(() => {
  'use strict';

  const API_BASE = new URLSearchParams(window.location.search).get('api') || window.location.origin;
  const TIMEOUT_MS = 4000;
  const ACTIVITY_MS = 450;
  const DISPLAY_DECAY_SIM_S = 0.32;
  const els = {
    stage: document.querySelector('#anatomy-stage'), canvas: document.querySelector('#anatomy-canvas'), empty: document.querySelector('#anatomy-empty'),
    status: document.querySelector('#anatomy-status'), caption: document.querySelector('#anatomy-caption'), placed: document.querySelector('#anatomy-placed'),
    spiking: document.querySelector('#anatomy-spiking'), unplaced: document.querySelector('#anatomy-unplaced'), reset: document.querySelector('#anatomy-reset'),
    filters: Array.from(document.querySelectorAll('[data-anatomy-filter]')),
  };
  let renderer = null;
  let manifest = null;
  let loadPending = false;
  let activityPending = false;
  let lastKey = null;
  let lastNewSampleAt = 0;
  let latestActivity = null;
  let inView = true;

  function endpoint(path) { return new URL(path, API_BASE).toString(); }
  function text(element, value) { element.textContent = value; }
  function safeNumber(value) { return Number.isFinite(value) ? value : null; }
  function format(value) { return Number.isFinite(value) ? value.toLocaleString() : '—'; }
  function setStatus(value, kind = '') { text(els.status, value); els.stage.dataset.state = kind; }

  async function fetchWithTimeout(url, options = {}) {
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), TIMEOUT_MS);
    try {
      const response = await fetch(url, Object.assign({ cache: 'no-store', signal: controller.signal }, options));
      if (!response.ok) throw new Error(`Local anatomy service returned ${response.status}.`);
      return response;
    } catch (error) {
      if (error && error.name === 'AbortError') throw new Error('Local anatomy service did not respond in time.');
      throw error;
    } finally { window.clearTimeout(timer); }
  }

  function checkedObject(value, name) {
    if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error(`${name} was not an object.`);
    return value;
  }

  function assetShape(asset, expectedRows, expectedColumns, name) {
    if (!asset || !Array.isArray(asset.shape) || asset.shape.length !== 2 || asset.shape[0] !== expectedRows || asset.shape[1] !== expectedColumns) {
      throw new Error(`Anatomy ${name} shape did not match its manifest.`);
    }
  }

  function regionRole(label) {
    const normalized = String(label || '').toLowerCase();
    if (normalized.startsWith('ol_') || normalized.startsWith('visual_')) return 2;
    if (normalized.startsWith('vnc_')) return 3;
    if (normalized.startsWith('cb_')) return 1;
    return 4;
  }

  function shader(gl, type, source) {
    const value = gl.createShader(type);
    gl.shaderSource(value, source); gl.compileShader(value);
    if (!gl.getShaderParameter(value, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(value) || 'WebGL shader failed to compile.');
    return value;
  }

  function program(gl) {
    const vertex = shader(gl, gl.VERTEX_SHADER, `
      attribute vec3 a_position; attribute float a_role;
      uniform mat4 u_matrix; uniform int u_filter; uniform float u_size; uniform int u_active;
      varying vec3 v_color;
      void main() {
        int role = int(a_role + 0.5);
        if (u_filter > 0 && role != u_filter) { gl_Position = vec4(2.0,2.0,2.0,1.0); gl_PointSize = 0.0; return; }
        gl_Position = u_matrix * vec4(a_position, 1.0);
        gl_PointSize = u_size;
        if (u_active == 1) v_color = vec3(0.79, 0.40, 0.13);
        else if (role == 2) v_color = vec3(0.25, 0.42, 0.50);
        else if (role == 3) v_color = vec3(0.29, 0.48, 0.34);
        else if (role == 4) v_color = vec3(0.48, 0.43, 0.36);
        else v_color = vec3(0.30, 0.50, 0.43);
      }`);
    const fragment = shader(gl, gl.FRAGMENT_SHADER, `
      precision mediump float; varying vec3 v_color; uniform float u_alpha;
      void main() { if (distance(gl_PointCoord, vec2(.5)) > .5) discard; gl_FragColor = vec4(v_color, u_alpha); }
    `);
    const value = gl.createProgram();
    gl.attachShader(value, vertex); gl.attachShader(value, fragment); gl.linkProgram(value);
    if (!gl.getProgramParameter(value, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(value) || 'WebGL program failed to link.');
    return value;
  }

  function identity() { return new Float32Array([1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1]); }
  function multiply(a, b) {
    const out = new Float32Array(16);
    for (let column = 0; column < 4; column += 1) for (let row = 0; row < 4; row += 1) {
      out[column * 4 + row] = a[row] * b[column * 4] + a[4 + row] * b[column * 4 + 1] + a[8 + row] * b[column * 4 + 2] + a[12 + row] * b[column * 4 + 3];
    }
    return out;
  }
  function perspective(fovy, aspect, near, far) {
    const f = 1 / Math.tan(fovy / 2); const range = 1 / (near - far);
    return new Float32Array([f / aspect,0,0,0, 0,f,0,0, 0,0,(near + far) * range,-1, 0,0,2 * near * far * range,0]);
  }
  function rotateX(angle) { const c = Math.cos(angle), s = Math.sin(angle); return new Float32Array([1,0,0,0, 0,c,s,0, 0,-s,c,0, 0,0,0,1]); }
  function rotateY(angle) { const c = Math.cos(angle), s = Math.sin(angle); return new Float32Array([c,0,-s,0, 0,1,0,0, s,0,c,0, 0,0,0,1]); }
  function translate(z) { const value = identity(); value[14] = z; return value; }

  class AnatomyRenderer {
    constructor(canvas, staticData, graphToPlaced) {
      this.canvas = canvas; this.graphToPlaced = graphToPlaced; this.staticData = staticData; this.gl = canvas.getContext('webgl', { antialias: false, alpha: false, preserveDrawingBuffer: false });
      if (!this.gl) throw new Error('WebGL is unavailable in this browser.');
      this.glProgram = program(this.gl); this.position = this.gl.getAttribLocation(this.glProgram, 'a_position'); this.role = this.gl.getAttribLocation(this.glProgram, 'a_role');
      this.uniforms = { matrix: this.gl.getUniformLocation(this.glProgram, 'u_matrix'), filter: this.gl.getUniformLocation(this.glProgram, 'u_filter'), size: this.gl.getUniformLocation(this.glProgram, 'u_size'), active: this.gl.getUniformLocation(this.glProgram, 'u_active'), alpha: this.gl.getUniformLocation(this.glProgram, 'u_alpha') };
      this.staticBuffer = this.gl.createBuffer(); this.events = []; this.filter = 0; this.yaw = .12; this.pitch = 0; this.distance = 3.15; this.pointer = null;
      this.gl.bindBuffer(this.gl.ARRAY_BUFFER, this.staticBuffer); this.gl.bufferData(this.gl.ARRAY_BUFFER, staticData, this.gl.STATIC_DRAW);
      this.installInput(); this.resize();
      new ResizeObserver(() => this.resize()).observe(canvas);
    }
    installInput() {
      this.canvas.addEventListener('pointerdown', (event) => { this.pointer = { id: event.pointerId, x: event.clientX, y: event.clientY }; this.canvas.setPointerCapture(event.pointerId); });
      this.canvas.addEventListener('pointermove', (event) => { if (!this.pointer || event.pointerId !== this.pointer.id) return; this.yaw += (event.clientX - this.pointer.x) * .012; this.pitch = Math.max(-1.3, Math.min(1.3, this.pitch + (event.clientY - this.pointer.y) * .012)); this.pointer = { id: event.pointerId, x: event.clientX, y: event.clientY }; this.render(); });
      this.canvas.addEventListener('pointerup', () => { this.pointer = null; });
      this.canvas.addEventListener('wheel', (event) => { event.preventDefault(); this.distance = Math.max(1.8, Math.min(6, this.distance + event.deltaY * .004)); this.render(); }, { passive: false });
      this.canvas.addEventListener('keydown', (event) => { const key = event.key.toLowerCase(); if (key === 'r') this.reset(); else if (key === '+' || key === '=') this.distance = Math.max(1.8, this.distance - .18); else if (key === '-') this.distance = Math.min(6, this.distance + .18); else if (key === 'arrowleft') this.yaw -= .12; else if (key === 'arrowright') this.yaw += .12; else if (key === 'arrowup') this.pitch = Math.max(-1.3, this.pitch - .12); else if (key === 'arrowdown') this.pitch = Math.min(1.3, this.pitch + .12); else return; event.preventDefault(); this.render(); });
    }
    reset() { this.yaw = .12; this.pitch = 0; this.distance = 3.15; this.render(); }
    resize() { const ratio = Math.min(window.devicePixelRatio || 1, 2); const width = Math.max(1, Math.round(this.canvas.clientWidth * ratio)); const height = Math.max(1, Math.round(this.canvas.clientHeight * ratio)); if (this.canvas.width !== width || this.canvas.height !== height) { this.canvas.width = width; this.canvas.height = height; } this.render(); }
    setFilter(value) { this.filter = value; this.render(); }
    addEvent(activity) {
      const indices = activity && activity.active && activity.active.graph_indices;
      const counts = activity && activity.active && activity.active.spike_counts;
      if (!Array.isArray(indices) || !Array.isArray(counts) || indices.length !== counts.length) return;
      const data = new Float32Array(indices.length * 4); let used = 0;
      indices.forEach((graphIndex, sourceIndex) => {
        const placedIndex = this.graphToPlaced.get(graphIndex);
        if (placedIndex === undefined || !Number.isFinite(counts[sourceIndex]) || counts[sourceIndex] <= 0) return;
        const base = placedIndex * 4; data[used * 4] = this.staticData[base]; data[used * 4 + 1] = this.staticData[base + 1]; data[used * 4 + 2] = this.staticData[base + 2]; data[used * 4 + 3] = this.staticData[base + 3]; used += 1;
      });
      if (!used) return;
      const buffer = this.gl.createBuffer(); this.gl.bindBuffer(this.gl.ARRAY_BUFFER, buffer); this.gl.bufferData(this.gl.ARRAY_BUFFER, data.subarray(0, used * 4), this.gl.STREAM_DRAW);
      this.events.push({ buffer, count: used, simTime: safeNumber(activity.sim_time_s) });
      while (this.events.length > 4) this.gl.deleteBuffer(this.events.shift().buffer);
      this.render(activity);
    }
    clearEvents() { this.events.forEach((event) => this.gl.deleteBuffer(event.buffer)); this.events = []; this.render(); }
    bind(buffer) { this.gl.bindBuffer(this.gl.ARRAY_BUFFER, buffer); this.gl.enableVertexAttribArray(this.position); this.gl.vertexAttribPointer(this.position, 3, this.gl.FLOAT, false, 16, 0); this.gl.enableVertexAttribArray(this.role); this.gl.vertexAttribPointer(this.role, 1, this.gl.FLOAT, false, 16, 12); }
    render(activity = latestActivity) {
      if (document.hidden || !inView || !this.gl || !this.staticData) return;
      const gl = this.gl; const aspect = this.canvas.width / this.canvas.height; const matrix = multiply(perspective(.82, aspect, .1, 20), multiply(translate(-this.distance), multiply(rotateX(this.pitch), rotateY(this.yaw))));
      gl.viewport(0, 0, this.canvas.width, this.canvas.height); gl.clearColor(.89, .92, .87, 1); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT); gl.useProgram(this.glProgram); gl.uniformMatrix4fv(this.uniforms.matrix, false, matrix); gl.uniform1i(this.uniforms.filter, this.filter); gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
      this.bind(this.staticBuffer); gl.uniform1i(this.uniforms.active, 0); gl.uniform1f(this.uniforms.alpha, .46); gl.uniform1f(this.uniforms.size, Math.max(1, Math.min(3.2, this.canvas.width / 480))); gl.drawArrays(gl.POINTS, 0, this.staticData.length / 4);
      const simTime = safeNumber(activity && activity.sim_time_s);
      this.events = this.events.filter((event) => { const retain = simTime === null || event.simTime === null || simTime - event.simTime <= DISPLAY_DECAY_SIM_S; if (!retain) gl.deleteBuffer(event.buffer); return retain; });
      this.events.forEach((event) => { const age = simTime !== null && event.simTime !== null ? Math.max(0, simTime - event.simTime) : 0; const alpha = Math.max(.08, .92 * (1 - age / DISPLAY_DECAY_SIM_S)); this.bind(event.buffer); gl.uniform1i(this.uniforms.active, 1); gl.uniform1f(this.uniforms.alpha, alpha); gl.uniform1f(this.uniforms.size, Math.max(3, Math.min(8, this.canvas.width / 170))); gl.drawArrays(gl.POINTS, 0, event.count); });
    }
  }

  async function load() {
    if (loadPending || renderer) return; loadPending = true;
    try {
      const response = await fetchWithTimeout(endpoint('/api/anatomy/manifest')); const value = checkedObject(await response.json(), 'Anatomy manifest');
      if (value.available !== true) throw new Error(value.error || 'Anatomical artifact is unavailable.');
      if (value.schema_version !== 1 || value.neuron_count !== 166700 || !value.assets || !Array.isArray(value.categories)) throw new Error('Anatomical manifest failed compatibility checks.');
      assetShape(value.assets.positions, value.placed_count, 3, 'positions');
      if (value.assets.positions.dtype !== '<f4' || value.assets.placed_graph_indices?.dtype !== '<u4' || value.assets.superclass_indices?.dtype !== '|u1') throw new Error('Anatomy asset types did not match the manifest.');
      const [positionsBuffer, graphBuffer, classesBuffer] = await Promise.all([
        fetchWithTimeout(endpoint('/api/anatomy/assets/positions.f32')).then((reply) => reply.arrayBuffer()),
        fetchWithTimeout(endpoint('/api/anatomy/assets/placed_graph_indices.u32')).then((reply) => reply.arrayBuffer()),
        fetchWithTimeout(endpoint('/api/anatomy/assets/superclass_indices.u8')).then((reply) => reply.arrayBuffer()),
      ]);
      if (positionsBuffer.byteLength !== value.placed_count * 3 * 4 || graphBuffer.byteLength !== value.placed_count * 4 || classesBuffer.byteLength !== value.neuron_count) throw new Error('Anatomy asset sizes did not match the manifest.');
      const positions = new Float32Array(positionsBuffer); const graphIndices = new Uint32Array(graphBuffer); const classes = new Uint8Array(classesBuffer);
      let minX = Infinity, minY = Infinity, minZ = Infinity, maxX = -Infinity, maxY = -Infinity, maxZ = -Infinity;
      positions.forEach((coordinate, index) => { if (!Number.isFinite(coordinate)) throw new Error(`Non-finite soma coordinate at ${index}.`); if (index % 3 === 0) { minX = Math.min(minX, coordinate); maxX = Math.max(maxX, coordinate); } else if (index % 3 === 1) { minY = Math.min(minY, coordinate); maxY = Math.max(maxY, coordinate); } else { minZ = Math.min(minZ, coordinate); maxZ = Math.max(maxZ, coordinate); } });
      const center = [(minX + maxX) / 2, (minY + maxY) / 2, (minZ + maxZ) / 2]; const scale = 2 / Math.max(maxX - minX, maxY - minY, maxZ - minZ, 1);
      const categoryByIndex = new Map(value.categories.map((category) => [category.index, category])); const staticData = new Float32Array(value.placed_count * 4); const graphToPlaced = new Map();
      graphIndices.forEach((graphIndex, placedIndex) => { if (graphIndex >= classes.length || graphToPlaced.has(graphIndex)) throw new Error('Placed graph-index mapping was invalid.'); const position = placedIndex * 3; const out = placedIndex * 4; const rawX = (positions[position] - center[0]) * scale; const rawY = (positions[position + 1] - center[1]) * scale; const rawZ = (positions[position + 2] - center[2]) * scale; staticData[out] = rawX; staticData[out + 1] = rawZ; staticData[out + 2] = rawY; staticData[out + 3] = regionRole(categoryByIndex.get(classes[graphIndex])?.label); graphToPlaced.set(graphIndex, placedIndex); });
      manifest = value; renderer = new AnatomyRenderer(els.canvas, staticData, graphToPlaced);
      text(els.placed, format(value.placed_count)); text(els.spiking, '—'); text(els.unplaced, '—'); setStatus(`${format(value.placed_count)} placed · raw EM voxels`, 'ready'); text(els.caption, 'Static released soma coordinates · unregistered raw EM voxels · display axes X/Z/Y.');
      els.canvas.toggleAttribute('hidden', false); els.empty.toggleAttribute('hidden', true); els.stage.classList.remove('is-empty'); els.stage.setAttribute('aria-busy', 'false'); els.reset.disabled = false; renderer.resize();
      const present = new Set(value.categories.map((category) => regionRole(category.label))); els.filters.forEach((button) => { const role = button.dataset.anatomyFilter; button.disabled = role !== 'all' && !present.has({ brain: 1, optic: 2, vnc: 3, other: 4 }[role]); });
      pollActivity();
    } catch (error) {
      setStatus(error.message || 'Anatomical artifact unavailable.', 'error'); text(els.caption, 'No anatomical point cloud is shown without the local artifact.'); els.stage.setAttribute('aria-busy', 'false');
    } finally { loadPending = false; }
  }

  function updateActivity(value) {
    if (!value || value.available !== true || value.runtime_status !== 'ready') throw new Error((value && value.error) || 'Anatomical activity is unavailable.');
    const trial = Number.isSafeInteger(value.trial_id) ? value.trial_id : null; const sample = Number.isSafeInteger(value.sample_id) ? value.sample_id : null;
    if (trial === null || sample === null) throw new Error('Anatomical activity was missing trial or sample identifiers.');
    const key = `${trial}:${sample}`;
    const pausedSnapshot = value.paused === true && value.stepping !== true;
    if (lastKey === key) {
      const heldMs = Date.now() - lastNewSampleAt;
      if (pausedSnapshot) {
        renderer.clearEvents(); setStatus(`Paused · sample ${sample} held`, 'paused');
        text(els.caption, 'Paused 20 ms simulation observation held; activity highlights are cleared.');
      } else if (heldMs > 3000) {
        renderer.clearEvents(); setStatus(`No newer sample for ${(heldMs / 1000).toFixed(1)} s`, 'stalled');
        text(els.caption, 'Latest 20 ms simulation observation is held; no current activity highlight is shown.');
      } else {
        setStatus(value.stepping === true ? `Bounded step · sample ${sample} held` : `Running · sample ${sample} held`, 'ready');
        text(els.caption, 'Latest 20 ms simulation observation held while awaiting a newer sample.');
      }
      return;
    }
    const reset = lastKey && !lastKey.startsWith(`${trial}:`); lastKey = key; latestActivity = value;
    lastNewSampleAt = Date.now();
    if (reset || pausedSnapshot) renderer.clearEvents();
    if (!pausedSnapshot) renderer.addEvent(value);
    const totals = checkedObject(value.totals, 'Anatomy totals'); text(els.spiking, format(totals.placed_active_neurons)); text(els.unplaced, format(totals.unplaced_active_neurons));
    const sim = safeNumber(value.sim_time_s); const valid = value.conservation && value.conservation.spikes === true && value.conservation.active_neurons === true;
    setStatus(!valid ? `Sample ${sample} · totals need review` : (pausedSnapshot ? `Paused · sample ${sample}` : (value.stepping === true ? `Bounded step · sample ${sample}` : `Running · sample ${sample}`)), valid ? (pausedSnapshot ? 'paused' : 'ready') : 'error');
    text(els.caption, pausedSnapshot ? `Paused 20 ms simulation observation at ${sim === null ? 'unknown time' : `${sim.toFixed(2)} s`} · activity highlights are cleared.` : `Exact sparse spikes at ${sim === null ? 'unknown time' : `${sim.toFixed(2)} s`} · display-only highlight trails newer simulation observations.`);
  }

  async function pollActivity() {
    if (activityPending || !renderer || document.hidden || !inView) return; activityPending = true;
    try { updateActivity(await (await fetchWithTimeout(endpoint('/api/anatomy/activity'))).json()); }
    catch (error) { setStatus(error.message || 'Anatomical activity unavailable.', 'error'); text(els.caption, 'Static soma positions remain visible; no current activity highlight is shown.'); if (renderer) renderer.clearEvents(); }
    finally { activityPending = false; }
  }

  els.filters.forEach((button) => button.addEventListener('click', () => { if (!renderer) return; const name = button.dataset.anatomyFilter; const role = { all: 0, brain: 1, optic: 2, vnc: 3, other: 4 }[name]; renderer.setFilter(role); els.filters.forEach((entry) => entry.setAttribute('aria-pressed', String(entry === button))); }));
  els.reset.addEventListener('click', () => renderer && renderer.reset());
  document.addEventListener('visibilitychange', () => { if (!document.hidden) { renderer && renderer.render(); pollActivity(); } });
  new IntersectionObserver((entries) => { inView = entries.some((entry) => entry.isIntersecting); if (inView) { renderer && renderer.render(); pollActivity(); } }, { threshold: .05 }).observe(els.stage);
  load(); window.setInterval(pollActivity, ACTIVITY_MS);
})();

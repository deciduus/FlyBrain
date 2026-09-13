(() => {
  'use strict';

  const STATE_MS = 160;
  const HISTORY_MS = 700;
  const FRAME_MS = 125;
  const TIMEOUT_MS = 2400;
  const ACTION_TIMEOUT_MS = 10000;
  const STALE_MS = 3000;
  const PRESETS = [
    ['background', 'Background'], ['left', 'Left light'], ['right', 'Right light'],
    ['moving_pattern', 'Moving pattern'], ['world_beacon', 'Direction light'], ['landmark', 'Arena light'],
  ];
  const apiBase = new URLSearchParams(window.location.search).get('api') || window.location.origin;
  const els = {
    connection: document.querySelector('#connection'), connectionText: document.querySelector('#connection-text'),
    play: document.querySelector('#play-button'), pause: document.querySelector('#pause-button'), reset: document.querySelector('#reset-button'),
    slider: document.querySelector('#stimulus-level'), sliderValue: document.querySelector('#stimulus-value'), angleControl: document.querySelector('#angle-control'), angleSlider: document.querySelector('#beacon-angle'), angleValue: document.querySelector('#beacon-angle-value'), presets: document.querySelector('#preset-buttons'), action: document.querySelector('#action-message'),
    stimulusStage: document.querySelector('#stimulus-stage'), stimulusCanvas: document.querySelector('#stimulus-preview'), stimulusEmpty: document.querySelector('#stimulus-empty'), stimulusStatus: document.querySelector('#stimulus-status'), stimulusCaption: document.querySelector('#stimulus-caption'),
    bodyStage: document.querySelector('#body-stage'), bodyFrame: document.querySelector('#body-frame'), bodyEmpty: document.querySelector('#body-empty'), bodyStatus: document.querySelector('#body-status'), bodyCaption: document.querySelector('#body-caption'),
    active: document.querySelector('#active-count'), spikes: document.querySelector('#spike-count'), simTime: document.querySelector('#sim-time'), neuronCount: document.querySelector('#neuron-count'), readout: document.querySelector('#readout-text'), readoutBars: document.querySelector('#readout-bars'),
    activityStatus: document.querySelector('#activity-status'), trace: document.querySelector('#activity-trace'), tracePath: document.querySelector('#activity-trace-path'), traceEmpty: document.querySelector('#activity-empty'), traceStart: document.querySelector('#trace-start'), traceRange: document.querySelector('#trace-range'), traceEnd: document.querySelector('#trace-end'),
    couplingMode: document.querySelector('#coupling-mode'), couplingText: document.querySelector('#coupling-text'), bodyConnect: document.querySelector('#body-connect-button'), bodyView: document.querySelector('#body-view-button'), about: document.querySelector('#about-provenance'),
  };
  let state = null;
  let statePending = false;
  let historyPending = false;
  let framePending = false;
  let actionPending = false;
  let lastSampleId = null;
  let lastSampleAt = 0;
  let actionEpoch = 0;
  let activeFrameUrl = null;
  let bodyEpoch = 0;
  let bodyView = 'close';
  let bodyViewPreference = null;
  let history = [];

  function endpoint(path) { return new URL(path, apiBase).toString(); }
  function setText(el, text) { el.textContent = text; }
  function number(value, suffix, digits = 0) { return Number.isFinite(value) ? value.toFixed(digits) + suffix : '—'; }
  function ready(value) { return value && value.status === 'ready'; }
  function escapeText(value) { return typeof value === 'string' && value ? value : '—'; }
  function landmarkSample(value) {
    const sample = value && value.body && value.body.environment && value.body.environment.landmark;
    return sample && typeof sample === 'object' ? sample : null;
  }
  function arenaAvailable(value) {
    const body = value && value.body;
    return Boolean(body && body.environment && body.environment.name === 'landmark_arena' && typeof body.arena_frame_url === 'string' && body.arena_frame_url);
  }

  async function fetchWithTimeout(url, options, timeout = TIMEOUT_MS) {
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), timeout);
    try { return await fetch(url, Object.assign({}, options, { signal: controller.signal })); }
    catch (error) { if (error && error.name === 'AbortError') throw new Error('Local brain service did not respond in time.'); throw error; }
    finally { window.clearTimeout(timer); }
  }

  function setConnection(kind, message) {
    els.connection.dataset.state = kind;
    setText(els.connectionText, message);
  }

  function setAction(message, error) {
    setText(els.action, message || '');
    els.action.classList.toggle('is-error', Boolean(error));
  }

  function updateControlAvailability(value) {
    const available = ready(value) && !actionPending;
    const bench = Boolean(value && value.experiment && value.experiment.enabled);
    els.play.disabled = !available || !value.paused || bench;
    els.pause.disabled = !available || (value.paused && !bench);
    els.pause.textContent = bench ? 'Stop experiment' : 'Pause';
    els.reset.disabled = !available;
    els.slider.disabled = !available || bench;
    const hasLandmark = Boolean(landmarkSample(value));
    Array.from(els.presets.querySelectorAll('button')).forEach((button) => {
      button.disabled = !available || bench || (button.dataset.preset === 'landmark' && !(value && value.body && value.body.requested && hasLandmark));
    });
    const body = value && value.body;
    els.bodyConnect.disabled = !available || !body || bench;
    els.angleSlider.disabled = !available || bench || !value || (value.stimulus && value.stimulus.type !== 'world_beacon');
    els.bodyView.disabled = !available || bench || !arenaAvailable(value);
  }

  function renderPresets(current) {
    if (els.presets.children.length) {
      Array.from(els.presets.children).forEach((button) => {
        button.setAttribute('aria-pressed', String(current === button.dataset.preset));
        const landmarkReady = Boolean(state && state.body && state.body.requested && landmarkSample(state));
        button.disabled = !ready(state) || actionPending || (button.dataset.preset === 'landmark' && !landmarkReady);
      });
      return;
    }
    PRESETS.forEach(([type, label]) => {
      const button = document.createElement('button');
      button.type = 'button'; button.textContent = label; button.dataset.preset = type;
      button.setAttribute('aria-pressed', String(current === type));
      const landmarkReady = Boolean(state && state.body && state.body.requested && landmarkSample(state));
      button.disabled = !ready(state) || actionPending || (type === 'landmark' && !landmarkReady);
      els.presets.append(button);
    });
  }

  function intensity(stimulus) {
    if (!stimulus || !stimulus.parameters) return null;
    const params = stimulus.parameters;
    if (stimulus.type === 'background') return Number.isFinite(params.background) ? params.background : null;
    if (stimulus.type === 'moving_pattern') return Number.isFinite(params.contrast) ? params.contrast : null;
    return Number.isFinite(params.intensity) ? params.intensity : null;
  }

  function drawSensoryPreview(preview) {
    const values = preview && preview.values;
    const width = preview && preview.width;
    const height = preview && preview.height;
    if (!Array.isArray(values) || !Number.isInteger(width) || !Number.isInteger(height) || width <= 0 || height <= 0 || values.length !== width * height || values.some((value) => !Number.isFinite(value))) {
      els.stimulusCanvas.toggleAttribute('hidden', true); els.stimulusEmpty.toggleAttribute('hidden', false); els.stimulusStage.classList.add('is-empty'); return;
    }
    const canvas = els.stimulusCanvas;
    canvas.width = width; canvas.height = height;
    const context = canvas.getContext('2d', { alpha: false });
    const pixels = context.createImageData(width, height);
    values.forEach((value, index) => {
      const shade = Math.max(0, Math.min(255, Math.round(value * 255)));
      const offset = index * 4;
      pixels.data[offset] = shade; pixels.data[offset + 1] = shade; pixels.data[offset + 2] = shade; pixels.data[offset + 3] = 255;
    });
    context.putImageData(pixels, 0, 0);
    canvas.toggleAttribute('hidden', false); els.stimulusEmpty.toggleAttribute('hidden', true); els.stimulusStage.classList.remove('is-empty');
  }

  function hideBodyFrame(message) {
    bodyEpoch += 1;
    if (activeFrameUrl) { URL.revokeObjectURL(activeFrameUrl); activeFrameUrl = null; }
    els.bodyFrame.removeAttribute('src'); els.bodyFrame.toggleAttribute('hidden', true); els.bodyEmpty.toggleAttribute('hidden', false); els.bodyStage.classList.add('is-empty');
    if (message) setText(els.bodyCaption, message);
  }

  function renderReadouts(readouts) {
    els.readoutBars.replaceChildren();
    if (!Array.isArray(readouts) || !readouts.length) { setText(els.readout, 'No neural readout reported.'); return; }
    const readoutKey = (item) => `${item.type || ''}:${item.side || ''}`;
    const findChannels = (keys) => keys.map((key) => readouts.find((item) => item && readoutKey(item) === key)).filter(Boolean);
    // These four cells are the fixed decoder inputs declared by /api/info.
    const adapter = findChannels(['DNp20:R', 'DNp20:L', 'DNpe017:R', 'DNpe017:L']);
    const comparator = findChannels(['DNa02:R', 'DNa02:L']);
    const visible = adapter.concat(comparator);
    const brief = adapter.map((item) => `${escapeText(item.type)}${item.side ? ` · ${item.side}` : ''}: ${number(item.rate_hz_ema, ' Hz', 1)}`).join(' · ');
    setText(els.readout, brief);
    const finiteRates = visible.map((item) => item.rate_hz_ema).filter(Number.isFinite);
    const maximum = Math.max(1, ...finiteRates);
    function addGroup(label, entries) {
      if (!entries.length) return;
      const heading = document.createElement('p'); heading.className = 'readout-group-title'; heading.textContent = label; els.readoutBars.append(heading);
      entries.forEach((item) => {
      const row = document.createElement('div'); row.className = 'readout-bar';
      const label = document.createElement('span'); label.textContent = `${escapeText(item.type)}${item.side ? ` ${item.side}` : ''}`;
      const track = document.createElement('i'); const fill = document.createElement('span'); fill.style.width = `${Number.isFinite(item.rate_hz_ema) ? Math.max(0, Math.min(100, item.rate_hz_ema / maximum * 100)) : 0}%`; track.append(fill);
      const value = document.createElement('span'); value.textContent = number(item.rate_hz_ema, ' Hz', 1);
      row.append(label, track, value); els.readoutBars.append(row);
      });
    }
    addGroup('BCI adapter signals', adapter);
    addGroup('Observed role comparator', comparator);
  }

  function renderBody(value) {
    const body = value && value.body;
    if (!body) { els.bodyView.toggleAttribute('hidden', true); setText(els.bodyStatus, 'Body status unavailable'); setText(els.couplingMode, 'No body report'); setText(els.couplingText, 'The brain service has not reported a physical bridge.'); hideBodyFrame('Neural mode only.'); return; }
    const hasArena = arenaAvailable(value);
    if (!hasArena) bodyView = 'close';
    else if (bodyViewPreference === null) bodyView = 'arena';
    else bodyView = bodyViewPreference;
    els.bodyView.toggleAttribute('hidden', !hasArena);
    els.bodyView.textContent = bodyView === 'arena' ? 'Close view' : 'Arena view';
    const connected = body.connected === true && body.status === 'connected';
    const pausedPreview = value.paused && body.requested && body.status === 'waiting' && Number.isFinite(body.heading_rad);
    const status = escapeText(body.status);
    setText(els.bodyStatus, connected ? 'Connected body frame' : (pausedPreview ? 'Body paused · connection released' : `Body ${status}`));
    setText(els.couplingMode, connected ? 'Neural readout connected to body' : (pausedPreview ? 'Ready to resume' : `Body ${status}`));
    els.couplingMode.classList.toggle('is-connected', connected); els.couplingMode.classList.toggle('is-unavailable', !connected);
    const decoder = value.decoder || {};
    const motor = Number.isFinite(decoder.forward) && Number.isFinite(decoder.turn) ? `forward ${decoder.forward.toFixed(2)} · turn ${decoder.turn.toFixed(2)}` : null;
    setText(els.couplingText, connected ? `${escapeText(decoder.label)} · ${motor || 'motor values unavailable'} · experimental neural adapter` : (body.error || (body.requested ? 'Press Play to resume neural control of the body.' : 'Connect the body to let the neural readout drive its gait.')));
    els.bodyConnect.textContent = body.requested ? 'Disconnect body' : 'Connect body'; els.bodyConnect.classList.toggle('is-connected', body.requested === true);
    if (!connected && !pausedPreview) { hideBodyFrame(body.error || (body.requested ? 'Press Play to begin the connection.' : 'Neural mode only.')); return; }
    const heading = Number.isFinite(body.heading_rad) ? ` heading ${(body.heading_rad * 180 / Math.PI).toFixed(1)}°` : '';
    const landmark = landmarkSample(value);
    const relative = landmark && Number.isFinite(landmark.relative_azimuth_rad) ? landmark.relative_azimuth_rad * 180 / Math.PI : null;
    const relativeText = Number.isFinite(relative) ? `${relative.toFixed(1)}° left` : 'relative bearing unavailable';
    const landmarkText = landmark ? `range ${number(landmark.horizontal_distance_mm, ' mm', 1)} · ${relativeText}` : '';
    const sampleText = value.paused ? 'Held sample' : `Live sample · step ${Number.isSafeInteger(body.sequence) ? body.sequence : '—'}`;
    const viewText = bodyView === 'arena' ? 'Arena view' : 'Close view';
    setText(els.bodyCaption, `${viewText} · ${sampleText}${heading}${landmarkText ? ` · ${landmarkText}` : ''}${landmark ? ' · Light from landmark geometry · optics approximate · learning off' : ''}`);
    const framePath = bodyView === 'arena' && hasArena ? body.arena_frame_url : (body.frame_url || '/api/body-frame.jpg');
    els.bodyFrame.alt = bodyView === 'arena' ? 'Latest landmark arena frame connected to this brain experiment' : 'Latest FlyGym body frame connected to this brain experiment';
    scheduleFrame(framePath);
  }

  function renderState(value) {
    state = value;
    if (!ready(value)) {
      const message = value && value.status === 'error' ? (value.error || 'Brain service reported an error.') : 'Starting local brain…';
      setConnection(value && value.status === 'error' ? 'error' : 'connecting', message);
      els.angleControl.toggleAttribute('hidden', true);
      setText(els.activityStatus, message); setText(els.active, '—'); setText(els.spikes, '—'); setText(els.simTime, '—'); renderReadouts(null); drawSensoryPreview(null); renderHistory(null); hideBodyFrame('Body frame unavailable.'); updateControlAvailability(value); return;
    }
    const now = Date.now();
    const sampleId = Number.isSafeInteger(value.sample_id) ? value.sample_id : null;
    if (!value.paused && sampleId !== null && sampleId !== lastSampleId) { lastSampleId = sampleId; lastSampleAt = now; }
    const stale = !value.paused && lastSampleAt && now - lastSampleAt > STALE_MS;
    const bench = Boolean(value.experiment && value.experiment.enabled);
    const runLabel = bench ? (value.stepping ? 'Experiment advancing' : 'Experiment between steps') : (value.paused ? 'Brain paused' : 'Brain running');
    setConnection(stale ? 'stalled' : (value.paused && !value.stepping ? 'paused' : 'ready'), stale ? 'Simulation samples have stopped advancing' : runLabel);
    const source = value.source || {};
    setText(els.neuronCount, Number.isFinite(source.neurons) ? source.neurons.toLocaleString() : '166,700');
    setText(els.active, number(value.activity && value.activity.active_neurons_interval, ''));
    setText(els.spikes, number(value.activity && value.activity.spikes_interval, ''));
    setText(els.simTime, number(value.sim_time_s, ' s', 2));
    renderReadouts(value.activity && value.activity.readouts);
    const stimulus = value.stimulus || {};
    const level = intensity(stimulus);
    if (document.activeElement !== els.slider) {
      if (Number.isFinite(level)) { els.slider.value = String(Math.max(0, Math.min(1, level))); setText(els.sliderValue, level.toFixed(2)); } else setText(els.sliderValue, '—');
    }
    renderPresets(stimulus.type);
    const worldBeacon = stimulus.type === 'world_beacon';
    const angleRad = worldBeacon && stimulus.parameters && Number.isFinite(stimulus.parameters.beacon_angle_rad) ? stimulus.parameters.beacon_angle_rad : 0;
    els.angleControl.toggleAttribute('hidden', !worldBeacon);
    if (document.activeElement !== els.angleSlider) {
      els.angleSlider.value = String(Math.max(-180, Math.min(180, angleRad * 180 / Math.PI)));
      setText(els.angleValue, `${Number(els.angleSlider.value).toFixed(0)}°`);
    }
    drawSensoryPreview(value.sensory_preview);
    setText(els.stimulusStatus, value.sensory_preview ? `Input sample ${Number.isSafeInteger(value.sensory_preview.sample_id) ? value.sensory_preview.sample_id : '—'}` : 'Preview unavailable');
    const stimulusLabel = stimulus.type === 'world_beacon' ? 'Direction light' : (stimulus.type === 'landmark' ? 'Arena light' : stimulus.type);
    setText(els.stimulusCaption, stimulus.type ? `${stimulusLabel.replace(/_/g, ' ')} · applied light, approximate retinal map` : 'No stimulus data yet.');
    setText(els.activityStatus, stale ? 'Latest state is stale; trace is held.' : `${Number.isFinite(value.observation_interval_ms) ? value.observation_interval_ms + ' ms observation interval' : 'Live service samples'}`);
    const provenance = source.commit ? `Pinned source ${source.commit}${Number.isFinite(source.edges) ? ` · ${source.edges.toLocaleString()} connections` : ''}.` : 'Local runtime provenance has not been reported yet.';
    setText(els.about, provenance);
    renderBody(value); updateControlAvailability(value);
  }

  function renderHistory(payload) {
    const samples = Array.isArray(payload && payload.samples) ? payload.samples.filter((item) => Number.isFinite(item.sim_time_s) && Number.isFinite(item.spikes_interval)) : [];
    history = samples.slice(-120);
    if (history.length < 2) { els.trace.toggleAttribute('hidden', true); els.traceEmpty.toggleAttribute('hidden', false); return; }
    const min = Math.min(...history.map((item) => item.spikes_interval)); const max = Math.max(...history.map((item) => item.spikes_interval));
    const low = min === max ? Math.max(0, min - 1) : min; const high = min === max ? max + 1 : max;
    const start = history[0].sim_time_s; const end = history[history.length - 1].sim_time_s; const span = end - start;
    const path = history.map((item, index) => {
      const x = span > 0 ? 42 + (item.sim_time_s - start) / span * 544 : 42 + index / (history.length - 1) * 544;
      const y = 122 - (item.spikes_interval - low) / (high - low) * 96;
      return `${index ? 'L' : 'M'}${x.toFixed(2)},${y.toFixed(2)}`;
    }).join(' ');
    els.tracePath.setAttribute('d', path); els.trace.toggleAttribute('hidden', false); els.traceEmpty.toggleAttribute('hidden', true);
    setText(els.traceStart, `t=${start.toFixed(2)} s`); setText(els.traceRange, `Scale: ${low.toLocaleString()}–${high.toLocaleString()} spikes`); setText(els.traceEnd, `t=${end.toFixed(2)} s`);
  }

  async function pollState() {
    if (statePending) return;
    statePending = true; const requestEpoch = actionEpoch;
    try {
      const response = await fetchWithTimeout(endpoint('/api/state'), { cache: 'no-store' });
      if (!response.ok) throw new Error(`Brain service returned ${response.status}.`);
      const result = await response.json();
      if (requestEpoch === actionEpoch) renderState(result);
    } catch (error) {
      setConnection('error', error.message || 'Brain service unavailable'); setText(els.activityStatus, 'No current brain data.'); setText(els.active, '—'); setText(els.spikes, '—'); setText(els.simTime, '—'); renderReadouts(null); drawSensoryPreview(null); renderHistory(null); hideBodyFrame('Body frame unavailable.'); updateControlAvailability(null);
    } finally { statePending = false; }
  }

  async function pollHistory() {
    if (historyPending || !ready(state)) return;
    historyPending = true;
    try {
      const response = await fetchWithTimeout(endpoint('/api/history?limit=120'), { cache: 'no-store' });
      if (!response.ok) throw new Error(`History returned ${response.status}.`);
      renderHistory(await response.json());
    } catch (_) { /* state remains the source of truthful connection status */ }
    finally { historyPending = false; }
  }

  async function scheduleFrame(framePath) {
    if (framePending) return;
    const epoch = bodyEpoch; framePending = true;
    try {
      const response = await fetchWithTimeout(endpoint(framePath), { cache: 'no-store', headers: { Accept: 'image/jpeg' } });
      if (!response.ok) throw new Error('Body frame is not ready.');
      const blob = await response.blob();
      if (!blob.size || epoch !== bodyEpoch || !(state && state.body && state.body.requested)) return;
      const url = URL.createObjectURL(blob); const image = new Image(); image.src = url; await image.decode();
      if (epoch !== bodyEpoch) { URL.revokeObjectURL(url); return; }
      if (activeFrameUrl) URL.revokeObjectURL(activeFrameUrl); activeFrameUrl = url; els.bodyFrame.src = url; els.bodyFrame.toggleAttribute('hidden', false); els.bodyEmpty.toggleAttribute('hidden', true); els.bodyStage.classList.remove('is-empty');
    } catch (_) { if (epoch === bodyEpoch) hideBodyFrame('Body frame unavailable.'); }
    finally { framePending = false; }
  }

  function currentStimulus(type, level) {
    const parameters = Object.assign({}, state && state.stimulus && state.stimulus.type === type ? state.stimulus.parameters : {}, type === 'background' ? { background: level } : (type === 'moving_pattern' ? { contrast: level } : { intensity: level }));
    if (type === 'world_beacon') {
      if (!Number.isFinite(parameters.beacon_angle_rad)) parameters.beacon_angle_rad = 0;
      if (!Number.isFinite(parameters.beacon_width)) parameters.beacon_width = 0.12;
    }
    return { type, parameters };
  }

  async function action(payload, success) {
    if (actionPending) return;
    actionPending = true; actionEpoch += 1; updateControlAvailability(state); setAction('Applying local experiment change…');
    try {
      const response = await fetchWithTimeout(endpoint('/api/action'), { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) }, ACTION_TIMEOUT_MS);
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.error || `Action returned ${response.status}.`);
      renderState(result); setAction(success || 'Applied.');
    } catch (error) { setAction(error.message || 'Action failed.', true); }
    finally { actionPending = false; updateControlAvailability(state); }
  }

  els.play.addEventListener('click', () => action({ action: 'resume' }, 'Brain resumed.'));
  els.pause.addEventListener('click', () => action({ action: 'pause' }, 'Brain paused.'));
  els.reset.addEventListener('click', () => { hideBodyFrame('Resetting neural trial…'); action({ action: 'reset' }, 'Trial reset to background and paused.'); });
  els.slider.addEventListener('input', () => setText(els.sliderValue, Number(els.slider.value).toFixed(2)));
  els.slider.addEventListener('change', () => action({ action: 'stimulus', stimulus: currentStimulus((state && state.stimulus && state.stimulus.type) || 'background', Number(els.slider.value)) }, 'Stimulus level updated.'));
  els.angleSlider.addEventListener('input', () => setText(els.angleValue, `${Number(els.angleSlider.value).toFixed(0)}°`));
  els.angleSlider.addEventListener('change', () => {
    const stimulus = currentStimulus('world_beacon', Number(els.slider.value));
    stimulus.parameters.beacon_angle_rad = Number(els.angleSlider.value) * Math.PI / 180;
    action({ action: 'stimulus', stimulus }, 'Direction light angle updated.');
  });
  els.presets.addEventListener('click', (event) => {
    const button = event.target.closest('button[data-preset]');
    if (!button) return;
    const type = button.dataset.preset;
    const level = type === 'background' ? 0 : (state && state.stimulus && state.stimulus.type === 'background' ? 1 : Number(els.slider.value));
    action({ action: 'stimulus', stimulus: currentStimulus(type, level) }, `Stimulus set to ${button.textContent}.`);
  });
  els.bodyConnect.addEventListener('click', () => action({ action: 'body_connect', enabled: !(state && state.body && state.body.requested) }, state && state.body && state.body.requested ? 'Body disconnect requested.' : 'Body connection requested.'));
  els.bodyView.addEventListener('click', () => {
    if (!arenaAvailable(state)) return;
    bodyViewPreference = bodyView === 'arena' ? 'close' : 'arena';
    bodyView = bodyViewPreference;
    hideBodyFrame('Switching body view…');
    renderBody(state);
  });

  renderPresets(null); updateControlAvailability(null); pollState();
  window.setInterval(pollState, STATE_MS); window.setInterval(pollHistory, HISTORY_MS); window.setInterval(() => { if (state && state.body && state.body.requested) { const path = bodyView === 'arena' && arenaAvailable(state) ? state.body.arena_frame_url : (state.body.frame_url || '/api/body-frame.jpg'); scheduleFrame(path); } }, FRAME_MS);
  window.addEventListener('beforeunload', () => { if (activeFrameUrl) URL.revokeObjectURL(activeFrameUrl); });
})();

(() => {
  'use strict';

  const PAUSED_POLL_MS = 500;
  const LIVE_POLL_MS = 50;
  const FRAME_MS = 50;
  const BENCH_POLL_MS = 5000;
  const FRESHNESS_TIMEOUT_MS = 3000;
  const TRACE_WINDOW_S = 2;
  const STATE_TIMEOUT_MS = 2500;
  const FRAME_TIMEOUT_MS = 2000;
  const ACTION_TIMEOUT_MS = 5000;
  const LEGS = [
    ['lf', 'Left front'], ['lm', 'Left middle'], ['lh', 'Left hind'],
    ['rf', 'Right front'], ['rm', 'Right middle'], ['rh', 'Right hind'],
  ];
  const els = {
    connection: document.querySelector('.connection'),
    statusText: document.querySelector('#status-text'),
    sceneStage: document.querySelector('#scene-stage'),
    sceneCaption: document.querySelector('#scene-caption'),
    frame: document.querySelector('#simulation-frame'),
    sceneEmpty: document.querySelector('#scene-empty'),
    sceneEmptyText: document.querySelector('#scene-empty-text'),
    fit: document.querySelector('#fit-button'),
    closer: document.querySelector('#closer-button'),
    expand: document.querySelector('#expand-button'),
    focusPause: document.querySelector('#focus-pause-button'),
    actionMessage: document.querySelector('#action-message'),
    pause: document.querySelector('#pause-button'),
    reset: document.querySelector('#reset-button'),
    controls: Array.from(document.querySelectorAll('[data-control]')),
    metricTime: document.querySelector('#metric-time'),
    metricDistance: document.querySelector('#metric-distance'),
    metricRtf: document.querySelector('#metric-rtf'),
    physics: document.querySelector('#physics-label'),
    controller: document.querySelector('#controller-label'),
    brainControl: document.querySelector('#brain-control-state'),
    bodyTilt: document.querySelector('#body-tilt'),
    bodyHeight: document.querySelector('#body-height'),
    observationStatus: document.querySelector('#observation-status'),
    tiltTrace: document.querySelector('#tilt-trace'),
    tiltPath: document.querySelector('#tilt-trace-path'),
    tiltEmpty: document.querySelector('#tilt-trace-empty'),
    tiltValue: document.querySelector('#tilt-trace-value'),
    tiltStart: document.querySelector('#tilt-trace-start'),
    tiltRange: document.querySelector('#tilt-trace-range'),
    tiltEnd: document.querySelector('#tilt-trace-end'),
    legRows: document.querySelector('#leg-observation'),
    benchStatus: document.querySelector('#bench-status'),
    benchRuns: document.querySelector('#bench-runs'),
    sourceLinks: document.querySelector('#source-links'),
    runtimeDetails: document.querySelector('#runtime-details'),
  };

  let lastState = null;
  let statePending = false;
  let framePending = false;
  let benchPending = false;
  let actionPending = false;
  let stateVersion = 0;
  let lastStatePollAt = 0;
  let activeFrameUrl = null;
  let viewerEpoch = 0;
  let renderedFrameId = null;
  let forceFrameFetch = false;
  let infoRequested = false;
  let focusReturnElement = null;
  let trace = [];
  let traceTrialId = null;
  let traceSampleId = null;
  let traceSimTime = null;
  let freshnessTrialId = null;
  let freshnessSimTime = null;
  let freshnessFrameId = null;
  let lastSimProgressAt = null;
  let lastFrameProgressAt = null;
  let freshnessState = 'fresh';

  async function fetchWithTimeout(url, options, timeoutMs) {
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), timeoutMs);
    try {
      return await fetch(url, Object.assign({}, options, { signal: controller.signal }));
    } catch (error) {
      if (error && error.name === 'AbortError') throw new Error('The local experiment did not respond in time.');
      throw error;
    } finally {
      window.clearTimeout(timer);
    }
  }

  function setText(element, value) { element.textContent = value; }
  function ready(state) { return Boolean(state && state.status === 'ready'); }
  function neuralControl(state) { return Boolean(state && state.bridge && state.bridge.connected); }
  function complete(state) { return Boolean(state && (state.trial_complete === true || state.pause_reason === 'trial_limit')); }
  function validFrameId(value) { return Number.isSafeInteger(value) && value >= 0 ? value : null; }
  function frameId(state) { return validFrameId(state && state.frame_id); }
  function responseFrameId(response) {
    const value = response.headers.get('X-Frame-Id');
    return value === null ? null : validFrameId(Number(value));
  }
  function number(value, unit, digits) {
    return Number.isFinite(value) ? value.toFixed(digits === undefined ? 1 : digits) + ' ' + unit : '—';
  }
  function degrees(value, velocity) {
    return Number.isFinite(value) ? (value * 180 / Math.PI).toFixed(1) + (velocity ? '°/s' : '°') : '—';
  }

  function updateReadings(state) {
    if (!ready(state)) {
      [els.metricTime, els.metricDistance, els.metricRtf, els.physics, els.controller, els.brainControl].forEach((element) => setText(element, '—'));
      return;
    }
    setText(els.metricTime, number(state.sim_time_s, 's'));
    setText(els.metricDistance, number(state.distance_mm, 'mm'));
    setText(els.metricRtf, Number.isFinite(state.real_time_factor) ? state.real_time_factor.toFixed(2) + '×' : '—');
    setText(els.physics, state.physics_label || '—');
    setText(els.controller, state.controller_label || '—');
    setText(els.brainControl, neuralControl(state) ? 'Neural readout → procedural gait' : 'Not connected · manual control');
  }

  function renderLegRows(legs) {
    const byId = new Map(Array.isArray(legs) ? legs.map((leg) => [leg && leg.id, leg]) : []);
    els.legRows.replaceChildren();
    LEGS.forEach(([id, fallback]) => {
      const leg = byId.get(id);
      const current = degrees(leg && leg.joint_angle_rad);
      const target = degrees(leg && leg.target_angle_rad);
      const knee = current === '—' && target === '—' ? '—' : current + ' → ' + target;
      const values = [
        leg && leg.label || fallback,
        knee,
        degrees(leg && leg.joint_velocity_rad_s, true),
        leg && typeof leg.grip_command === 'boolean' ? (leg.grip_command ? 'On' : 'Off') : '—',
      ];
      const row = document.createElement('tr');
      values.forEach((value) => {
        const cell = document.createElement('td');
        cell.textContent = value;
        row.append(cell);
      });
      els.legRows.append(row);
    });
  }

  function clearTrace() {
    trace = [];
    traceTrialId = null;
    traceSampleId = null;
    traceSimTime = null;
    els.tiltPath.setAttribute('d', '');
    els.tiltTrace.toggleAttribute('hidden', true);
    els.tiltEmpty.toggleAttribute('hidden', false);
    setText(els.tiltValue, '—');
    setText(els.tiltStart, '—');
    setText(els.tiltRange, 'Scale: —');
    setText(els.tiltEnd, '—');
  }

  function clearObservability(message) {
    setText(els.bodyTilt, '—');
    setText(els.bodyHeight, '—');
    setText(els.observationStatus, message || 'Runtime observations unavailable');
    renderLegRows(null);
    clearTrace();
  }

  function renderTrace() {
    if (trace.length < 2) {
      els.tiltTrace.toggleAttribute('hidden', true);
      els.tiltEmpty.toggleAttribute('hidden', false);
      if (trace.length === 1) {
        const time = 't=' + trace[0].simTime.toFixed(2) + ' s';
        setText(els.tiltStart, time);
        setText(els.tiltRange, 'Scale: ' + trace[0].tilt.toFixed(1) + '°');
        setText(els.tiltEnd, time);
      }
      return;
    }
    const values = trace.map((sample) => sample.tilt);
    const observedLow = Math.min.apply(null, values);
    const observedHigh = Math.max.apply(null, values);
    let low = observedLow;
    let high = observedHigh;
    if (low === high) { low -= 0.5; high += 0.5; }
    const startTime = trace[0].simTime;
    const endTime = trace[trace.length - 1].simTime;
    const elapsed = endTime - startTime;
    const path = trace.map((sample, index) => {
      const x = elapsed > 0 ? (sample.simTime - startTime) / elapsed * 120 : index / (trace.length - 1) * 120;
      const y = 29 - (sample.tilt - low) / (high - low) * 26 + 2;
      return (index ? 'L' : 'M') + x.toFixed(2) + ',' + y.toFixed(2);
    }).join(' ');
    els.tiltPath.setAttribute('d', path);
    els.tiltTrace.toggleAttribute('hidden', false);
    els.tiltEmpty.toggleAttribute('hidden', true);
    setText(els.tiltStart, 't=' + startTime.toFixed(2) + ' s');
    setText(els.tiltRange, 'Scale: ' + observedLow.toFixed(1) + '–' + observedHigh.toFixed(1) + '°');
    setText(els.tiltEnd, 't=' + endTime.toFixed(2) + ' s');
  }

  function updateTrace(observation) {
    const tilt = observation.body_tilt_deg;
    const sampleId = Number.isSafeInteger(observation.sample_id) ? observation.sample_id : null;
    const trialId = Number.isSafeInteger(observation.trial_id) ? observation.trial_id : null;
    const simTime = observation.sim_time_s;
    if (!Number.isFinite(tilt) || !Number.isFinite(simTime)) return;
    if (trialId !== traceTrialId || (Number.isFinite(simTime) && Number.isFinite(traceSimTime) && simTime < traceSimTime)) {
      trace = [];
      traceTrialId = trialId;
      traceSampleId = null;
      traceSimTime = null;
    }
    if (sampleId !== null && sampleId === traceSampleId) return;
    if (Number.isFinite(traceSimTime) && simTime <= traceSimTime) return;
    trace.push({ tilt, simTime });
    trace = trace.filter((sample) => sample.simTime >= simTime - TRACE_WINDOW_S);
    traceSampleId = sampleId;
    if (Number.isFinite(simTime)) traceSimTime = simTime;
    setText(els.tiltValue, tilt.toFixed(1) + '°');
    renderTrace();
  }

  function updateObservability(state) {
    const observation = state && state.observability;
    if (!ready(state) || !observation || typeof observation !== 'object') {
      clearObservability(ready(state) ? 'Observability is not provided by this runtime' : 'Runtime observations unavailable');
      return;
    }
    setText(els.bodyTilt, number(observation.body_tilt_deg, '°'));
    setText(els.bodyHeight, number(observation.body_height_mm, 'mm', 2));
    const origin = observation.source === 'simulator_state' ? 'Simulator state' : 'Runtime observation';
    const sample = Number.isSafeInteger(observation.sample_id) ? ' · sample ' + observation.sample_id : '';
    setText(els.observationStatus, origin + sample);
    renderLegRows(observation.legs);
    updateTrace(observation);
  }

  function clearFrame() {
    viewerEpoch += 1;
    renderedFrameId = null;
    forceFrameFetch = false;
    els.frame.hidden = true;
    els.frame.removeAttribute('src');
    els.sceneStage.classList.add('is-empty');
    if (activeFrameUrl) {
      URL.revokeObjectURL(activeFrameUrl);
      activeFrameUrl = null;
    }
  }

  function showEmpty(message) {
    clearFrame();
    els.sceneEmpty.hidden = false;
    els.sceneStage.setAttribute('aria-busy', 'false');
    setText(els.sceneEmptyText, message);
  }

  function frameCaption(state) {
    if (complete(state)) return 'Trial complete — reset to begin again.';
    if (freshnessState === 'simulation-stalled') return 'The simulation clock has not advanced; holding the last rendered frame.';
    if (freshnessState === 'frame-stalled') return 'Simulation is progressing; waiting for a newer camera frame.';
    return neuralControl(state) ? 'Body advances with each neural command; physical heading returns to the brain experiment.' : state.paused ? 'Paused at the last rendered state.' : 'Current frame from the live walking-body simulation. It may run slower than real time.';
  }

  function queueFrame(state, force) {
    if (!ready(state)) return;
    const nextId = frameId(state);
    if (force) {
      viewerEpoch += 1;
      forceFrameFetch = true;
    } else if (nextId !== null && nextId !== renderedFrameId) {
      forceFrameFetch = true;
    } else if (nextId === null && (!state.paused || els.frame.hidden)) {
      forceFrameFetch = true;
    }
  }

  function updateControls(state) {
    const available = ready(state) && !actionPending;
    const finished = complete(state);
    const selected = available ? state.control : null;
    els.controls.forEach((button) => {
      button.disabled = !available || finished;
      button.setAttribute('aria-pressed', String(button.dataset.control === selected));
    });
    els.pause.disabled = !available || finished;
    els.reset.disabled = !available;
    setText(els.pause, neuralControl(state) ? 'Take manual control' : finished ? 'Trial complete' : available && state.paused ? 'Resume simulation' : 'Pause simulation');
    els.focusPause.disabled = !available || finished;
    setText(els.focusPause, neuralControl(state) ? 'Take manual control' : finished ? 'Trial complete' : available && state.paused ? 'Resume simulation' : 'Pause simulation');
  }

  function updateFreshness(state) {
    if (!ready(state) || state.paused || complete(state)) {
      freshnessTrialId = null;
      freshnessSimTime = null;
      freshnessFrameId = null;
      lastSimProgressAt = null;
      lastFrameProgressAt = null;
      freshnessState = 'fresh';
      return;
    }
    const simTime = Number.isFinite(state.sim_time_s) ? state.sim_time_s : null;
    const trialId = Number.isSafeInteger(state.observability && state.observability.trial_id) ? state.observability.trial_id : null;
    const latestFrame = frameId(state);
    const now = performance.now();
    if (simTime !== null && (trialId !== freshnessTrialId || simTime !== freshnessSimTime)) {
      freshnessTrialId = trialId;
      freshnessSimTime = simTime;
      lastSimProgressAt = now;
    }
    if (latestFrame !== null && latestFrame !== freshnessFrameId) {
      freshnessFrameId = latestFrame;
      lastFrameProgressAt = now;
    }
    if (simTime !== null && lastSimProgressAt === null) lastSimProgressAt = now;
    if (latestFrame !== null && lastFrameProgressAt === null) lastFrameProgressAt = now;
    const simulationStalled = lastSimProgressAt !== null && now - lastSimProgressAt >= FRESHNESS_TIMEOUT_MS;
    const frameStalled = !simulationStalled && lastFrameProgressAt !== null && now - lastFrameProgressAt >= FRESHNESS_TIMEOUT_MS;
    freshnessState = simulationStalled ? 'simulation-stalled' : frameStalled ? 'frame-stalled' : 'fresh';
  }

  function displayState(state, requestError, forceFrame) {
    lastState = state;
    updateReadings(state);
    updateObservability(state);
    updateControls(state);
    updateFreshness(state);
    const status = state ? state.status : 'error';
    els.connection.dataset.state = status;
    if (status === 'ready') {
      const finished = complete(state);
      els.connection.dataset.state = freshnessState === 'simulation-stalled' ? 'stalled' : freshnessState === 'frame-stalled' ? 'waiting-frame' : status;
      setText(els.statusText, neuralControl(state) ? 'Neural body connection' : finished ? 'Trial complete — reset to begin again' : state.paused ? 'Simulation paused' : freshnessState === 'simulation-stalled' ? 'Simulation update stalled' : freshnessState === 'frame-stalled' ? 'Waiting for a newer camera frame' : 'Simulation live');
      if (finished) {
        els.sceneStage.setAttribute('aria-busy', 'false');
        setText(els.sceneCaption, frameCaption(state));
      } else if (freshnessState === 'simulation-stalled') {
        els.sceneStage.setAttribute('aria-busy', 'false');
        setText(els.sceneCaption, 'The simulation clock has not advanced; holding the last rendered frame.');
      } else if (freshnessState === 'frame-stalled') {
        els.sceneStage.setAttribute('aria-busy', 'false');
        setText(els.sceneCaption, 'Simulation is progressing; waiting for a newer camera frame.');
      } else if (els.frame.hidden) {
        els.sceneStage.setAttribute('aria-busy', 'true');
        setText(els.sceneCaption, 'Waiting for a current frame from the physics simulator.');
      } else {
        setText(els.sceneCaption, frameCaption(state));
      }
      queueFrame(state, forceFrame);
      if (!infoRequested) loadInfo();
      return;
    }
    if (status === 'initializing') {
      setText(els.statusText, 'Preparing the experiment…');
      setText(els.sceneCaption, 'The simulator is initializing; no frame is shown yet.');
      showEmpty('The local simulator is preparing the observation window.');
      return;
    }
    setText(els.statusText, 'Experiment unavailable');
    setText(els.sceneCaption, 'No current frame is available.');
    showEmpty(requestError || state && state.error || 'The local experiment is unavailable.');
  }

  async function readState() {
    if (statePending) return;
    statePending = true;
    lastStatePollAt = performance.now();
    const requestVersion = stateVersion;
    try {
      const response = await fetchWithTimeout('/api/state', { cache: 'no-store', headers: { Accept: 'application/json' } }, STATE_TIMEOUT_MS);
      if (!response.ok) throw new Error('State request failed (' + response.status + ').');
      const state = await response.json();
      if (actionPending || requestVersion !== stateVersion) return;
      displayState(state);
    } catch (error) {
      if (!actionPending && requestVersion === stateVersion) displayState(null, error instanceof Error ? error.message : 'Unable to reach the local experiment.');
    } finally {
      statePending = false;
    }
  }

  async function readFrame() {
    if (framePending || !ready(lastState)) return;
    const requestedId = frameId(lastState);
    const needed = forceFrameFetch || (requestedId !== null ? requestedId !== renderedFrameId : !lastState.paused);
    if (!needed) return;
    framePending = true;
    const epoch = viewerEpoch;
    let nextUrl = null;
    let committed = false;
    els.sceneStage.setAttribute('aria-busy', 'true');
    try {
      const response = await fetchWithTimeout('/api/frame.jpg', { cache: 'no-store', headers: { Accept: 'image/jpeg' } }, FRAME_TIMEOUT_MS);
      if (!response.ok) throw new Error('Frame unavailable (' + response.status + ').');
      const encodedId = responseFrameId(response);
      const blob = await response.blob();
      if (!blob.size) throw new Error('The simulator returned an empty frame.');
      if (epoch !== viewerEpoch || !ready(lastState)) return;
      nextUrl = URL.createObjectURL(blob);
      const decoded = new Image();
      decoded.src = nextUrl;
      await decoded.decode();
      if (epoch !== viewerEpoch || !ready(lastState)) return;
      const oldUrl = activeFrameUrl;
      activeFrameUrl = nextUrl;
      committed = true;
      els.frame.src = nextUrl;
      els.frame.hidden = false;
      els.sceneEmpty.hidden = true;
      els.sceneStage.classList.remove('is-empty');
      els.sceneStage.setAttribute('aria-busy', 'false');
      setText(els.sceneCaption, frameCaption(lastState));
      renderedFrameId = encodedId === null ? requestedId : encodedId;
      forceFrameFetch = false;
      if (oldUrl) URL.revokeObjectURL(oldUrl);
    } catch (_) {
      if (ready(lastState)) {
        setText(els.sceneCaption, 'A current camera frame is not available yet.');
        showEmpty('Waiting for the simulator to publish a current observation frame.');
      }
    } finally {
      if (nextUrl && !committed) URL.revokeObjectURL(nextUrl);
      framePending = false;
    }
  }

  function setActionMessage(message, failure) {
    setText(els.actionMessage, message);
    els.actionMessage.classList.toggle('is-error', Boolean(failure));
  }

  async function sendAction(payload) {
    if (!ready(lastState) || actionPending) return;
    actionPending = true;
    stateVersion += 1;
    const source = document.activeElement;
    updateControls(lastState);
    setActionMessage('Applying control…');
    try {
      const response = await fetchWithTimeout('/api/action', {
        method: 'POST', cache: 'no-store',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify(payload),
      }, ACTION_TIMEOUT_MS);
      const state = await response.json().catch(() => null);
      if (!response.ok || !state) throw new Error(state && state.error || 'Action failed (' + response.status + ').');
      displayState(state, '', true);
      setActionMessage(payload.action === 'reset' ? 'Trial reset: paused and resting.' : 'Control applied.');
    } catch (error) {
      setActionMessage(error instanceof Error ? error.message : 'The action could not be applied.', true);
    } finally {
      actionPending = false;
      stateVersion += 1;
      if (source instanceof HTMLElement) source.focus();
      updateControls(lastState);
      readState();
    }
  }

  function benchConditions(parameters) {
    if (!parameters || typeof parameters !== 'object') return 'Conditions were not recorded.';
    const items = [];
    if (Array.isArray(parameters.seeds)) items.push(parameters.seeds.length + (parameters.seeds.length === 1 ? ' seed' : ' seeds'));
    if (Number.isFinite(parameters.duration_s)) items.push(parameters.duration_s + 's');
    if (Number.isFinite(parameters.pulse_weight_multiple)) items.push(parameters.pulse_weight_multiple + '× pulse');
    if (typeof parameters.pulse_direction === 'string') items.push(parameters.pulse_direction);
    return items.length ? items.join(' · ') : 'Conditions were not recorded.';
  }

  function readableScope(value) {
    if (typeof value !== 'string' || !value) return 'Not recorded';
    if (value === 'infrastructure_validation') return 'Pipeline checks';
    if (value === 'simulation_mechanism') return 'Simulated controller experiment';
    return value.replace(/[_-]+/g, ' ').replace(/\b\w/g, (letter) => letter.toUpperCase());
  }

  function readableRunName(value) {
    if (value === 'controller-smoke') return 'Pipeline check';
    if (value === 'controller-reference') return 'Controller reference';
    return typeof value === 'string' && value ? value : 'unknown';
  }

  function wholeNumber(value) {
    return Number.isInteger(value) && value >= 0 ? String(value) : '—';
  }

  function renderBenchRun(run) {
    const article = document.createElement('article');
    article.className = 'bench-run';
    const header = document.createElement('header');
    const title = document.createElement('strong');
    title.textContent = 'Run: ' + readableRunName(run.name || run.run_id);
    const status = document.createElement('span');
    status.textContent = 'Saved attempt: ' + (run.status || 'unknown');
    header.append(title, status);
    article.append(header);
    const conditions = document.createElement('p');
    conditions.textContent = benchConditions(run.parameters);
    article.append(conditions);
    const trials = document.createElement('p');
    trials.textContent = 'Trials: ' + wholeNumber(run.trials_recorded) + ' recorded / ' + wholeNumber(run.expected_trials) + ' planned';
    article.append(trials);
    const checks = document.createElement('p');
    if (run.read_error) {
      checks.textContent = 'Checks unavailable: ' + run.read_error;
    } else if (run.validation && Number.isFinite(run.validation.passed) && Number.isFinite(run.validation.total)) {
      const failed = Array.isArray(run.validation.failed) && run.validation.failed.length ? ' · ' + run.validation.failed.join(', ') : '';
      checks.textContent = 'Checks: ' + run.validation.passed + '/' + run.validation.total + failed;
    } else {
      checks.textContent = 'Checks: not reported';
    }
    article.append(checks);
    if (typeof run.claim_scope === 'string' && run.claim_scope) {
      const scope = document.createElement('p');
      scope.textContent = 'Scope: ' + readableScope(run.claim_scope);
      article.append(scope);
    }
    const notes = document.createElement('p');
    notes.textContent = 'Notes: ' + wholeNumber(run.note_count);
    article.append(notes);
    if (typeof run.report_url === 'string' && run.report_url.startsWith('/bench/')) {
      const link = document.createElement('a');
      link.href = run.report_url;
      link.target = '_blank';
      link.rel = 'noreferrer';
      link.textContent = 'Open saved report';
      article.append(link);
    }
    return article;
  }

  function renderBench(data) {
    els.benchRuns.replaceChildren();
    if (!data || data.status !== 'ready') {
      els.benchStatus.classList.add('bench-status-error');
      setText(els.benchStatus, 'Saved records unavailable: ' + (data && data.error || 'the bench service did not return records.'));
      return;
    }
    els.benchStatus.classList.remove('bench-status-error');
    const runs = Array.isArray(data.runs) ? data.runs : [];
    setText(els.benchStatus, runs.length ? 'Saved run records · separate from the live view' : 'No saved bench runs yet');
    runs.forEach((run) => { if (run && typeof run === 'object') els.benchRuns.append(renderBenchRun(run)); });
  }

  async function loadBench() {
    if (benchPending) return;
    benchPending = true;
    try {
      const response = await fetchWithTimeout('/api/bench', { cache: 'no-store', headers: { Accept: 'application/json' } }, STATE_TIMEOUT_MS);
      if (!response.ok) throw new Error('Bench request failed (' + response.status + ').');
      renderBench(await response.json());
    } catch (error) {
      renderBench({ status: 'error', error: error instanceof Error ? error.message : 'Unable to reach saved records.' });
    } finally {
      benchPending = false;
    }
  }

  async function loadInfo() {
    infoRequested = true;
    try {
      const response = await fetchWithTimeout('/api/info', { cache: 'no-store', headers: { Accept: 'application/json' } }, STATE_TIMEOUT_MS);
      if (!response.ok) return;
      const info = await response.json();
      if (info.model) setText(els.runtimeDetails, 'Model: ' + info.model);
      const sources = Array.isArray(info.sources) ? info.sources.filter((source) => source && source.name && source.url) : [];
      if (sources.length) {
        els.sourceLinks.replaceChildren('Sources: ');
        sources.forEach((source, index) => {
          if (index) els.sourceLinks.append(', ');
          const link = document.createElement('a');
          link.href = source.url;
          link.target = '_blank';
          link.rel = 'noreferrer';
          link.textContent = source.license ? source.name + ' (' + source.license + ')' : source.name;
          els.sourceLinks.append(link);
        });
      }
      if (info.model) els.runtimeDetails.hidden = false;
    } catch (_) {
      // Optional metadata does not affect reported simulator status.
    }
  }

  function setZoom(closer) {
    els.sceneStage.classList.toggle('is-closer', closer);
    els.fit.setAttribute('aria-pressed', String(!closer));
    els.closer.setAttribute('aria-pressed', String(closer));
  }

  function setFocus(active) {
    if (active) focusReturnElement = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    document.body.classList.toggle('focus-mode', active);
    els.expand.setAttribute('aria-pressed', String(active));
    setText(els.expand, active ? 'Exit expanded view' : 'Expand view');
    if (!active && focusReturnElement) {
      focusReturnElement.focus();
      focusReturnElement = null;
    }
  }

  els.controls.forEach((button) => button.addEventListener('click', () => sendAction({ action: 'control', control: button.dataset.control })));
  els.pause.addEventListener('click', () => sendAction({ action: lastState && lastState.paused ? 'resume' : 'pause' }));
  els.focusPause.addEventListener('click', () => sendAction({ action: lastState && lastState.paused ? 'resume' : 'pause' }));
  els.reset.addEventListener('click', () => sendAction({ action: 'reset' }));
  els.fit.addEventListener('click', () => setZoom(false));
  els.closer.addEventListener('click', () => setZoom(true));
  els.expand.addEventListener('click', () => setFocus(!document.body.classList.contains('focus-mode')));
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && document.body.classList.contains('focus-mode')) {
      event.preventDefault();
      setFocus(false);
    }
  });

  function pollStateWhenDue() {
    const cadence = ready(lastState) && (!lastState.paused || neuralControl(lastState)) ? LIVE_POLL_MS : PAUSED_POLL_MS;
    if (!statePending && performance.now() - lastStatePollAt >= cadence) readState();
  }

  clearObservability('Waiting for runtime observations');
  readState();
  loadBench();
  window.setInterval(pollStateWhenDue, LIVE_POLL_MS);
  window.setInterval(readFrame, FRAME_MS);
  window.setInterval(loadBench, BENCH_POLL_MS);
  window.addEventListener('beforeunload', () => { if (activeFrameUrl) URL.revokeObjectURL(activeFrameUrl); });
})();

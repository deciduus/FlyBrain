(() => {
  'use strict';

  const pausedPollMs = 500;
  const livePollMs = 50;
  const frameMs = 50;
  const stateTimeoutMs = 2500;
  const frameTimeoutMs = 2000;
  const actionTimeoutMs = 5000;
  const els = {
    connection: document.querySelector('.connection'),
    statusText: document.querySelector('#status-text'),
    statusDot: document.querySelector('#status-dot'),
    sceneStage: document.querySelector('#scene-stage'),
    sceneCaption: document.querySelector('#scene-caption'),
    frame: document.querySelector('#simulation-frame'),
    sceneEmpty: document.querySelector('#scene-empty'),
    sceneEmptyText: document.querySelector('#scene-empty-text'),
    actionMessage: document.querySelector('#action-message'),
    pause: document.querySelector('#pause-button'),
    reset: document.querySelector('#reset-button'),
    controls: Array.from(document.querySelectorAll('[data-control]')),
    metrics: {
      time: document.querySelector('#metric-time'),
      distance: document.querySelector('#metric-distance'),
      rtf: document.querySelector('#metric-rtf'),
      physics: document.querySelector('#physics-label'),
      controller: document.querySelector('#controller-label'),
    },
    sourceLinks: document.querySelector('#source-links'),
    runtimeDetails: document.querySelector('#runtime-details'),
  };

  let lastState = null;
  let statePending = false;
  let framePending = false;
  let activeFrameUrl = null;
  let viewerEpoch = 0;
  let infoRequested = false;
  let actionPending = false;
  let stateVersion = 0;
  let lastStatePollAt = 0;
  let renderedFrameId = null;
  let forceFrameFetch = false;

  async function fetchWithTimeout(url, options, timeoutMs) {
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), timeoutMs);
    try {
      return await fetch(url, { ...options, signal: controller.signal });
    } catch (error) {
      if (error && typeof error === 'object' && error.name === 'AbortError') {
        throw new Error('The local experiment did not respond in time.');
      }
      throw error;
    } finally {
      window.clearTimeout(timeout);
    }
  }

  function isReady(state) {
    return Boolean(state && state.status === 'ready');
  }

  function isTrialComplete(state) {
    return Boolean(state && (state.trial_complete === true || state.pause_reason === 'trial_limit'));
  }

  function validFrameId(value) {
    return Number.isSafeInteger(value) && value >= 0 ? value : null;
  }

  function frameId(state) {
    return validFrameId(state?.frame_id);
  }

  function responseFrameId(response) {
    const value = response.headers.get('X-Frame-Id');
    return value === null ? null : validFrameId(Number(value));
  }

  function setText(node, value) {
    node.textContent = value;
  }

  function formatNumber(value, unit, digits = 1) {
    return Number.isFinite(value) ? `${value.toFixed(digits)} ${unit}` : '—';
  }

  function setReadings(state) {
    if (!isReady(state)) {
      setText(els.metrics.time, '—');
      setText(els.metrics.distance, '—');
      setText(els.metrics.rtf, '—');
      setText(els.metrics.physics, '—');
      setText(els.metrics.controller, '—');
      return;
    }
    setText(els.metrics.time, formatNumber(state.sim_time_s, 's'));
    setText(els.metrics.distance, formatNumber(state.distance_mm, 'mm'));
    setText(els.metrics.rtf, Number.isFinite(state.real_time_factor) ? `${state.real_time_factor.toFixed(2)}×` : '—');
    setText(els.metrics.physics, state.physics_label || '—');
    setText(els.metrics.controller, state.controller_label || '—');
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

  function liveFrameCaption(state) {
    if (isTrialComplete(state)) return 'Trial complete — reset to begin again.';
    return state.paused ? 'Paused at the last rendered state.' : 'Current frame from the live simulation. It may run slower than real time.';
  }

  function queueFrame(state, force = false) {
    if (!isReady(state)) return;
    const nextFrameId = frameId(state);
    if (force) {
      viewerEpoch += 1;
      forceFrameFetch = true;
      return;
    }
    if (nextFrameId !== null && nextFrameId !== renderedFrameId) {
      forceFrameFetch = true;
    } else if (nextFrameId === null && (!state.paused || els.frame.hidden)) {
      // Compatibility fallback until every runtime includes frame_id.
      forceFrameFetch = true;
    }
  }

  function updateControls(state) {
    const available = isReady(state) && !actionPending;
    const completed = isTrialComplete(state);
    const selected = available ? state.control : null;
    els.controls.forEach((button) => {
      const active = button.dataset.control === selected;
      button.disabled = !available || completed;
      button.setAttribute('aria-pressed', String(active));
    });
    els.pause.disabled = !available || completed;
    els.reset.disabled = !available;
    setText(els.pause, completed ? 'Trial complete' : available && state.paused ? 'Resume simulation' : 'Pause simulation');
  }

  function displayState(state, requestError = '', forceFrame = false) {
    lastState = state;
    setReadings(state);
    updateControls(state);
    const status = state ? state.status : 'error';
    els.connection.dataset.state = status;
    if (status === 'ready') {
      const completed = isTrialComplete(state);
      setText(els.statusText, completed ? 'Trial complete — reset to begin again' : state.paused ? 'Simulation paused' : 'Simulation live');
      if (completed) {
        els.sceneStage.setAttribute('aria-busy', 'false');
        setText(els.sceneCaption, liveFrameCaption(state));
      } else if (els.frame.hidden) {
        els.sceneStage.setAttribute('aria-busy', 'true');
        setText(els.sceneCaption, 'Waiting for a current frame from the physics simulator.');
      } else {
        setText(els.sceneCaption, liveFrameCaption(state));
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
    const message = requestError || state?.error || 'The local experiment is unavailable.';
    setText(els.statusText, 'Experiment unavailable');
    setText(els.sceneCaption, 'No current frame is available.');
    showEmpty(message);
  }

  async function readState() {
    if (statePending) return;
    statePending = true;
    lastStatePollAt = performance.now();
    const requestVersion = stateVersion;
    try {
      const response = await fetchWithTimeout('/api/state', { cache: 'no-store', headers: { Accept: 'application/json' } }, stateTimeoutMs);
      if (!response.ok) throw new Error(`State request failed (${response.status}).`);
      const state = await response.json();
      if (actionPending || requestVersion !== stateVersion) return;
      displayState(state);
    } catch (error) {
      if (actionPending || requestVersion !== stateVersion) return;
      displayState(null, error instanceof Error ? error.message : 'Unable to reach the local experiment.');
    } finally {
      statePending = false;
    }
  }

  async function readFrame() {
    if (framePending || !isReady(lastState)) return;
    const requestedFrameId = frameId(lastState);
    const needsFrame = forceFrameFetch || (requestedFrameId !== null
      ? requestedFrameId !== renderedFrameId
      : !lastState.paused);
    if (!needsFrame) return;
    framePending = true;
    const epoch = viewerEpoch;
    let nextUrl = null;
    let committed = false;
    els.sceneStage.setAttribute('aria-busy', 'true');
    try {
      const response = await fetchWithTimeout('/api/frame.jpg', { cache: 'no-store', headers: { Accept: 'image/jpeg' } }, frameTimeoutMs);
      if (!response.ok) throw new Error(`Frame unavailable (${response.status}).`);
      const encodedFrameId = responseFrameId(response);
      const blob = await response.blob();
      if (!blob.size) throw new Error('The simulator returned an empty frame.');
      if (epoch !== viewerEpoch || !isReady(lastState)) return;
      nextUrl = URL.createObjectURL(blob);
      const decodedFrame = new Image();
      decodedFrame.src = nextUrl;
      await decodedFrame.decode();
      if (epoch !== viewerEpoch || !isReady(lastState)) return;
      const previousUrl = activeFrameUrl;
      activeFrameUrl = nextUrl;
      committed = true;
      els.frame.src = nextUrl;
      els.frame.hidden = false;
      els.sceneEmpty.hidden = true;
      els.sceneStage.classList.remove('is-empty');
      els.sceneStage.setAttribute('aria-busy', 'false');
      setText(els.sceneCaption, liveFrameCaption(lastState));
      renderedFrameId = encodedFrameId ?? requestedFrameId;
      forceFrameFetch = false;
      if (previousUrl) URL.revokeObjectURL(previousUrl);
    } catch (_) {
      if (isReady(lastState)) {
        setText(els.sceneCaption, 'A current camera frame is not available yet.');
        showEmpty('Waiting for the simulator to publish a current observation frame.');
      }
    } finally {
      if (nextUrl && !committed) URL.revokeObjectURL(nextUrl);
      framePending = false;
    }
  }

  function setActionMessage(message, failed = false) {
    setText(els.actionMessage, message);
    els.actionMessage.classList.toggle('is-error', failed);
  }

  async function sendAction(payload) {
    if (!isReady(lastState) || actionPending) return;
    actionPending = true;
    stateVersion += 1;
    const source = document.activeElement;
    els.controls.forEach((button) => { button.disabled = true; });
    els.pause.disabled = true;
    els.reset.disabled = true;
    setActionMessage('Applying control…');
    try {
      const response = await fetchWithTimeout('/api/action', {
        method: 'POST',
        cache: 'no-store',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify(payload),
      }, actionTimeoutMs);
      const state = await response.json().catch(() => null);
      if (!response.ok || !state) throw new Error(state?.error || `Action failed (${response.status}).`);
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

  async function loadInfo() {
    infoRequested = true;
    try {
      const response = await fetchWithTimeout('/api/info', { cache: 'no-store', headers: { Accept: 'application/json' } }, stateTimeoutMs);
      if (!response.ok) return;
      const info = await response.json();
      if (info.model) setText(els.runtimeDetails, `Model: ${info.model}`);
      const sources = Array.isArray(info.sources) ? info.sources.filter((source) => source?.name && source?.url) : [];
      if (sources.length) {
        els.sourceLinks.replaceChildren('Sources: ');
        sources.forEach((source, index) => {
          if (index) els.sourceLinks.append(', ');
          const link = document.createElement('a');
          link.href = source.url;
          link.target = '_blank';
          link.rel = 'noreferrer';
          link.textContent = source.license ? `${source.name} (${source.license})` : source.name;
          els.sourceLinks.append(link);
        });
      }
      if (info.model) els.runtimeDetails.hidden = false;
    } catch (_) {
      // Optional metadata must not change the simulator's reported status.
    }
  }

  els.controls.forEach((button) => button.addEventListener('click', () => sendAction({ action: 'control', control: button.dataset.control })));
  els.pause.addEventListener('click', () => sendAction({ action: lastState?.paused ? 'resume' : 'pause' }));
  els.reset.addEventListener('click', () => sendAction({ action: 'reset' }));

  function pollStateWhenDue() {
    const cadence = isReady(lastState) && !lastState.paused ? livePollMs : pausedPollMs;
    if (!statePending && performance.now() - lastStatePollAt >= cadence) readState();
  }

  readState();
  window.setInterval(pollStateWhenDue, livePollMs);
  window.setInterval(readFrame, frameMs);
  window.addEventListener('beforeunload', () => { if (activeFrameUrl) URL.revokeObjectURL(activeFrameUrl); });
})();

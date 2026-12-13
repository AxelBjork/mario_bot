import { ClipHealth } from './clip-buffer.js';

const el = (id) => document.getElementById('clip-' + id);
const preference = 'kart.liveBuffer';
const clock = (seconds) =>
  [Math.floor(seconds / 60), Math.floor(seconds % 60)].map((n) => String(n).padStart(2, '0')).join(':');

export function liveClips(video, upload) {
  const toggle = el('enabled'),
    panel = el('panel'),
    player = el('player'),
    length = el('length');
  let worker,
    callback,
    health,
    pending,
    file,
    action,
    saved,
    active = false;
  try {
    toggle.checked = localStorage.getItem(preference) !== 'off';
  } catch {
    /* Optional preference storage. */
  }

  function state(text, buffering = false) {
    el('state').textContent = text;
    el('state').toggleAttribute('data-active', buffering);
  }
  function idle() {
    state(toggle.checked ? 'On this device only' : 'Buffer off');
  }
  idle();

  async function usage() {
    try {
      const result = await fetch('/api/recordings/live', { cache: 'no-store' });
      if (!result.ok) throw Error();
      const { used } = await result.json();
      el('usage').textContent = Math.ceil(used / 1024 ** 2) + ' MiB used. ';
    } catch {
      el('usage').textContent = 'Usage unavailable. ';
    }
  }

  function clearPreview() {
    player.pause();
    if (player.src) URL.revokeObjectURL(player.src);
    player.removeAttribute('src');
    player.load();
    player.hidden = true;
    file = undefined;
    el('error').textContent = '';
  }
  function cancelSampling() {
    if (callback != null) video.cancelVideoFrameCallback(callback);
    callback = null;
    active = false;
    health = null;
  }
  function discard() {
    cancelSampling();
    worker?.terminate();
    worker = undefined;
    clearPreview();
    saved = false;
    panel.hidden = true;
    idle();
  }
  function prepare() {
    if (action) return false;
    if (!toggle.checked || !worker) return true;
    if (!saved && !confirm('Starting a new recording will discard the recent buffer. Continue?'))
      return false;
    discard();
    return true;
  }
  function stop(reason) {
    player.pause();
    if (!active) return;
    cancelSampling();
    state('Finishing clip…');
    worker.postMessage({ kind: 'stop', reason });
  }

  function sample() {
    health = new ClipHealth(performance.now());
    let origin,
      next = 0;
    pending = false;
    function frame(now, meta) {
      if (!active) return;
      if (health.check(now) === 'suspend')
        return stop('Buffer paused to protect detection. Restart camera to retry.');
      callback = video.requestVideoFrameCallback(frame);
      origin ??= meta.mediaTime;
      const timestamp = Math.round((meta.mediaTime - origin) * 1e6);
      if (timestamp < next) return;
      const duration = Math.round(1e6 / health.fps);
      next = Math.max(next + duration, timestamp + duration / 2);
      health.attempts++;
      if (pending) {
        health.skipped++;
        return;
      }
      // Never wait on an encoder or clone the detector's ImageBitmap.
      let input;
      try {
        input = new VideoFrame(video, { timestamp, duration });
        worker.postMessage({ kind: 'frame', frame: input }, [input]);
        pending = true;
      } catch {
        input?.close();
        stop('Browser cannot capture video frames.');
      }
    }
    callback = video.requestVideoFrameCallback(frame);
  }

  function stopped({ reason, duration, bytes }) {
    cancelSampling();
    if (!duration) {
      discard();
      state(reason || 'No frames recorded.');
      return;
    }
    state(reason || 'Local copy · cleared on reload');
    el('info').textContent = clock(Math.ceil(duration)) + ' · ' + (bytes / 1e6).toFixed(1) + ' MB';
    for (const option of length.options)
      option.disabled = Number(option.value) < 120 && duration <= Number(option.value);
    length.value = duration > 60 ? '60' : '120';
    panel.hidden = false;
    usage();
  }

  function lock(value) {
    action = value;
    for (const control of panel.querySelectorAll('button,select')) control.disabled = !!value;
    toggle.disabled = !!value;
    el('save').textContent = value === 'save' ? 'Saving…' : 'Save to server';
  }
  async function deliver() {
    try {
      if (action === 'save') {
        if (await upload(file)) {
          saved = length.value === '120';
          usage();
        }
      } else {
        if (!player.src) player.src = URL.createObjectURL(file);
        player.hidden = false;
        await player.play();
      }
    } catch (e) {
      el('error').textContent = e.message;
    } finally {
      lock(null);
    }
  }
  function request(value) {
    lock(value);
    el('error').textContent = '';
    if (file) return deliver();
    worker.postMessage({ kind: 'package', seconds: Number(length.value) });
  }

  function start() {
    if (!toggle.checked || active || !video.videoWidth) return;
    if (!globalThis.VideoFrame || !video.requestVideoFrameCallback)
      return state('Recording unavailable in this browser.');
    if (!document.getElementById('movie').disabled) document.getElementById('movie-status').hidden = true;
    state('Starting buffer…');
    active = true;
    function unavailable() {
      discard();
      lock(null);
      state('Recording unavailable. Camera detection continues.');
    }
    try {
      const current = (worker = new Worker('/clip-worker.js', { type: 'module' }));
      current.onerror = () => {
        if (current === worker) unavailable();
      };
      current.onmessage = ({ data }) => {
        if (current !== worker) return;
        switch (data.kind) {
          case 'ready':
            if (active) sample();
            break;
          case 'ack':
            pending = false;
            if (health && data.skipped) health.skipped++;
            break;
          case 'tick':
            if (active)
              state('Buffering · ' + clock(data.duration) + ' / 02:00 · ' + health.fps + ' fps', true);
            break;
          case 'stopped':
            stopped(data);
            break;
          case 'clip':
            file = new Blob([data.data], { type: data.type });
            deliver();
            break;
          case 'error':
            el('error').textContent = 'Could not prepare clip. ' + data.message;
            lock(null);
            break;
        }
      };
      worker.postMessage({ kind: 'start', width: video.videoWidth, height: video.videoHeight });
    } catch {
      unavailable();
    }
  }

  length.onchange = clearPreview;
  el('discard').onclick = discard;
  el('preview').onclick = () => request('preview');
  el('save').onclick = () => request('save');
  toggle.onchange = () => {
    if (toggle.checked && video.srcObject && !prepare()) {
      toggle.checked = false;
      return;
    }
    try {
      localStorage.setItem(preference, toggle.checked ? 'on' : 'off');
    } catch {
      /* Session only. */
    }
    if (!toggle.checked && active) stop();
    else if (toggle.checked && video.srcObject) start();
    else if (!worker) idle();
  };
  return { start, stop, prepare, observe: (age) => health?.ages.push(age) };
}

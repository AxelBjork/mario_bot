import { drawTags } from './camera.js';
import { mediaLab } from './video-media.js';

const el = (id) => document.getElementById(id);
const value = (id) => Number(el(id).value);
const note = (message) => (el('video-report').textContent = message);
const synthetic = (source) => ['scene', 'markers'].includes(source);
const motionFields = [
  ['height', 'Height', 0.3, 7, 0.05, 3.85, 'm'],
  ['distance', 'Stand-off', 0, 4, 0.05, 1.1, 'm'],
  ['tilt', 'Tilt', 10, 90, 1, 74, '°'],
  ['pan', 'Pan', -180, 180, 1, 0, '°'],
  ['x', 'East', -5, 5, 0.05, 0, 'm'],
  ['y', 'North', -5, 5, 0.05, 0, 'm'],
  ['roll', 'Roll', -90, 90, 1, 0, '°'],
  ['smoothing', 'Follow lag', 0, 1, 0.05, 0.2, 's'],
  ['shake', 'Shake', 0, 6, 0.1, 0, '°'],
];
const effectFields = [
  ['blur', 'Motion blur', 0, 18, 1, 0, 'px'],
  ['noise', 'Noise', 0, 90, 1, 0, ''],
  ['exposure', 'Exposure', 0.1, 2, 0.1, 1, '×'],
  ['compression', 'JPEG loss', 0, 95, 5, 0, '%'],
  ['barrel', 'Lens error', 0, 0.6, 0.01, 0, ''],
  ['occlusion', 'Obstruction', 0, 90, 1, 0, '%'],
];
const timingFields = [
  ['delay_ms', 'Latency', 0, 500, 10, 0, 'ms'],
  ['dropEvery', 'Drop every N', 0, 20, 1, 0, ''],
  ['from_ms', 'Blackout start', 0, 12000, 100, 1500, 'ms'],
  ['duration_ms', 'Duration', 0, 1500, 50, 400, 'ms'],
];

function controls(parent, fields) {
  for (const [key, label, min, max, step, start, unit] of fields) {
    const row = document.createElement('label');
    row.innerHTML = label + ' <output></output><input type="range" id="cam-' + key + '">';
    const input = row.querySelector('input');
    Object.assign(input, { min, max, step, value: start });
    input.oninput = () => (row.querySelector('output').textContent = input.value + unit);
    input.oninput();
    el(parent).append(row);
  }
}
const values = (fields) => Object.fromEntries(fields.map(([key]) => [key, value('cam-' + key)]));
const motion = () => ({
  ...values(motionFields),
  preset: el('motion-preset').value,
  seed: value('video-seed'),
});

function plot(frames) {
  const canvas = el('error-plot');
  const ctx = canvas.getContext('2d');
  canvas.hidden = el('plot-key').hidden = false;
  const scale = canvas.width / frames.length;
  const peak = Math.max(1, ...frames.map((f) => f.errors.position_mm || 0));
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.beginPath();
  let ids;
  frames.forEach((f, i) => {
    const seen = f.tags
      .filter((t) => t.id < 30)
      .map((t) => t.id)
      .sort()
      .join();
    if (f.rejected || !f.pose || (i && seen !== ids)) {
      ctx.fillStyle = f.rejected || !f.pose ? '#dc305c77' : '#408bf066';
      ctx.fillRect(i * scale, 0, Math.max(2, scale * 0.4), canvas.height);
    }
    ids = seen;
    const y = 87 - (76 * (f.errors.position_mm ?? 0)) / peak;
    ctx.lineTo((i + 0.5) * scale, y);
  });
  ctx.strokeStyle = '#18489c';
  ctx.lineWidth = 3;
  ctx.stroke();
  el('plot-key').textContent =
    'Peak error ' + peak.toFixed(1) + ' mm scale · blue handoff · red rejected or missing fix';
}

function showStats(f, fps) {
  const e = f.errors;
  const edges = f.tags.flatMap((t) =>
    t.corners.map(([x, y], i) => {
      const [u, v] = t.corners[(i + 1) % 4];
      return Math.hypot(u - x, v - y);
    }),
  );
  const pair = (mm, deg) => (mm == null ? '—' : mm.toFixed(1) + ' mm / ' + deg.toFixed(2) + '°');
  const state = f.dropped ? 'Dropped' : !f.pose ? 'No fix' : f.rejected ? 'Rejected' : 'Pose';
  el('sensor-time').textContent = (f.at_ms / 1000).toFixed(2) + ' s · ' + state;
  el('sensor-stats').textContent =
    f.tags.length +
    ' detected / ' +
    f.sample.frame.tags.length +
    ' projected · ' +
    (edges.length ? Math.min(...edges).toFixed(0) + ' px min · ' : '') +
    f.processing_ms.toFixed(1) +
    ' ms processing · ' +
    fps +
    ' fps\nKart error ' +
    pair(e.position_mm, e.yaw_deg) +
    ' · Camera ' +
    pair(e.camera_mm, e.camera_deg) +
    '\nPose age ' +
    (f.age_ms == null ? '—' : f.age_ms + ' ms') +
    ' · Gap ' +
    f.gap_ms +
    ' ms · ' +
    f.invalid +
    ' missing or rejected';
}

export function videoLab(host) {
  const source = el('video-source');
  const workspace = document.querySelector('.workspace');
  const overlay = el('sensor-overlay');
  const output = el('sensor-image').getContext('2d');
  const media = mediaLab(note);
  let worker, timer, active, paused, history, settings, scene, frames;
  let drawing,
    pending,
    lastRender,
    lastFrame,
    startTime,
    rendered,
    fps = 0;
  let saved, loaded;
  controls('motion-fields', motionFields);
  controls('video-options', timingFields.concat(effectFields));
  const mode = () => source.value;
  function refreshMotion() {
    const preset = el('motion-preset');
    preset.disabled = active && (!settings.interactive || !!history);
    for (const [key] of motionFields) {
      el('cam-' + key).disabled =
        preset.disabled ||
        preset.value === 'fixed' ||
        (preset.value === 'manual' && ['smoothing', 'distance'].includes(key));
    }
    el('motion-hint').textContent = active
      ? preset.disabled
        ? 'Processing the recorded settings in simulation time.'
        : 'Adjust the view while the camera is running.'
      : 'Choose Run video to apply changes. Hide detections for smooth 3D playback.';
  }
  el('motion-preset').onchange = refreshMotion;
  const option = () => ({
    source: mode(),
    motion: motion(),
    effects: values(effectFields),
    dropEvery: value('cam-dropEvery'),
    period: value('video-period'),
    interactive: el('video-mode').value === 'interactive',
    faults: { ...values(timingFields), hide: el('video-hide').value || null },
  });

  function running(yes) {
    active = yes;
    workspace.classList.toggle('sensor-running', yes);
    el('video-options').disabled = yes;
    el('video-stop').disabled = el('video-pause').disabled = !yes;
    el('video-pause').textContent = 'Pause';
    el('video-pause').setAttribute('aria-label', 'Pause capture');
    el('video-run').disabled = yes;
    el('video-load').disabled = yes;
    refreshMotion();
    el('video-save').disabled = yes || !saved;
  }
  function cancel() {
    clearTimeout(timer);
    worker?.terminate();
    worker = undefined;
    drawing = paused = false;
    pending = lastRender = lastFrame = null;
    scene = history = frames = null;
    running(false);
  }
  function change() {
    cancel();
    media.close();
    const external = ['camera', 'file'].includes(mode());
    workspace.classList.toggle('video-enabled', mode() !== 'fast');
    workspace.classList.toggle('media-active', external);
    el('video-panel').hidden = mode() === 'fast';
    el('synthetic-controls').hidden = external;
    el('media-controls').hidden = el('media-map').hidden = el('media-input').hidden = !external;
    el('sensor-image').hidden = external;
    el('plot-key').hidden = el('error-plot').hidden = true;
    el('sensor-time').textContent = 'Ready';
    el('sensor-stats').textContent = '';
    output.clearRect(0, 0, 960, 720);
    overlay.width = 0;
    note('');
    if (external) media.open(mode());
    host.change(external, loaded?.request);
  }
  source.onchange = change;
  el('overlay-visible').onchange = (e) => (overlay.hidden = !e.target.checked);
  el('expand-feed').onclick = () =>
    el('sensor-window')
      .requestFullscreen()
      .catch((e) => note(e.message));
  el('video-run').onclick = () => host.run();
  el('video-stop').onclick = () => {
    cancel();
    host.stop();
    note('Stopped. Choose Run video to restart.');
  };
  el('video-pause').onclick = () => {
    paused = !paused;
    el('video-pause').textContent = paused ? 'Resume' : 'Pause';
    el('video-pause').setAttribute('aria-label', paused ? 'Resume capture' : 'Pause capture');
    if (paused) clearTimeout(timer);
    else if (!drawing) step();
  };
  el('error-plot').onclick = (e) => {
    if (!active && frames)
      host.seek(Math.floor((e.offsetX / e.target.clientWidth) * frames.length) * settings.period);
  };
  el('video-save').onclick = () => {
    const url = URL.createObjectURL(new Blob([JSON.stringify(saved)], { type: 'application/json' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = 'camera-scenario.json';
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
  };
  el('video-load').onchange = async (e) => {
    const [file] = e.target.files;
    e.target.value = '';
    if (!file) return;
    try {
      if (file.size > 16 * 1024 * 1024) throw Error('Scenario too large');
      const data = JSON.parse(await file.text());
      const { options, request, movements } = data;
      const validPath = (points, max) =>
        Array.isArray(points) &&
        points.length >= 3 &&
        points.length <= max &&
        points.every((p) => Array.isArray(p) && p.length === 2 && p.every(Number.isFinite));
      if (
        data.version !== 1 ||
        !synthetic(options.source) ||
        !Array.isArray(movements) ||
        !movements.length ||
        !validPath(request.path, 4096) ||
        (request.anchors && !validPath(request.anchors, 64)) ||
        !request.limits ||
        ![40, 100, 200].includes(options.period) ||
        !movements.every(
          (m) =>
            m &&
            motionFields.every(
              ([key, , min, max]) => Number.isFinite(m[key]) && m[key] >= min && m[key] <= max,
            ),
        ) ||
        JSON.stringify(data.reference) !== JSON.stringify(host.reference())
      )
        throw Error('Use a saved scenario for this course');
      source.value = options.source;
      el('motion-preset').value = options.motion.preset;
      el('video-seed').value = options.motion.seed;
      el('video-period').value = options.period;
      el('video-hide').value = options.faults.hide || '';
      el('video-mode').value = 'batch';
      for (const [key, v] of Object.entries({
        ...options.motion,
        ...options.effects,
        ...options.faults,
        dropEvery: options.dropEvery,
      })) {
        const input = el('cam-' + key);
        if (input) {
          input.value = v;
          input.oninput();
        }
      }
      loaded = data;
      change();
    } catch (error) {
      note(error.message);
    } finally {
      loaded = null;
    }
  };

  function present(f, image) {
    output.putImageData(image, 0, 0);
    rendered++;
    if (performance.now() - startTime > 500) {
      fps = Math.round((rendered * 1000) / (performance.now() - startTime));
      startTime = performance.now();
      rendered = 0;
    }
    drawTags(overlay, f, scene);
    showStats(f, fps);
  }
  function step() {
    if (!active || paused || drawing) return;
    drawing = true;
    lastFrame = performance.now();
    const controls = history
      ? history[Math.min(frames.length, history.length - 1)]
      : settings.interactive
        ? motion()
        : settings.motion;
    worker.postMessage({ kind: 'step', motion: controls });
  }
  function paint(request) {
    if (drawing) {
      pending = request;
      return;
    }
    drawing = true;
    worker.postMessage(request);
  }
  function display(elapsed) {
    if (active || !worker || !frames?.length) return;
    const index = Math.min(frames.length - 1, Math.floor(elapsed / settings.period));
    const fraction = settings.source === 'scene' && overlay.hidden ? elapsed / settings.period - index : 0;
    const key = fraction ? 'smooth-'+Math.floor((elapsed * value('video-rate')) / 1000) : index;
    if (key === lastRender?.key && index === lastRender.index) return;
    lastRender = { key, index };
    paint({ kind: 'image', index, sample: frames[index].sample, next: frames[index + 1]?.sample, fraction });
  }
  function start(request, setup, pose) {
    cancel();
    if (!el('video-seed').checkValidity() || !Number.isInteger(value('video-seed'))) {
      const error = 'Enter an unsigned integer seed.';
      note(error);
      host.fail(error, pose);
      return;
    }
    settings = option();
    history = loaded?.movements;
    frames = [];
    startTime = performance.now();
    rendered = fps = 0;
    running(true);
    note('Loading camera and detector…');
    el('error-plot').hidden = el('plot-key').hidden = true;
    const fail = (message) => {
      cancel();
      note(message);
      host.fail(message, pose);
    };
    try {
      worker = new Worker('/video-worker.js', { type: 'module' });
    } catch (error) {
      return fail(error.message);
    }
    worker.onerror = (e) => fail(e.message || 'Video worker failed. Build the web assets.');
    const current = worker;
    worker.onmessage = ({ data }) => {
      if (worker !== current) return;
      if (data.kind === 'error') return fail(data.message);
      if (data.kind === 'ready') {
        scene = data.course;
        note('Reading pixels · ' + (settings.interactive ? 'interactive' : 'deterministic'));
        step();
        return;
      }
      drawing = false;
      if (data.kind === 'image') {
        present(frames[data.index], data.image);
        if (pending) {
          const next = pending;
          pending = null;
          paint(next);
        }
        return;
      }
      const f = data.capture;
      f.width = f.sample.frame.width;
      f.height = f.sample.frame.height;
      const previous = frames.at(-1);
      // A capture is scored against truth now. Show final controller acceptance
      // and actual delivery times once the delayed command trace is complete.
      f.gap_ms = f.pose ? 0 : (previous?.gap_ms || 0) + settings.period;
      f.invalid = (previous?.invalid || 0) + Number(!f.pose);
      frames.push(f);
      present(f, data.image);
      host.preview(f);
      if (!data.result) {
        const wait = settings.interactive ? settings.period - (performance.now() - lastFrame) : 0;
        if (!paused) timer = setTimeout(step, Math.max(0, wait));
        return;
      }
      running(false);
      const accepted = new Map(
        data.result.result.commands
          .filter((t) => t.detection_captured_ms != null)
          .map((t) => [t.detection_captured_ms, t.at_ms]),
      );
      let last,
        invalid = 0,
        gap = 0;
      for (const frame of frames) {
        frame.rejected = !!frame.pose && !accepted.has(frame.at_ms);
        if (accepted.has(frame.at_ms)) {
          last = frame.at_ms;
          gap = 0;
          frame.age_ms = accepted.get(last) - last;
        } else {
          gap += settings.period;
          invalid++;
          frame.age_ms = last == null ? null : frame.at_ms - last;
        }
        frame.gap_ms = gap;
        frame.invalid = invalid;
      }
      plot(frames);
      const { path, anchors, limits, start } = request;
      saved = {
        version: 1,
        reference: host.reference(),
        request: { path, anchors, limits, start },
        options: settings,
        movements: frames.map((f) => f.motion),
      };
      el('video-save').disabled = false;
      note(frames.length + ' frames · ' + invalid + ' missing or rejected · scrub Lap playback to inspect');
      host.finish(request, data.result.result, {
        ...data.result,
        frames,
        video: settings,
        delay_ms: settings.faults.delay_ms,
        wall_ms: performance.now() - request.started,
      });
    };
    worker.postMessage({
      kind: 'start',
      pose,
      options: settings,
      setup: { ...setup, period_ms: settings.period, faults: settings.faults, roof_tags: mode() === 'scene' },
    });
  }
  return {
    start,
    cancel,
    display,
    mode,
    synthetic: () => synthetic(mode()),
    external: () => ['file', 'camera'].includes(mode()),
  };
}

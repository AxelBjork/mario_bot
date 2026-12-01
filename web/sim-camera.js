// The panel owns its worker and camera settings. Lap playback stays in sim.js.
export function cameraPanel({ selection, pause, install, showFastLap, displayCamera }) {
  const byId = id => document.getElementById(id);
  const toggle = byId('camera-toggle');
  const panel = byId('camera-panel');
  const fields = byId('camera-settings');
  const runButton = byId('camera-run');
  const reset = byId('camera-reset');
  const fast = byId('camera-fast');
  const cancel = byId('camera-cancel');
  const overlay = byId('camera-overlay');
  const status = byId('camera-status');
  const canvas = byId('camera-image');
  const context = canvas.getContext('2d');
  const viewInputs = {
    x: byId('camera-x'), y: byId('camera-y'), height: byId('camera-height'),
    heading_deg: byId('camera-heading'), tilt_deg: byId('camera-tilt'),
  };
  const numericInputs = [...fields.querySelectorAll('input')];
  let worker;
  let ready = false;
  let sequence = 0;
  let active;
  let pending;
  let requested;
  let lastImage;
  let defaultView = true;
  let preview = true;
  let revision = 0;

  function message(text, outcome = '') {
    status.textContent = text;
    status.dataset.outcome = outcome;
  }

  function controls() {
    const selected = selection();
    fields.disabled = !ready || Boolean(active);
    runButton.disabled = !ready || Boolean(active) || !selected || !validInputs();
    reset.disabled = !ready || Boolean(active);
    fast.hidden = !selected?.trial;
    fast.disabled = Boolean(active);
    cancel.hidden = !active;
  }

  function validInputs() {
    return numericInputs.every(input =>
      (defaultView && Object.values(viewInputs).includes(input)) || input.checkValidity());
  }

  function setup(selected) {
    return {
      course: selected.course,
      anchor_path: selected.anchorPath,
      view: defaultView ? null : Object.fromEntries(
        Object.entries(viewInputs).map(([name, input]) => [name, input.valueAsNumber]),
      ),
      faults: {
        delay_ms: byId('camera-delay').valueAsNumber,
        hide: byId('camera-hide').value || null,
        from_ms: Math.round(byId('camera-from').valueAsNumber * 1000),
        duration_ms: Math.round(byId('camera-duration').valueAsNumber * 1000),
      },
    };
  }

  function paint() {
    if (!lastImage) return;
    const { frame, pixels, observation, draft, selectedAt, view, lens, road } = lastImage;
    if (canvas.width !== frame.width || canvas.height !== frame.height) {
      canvas.width = frame.width;
      canvas.height = frame.height;
    }
    context.putImageData(new ImageData(pixels, frame.width, frame.height), 0, 0);
    // The projected course is a display layer drawn after detection.
    paintRoad(context, road, view, lens);
    if (overlay.checked) {
      context.lineWidth = 2.5;
      context.strokeStyle = '#2c7058';
      context.fillStyle = '#183f32';
      context.font = 'bold 16px system-ui';
      for (const { id, corners } of observation.tags) {
        context.beginPath();
        corners.forEach(([x, y], i) => i === 0 ? context.moveTo(x, y) : context.lineTo(x, y));
        context.closePath();
        context.stroke();
        const left = Math.min(...corners.map(([x]) => x));
        const top = Math.min(...corners.map(([, y]) => y));
        context.fillText(id, left, Math.max(16, top - 5));
      }
    }
    const time = ((draft ? selectedAt : frame.at_ms) / 1000).toFixed(2) + ' s';
    byId('camera-frame-label').textContent = (draft ? 'Start pose at ' : 'Captured at ') + time;
    byId('camera-pose-label').textContent = observation.tags.length + ' tags · '
      + (observation.pose ? 'Pose fit' : 'No pose fit');
  }

  function draw() {
    if (panel.hidden || !ready || active || pending || !validInputs()) return;
    const selected = selection();
    if (!selected) return;
    const trial = preview ? null : selected.trial;
    const capture = trial?.frames[Math.min(
      trial.frames.length - 1, Math.floor(selected.at_ms / selected.detectionPeriod),
    )];
    const at = selected.playing ? Math.floor(selected.at_ms / selected.detectionPeriod) : selected.at_ms;
    const key = capture ? 'run:' + trial.id + ':' + capture.frame.at_ms
      : 'draft:' + revision + ':' + at;
    if (key === requested) return;
    requested = key;
    const id = ++sequence;
    pending = { id, draft: !capture, revision, selectedAt: selected.at_ms, road: selected.course };
    if (capture) {
      worker.postMessage({
        kind: 'playback', id, frame: capture.frame, observation: capture, view: trial.view, lens: trial.lens,
      });
    } else {
      worker.postMessage({ kind: 'preview', id, setup: setup(selected), pose: selected.pose, at_ms: 0 });
    }
  }

  function render() {
    if (!panel.hidden) {
      controls();
      const selected = selection();
      byId('camera-feedback-label').textContent = !preview && selected?.trial
        ? selected.poseAge === undefined ? 'Control has no fresh pose' : 'Control pose age ' + selected.poseAge + ' ms'
        : '';
      draw();
    }
  }

  function cancelTrial() {
    if (!active) return;
    worker.postMessage({ kind: 'cancel', id: active.id });
    active = undefined;
    message('Calculation cancelled.');
    render();
  }

  function onWorkerMessage({ data }) {
    if (data.kind === 'ready') {
      ready = true;
      render();
      return;
    }
    if (pending?.id === data.id) {
      const { draft, revision: requestRevision, selectedAt, road } = pending;
      pending = undefined;
      if (requestRevision === revision && !active && !panel.hidden) {
        if (data.kind === 'error') message(data.message, 'error');
        else {
          if (defaultView && data.view) {
            for (const [name, input] of Object.entries(viewInputs)) input.value = Number(data.view[name].toFixed(3));
          }
          lastImage = { ...data, draft, selectedAt, road };
          paint();
        }
      }
      draw();
      return;
    }
    if (active?.id !== data.id) return;
    if (data.kind === 'progress') {
      message('Calculating · ' + (data.at_ms / 1000).toFixed(1) + ' s simulated');
      return;
    }
    const { path } = active;
    active = undefined;
    if (data.kind === 'error') {
      message(data.message, 'error');
      render();
      return;
    }
    preview = false;
    requested = undefined;
    const wall = (data.wall_ms / 1000).toFixed(2) + ' s compute time';
    const stop = data.tracking_stop;
    if (stop) {
      const distance = (stop.distance_m * 100).toFixed(1) + ' cm';
      const end = stop.settled ? ' travelled before stopping' : ' travelled before time limit';
      message('Tracking lost at ' + (stop.requested_at_ms / 1000).toFixed(2) + ' s · '
        + distance + end + ' · ' + wall, data.result.status);
    } else if (data.result.status === 'completed') {
      message('Lap complete · ' + (data.min_clearance_m * 100).toFixed(1)
        + ' cm minimum clearance bound · ' + wall, data.result.status);
    } else {
      message('Lap incomplete · ' + wall, data.result.status);
    }
    install(path, data.result, data);
    render();
  }

  function show(visible) {
    if (visible === !panel.hidden) return;
    panel.hidden = !visible;
    canvas.hidden = !visible;
    toggle.setAttribute('aria-expanded', String(visible));
    displayCamera(visible);
    if (panel.hidden) {
      cancelTrial();
      if (pending) {
        revision += 1;
        requested = undefined;
      }
      return;
    }
    pause();
    if (!worker) {
      byId('camera-frame-label').textContent = 'Loading the vision worker';
      worker = new Worker('/sim-camera-worker.js', { type: 'module' });
      worker.onmessage = onWorkerMessage;
      worker.onerror = () => {
        worker.terminate();
        worker = undefined;
        ready = false;
        active = undefined;
        pending = undefined;
        requested = undefined;
        byId('camera-frame-label').textContent = 'Vision worker unavailable';
        message('Run scripts/build-web.sh to build the camera assets, then reopen this panel.', 'error');
        controls();
      };
    }
    render();
  }
  toggle.addEventListener('click', () => show(panel.hidden));
  fields.addEventListener('input', ({ target }) => {
    if (Object.values(viewInputs).includes(target)) defaultView = false;
    preview = true;
    revision += 1;
    pause();
    render();
  });
  overlay.addEventListener('change', paint);
  reset.addEventListener('click', () => {
    defaultView = true;
    preview = true;
    revision += 1;
    pause();
    render();
  });
  fast.addEventListener('click', () => {
    preview = true;
    revision += 1;
    message('Showing the fast lap. Start a trial to drive from camera frames.');
    showFastLap();
  });
  cancel.addEventListener('click', cancelTrial);
  runButton.addEventListener('click', () => {
    const selected = selection();
    if (!selected || !ready || active || !validInputs()) return;
    pause();
    const id = ++sequence;
    active = { id, path: selected.path };
    requested = undefined;
    message('Calculating from ' + (selected.at_ms / 1000).toFixed(2) + ' s · starting from rest');
    controls();
    worker.postMessage({ kind: 'run', id, setup: setup(selected), pose: selected.pose });
  });

  return {
    render,
    close() { show(false); },
    loaded() { toggle.disabled = false; },
    trackChanged() {
      cancelTrial();
      preview = true;
      revision += 1;
      render();
    },
  };
}

function paintRoad(context, road, view, lens) {
  const { path, lane_width: width } = road;
  const heading = view.heading_deg * Math.PI / 180;
  const tilt = view.tilt_deg * Math.PI / 180;
  const sin = Math.sin(heading);
  const cos = Math.cos(heading);
  const down = Math.sin(tilt);
  const forward = Math.cos(tilt);
  const project = ([x, y]) => {
    const dx = x - view.x;
    const dy = y - view.y;
    const along = dx * cos + dy * sin;
    const depth = forward * along + down * view.height;
    if (depth < 0.03) return null;
    return [
      lens.cx + lens.fx * (sin * dx - cos * dy) / depth,
      lens.cy + lens.fy * (forward * view.height - down * along) / depth,
    ];
  };
  const edges = path.map(([x, y], i) => {
    const [ax, ay] = path[(i + path.length - 1) % path.length];
    const [bx, by] = path[(i + 1) % path.length];
    const length = Math.hypot(bx - ax, by - ay);
    const dx = length ? -(by - ay) * width / (2 * length) : 0;
    const dy = length ? (bx - ax) * width / (2 * length) : 0;
    return [project([x + dx, y + dy]), project([x - dx, y - dy])];
  });
  context.beginPath();
  for (const [i, [left, right]] of edges.entries()) {
    const [nextLeft, nextRight] = edges[(i + 1) % edges.length];
    if (!left || !right || !nextLeft || !nextRight) continue;
    context.moveTo(...left);
    context.lineTo(...nextLeft);
    context.lineTo(...nextRight);
    context.lineTo(...right);
    context.closePath();
  }
  context.fillStyle = 'rgba(49, 74, 58, 0.19)';
  context.fill();
  context.save();
  context.lineWidth = 1.5;
  context.strokeStyle = '#63816c';
  const strokeLoop = points => {
    context.beginPath();
    let connected = false;
    for (const [i, a] of points.entries()) {
      const b = points[(i + 1) % points.length];
      if (!a || !b) {
        connected = false;
        continue;
      }
      if (!connected) context.moveTo(...a);
      context.lineTo(...b);
      connected = true;
    }
    context.stroke();
  };
  strokeLoop(edges.map(([left]) => left));
  strokeLoop(edges.map(([, right]) => right));
  context.setLineDash([6, 8]);
  strokeLoop(path.map(project));
  context.restore();
}

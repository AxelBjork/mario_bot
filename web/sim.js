import { cameraPanel } from './sim-camera.js';
import { sampleLoop } from './sim-track.js';

const byId = id => document.getElementById(id);
const map = byId('map');
const pointsLayer = byId('track-points');
const timeline = byId('timeline');
const playback = byId('playback-toggle');
const replay = byId('replay');
const resetTrack = byId('track-reset');
const retry = byId('recalculate');
const editMode = byId('mode-edit');
const panMode = byId('mode-pan');
const zoomIn = byId('zoom-in');
const zoomOut = byId('zoom-out');
const resetView = byId('view-reset');
const motionIds = [
  'actual-speed', 'actual-steering', 'speed', 'steering', 'left-pwm', 'right-pwm',
  'left-current', 'right-current', 'lateral-accel',
];
const svgNamespace = 'http://www.w3.org/2000/svg';

let initialPath;
let initialAnchors;
let course;
let draftPath;
let draftAnchors;
let floor;
let run;
let fastRun;
let calculating = false;
let drag;
let controls = [];
let frontTires = [];
let camera;
let mode = 'edit';
let playing = false;
let elapsed = 0;
let playbackStart;
let animationId;
let keyboardSolve;

function setAttributes(element, attributes) {
  for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
}

function svg(tag, attributes = {}, parent) {
  const node = document.createElementNS(svgNamespace, tag);
  setAttributes(node, attributes);
  parent.append(node);
  return node;
}

function status(label, message = '', kind = '') {
  byId('status').textContent = label;
  byId('status').dataset.kind = kind;
  byId('run-message').textContent = message;
}

function pathData(points) {
  return 'M ' + points.map(([x, y]) => x + ' ' + -y).join(' L ');
}

function distance(a, b) {
  return Math.hypot(a[0] - b[0], a[1] - b[1]);
}

function perimeter(path) {
  return path.reduce((total, point, index) => total + distance(point, path[(index + 1) % path.length]), 0);
}

function baseCamera() {
  const floorPoints = Object.values(floor?.tags ?? {}).map(({ x, y }) => [x, y]);
  const points = floorPoints.length ? floorPoints : initialPath;
  const xs = points.map(point => point[0]);
  const ys = points.map(point => -point[1]);
  const x = (Math.min(...xs) + Math.max(...xs)) / 2;
  const y = (Math.min(...ys) + Math.max(...ys)) / 2;
  const { width, height } = map.getBoundingClientRect();
  const shorter = Math.min(width, height);
  const padding = floorPoints.length ? 0.66 : course.lane_width + 0.30;
  const span = Math.max(
    (Math.max(...xs) - Math.min(...xs) + padding) * shorter / width,
    (Math.max(...ys) - Math.min(...ys) + padding) * shorter / height,
    1,
  );
  return { x, y, span };
}

function renderCamera() {
  if (!camera) return;
  const size = map.getBoundingClientRect();
  const shorter = Math.min(size.width, size.height);
  if (!shorter) return;
  const metresPerPixel = camera.span / shorter;
  const width = size.width * metresPerPixel;
  const height = size.height * metresPerPixel;
  const x = camera.x - width / 2;
  const y = camera.y - height / 2;
  map.setAttribute('viewBox', [x, y, width, height].join(' '));
  setAttributes(byId('map-grid'), { x, y, width, height });
  byId('map-axes').setAttribute('d', 'M ' + x + ' 0 H ' + (x + width) + ' M 0 ' + y + ' V ' + (y + height));

  const scaleDistance = niceScale(68 * metresPerPixel);
  byId('scale-label').textContent = Number(scaleDistance.toPrecision(2)) + ' m';
  byId('scale-bar').style.width = (scaleDistance / metresPerPixel) + 'px';
  for (const control of controls) {
    control.hit.setAttribute('r', 12 * metresPerPixel);
    control.dot.setAttribute('r', 3.2 * metresPerPixel);
  }
  byId('detections').firstElementChild?.setAttribute('r', 3.3 * metresPerPixel);
}

function niceScale(distanceInView) {
  const unit = 10 ** Math.floor(Math.log10(distanceInView));
  const steps = distanceInView / unit;
  return (steps >= 5 ? 5 : steps >= 2 ? 2 : 1) * unit;
}

function zoom(factor, anchor = camera) {
  if (!camera || drag) return;
  const home = baseCamera();
  const span = Math.max(home.span * 0.18, Math.min(home.span * 12, camera.span * factor));
  const ratio = span / camera.span;
  camera = {
    x: anchor.x + (camera.x - anchor.x) * ratio,
    y: anchor.y + (camera.y - anchor.y) * ratio,
    span,
  };
  renderCamera();
}

function coordinates(event, inverse) {
  return new DOMPoint(event.clientX, event.clientY).matrixTransform(inverse);
}

function setMode(nextMode) {
  if (drag) return;
  mode = nextMode;
  map.dataset.mode = mode;
  editMode.setAttribute('aria-pressed', mode === 'edit');
  panMode.setAttribute('aria-pressed', mode === 'pan');
  for (const control of controls) control.group.setAttribute('tabindex', mode === 'edit' ? 0 : -1);
  byId('map-hint').textContent = mode === 'edit'
    ? 'Drag an anchor to reshape the track, or drag the lane to move the whole loop.'
    : 'Drag anywhere to pan the map. Scroll or use the buttons to zoom.';
}

function buildPoints() {
  pointsLayer.replaceChildren();
  controls = draftAnchors.map((_, index) => {
    const group = svg('g', {
      class: 'track-point',
      'data-point': index,
      tabindex: 0,
      role: 'button',
      'aria-label': 'Adjust track anchor ' + (index + 1) + ' with arrow keys',
    }, pointsLayer);
    return {
      group,
      hit: svg('circle', { class: 'point-hit' }, group),
      dot: svg('circle', { class: 'point-dot' }, group),
    };
  });
  setMode(mode);
}

function renderTrack() {
  const outline = pathData(draftPath) + ' Z';
  for (const layer of ['track-edge', 'track-lane', 'track-center', 'track-hit']) {
    byId(layer).setAttribute('d', outline);
  }
  byId('track-edge').setAttribute('stroke-width', course.lane_width + 0.021);
  byId('track-lane').setAttribute('stroke-width', course.lane_width);
  byId('track-hit').setAttribute('stroke-width', course.lane_width);

  const [start, next] = draftPath;
  const direction = Math.atan2(next[1] - start[1], next[0] - start[0]);
  setAttributes(byId('start-line'), { transform: poseTransform({ x: start[0], y: start[1], yaw: direction }) });
  setAttributes(byId('start-line').firstElementChild, {
    x: -0.015, y: -course.lane_width / 2, width: 0.03, height: course.lane_width,
  });
  controls.forEach(({ group }, index) => {
    const [x, y] = draftAnchors[index];
    group.setAttribute('transform', 'translate(' + x + ' ' + -y + ')');
  });

  const solved = run?.path === draftPath;
  const previous = byId('previous-track');
  previous.setAttribute('visibility', run && !solved ? 'visible' : 'hidden');
  if (run && !solved) previous.setAttribute('d', pathData(run.path) + ' Z');
  byId('trajectory').setAttribute('visibility', solved ? 'visible' : 'hidden');
  resetTrack.disabled = draftPath === initialPath;
}

function poseTransform({ x, y, yaw }) {
  return 'translate(' + x + ' ' + -y + ') rotate(' + (-yaw * 180 / Math.PI) + ')';
}

// White cells of the 36h11 markers used by the fixed simulator floor fixture.
const floorPatterns = {
  20: '007a24484a5c0200', 21: '00164a4e180c4200', 22: '003e742c14586200',
  23: '0074681870267200', 24: '001c221e2a1a0a00', 25: '006a7258341c6a00',
};

function buildFloor() {
  const root = byId('floor-tags');
  root.replaceChildren();
  if (!floor) return;
  for (const [id, pose] of Object.entries(floor.tags)) {
    const tag = svg('g', {
      transform: poseTransform(pose) + ' scale(' + floor.tag_size / 8 + ')',
      'data-tag': id,
    }, root);
    svg('title', {}, tag).textContent = 'Floor AprilTag ' + id;
    svg('rect', { x: -5, y: -5, width: 10, height: 10, fill: '#fffef9' }, tag);
    svg('rect', { x: -4, y: -4, width: 8, height: 8, fill: '#29362e' }, tag);
    const white = [];
    for (const [row, hex] of (floorPatterns[id]?.match(/../g) ?? []).entries()) {
      const bits = Number.parseInt(hex, 16);
      for (let col = 0; col < 8; col++) {
        if (bits & (1 << (7 - col))) white.push('M' + (col - 4) + ',' + (row - 4) + 'h1v1h-1Z');
      }
    }
    svg('path', { d: white.join(''), fill: '#fffef9' }, tag);
  }
}

function buildKart() {
  const parent = byId('kart');
  parent.replaceChildren();
  frontTires = [];
  const scale = Math.max(course.rig.kart_width, 0.08) / 0.13;
  const kart = svg('g', { transform: 'scale(' + scale + ')' }, parent);
  for (const x of [-0.048, 0.066]) {
    for (const y of [-0.052, 0.032]) {
      const width = 0.037;
      const height = 0.02;
      const node = svg('rect', { x, y, width, height, rx: 0.005, class: 'kart-tire' }, kart);
      if (x > 0) frontTires.push({ node, x: x + width / 2, y: y + height / 2 });
    }
  }
  svg('path', {
    d: 'M -.066 -.034 H .043 L .095 -.026 Q .114 0 .095 .026 L .043 .034 H -.066 Z',
    class: 'kart-body',
  }, kart);
  svg('rect', { x: -0.029, y: -0.014, width: 0.034, height: 0.028, rx: 0.011, class: 'kart-seat' }, kart);
}

function prepareRun(path, result, trial) {
  const poses = result.commands.map(frame => [frame.actual_pose.x, frame.actual_pose.y]);
  poses.push([result.final_pose.x, result.final_pose.y]);
  const sampleInterval = Math.ceil(poses.length / 1600);
  const trailPoints = poses
    .filter((_, index) => index % sampleInterval === 0)
    .map(([x, y]) => x + ' ' + -y);
  const last = poses.at(-1);
  const trail = 'M ' + trailPoints.join(' L ') + ' L ' + last[0] + ' ' + -last[1];

  let latestDetection;
  let latestCapture;
  const detections = result.commands.map(frame => {
    if (frame.detection_pose) latestDetection = frame.detection_pose;
    return latestDetection;
  });
  const captures = trial ? result.commands.map(frame => {
    latestCapture = frame.detection_captured_ms ?? latestCapture;
    return latestCapture;
  }) : undefined;
  return { path, result, trial, detections, captures, pathLength: perimeter(path), trail, trailPoints, sampleInterval };
}

function formatReading(value, decimals, units) {
  return Number.isFinite(value) ? value.toFixed(decimals) + units : '—';
}

function renderMotion(result, frame, next, fraction, finished) {
  const values = field => {
    const current = finished ? result.final_state?.[field] : frame?.[field];
    const end = next?.[field] ?? result.final_state?.[field];
    return !finished && Number.isFinite(current) && Number.isFinite(end)
      ? current + (end - current) * fraction
      : current;
  };
  const degrees = 180 / Math.PI;
  const steering = values('actual_steering_rad') * degrees;
  byId('actual-speed').textContent = formatReading(values('actual_speed_mps'), 2, ' m/s');
  byId('actual-steering').textContent = formatReading(steering, 1, '°');
  byId('speed').textContent = formatReading(finished ? undefined : frame.command.speed, 2, ' m/s');
  byId('steering').textContent = formatReading(finished ? undefined : frame.command.steering * degrees, 1, '°');
  byId('left-pwm').textContent = formatReading(values('left_pwm') * 100, 1, '%');
  byId('right-pwm').textContent = formatReading(values('right_pwm') * 100, 1, '%');
  byId('left-current').textContent = formatReading(values('left_current_a'), 2, ' A');
  byId('right-current').textContent = formatReading(values('right_current_a'), 2, ' A');
  const lateral = Math.abs(values('lateral_accel_g'));
  byId('lateral-accel').textContent = formatReading(lateral, 3, ' g');
  const warning = result.physics?.simulation?.lateral_acceleration_warning_g ?? 0.4;
  byId('lateral-reading').dataset.warn = lateral > warning;

  const angle = Number.isFinite(steering) ? -steering : 0;
  for (const tire of frontTires) {
    tire.node.setAttribute('transform', 'rotate(' + angle + ' ' + tire.x + ' ' + tire.y + ')');
  }
}

function playbackFrame(result) {
  const frames = result.commands;
  const finished = elapsed >= result.elapsed_ms;
  const index = Math.min(Math.floor(elapsed / result.step_ms), frames.length - 1);
  const frame = frames[index];
  const next = frames[index + 1];
  const end = next?.actual_pose ?? result.final_pose;
  const origin = frame?.actual_pose ?? end;
  const fraction = finished ? 1 : (elapsed % result.step_ms) / result.step_ms;
  const angle = Math.atan2(Math.sin(end.yaw - origin.yaw), Math.cos(end.yaw - origin.yaw));
  const mix = (a, b) => a + (b - a) * fraction;
  const pose = { x: mix(origin.x, end.x), y: mix(origin.y, end.y), yaw: origin.yaw + angle * fraction };
  return { pose, finished, index, frame, next, fraction, mix };
}

function renderRun() {
  if (run?.path !== draftPath) return;
  const { result, trial, detections, pathLength, trail, sampleInterval, trailPoints } = run;
  const { pose, finished, index, frame, next, fraction, mix } = playbackFrame(result);
  const { x, y } = pose;
  byId('kart').setAttribute('transform', poseTransform(pose));

  if (finished) {
    byId('driven-trail').setAttribute('d', trail);
  } else {
    const sample = Math.floor(index / sampleInterval);
    if (sample !== run.lastTrailSample) {
      run.trailPrefix = 'M ' + trailPoints.slice(0, sample + 1).join(' L ');
      run.lastTrailSample = sample;
    }
    byId('driven-trail').setAttribute('d', run.trailPrefix + ' L ' + x + ' ' + -y);
  }
  const detection = trial ? frame.estimated_pose : detections[index];
  const dot = byId('detections').firstElementChild;
  dot.setAttribute('visibility', detection ? 'visible' : 'hidden');
  if (detection) setAttributes(dot, { cx: detection.x, cy: -detection.y });

  timeline.value = Math.round(elapsed);
  byId('elapsed').textContent = (elapsed / 1000).toFixed(1);
  timeline.setAttribute('aria-valuetext', (elapsed / 1000).toFixed(1) + ' seconds');
  const laps = finished
    ? result.metrics.completed_laps
    : mix(frame.course_progress_m / pathLength, next ? next.course_progress_m / pathLength : result.metrics.completed_laps);
  byId('lap-progress').textContent = Math.min(100, Math.max(0, laps * 100)).toFixed(0) + '%';
  renderMotion(result, frame, next, fraction, finished);
  syntheticCamera.render();
}

function renderPlaybackControls() {
  const valid = run && run.path === draftPath;
  timeline.disabled = !valid;
  replay.disabled = !valid;
  playback.disabled = !valid;
  playback.dataset.playing = playing;
  byId('play-label').textContent = playing ? 'Pause' : valid && elapsed >= run.result.elapsed_ms ? 'Replay lap' : 'Play';
}

function stopPlayback() {
  if (animationId !== undefined) cancelAnimationFrame(animationId);
  animationId = undefined;
  playbackStart = undefined;
  playing = false;
  renderPlaybackControls();
}

function indicateEnd() {
  const { result } = run;
  if (result.status === 'completed') {
    status('Lap complete');
  } else if (result.status === 'tracking_lost') {
    status('Tracking lost', 'Reposition the camera or change the observation faults, then run again.', 'error');
  } else if (result.status === 'stalled') {
    status('Kart stopped', 'Reshape the track to give the kart a wider turn.', 'error');
  } else {
    status('Time limit', 'The kart ran out of simulation time before finishing the lap.', 'error');
  }
}

function pause() {
  stopPlayback();
  if (run?.path !== draftPath) return;
  if (elapsed < run.result.elapsed_ms) status('Paused', 'Resume or scrub through the run.');
  else indicateEnd();
}

function tick(timestamp) {
  if (!playing) return;
  if (playbackStart === undefined) playbackStart = timestamp - elapsed;
  elapsed = Math.min(timestamp - playbackStart, run.result.elapsed_ms);
  renderRun();
  if (elapsed >= run.result.elapsed_ms) {
    stopPlayback();
    indicateEnd();
    return;
  }
  animationId = requestAnimationFrame(tick);
}

function play(fromStart = false) {
  if (run?.path !== draftPath) return;
  stopPlayback();
  if (fromStart || elapsed >= run.result.elapsed_ms) elapsed = 0;
  playing = true;
  status('Playing');
  renderPlaybackControls();
  renderRun();
  animationId = requestAnimationFrame(tick);
}

function renderRunMetadata() {
  const { result } = run;
  timeline.max = result.elapsed_ms;
  timeline.step = result.step_ms;
  byId('timeline-end').textContent = (result.elapsed_ms / 1000).toFixed(1) + ' s';
  byId('cross-track').textContent = (result.metrics.cross_track_rmse_m * 1000).toFixed(1) + ' mm';
  byId('command-count').textContent = result.metrics.command_count.toLocaleString();
}

function installRun(path, result, trial) {
  if (!result.commands?.length || !Number.isFinite(result.step_ms) || result.step_ms <= 0 ||
      !Number.isFinite(result.elapsed_ms) || result.elapsed_ms <= 0) {
    throw new Error('The server returned an empty lap.');
  }

  run = prepareRun(path, result, trial);
  if (!trial) fastRun = { path, result };
  elapsed = 0;
  retry.hidden = true;
  renderRunMetadata();
  byId('planned-trail').setAttribute('d', run.trail);
  renderTrack();
  play(true);
}

function previewPath(path, anchors) {
  draftPath = path;
  draftAnchors = anchors;
  stopPlayback();
  syntheticCamera.trackChanged();
  renderTrack();
  retry.hidden = true;
  byId('elapsed').textContent = '0.0';
  timeline.value = 0;
  byId('lateral-reading').dataset.warn = false;
  for (const id of [...motionIds, 'lap-progress', 'cross-track', 'command-count', 'timeline-end']) {
    byId(id).textContent = '—';
  }
  status('Track changed', 'Calculating a new lap after the edit.', 'busy');
}

async function recalculate() {
  if (calculating || drag?.kind === 'point' || drag?.kind === 'track' || run?.path === draftPath) return;
  calculating = true;
  retry.hidden = true;
  const path = draftPath;
  status('Calculating', 'Finding commands for one lap.', 'busy');
  try {
    const response = await fetch('/api/simulate', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ path, lane_width: course.lane_width }),
    });
    if (!response.ok) throw new Error((await response.text()) || 'The lap could not be calculated.');
    const result = await response.json();
    if (draftPath === path) installRun(path, result);
  } catch (error) {
    if (draftPath === path) {
      status('Calculation failed', error.message, 'error');
      retry.hidden = false;
    }
  } finally {
    calculating = false;
    if (draftPath !== path && run?.path !== draftPath) recalculate();
  }
}

function orientation(a, b, point) {
  return (b[0] - a[0]) * (point[1] - a[1]) - (b[1] - a[1]) * (point[0] - a[0]);
}

function intersect(a, b, c, d) {
  const intersectsBounds = axis => Math.max(Math.min(a[axis], b[axis]), Math.min(c[axis], d[axis]))
    <= Math.min(Math.max(a[axis], b[axis]), Math.max(c[axis], d[axis]));
  return intersectsBounds(0) && intersectsBounds(1) &&
    orientation(a, b, c) * orientation(a, b, d) <= 0 &&
    orientation(c, d, a) * orientation(c, d, b) <= 0;
}

function reshape(path, index, point) {
  const count = path.length;
  const wrap = i => (i + count) % count;
  const previous = wrap(index - 1);
  const next = wrap(index + 1);
  if (distance(path[previous], point) < 0.02 || distance(path[next], point) < 0.02) return;
  const turnsBack = orientation(path[previous], point, path[next]) === 0 &&
    (path[previous][0] - point[0]) * (path[next][0] - point[0]) +
    (path[previous][1] - point[1]) * (path[next][1] - point[1]) > 0;
  if (turnsBack) return;
  const changed = [...path];
  changed[index] = point;
  for (const segment of [previous, index]) {
    const end = wrap(segment + 1);
    for (let other = 0; other < count; other++) {
      const otherEnd = wrap(other + 1);
      if (other === segment || otherEnd === segment || other === end) continue;
      if (intersect(changed[segment], changed[end], changed[other], changed[otherEnd])) return;
    }
  }
  return changed;
}

function smoothPath(anchors) {
  if (!course.anchors) return anchors;
  const path = sampleLoop(anchors);
  for (const [i, a] of path.entries()) {
    const b = path[(i + 1) % path.length];
    if (distance(a, b) < 0.001) return;
    for (let j = i + 2; j < path.length; j++) {
      if (i === 0 && j === path.length - 1) continue;
      if (intersect(a, b, path[j], path[(j + 1) % path.length])) return;
    }
  }
  return path;
}

function nearestPoint(point) {
  let nearest = 0;
  let best = Infinity;
  draftAnchors.forEach((value, index) => {
    const gap = distance(value, [point.x, -point.y]);
    if (gap < best) {
      best = gap;
      nearest = index;
    }
  });
  return nearest;
}

map.addEventListener('pointerdown', event => {
  if (!course || drag || event.button !== 0) return;
  const inverse = map.getScreenCTM().inverse();
  const point = coordinates(event, inverse);
  let kind = 'pan';
  let index;
  if (mode === 'edit') {
    if (event.target.closest('[data-point]')) {
      kind = 'point';
      index = nearestPoint(point);
      controls[index].group.classList.add('active-point');
    } else if (event.target.id === 'track-hit') {
      kind = 'track';
    }
  }
  drag = {
    kind, index, inverse, point, path: draftPath, anchors: draftAnchors, camera, wasPlaying: playing,
    previewed: false, pointerId: event.pointerId,
  };
  map.setPointerCapture(event.pointerId);
  map.classList.add('is-dragging');
  event.preventDefault();
});

map.addEventListener('pointermove', event => {
  if (!drag || drag.pointerId !== event.pointerId) return;
  const point = coordinates(event, drag.inverse);
  const dx = point.x - drag.point.x;
  const dy = point.y - drag.point.y;
  if (drag.kind === 'pan') {
    camera = { ...drag.camera, x: drag.camera.x - dx, y: drag.camera.y - dy };
    renderCamera();
    return;
  }
  const round = n => Math.round(n * 1000) / 1000;
  const shiftX = round(dx);
  const shiftY = round(dy);
  if (!shiftX && !shiftY && !drag.previewed) return;

  let changed;
  let anchors;
  if (!shiftX && !shiftY) {
    changed = drag.path;
    anchors = drag.anchors;
  } else if (drag.kind === 'track') {
    const shift = points => points.map(([x, y]) => [x + shiftX, y - shiftY]);
    changed = shift(drag.path);
    anchors = shift(drag.anchors);
  } else {
    const [x, y] = drag.anchors[drag.index];
    anchors = reshape(draftAnchors, drag.index, [round(x + dx), round(y - dy)]);
    if (anchors) changed = smoothPath(anchors);
  }

  if (changed) {
    drag.previewed = true;
    previewPath(changed, anchors);
  }
});

function finishDrag(event) {
  if (!drag || drag.pointerId !== event.pointerId) return;
  const cancelled = event.type !== 'pointerup';
  const edit = drag;
  drag = undefined;
  map.classList.remove('is-dragging');
  if (edit.index !== undefined) controls[edit.index].group.classList.remove('active-point');
  if (edit.kind === 'pan') {
    if (cancelled) {
      camera = edit.camera;
      renderCamera();
    }
    return;
  }
  if (!edit.previewed) return;
  if (cancelled) {
    draftPath = edit.path;
    draftAnchors = edit.anchors;
  }
  if (run?.path === draftPath) {
    renderTrack();
    renderRunMetadata();
    if (edit.wasPlaying) play();
    else {
      pause();
      renderRun();
    }
  } else {
    renderTrack();
    recalculate();
  }
}

for (const event of ['pointerup', 'pointercancel', 'lostpointercapture']) {
  map.addEventListener(event, finishDrag);
}

pointsLayer.addEventListener('keydown', event => {
  const directions = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowDown: [0, -1], ArrowUp: [0, 1] };
  const direction = directions[event.key];
  const point = event.target.closest('[data-point]');
  if (!direction || !point || mode !== 'edit') return;
  event.preventDefault();
  const index = Number(point.dataset.point);
  const [x, y] = draftAnchors[index];
  const step = event.shiftKey ? 0.05 : 0.01;
  const anchors = reshape(draftAnchors, index, [x + step * direction[0], y + step * direction[1]]);
  const changed = anchors && smoothPath(anchors);
  if (!changed) return;
  previewPath(changed, anchors);
  clearTimeout(keyboardSolve);
  keyboardSolve = setTimeout(recalculate, 180);
});

map.addEventListener('wheel', event => {
  if (!camera || drag) return;
  event.preventDefault();
  const anchor = coordinates(event, map.getScreenCTM().inverse());
  zoom(event.deltaY < 0 ? 0.85 : 1.18, anchor);
}, { passive: false });

editMode.addEventListener('click', () => {
  syntheticCamera.close();
  setMode('edit');
});
panMode.addEventListener('click', () => {
  syntheticCamera.close();
  setMode('pan');
});
zoomIn.addEventListener('click', () => zoom(0.8));
zoomOut.addEventListener('click', () => zoom(1.25));
resetView.addEventListener('click', () => {
  if (drag) return;
  camera = baseCamera();
  renderCamera();
});
resetTrack.addEventListener('click', () => {
  if (!course || drag || draftPath === initialPath) return;
  previewPath(initialPath, initialAnchors);
  if (run?.path === initialPath) installRun(initialPath, run.result);
  else recalculate();
});
retry.addEventListener('click', () => course ? recalculate() : load());
timeline.addEventListener('input', () => {
  if (run?.path !== draftPath) return;
  elapsed = Number(timeline.value);
  pause();
  renderRun();
});
playback.addEventListener('click', () => playing ? pause() : play());
replay.addEventListener('click', () => play(true));
new ResizeObserver(renderCamera).observe(map);

const syntheticCamera = cameraPanel({
  selection: () => {
    if (!run || run.path !== draftPath) return null;
    const { pose, index, frame } = playbackFrame(run.result);
    const captured = run.captures?.[index];
    return {
      course: { ...course, path: draftPath },
      anchorPath: initialPath,
      path: draftPath,
      pose,
      poseAge: frame.estimated_pose && captured !== undefined ? Math.round(elapsed - captured) : undefined,
      at_ms: elapsed,
      trial: run.trial,
      playing,
      detectionPeriod: run.result.detection_period_ms,
    };
  },
  pause,
  install: (path, result, trial) => {
    if (draftPath === path) installRun(path, result, trial);
  },
  showFastLap: () => {
    if (fastRun?.path === draftPath) installRun(fastRun.path, fastRun.result);
  },
  displayCamera: visible => {
    map.parentElement.classList.toggle('camera-view', visible);
    byId('map-title').textContent = visible ? 'Track through camera' : 'Track map';
    if (visible) {
      editMode.setAttribute('aria-pressed', 'false');
      panMode.setAttribute('aria-pressed', 'false');
      byId('map-hint').textContent = 'Scrub the timeline to choose a starting pose. Adjust the camera below.';
    } else {
      setMode(mode);
    }
  },
});

async function load() {
  status('Loading', 'Preparing the first lap.', 'busy');
  retry.hidden = true;
  try {
    const response = await fetch('/api/demo');
    if (!response.ok) throw new Error('The simulator returned HTTP ' + response.status + '.');
    const data = await response.json();
    course = data.course;
    floor = data.floor;
    initialPath = course.path;
    draftPath = initialPath;
    if (course.anchors?.length < 3 || course.anchors?.length > 64) course.anchors = undefined;
    initialAnchors = course.anchors ?? initialPath;
    draftAnchors = initialAnchors;
    buildFloor();
    buildPoints();
    buildKart();
    svg('circle', { class: 'detection-dot' }, byId('detections'));
    camera = baseCamera();
    renderCamera();
    installRun(draftPath, data.result);
    syntheticCamera.loaded();
    for (const button of [editMode, panMode, zoomIn, zoomOut, resetView]) button.disabled = false;
  } catch (error) {
    course = undefined;
    status('Could not load', error.message, 'error');
    retry.hidden = false;
  }
}
load();

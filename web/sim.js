import { videoLab } from './video-lab.js';
import { installChart, updateChart } from './sim-chart.js';
import { sampleLoop } from './sim-track.js';

const byId = id => document.getElementById(id);
const map = byId('map');
const pointsLayer = byId('track-points');
const timeline = byId('timeline');
const playback = byId('playback-toggle');
const replay = byId('replay');
const resetTrack = byId('track-reset');
const retry = byId('recalculate');
const restartLap = byId('restart-lap');
const limitsPanel = byId('planner-limits');
const resetLimits = byId('reset-limits');
const limitFields = [
  { key: 'speed_mps', name: 'speed-limit', decimals: 2, unit: 'm/s' },
  { key: 'corner_accel_g', name: 'cornering-limit', decimals: 3, unit: 'g' },
].map(field => ({
  ...field,
  input: byId(field.name),
  reading: byId(field.name + '-value'),
  rangeLabel: byId(field.name + '-range'),
}));
const coverage = byId('camera-coverage');
const svgNamespace = 'http://www.w3.org/2000/svg';
const forwardAccelTimeConstantMs = 250;

let initialPath;
let initialAnchors;
let course;
let draftPath;
let draftAnchors;
let draftLimits = {};
let floor;
let footprint;
let referenceResult;
let run;
let worker;
let workerReady = false;
let fallback = false;
let fallbackBusy = false;
let job;
let nextJobId = 0;
let retryStart = null;
let floorTags = new Map();
let shownCapture;
let drag;
let controls = [];
let frontTires = [];
let playing = false;
let elapsed = 0;
let playbackStart;
let animationId;
let scene;
const tilt = Math.PI / 9;

async function loadScene() {
  function fallbackMap() {
    scene = undefined;
    map.classList.remove('in-scene');
    map.parentNode.querySelector('canvas:not(#media-map)')?.remove();
    byId('map-model').textContent = 'SVG map';
  }
  try {
    const { createScene } = await import('/sim-3d.js');
    scene = await createScene(map, floor, tilt, fallbackMap);
    if (run) {
      const { pose, index, finished } = playbackFrame(run.result);
      scene.move(run.result, pose, index + Number(finished));
    }
    map.classList.add('in-scene');
    byId('map-model').textContent = 'V5 kart · 3D';
  } catch (error) {
    fallbackMap();
    console.warn('Using SVG map', error);
  }
}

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
  const badge = byId('status');
  const detail = byId('run-message');
  if (badge.textContent !== label) badge.textContent = label;
  if (badge.dataset.kind !== kind) badge.dataset.kind = kind;
  if (detail.textContent !== message) detail.textContent = message;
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

function fitMap() {
  if (!initialPath) return;
  const { width, height } = map.getBoundingClientRect();
  if (!width || !height) return;
  const floorPoints = Object.values(floor?.tags ?? {}).map(({ x, y }) => [x, y]);
  // Keep the track large enough to edit. Include the near camera edge and let
  // the distant part of its footprint extend beyond the viewport.
  const points = [...initialPath, ...floorPoints, ...(footprint?.slice(2) ?? [])];
  const xs = points.map(point => point[0]);
  const ys = points.map(point => -point[1]);
  const centerX = (Math.min(...xs) + Math.max(...xs)) / 2;
  const centerY = (Math.min(...ys) + Math.max(...ys)) / 2;
  const metresPerPixel = Math.max(
    (Math.max(...xs) - Math.min(...xs) + 0.45) / width,
    (Math.max(...ys) - Math.min(...ys) + 0.45) / height,
  );
  const spanX = width * metresPerPixel;
  // The orthographic tilt compresses only the north/south axis. The SVG
  // screen CTM is thus also the inverse projection for floor hit testing.
  const spanY = height * metresPerPixel / Math.cos(tilt);
  const x = centerX - spanX / 2;
  const y = centerY - spanY / 2;
  map.setAttribute('viewBox', [x, y, spanX, spanY].join(' '));
  setAttributes(byId('map-grid'), { x, y, width: spanX, height: spanY });
  byId('map-axes').setAttribute('d', 'M ' + x + ' 0 H ' + (x + spanX) + ' M 0 ' + y + ' V ' + (y + spanY));

  scene?.resize();
  const scaleDistance = niceScale(68 * metresPerPixel);
  byId('scale-label').textContent = Number(scaleDistance.toPrecision(2)) + ' m';
  byId('scale-bar').style.width = (scaleDistance / metresPerPixel) + 'px';
  const hitRadius = matchMedia('(pointer: coarse)').matches ? 17 : 12;
  for (const control of controls) {
    control.hit.setAttribute('r', hitRadius * metresPerPixel);
    control.dot.setAttribute('r', 4.5 * metresPerPixel);
  }
  byId('detections').firstElementChild?.setAttribute('r', 3.3 * metresPerPixel);
}

function niceScale(distanceInView) {
  const unit = 10 ** Math.floor(Math.log10(distanceInView));
  const steps = distanceInView / unit;
  return (steps >= 5 ? 5 : steps >= 2 ? 2 : 1) * unit;
}

function coordinates(event, inverse) {
  return new DOMPoint(event.clientX, event.clientY).matrixTransform(inverse);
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
}

function renderTrack() {
  const activePath = job?.video ? draftPath : run?.path ?? initialPath;
  const outline = pathData(activePath) + ' Z';
  const draft = pathData(draftPath) + ' Z';
  for (const layer of ['track-edge', 'track-curb', 'track-lane', 'track-center']) {
    byId(layer).setAttribute('d', outline);
  }
  byId('track-hit').setAttribute('d', draft);
  for (const layer of ['track-edge', 'track-curb']) {
    byId(layer).setAttribute('stroke-width', course.lane_width + 0.066);
  }
  byId('track-lane').setAttribute('stroke-width', course.lane_width);
  byId('track-hit').setAttribute('stroke-width', course.lane_width);

  const [start, next] = activePath;
  const direction = Math.atan2(next[1] - start[1], next[0] - start[0]);
  setAttributes(byId('start-line'), { transform: poseTransform({ x: start[0], y: start[1], yaw: direction }) });
  setAttributes(byId('start-line').firstElementChild, {
    x: -0.015, y: -course.lane_width / 2, width: 0.03, height: course.lane_width,
  });
  controls.forEach(({ group }, index) => {
    const [x, y] = draftAnchors[index];
    group.setAttribute('transform', 'translate(' + x + ' ' + -y + ')');
  });

  byId('ghost-track').setAttribute('visibility', activePath === draftPath ? 'hidden' : 'visible');
  setAttributes(byId('ghost-lane'), { d: draft, 'stroke-width': course.lane_width });
  byId('ghost-center').setAttribute('d', draft);
  byId('trajectory').setAttribute('visibility', run ? 'visible' : 'hidden');
  resetTrack.disabled = draftPath === initialPath;
  scene?.paint();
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
  floorTags = new Map();
  if (!floor) return;
  for (const [id, pose] of Object.entries(floor.tags)) {
    const tag = svg('g', {
      transform: poseTransform(pose) + ' scale(' + floor.tag_size / 8 + ')',
      'data-tag': id,
    }, root);
    floorTags.set(Number(id), tag);
    svg('title', {}, tag).textContent = 'Floor AprilTag ' + id;
    svg('rect', { x: -5, y: -5, width: 10, height: 10, fill: '#fffef9', class: 'floor-tag-border' }, tag);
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

function prepareRun({ path, limits }, result, trial) {
  const poses = result.commands.map(frame => [frame.actual_pose.x, frame.actual_pose.y]);
  poses.push([result.final_pose.x, result.final_pose.y]);
  const sampleInterval = Math.ceil(poses.length / 1600);
  const trailPoints = poses
    .filter((_, index) => index % sampleInterval === 0)
    .map(([x, y]) => x + ' ' + -y);
  const last = poses.at(-1);
  const trail = 'M ' + trailPoints.join(' L ') + ' L ' + last[0] + ' ' + -last[1];

  let latestDetection;
  const detections = result.commands.map(frame => {
    if (frame.detection_pose) latestDetection = frame.detection_pose;
    return latestDetection;
  });

  // Filter in lap time so seeking and playback show the same reading.
  const weight = 1 - Math.exp(-result.step_ms / forwardAccelTimeConstantMs);
  let filteredAccel;
  const smoothAccel = sample => {
    const raw = sample?.longitudinal_accel_g;
    filteredAccel = Number.isFinite(filteredAccel) && Number.isFinite(raw)
      ? filteredAccel + weight * (raw - filteredAccel)
      : raw;
    return filteredAccel;
  };
  const forwardAccel = result.commands.map(smoothAccel);
  forwardAccel.push(smoothAccel(result.final_state));
  return { path, limits, result, trial, detections, forwardAccel, pathLength: perimeter(path), trail, trailPoints, sampleInterval };
}

function formatReading(value, decimals, units) {
  return Number.isFinite(value) ? value.toFixed(decimals) + units : '—';
}

function renderMotion(result, frame, next, fraction, finished, forward) {
  const values = field => {
    const current = finished ? result.final_state?.[field] : frame?.[field];
    const end = next?.[field] ?? result.final_state?.[field];
    return !finished && Number.isFinite(current) && Number.isFinite(end)
      ? current + (end - current) * fraction
      : current;
  };
  const degrees = 180 / Math.PI;
  const speed = values('actual_speed_mps');
  const steering = values('actual_steering_rad') * degrees;
  byId('actual-speed').textContent = formatReading(speed, 2, ' m/s');
  byId('actual-steering').textContent = formatReading(steering, 1, '°');
  byId('speed').textContent = formatReading(finished ? undefined : frame.command.speed, 2, ' m/s');
  byId('steering').textContent = formatReading(finished ? undefined : frame.command.steering * degrees, 1, '°');
  byId('left-pwm').textContent = formatReading(values('left_pwm') * 100, 1, '%');
  byId('right-pwm').textContent = formatReading(values('right_pwm') * 100, 1, '%');
  byId('left-current').textContent = formatReading(values('left_current_a'), 2, ' A');
  byId('right-current').textContent = formatReading(values('right_current_a'), 2, ' A');
  byId('requested-pwm').textContent = formatReading(finished ? undefined : frame.requested_pwm * 100, 1, '%');
  byId('forward-accel').textContent = formatReading(forward, 3, ' g');
  const gravity = result.physics?.vehicle?.gravity ?? 9.81;
  byId('forward-accel').title = formatReading(forward * gravity, 2, ' m/s²');
  setMeter(byId('forward-accel-meter'), 0.5 + forward);
  const lateral = Math.abs(values('lateral_accel_g'));
  byId('lateral-accel').textContent = formatReading(lateral, 3, ' g');
  const warning = result.physics?.simulation?.lateral_acceleration_warning_g ?? 0.4;
  byId('lateral-reading').dataset.warn = lateral > warning;
  const speedLimit = run.limits.speed_mps ?? course.rig.speed;
  const corneringLimit = run.limits.corner_accel_g ?? course.rig.corner_accel_mps2 / gravity;
  setMeter(byId('speed-meter'), Math.abs(speed) / speedLimit);
  setMeter(byId('steering-meter'), 0.5 + 0.5 * steering / (course.rig.max_steer * degrees));
  setMeter(byId('lateral-meter'), lateral / corneringLimit);

  const angle = Number.isFinite(steering) ? -steering : 0;
  for (const tire of frontTires) {
    tire.node.setAttribute('transform', 'rotate(' + angle + ' ' + tire.x + ' ' + tire.y + ')');
  }
}

function setMeter(element, ratio) {
  const percent = Math.max(0, Math.min(100, ratio * 100)) || 0;
  element.style.setProperty('--reading', percent.toFixed(2) + '%');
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
  const { result, trial, detections, forwardAccel, pathLength, trail, sampleInterval, trailPoints } = run;
  const { pose, finished, index, frame, next, fraction, mix } = playbackFrame(result);
  const { x, y } = pose;
  byId('kart').setAttribute('transform', poseTransform(pose));
  scene?.move(result, pose, index + Number(finished));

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
  const detection = trial && !frame.estimated_pose ? undefined : detections[index];
  const dot = byId('detections').firstElementChild;
  dot.setAttribute('visibility', detection ? 'visible' : 'hidden');
  if (detection) setAttributes(dot, { cx: detection.x, cy: -detection.y });

  updateChart(elapsed);
  timeline.value = Math.round(elapsed);
  setMeter(timeline, elapsed / result.elapsed_ms);
  setMeter(byId('trace-cursor'), elapsed / result.elapsed_ms);
  byId('elapsed').textContent = (elapsed / 1000).toFixed(1);
  timeline.setAttribute('aria-valuetext', (elapsed / 1000).toFixed(1) + ' seconds');
  const laps = finished
    ? result.metrics.completed_laps
    : mix(frame.course_progress_m / pathLength, next ? next.course_progress_m / pathLength : result.metrics.completed_laps);
  byId('lap-progress').textContent = Math.min(100, Math.max(0, laps * 100)).toFixed(0) + '%';
  setMeter(byId('progress-meter'), laps);
  const forward = mix(forwardAccel[index], forwardAccel[index + 1]);
  renderMotion(result, frame, next, fraction, finished, forward);
  const capture = trial?.frames[Math.min(trial.frames.length - 1, Math.floor(elapsed / result.detection_period_ms))];
  if (trial?.video) video.display(elapsed);
  if (capture !== shownCapture) {
    showCoverage(capture);
    shownCapture = capture;
  }
}

function showCoverage(capture) {
  const ids = new Set(capture?.tags.map(tag => tag.id));
  if (capture?.sample) {
    const corners = capture.sample.footprint;
    byId('camera-footprint').setAttribute('d',corners ? pathData(corners)+' Z' : '');
  }
  let visible = 0;
  let changed = false;
  for (const [id, tag] of floorTags) {
    const seen = ids.has(id);
    if (tag.dataset.visible !== String(seen)) changed = true;
    tag.dataset.visible = String(seen);
    visible += Number(seen);
  }
  if (changed && !job?.video) scene?.paint();
  coverage.textContent = capture
    ? visible + ' floor tags · ' + (ids.size - visible) + ' kart tags'
    : fallback ? 'Fast preview · camera model unavailable' : 'Waiting for camera observations';
}

function matchesDraft() {
  return run && !video.external() && (run.trial?.video?.source ?? "fast") === video.mode() && run.path === draftPath &&
    limitFields.every(({ key }) => run.limits[key] === draftLimits[key]);
}

function renderPlaybackControls() {
  const ready = Boolean(course && !drag && !job);
  const needsRun = Boolean(course && !matchesDraft());
  const valid = ready && !needsRun;
  timeline.disabled = !valid;
  replay.disabled = !valid;
  playback.disabled = !ready;
  restartLap.disabled = !valid;
  restartLap.hidden = needsRun;
  resetLimits.disabled = Object.keys(draftLimits).length === 0;
  playback.dataset.playing = playing;
  byId('play-label').textContent = playing ? 'Pause' : needsRun ? 'Run track'
    : valid && elapsed >= run.result.elapsed_ms ? 'Replay lap' : 'Play';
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
    status('Tracking lost', trackingMessage(), 'error');
  } else if (result.status === 'stalled') {
    status('Kart stopped', 'Reshape the track to give the kart a wider turn.', 'error');
  } else {
    status('Time limit', 'The kart ran out of simulation time before finishing the lap.', 'error');
  }
}

function trackingMessage() {
  const at = (run.trial.tracking_stop.requested_at_ms / 1000).toFixed(2);
  return 'Tracking expired at ' + at + ' s. Keep the track within camera coverage.';
}

function pause() {
  stopPlayback();
  if (!matchesDraft()) return;
  if (elapsed >= run.result.elapsed_ms) indicateEnd();
  else if (elapsed >= run.trial?.tracking_stop?.requested_at_ms) {
    status('Tracking lost', trackingMessage(), 'error');
  } else status('Paused', 'Resume or scrub through the run.', 'paused');
}

function tick(timestamp) {
  if (!playing) return;
  if (playbackStart === undefined) playbackStart = timestamp - elapsed;
  elapsed = Math.min(timestamp - playbackStart, run.result.elapsed_ms);
  const stop = run.trial?.tracking_stop?.requested_at_ms;
  if (elapsed >= stop && byId('status').dataset.kind !== 'error') {
    status('Stopping', trackingMessage(), 'error');
  }
  renderRun();
  if (elapsed >= run.result.elapsed_ms) {
    if (run.result.status !== 'completed') {
      stopPlayback();
      indicateEnd();
      return;
    }
    // Loop a completed lap: replay the same computed trace from the start.
    elapsed = 0;
    playbackStart = timestamp;
    status('Playing', 'Lap complete in ' + (run.result.elapsed_ms / 1000).toFixed(2) + ' s. Looping.');
  }
  animationId = requestAnimationFrame(tick);
}

function play(fromStart = false) {
  if (!matchesDraft()) return;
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
  byId('lap-duration').textContent = (result.status === 'completed' ? 'Lap' : 'Run') +
    ' time · ' + (result.elapsed_ms / 1000).toFixed(2) + ' s';
  byId('timeline-end').textContent = (result.elapsed_ms / 1000).toFixed(1) + ' s';
  byId('cross-track').textContent = (result.metrics.cross_track_rmse_m * 1000).toFixed(1) + ' mm';
  byId('command-count').textContent = result.metrics.command_count.toLocaleString();
  installChart(run);
  const marker = byId('tracking-stop');
  const stop = run.trial?.tracking_stop;
  marker.hidden = byId('stop-legend').hidden = !stop;
  if (stop) marker.style.left = (stop.requested_at_ms / result.elapsed_ms * 100) + '%';
}

async function logRun(request, result, trial) {
  // Native recalculations are logged directly in the HTTPS server.
  if (!trial && result !== referenceResult) return;
  const projected = trial && {
    path: request.path, anchors: request.anchors, planner_limits: request.limits, result,
    camera: { video: trial.video, frames:trial.frames.map(({at_ms,tags,pose,sample,motion,errors,dropped,processing_ms}) =>
      ({at_ms,tags,pose,view:sample?.view,motion,errors,dropped,processing_ms})), delay_ms: trial.delay_ms, tracking_stop_ms: trial.tracking_stop?.requested_at_ms },
  };
  const body = JSON.stringify({ run_id: crypto.randomUUID(), projected });
  const send = () => fetch('/api/runs', {
    method: 'POST', headers: { 'content-type': 'application/json' }, body,
  });
  const response = await send().catch(send);
  if (!response.ok) throw new Error('HTTP ' + response.status + ' ' + await response.text());
}

function installRun(request, result, trial) {
  if (!result.commands?.length || !Number.isFinite(result.step_ms) || result.step_ms <= 0 ||
      !Number.isFinite(result.elapsed_ms) || result.elapsed_ms <= 0) {
    throw new Error('The server returned an empty lap.');
  }

  run = prepareRun(request, result, trial);
  shownCapture = undefined;
  showCoverage(undefined);
  coverage.dataset.source = trial?.video?.source ?? (trial ? 'projected' : 'fallback');
  if (trial) coverage.dataset.computeMs = String(Math.round(trial.wall_ms));
  elapsed = 0;
  retry.hidden = true;
  renderRunMetadata();
  byId('planned-trail').setAttribute('d', run.trail);
  renderTrack();
  if (drag) {
    pause();
    renderRun();
  } else play(true);
  logRun(request, result, trial).catch(error => console.warn('Run log unavailable', error));
}

function previewPath(path, anchors) {
  draftPath = path;
  draftAnchors = anchors;
  renderTrack();
  previewEdits();
}

function initializeLimits(options) {
  for (const field of limitFields) {
    const { input, rangeLabel, decimals } = field;
    const { min, max, default: value } = options[field.key];
    const rounded = Number(value.toFixed(decimals));
    field.defaultValue = rounded >= min && rounded <= max ? rounded : value;
    input.min = min;
    input.max = max;
    input.step = [min, max, field.defaultValue].every(n => Number(n.toFixed(decimals)) === n)
      ? String(10 ** -decimals) : 'any';
    input.value = field.defaultValue;
    rangeLabel.firstElementChild.textContent = formatLimit(min, field);
    rangeLabel.lastElementChild.textContent = formatLimit(max, field);
    renderLimit(field);
  }
  draftLimits = {};
  limitsPanel.disabled = false;
}

function formatLimit(value, { input, decimals }) {
  return value.toFixed(input.step === 'any' ? decimals + 2 : decimals);
}

function renderLimit(field) {
  const { input, reading, unit } = field;
  const value = input.valueAsNumber;
  const text = formatLimit(value, field) + ' ' + unit;
  reading.textContent = text;
  input.setAttribute('aria-valuetext', text);
  setMeter(input, (value - Number(input.min)) / (Number(input.max) - Number(input.min)));
  return value;
}

function previewLimits() {
  const limits = {};
  for (const field of limitFields) {
    const value = renderLimit(field);
    if (value !== field.defaultValue) limits[field.key] = value;
  }
  draftLimits = limits;
  previewEdits();
}

function previewEdits() {
  cancelJob();
  retry.hidden = true;
  if (matchesDraft()) {
    pause();
    return;
  }
  stopPlayback();
  status((run?.path ?? initialPath) === draftPath ? 'Draft settings' : 'Draft track', 'Choose Run track above the map.', 'draft');
}

function cancelJob() {
  if (job?.video) {
    video.cancel();
    limitsPanel.disabled=false;
    run=undefined;
    renderTrack();
  }
  else if (job?.sent && workerReady) worker.postMessage({ kind: 'cancel', id: job.id });
  job = undefined;
}

function recalculate(start = null) {
  if (drag) return;
  cancelJob();
  job = { id: ++nextJobId, path: draftPath, anchors: course.anchors && draftAnchors, limits: draftLimits, start };
  stopPlayback();
  retry.hidden = true;
  status('Calculating', start ? 'Starting from the selected pose.' : 'Finding commands for one lap.', 'busy');
  if (video.synthetic()) {
    job.video=true;
    job.started=performance.now();
    renderTrack();
    limitsPanel.disabled = resetLimits.disabled = resetTrack.disabled = true;
    byId('trajectory').setAttribute('visibility','visible');
    video.start(job,setupFor(job),start);
    return;
  }
  if (!worker && !fallback) startWorker();
  sendJob();
}

function finishJob(request, result, trial) {
  if (job !== request) return;
  job = undefined;
  limitsPanel.disabled=false;
  try {
    installRun(request, result, trial);
  } catch (error) {
    showError(error.message, request.start);
  }
}

function showError(message, start) {
  limitsPanel.disabled=false;
  if(job?.video) run=undefined;
  job = undefined;
  retryStart = start;
  status('Calculation failed', message, 'error');
  renderPlaybackControls();
  retry.hidden = false;
}

function startWorker() {
  const started = performance.now();
  const useFallback = () => {
    worker?.terminate();
    worker = undefined;
    workerReady = false;
    fallback = true;
    sendJob();
  };
  try {
    worker = new Worker('/sim-camera-worker.js', { type: 'module' });
  } catch {
    useFallback();
    return;
  }
  worker.onerror = useFallback;
  worker.onmessage = ({ data }) => {
    if (data.kind === 'ready') {
      workerReady = true;
      coverage.dataset.startupMs = String(Math.round(performance.now() - started));
      sendJob();
    } else if (job?.id === data.id) {
      if (data.kind === 'result') finishJob(job, data.result, data);
      else if (data.kind === 'error') showError(data.message, job.start);
    }
  };
}

function setupFor({path,limits}) {
  return {course:{...course,path},planner_limits:limits,anchor_path:initialPath,
    seed:referenceResult.initial_detection,skip_clearance:true};
}

function sendJob() {
  if (!job || job.video) return;
  if (fallback) {
    if (!fallbackBusy) calculateFallback(job);
  } else if (workerReady && !job.sent) {
    const { id, path, limits, start: pose } = job;
    job.sent = true;
    worker.postMessage({
      kind: 'run', id, pose,
      setup:setupFor({path,limits}),
    });
  }
}

async function calculateFallback(request) {
  fallbackBusy = true;
  const { path, limits, start } = request;
  try {
    if (path === initialPath && !start && Object.keys(limits).length === 0) {
      finishJob(request, referenceResult);
      return;
    }
    const response = await fetch('/api/simulate', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ path, anchors: request.anchors, lane_width: course.lane_width, start, planner_limits: limits }),
    });
    if (!response.ok) throw new Error((await response.text()) || 'The lap could not be calculated.');
    finishJob(request, await response.json());
  } catch (error) {
    if (job === request) showError(error.message, request.start);
  } finally {
    fallbackBusy = false;
    sendJob();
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

function dragTarget(target) {
  return target.closest('[data-point], #track-hit');
}

map.addEventListener('touchstart', event => {
  // Mobile browsers can begin scrolling through an SVG hit area even when
  // pointer capture is active. Reserve touch gestures on the track for edits.
  if (course && dragTarget(event.target) && event.cancelable) event.preventDefault();
}, { passive: false });

map.addEventListener('pointerdown', event => {
  if (!course || drag || event.button !== 0) return;
  const target = dragTarget(event.target);
  if (!target) return;
  const onPoint = target.hasAttribute('data-point');
  const inverse = map.getScreenCTM().inverse();
  const point = coordinates(event, inverse);
  const kind = onPoint ? 'point' : 'track';
  const index = onPoint ? nearestPoint(point) : undefined;
  if (index !== undefined) controls[index].group.classList.add('active-point');
  drag = {
    kind, index, inverse, point, path: draftPath, anchors: draftAnchors,
    previewed: false, pointerId: event.pointerId,
  };
  map.setPointerCapture(event.pointerId);
  map.classList.add('is-dragging');
  pause();
  event.preventDefault();
});

map.addEventListener('pointermove', event => {
  if (!drag || drag.pointerId !== event.pointerId) return;
  const point = coordinates(event, drag.inverse);
  const dx = point.x - drag.point.x;
  const dy = point.y - drag.point.y;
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
  if (cancelled && edit.previewed) previewPath(edit.path, edit.anchors);
  renderPlaybackControls();
}

for (const event of ['pointerup', 'pointercancel', 'lostpointercapture']) {
  map.addEventListener(event, finishDrag);
}

pointsLayer.addEventListener('keydown', event => {
  const directions = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowDown: [0, -1], ArrowUp: [0, 1] };
  const direction = directions[event.key];
  const point = event.target.closest('[data-point]');
  if (!direction || !point || drag) return;
  event.preventDefault();
  const index = Number(point.dataset.point);
  const [x, y] = draftAnchors[index];
  const step = event.shiftKey ? 0.05 : 0.01;
  const anchors = reshape(draftAnchors, index, [x + step * direction[0], y + step * direction[1]]);
  const changed = anchors && smoothPath(anchors);
  if (!changed) return;
  previewPath(changed, anchors);
});

resetTrack.addEventListener('click', () => {
  if (!course || drag || draftPath === initialPath) return;
  previewPath(initialPath, initialAnchors);
});
retry.addEventListener('click', () => course ? recalculate(retryStart) : load());
for (const { input } of limitFields) input.addEventListener('input', previewLimits);
resetLimits.addEventListener('click', () => {
  for (const { input, defaultValue } of limitFields) input.value = defaultValue;
  previewLimits();
});
const trace = document.querySelector('.speed-trace');
function seekTrace(event) {
  if (timeline.disabled) return;
  const bounds = trace.getBoundingClientRect();
  timeline.value = (event.clientX - bounds.left) / bounds.width * timeline.max;
  timeline.dispatchEvent(new Event('input'));
}
trace.addEventListener('pointerdown', event => {
  if (event.button !== 0 || timeline.disabled) return;
  trace.setPointerCapture(event.pointerId);
  seekTrace(event);
});
trace.addEventListener('pointermove', event => {
  if (trace.hasPointerCapture(event.pointerId)) seekTrace(event);
});
timeline.addEventListener('input', () => {
  if (!matchesDraft()) return;
  elapsed = Number(timeline.value);
  pause();
  renderRun();
});
playback.addEventListener('click', () => {
  if (!course || drag || job) return;
  if (!matchesDraft()) recalculate();
  else if (playing) pause();
  else play();
});
replay.addEventListener('click', () => play(true));
restartLap.addEventListener('click', () => {
  if (matchesDraft() && !job) recalculate(playbackFrame(run.result).pose);
});
new ResizeObserver(fitMap).observe(map);

const video = videoLab({
  run:recalculate, finish:finishJob, fail:showError,
  reference:()=>({course,seed:referenceResult.initial_detection}),
  change(external, saved) {
    cancelJob();
    stopPlayback();
    byId('camera-footprint').setAttribute('d',footprint ? pathData(footprint)+' Z' : '');
    byId('map-title').lastChild.textContent = external ? 'Observed course' : 'Track editor';
    if (external) {
      status('Video · mock only');
      return;
    }
    if (saved) {
      draftPath=saved.path;
      draftAnchors=saved.anchors ?? draftPath;
      buildPoints();
      for (const {key,input} of limitFields) input.value=saved.limits[key] ?? input.defaultValue;
      previewLimits();
    }
    renderTrack();
    fitMap();
    recalculate(saved?.start ?? null);
  },
  stop() {
    cancelJob();
    run=undefined;
    stopPlayback();
    renderTrack();
    status('Stopped','Run the video to start again.','paused');
  },
  preview(f) {
    status('Video trial', 'Reading simulated camera pixels.', 'busy');
    byId('kart').setAttribute('transform',poseTransform(f.sample.truth));
    const dot=byId('detections').firstElementChild;
    dot.setAttribute('visibility', f.pose ? 'visible':'hidden');
    if (f.pose) setAttributes(dot,{cx:f.pose.x,cy:-f.pose.y});
    showCoverage(f);
  },
  seek(ms) {
    if (!matchesDraft() || job) return;
    elapsed=Math.min(ms,run.result.elapsed_ms);
    pause();
    renderRun();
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
    byId('video-source').disabled=false;
    floor = data.floor;
    footprint = data.camera_footprint;
    referenceResult = data.result;
    const physics = data.result.physics;
    byId('plant-profile').textContent = data.physics_profile + ' physics · ' +
      Math.round(physics.vehicle.wheelbase_m * 1000) + ' mm wheelbase · ±' +
      (physics.steering.max_angle_rad * 180 / Math.PI).toFixed(0) + '°';
    initialPath = course.path;
    draftPath = initialPath;
    initializeLimits(data.planner_limit_options);
    if (course.anchors?.length < 3 || course.anchors?.length > 64) course.anchors = undefined;
    initialAnchors = course.anchors ?? initialPath;
    draftAnchors = initialAnchors;
    buildFloor();
    buildPoints();
    buildKart();
    svg('circle', { class: 'detection-dot' }, byId('detections'));
    if (footprint) byId('camera-footprint').setAttribute('d', pathData(footprint) + ' Z');
    fitMap();
    renderTrack();
    recalculate();
    loadScene();
  } catch (error) {
    course = undefined;
    limitsPanel.disabled = true;
    status('Could not load', error.message, 'error');
    retry.hidden = false;
  }
}
load();

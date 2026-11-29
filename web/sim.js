const svg = document.querySelector('#map');
const scene = document.querySelector('#scene');
const timeline = document.querySelector('#timeline');
const recalculateButton = document.querySelector('#recalculate');
const statusNode = document.querySelector('#status');
const NS = 'http://www.w3.org/2000/svg';

let course;
let result;
let view;
let drag = null;

function setStatus(message, kind = '') {
  statusNode.textContent = message;
  statusNode.dataset.kind = kind;
}

function svgElement(tag, attributes = {}, parent = scene) {
  const node = document.createElementNS(NS, tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  parent.append(node);
  return node;
}

function setViewBox() {
  svg.setAttribute('viewBox', `${view.x} ${view.y} ${view.width} ${view.height}`);
}

function fitCourse() {
  const xs = course.path.map(point => point[0]);
  const ys = course.path.map(point => -point[1]);
  const xsAll = xs.concat(result.commands.map(frame => frame.actual_pose.x));
  const ysAll = ys.concat(result.commands.map(frame => -frame.actual_pose.y));
  const pad = Math.max(Math.max(...xsAll) - Math.min(...xsAll), Math.max(...ysAll) - Math.min(...ysAll)) * 0.13;
  let width = Math.max(1, Math.max(...xsAll) - Math.min(...xsAll) + pad * 2);
  let height = Math.max(1, Math.max(...ysAll) - Math.min(...ysAll) + pad * 2);
  const aspect = 1.5;
  if (width / height > aspect) height = width / aspect;
  else width = height * aspect;
  const midX = (Math.min(...xsAll) + Math.max(...xsAll)) / 2;
  const midY = (Math.min(...ysAll) + Math.max(...ysAll)) / 2;
  view = { x: midX - width / 2, y: midY - height / 2, width, height };
  setViewBox();
}

function pathData(points, close = false) {
  if (!points.length) return '';
  return `M ${points.map(([x, y]) => `${x} ${-y}`).join(' L ')}${close ? ' Z' : ''}`;
}

function worldFromEvent(event) {
  const point = svg.createSVGPoint();
  point.x = event.clientX;
  point.y = event.clientY;
  const mapPoint = point.matrixTransform(svg.getScreenCTM().inverse());
  return { x: mapPoint.x, y: -mapPoint.y };
}

function drawGrid() {
  const spacing = 1;
  const firstX = Math.ceil(view.x / spacing) * spacing;
  const lastX = view.x + view.width;
  const firstY = Math.ceil(-view.y / spacing) * spacing;
  const lastY = -(view.y + view.height);
  const grid = svgElement('g', { class: 'map-grid' });
  for (let x = firstX; x <= lastX; x += spacing) {
    svgElement('line', { x1: x, y1: view.y, x2: x, y2: view.y + view.height }, grid);
  }
  for (let y = firstY; y >= lastY; y -= spacing) {
    svgElement('line', { x1: view.x, y1: -y, x2: view.x + view.width, y2: -y }, grid);
  }
}

function drawBaseMap() {
  scene.replaceChildren();
  drawGrid();

  svgElement('path', {
    d: pathData(course.path, true),
    class: 'track-lane',
    'stroke-width': Math.max(course.lane_width, 0.08),
  });
  svgElement('path', { d: pathData(course.path, true), class: 'track-center' });

  const allPoses = result.commands.map(frame => [frame.actual_pose.x, frame.actual_pose.y]);
  svgElement('polyline', {
    points: allPoses.map(([x, y]) => `${x},${-y}`).join(' '),
    class: 'full-trail',
  });

  const markerRadius = Math.max(view.width * 0.008, 0.045);
  const labelSize = Math.max(view.width * 0.012, 0.065);
  course.path.forEach(([x, y], index) => {
    const group = svgElement('g', { 'data-index': index });
    svgElement('circle', {
      cx: x,
      cy: -y,
      r: markerRadius,
      class: 'path-point',
      'data-index': index,
    }, group);
    const label = svgElement('text', {
      x,
      y: -y,
      class: 'point-label',
      'font-size': labelSize,
      'data-index': index,
    }, group);
    label.textContent = String(index + 1);
  });

  svgElement('polyline', { id: 'driven-trail', class: 'driven-trail' });
  svgElement('g', { id: 'detections' });
  const kart = svgElement('g', { id: 'kart' });
  svgElement('ellipse', {
    cx: 0,
    cy: 0,
    rx: course.rig.wheelbase * 0.62,
    ry: course.rig.kart_width * 0.65,
    class: 'kart-shadow',
  }, kart);
  const halfWidth = course.rig.kart_width / 2;
  const back = -course.rig.wheelbase * 0.42;
  const nose = course.rig.wheelbase * 0.7;
  svgElement('polygon', {
    points: `${nose},0 ${back},${-halfWidth} ${back * 0.65},0 ${back},${halfWidth}`,
    class: 'kart-body',
  }, kart);
  svgElement('circle', {
    cx: course.rig.wheelbase * 0.3,
    cy: 0,
    r: Math.max(view.width * 0.003, 0.02),
    class: 'kart-front',
  }, kart);
  drawFrame();
}

function drawFrame() {
  if (!result?.commands.length) return;
  const index = Math.min(Number(timeline.value), result.commands.length - 1);
  const frame = result.commands[index];
  const history = result.commands.slice(0, index + 1);
  document.querySelector('#driven-trail')?.setAttribute(
    'points',
    history.map(item => `${item.actual_pose.x},${-item.actual_pose.y}`).join(' '),
  );

  const detections = document.querySelector('#detections');
  detections.replaceChildren();
  const detectionRadius = Math.max(view.width * 0.0025, 0.018);
  for (const item of history) {
    if (!item.detection_pose) continue;
    svgElement('circle', {
      cx: item.detection_pose.x,
      cy: -item.detection_pose.y,
      r: detectionRadius,
      class: 'detection-dot',
    }, detections);
  }

  const kart = document.querySelector('#kart');
  kart.setAttribute(
    'transform',
    `translate(${frame.actual_pose.x} ${-frame.actual_pose.y}) rotate(${-frame.actual_pose.yaw * 180 / Math.PI})`,
  );
  const perimeter = course.path.reduce((total, point, pointIndex) => {
    const next = course.path[(pointIndex + 1) % course.path.length];
    return total + Math.hypot(next[0] - point[0], next[1] - point[1]);
  }, 0);
  const laps = frame.course_progress_m / perimeter;
  document.querySelector('#frame-label').textContent =
    `Command ${index + 1} of ${result.commands.length} · ${(frame.at_ms / 1000).toFixed(2)} s · lap ${laps.toFixed(2)}`;
  document.querySelector('#speed').textContent = `${frame.command.speed.toFixed(2)} m/s`;
  document.querySelector('#steering').textContent = `${frame.command.steering.toFixed(3)} rad`;
  document.querySelector('#lap-progress').textContent = `${laps.toFixed(2)} / ${result.metrics.requested_laps}`;
}

function updateReadouts() {
  document.querySelector('#run-status').textContent = result.status;
  document.querySelector('#cross-track').textContent = `${(result.metrics.cross_track_rmse_m * 1000).toFixed(1)} mm`;
  document.querySelector('#command-count').textContent = result.metrics.command_count.toLocaleString();
  document.querySelector('#timeline-end').textContent = `${(result.commands.at(-1)?.at_ms / 1000 || 0).toFixed(1)} s`;
  timeline.max = String(Math.max(0, result.commands.length - 1));
  timeline.value = '0';
  timeline.disabled = result.commands.length < 2;
  drawFrame();
}

function installPayload(payload) {
  course = payload.course;
  result = payload.result;
  if (!view) fitCourse();
  drawBaseMap();
  updateReadouts();
  recalculateButton.disabled = false;
}

async function recalculate() {
  recalculateButton.disabled = true;
  setStatus('Recalculating the simulated trajectory…', 'busy');
  try {
    const response = await fetch('/api/simulate', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(course),
    });
    if (!response.ok) throw new Error(await response.text());
    result = await response.json();
    drawBaseMap();
    updateReadouts();
    setStatus(`Simulation ready · ${result.metrics.command_count.toLocaleString()} commands`);
  } catch (error) {
    setStatus(`Could not recalculate: ${error.message}`, 'error');
  } finally {
    recalculateButton.disabled = false;
  }
}

function finishDrag() {
  if (!drag) return;
  const changedPath = drag.kind === 'point' || drag.kind === 'track';
  drag = null;
  svg.classList.remove('is-panning', 'is-editing');
  if (changedPath) recalculate();
}

timeline.addEventListener('input', drawFrame);
recalculateButton.addEventListener('click', recalculate);

svg.addEventListener('pointerdown', event => {
  if (!course || !result) return;
  const marker = event.target.closest('[data-index]');
  if (marker) {
    const index = Number(marker.getAttribute('data-index'));
    drag = { kind: 'point', index };
    svg.classList.add('is-editing');
  } else if (event.shiftKey) {
    drag = {
      kind: 'track',
      start: worldFromEvent(event),
      points: course.path.map(point => [...point]),
    };
    svg.classList.add('is-editing');
  } else {
    drag = {
      kind: 'view',
      clientX: event.clientX,
      clientY: event.clientY,
      view: { ...view },
    };
    svg.classList.add('is-panning');
  }
  svg.setPointerCapture(event.pointerId);
  event.preventDefault();
});

svg.addEventListener('pointermove', event => {
  if (!drag) return;
  if (drag.kind === 'point') {
    const point = worldFromEvent(event);
    course.path[drag.index] = [point.x, point.y];
    drawBaseMap();
    svg.classList.add('is-editing');
  } else if (drag.kind === 'track') {
    const point = worldFromEvent(event);
    const dx = point.x - drag.start.x;
    const dy = point.y - drag.start.y;
    course.path = drag.points.map(([x, y]) => [x + dx, y + dy]);
    drawBaseMap();
    svg.classList.add('is-editing');
  } else if (drag.kind === 'view') {
    const rect = svg.getBoundingClientRect();
    const dx = (event.clientX - drag.clientX) * drag.view.width / rect.width;
    const dy = (event.clientY - drag.clientY) * drag.view.height / rect.height;
    view = { ...drag.view, x: drag.view.x - dx, y: drag.view.y - dy };
    setViewBox();
    drawBaseMap();
    svg.classList.add('is-panning');
  }
});

svg.addEventListener('pointerup', finishDrag);
svg.addEventListener('pointercancel', finishDrag);
svg.addEventListener('wheel', event => {
  if (!view) return;
  event.preventDefault();
  const anchor = worldFromEvent(event);
  const anchorSvgY = -anchor.y;
  const factor = event.deltaY < 0 ? 0.86 : 1.16;
  const nextWidth = view.width * factor;
  const nextHeight = view.height * factor;
  const u = (anchor.x - view.x) / view.width;
  const v = (anchorSvgY - view.y) / view.height;
  view = {
    x: anchor.x - u * nextWidth,
    y: anchorSvgY - v * nextHeight,
    width: nextWidth,
    height: nextHeight,
  };
  setViewBox();
  drawBaseMap();
}, { passive: false });

fetch('/api/demo')
  .then(response => {
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
  })
  .then(payload => {
    installPayload(payload);
    setStatus(`Simulation ready · ${result.metrics.command_count.toLocaleString()} commands`);
  })
  .catch(error => setStatus(`Could not load simulation: ${error.message}`, 'error'));

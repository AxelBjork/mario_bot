// Only one step or playback request outstanding. The UI terminates this worker
// on cancellation, releasing the trial, camera renderer and WASM allocations.
import init, { analyze, SyntheticTrial } from './sim-pkg/kart_phone.js';
import createVision from './vision.js';
import { createFrameVision, qualify } from './frame-vision.js';
import { sensor } from './video-effects.js';

const ready = Promise.all([createVision(), init()]);
let vision;
let trial, calibration, course, render, process, options;
let index = 0;
const degrees = 180 / Math.PI;

async function start(data) {
  const [cv] = await ready;
  vision = createFrameVision(cv, analyze);
  trial = new SyntheticTrial(JSON.stringify(data.setup), JSON.stringify(data.pose));
  calibration = trial.course();
  course = JSON.parse(calibration);
  options = data.options;
  const { width, height } = course.camera;
  process = sensor(width, height, options.effects);
  if (options.source === 'scene') {
    const { createVideoScene } = await import('./sim-3d.js');
    render = await createVideoScene(course, vision);
  } else render = (sample) => vision.pixels(sample.frame);
  self.postMessage({ kind: 'ready', course });
}

function errors(sample, observation) {
  const { truth, view, axes } = sample;
  const { pose, camera_pose: camera } = observation;
  const result = {};
  if (pose) {
    result.position_mm = Math.hypot(truth.x - pose.x, truth.y - pose.y) * 1000;
    result.yaw_deg = Math.acos(Math.min(1, Math.max(-1, Math.cos(truth.yaw - pose.yaw)))) * degrees;
  }
  if (camera) {
    const [x, y, z] = camera.position;
    result.camera_mm = Math.hypot(x - view.x, y - view.y, z - view.height) * 1000;
    const estimate = camera.axes.flat();
    const trace = axes.flat().reduce((s, v, i) => s + estimate[i] * v, 0);
    result.camera_deg = Math.acos(Math.min(1, Math.max(-1, (trace - 1) / 2))) * degrees;
  }
  return result;
}

async function draw(sample, next, fraction) {
  const pixels = await process(render(sample, next, fraction), sample.frame, options.motion.seed);
  return pixels;
}

async function step(motion) {
  const started = performance.now();
  const sample = JSON.parse(trial.capture(JSON.stringify(motion)));
  const { frame } = sample;
  const image = await draw(sample);
  const dropped = !!options.dropEvery && (index + 1) % options.dropEvery === 0;
  const detected = dropped
    ? { tags: [], pose: null }
    : qualify(vision.observeImage(image, frame.at_ms, calibration), course);
  const done = trial.advance(JSON.stringify(detected.pose));
  const capture = {
    at_ms: frame.at_ms,
    tags: detected.tags,
    pose: detected.pose,
    heading: detected.heading,
    dropped,
    errors: errors(sample, detected),
    sample,
    motion,
    processing_ms: performance.now() - started,
  };
  index++;
  const result = done ? JSON.parse(trial.finish()) : undefined;
  self.postMessage({ kind: 'step', capture, image, result }, [image.data.buffer]);
}

self.onmessage = async ({ data }) => {
  try {
    if (data.kind === 'start') await start(data);
    else if (data.kind === 'step') await step(data.motion);
    else {
      const image = await draw(data.sample, data.next, data.fraction);
      self.postMessage({ kind: 'image', index: data.index, image }, [image.data.buffer]);
    }
  } catch (e) {
    self.postMessage({ kind: 'error', message: e.message || String(e) });
  }
};

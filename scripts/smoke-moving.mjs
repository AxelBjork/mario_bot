// Fixed-seed, real rendered pixels, simulated time. Ground truth only scores the fit.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import createVision from '../web/vision.js';
import { createFrameVision, qualify } from '../web/frame-vision.js';
import { analyze, initSync, synthetic_preview, SyntheticTrial } from '../web/sim-pkg/kart_phone.js';

const read = (path) => readFileSync(new URL(path, import.meta.url));
initSync({ module: read('../web/sim-pkg/kart_phone_bg.wasm') });
const cv = await createVision({ wasmBinary: read('../web/vision.wasm') });
const vision = createFrameVision(cv, analyze);
const course = JSON.parse(read('../examples/demo-course.json'));
const start = JSON.parse(read('../examples/demo-pose.json')).pose;
const setup = { course, anchor_path: course.path };
const motion = {
  preset: 'handheld',
  height: 3.85,
  x: 0,
  y: 0,
  distance: 1.1,
  tilt: 74,
  pan: 0,
  roll: 0,
  seed: 1,
  smoothing: 0.2,
  shake: 0,
};
const stationary = { ...setup, motion: { ...motion, preset: 'walk' } };
const offset = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
let peak = 0,
  rotation = 0,
  missing = 0;
for (let t = 0; t < 6000; t += 100) {
  const { view, frame, course } = JSON.parse(
    synthetic_preview(JSON.stringify(stationary), JSON.stringify(start), t),
  );
  const o = qualify(vision.observeSynthetic(frame, JSON.stringify(course)), course);
  if (!o.pose) {
    // Two nearly collinear anchors can yield an ambiguous planar fit.
    missing++;
    continue;
  }
  assert(o.heading && o.camera_pose);
  peak = Math.max(peak, offset(o.pose, start));
  rotation = Math.max(rotation, Math.abs(o.pose.yaw - start.yaw));
  assert(Math.abs(o.camera_pose.position[2] - view.height) < 0.3);
}
console.log(
  'Stationary kart, moving camera, 60 frames, ' +
    missing +
    ' missing. Peak drift ' +
    (peak * 1000).toFixed(2) +
    ' mm, yaw ' +
    rotation.toFixed(3) +
    ' rad.',
);
assert(missing <= 1 && peak < 0.02 && rotation < 0.06);

function lap(preset, settings = {}, expected = 'completed', changes = {}) {
  const trial = new SyntheticTrial(JSON.stringify({ ...setup, ...settings }), JSON.stringify(start));
  const calibration = trial.course();
  const scene = JSON.parse(calibration);
  const groups = new Set();
  const views = [];
  for (let n = 0; n < 500; n++) {
    const sample = JSON.parse(trial.capture(JSON.stringify({ ...motion, preset, ...changes })));
    views.push(sample.view);
    const frame = sample.frame;
    const o = qualify(vision.observeSynthetic(frame, calibration), scene);
    groups.add(
      o.tags
        .filter((t) => scene.floor.tags[t.id])
        .map((t) => t.id)
        .sort()
        .join(),
    );
    if (!trial.advance(JSON.stringify(o.pose))) continue;
    const result = JSON.parse(trial.finish());
    assert.equal(result.result.status, expected, preset);
    if (expected === 'completed') {
      assert(groups.size >= 3, 'Expected anchor handoffs');
      assert(!result.tracking_stop);
    } else {
      const stop = result.tracking_stop;
      assert(stop.settled);
      const ticks = result.result.commands;
      const last = ticks.findLast((t) => t.at_ms < stop.requested_at_ms && t.detection_captured_ms != null);
      const stale = stop.requested_at_ms - (last?.detection_captured_ms ?? 0);
      assert(stale >= 250 && stale < 270);
      assert(ticks.filter((t) => t.at_ms >= stop.requested_at_ms).every((t) => t.command.speed === 0));
    }
    return { views, commands: result.result.commands.map((t) => t.command) };
  }
  trial.free();
  assert.fail('Exceeded frame budget');
}
const handheld = lap('handheld');
assert.deepEqual(lap('handheld'), handheld);
lap('walk');
lap('trackside');
lap('follow', { period_ms: 40, faults: { delay_ms: 40, from_ms: 800, duration_ms: 80, hide: 'kart' } });
lap('handheld', { faults: { delay_ms: 0, from_ms: 1200, duration_ms: 500, hide: 'floor' } }, 'tracking_lost');
lap('handheld', { faults: { delay_ms: 300, from_ms: 0, duration_ms: 0 } }, 'tracking_lost');
console.log('Moving camera passed seeded repeat, handoffs, following, trackside, delay and blackouts.');

if (process.env.KART_SWEEP) {
  let runs = 0;
  for (const seed of [1, 17, 101]) {
    for (const tilt of [67, 74, 81]) {
      for (const shake of [0, 0.75]) {
        const height = 3.85;
        const distance = height / Math.tan((tilt * Math.PI) / 180);
        lap('handheld', {}, 'completed', { seed, height, tilt, distance, shake });
        runs++;
      }
    }
  }
  console.log(runs + ' seeded handheld pixel laps completed.');
}

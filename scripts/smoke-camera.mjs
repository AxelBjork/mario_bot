import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import createVision from '../web/vision.js';
import { createFrameVision } from '../web/frame-vision.js';
import { analyze, initSync, synthetic_preview, SyntheticTrial } from '../web/sim-pkg/kart_phone.js';
import { sampleLoop } from '../web/sim-track.js';

const read = path => readFileSync(new URL(path, import.meta.url));
initSync({ module: read('../web/sim-pkg/kart_phone_bg.wasm') });
const cv = await createVision({ wasmBinary: read('../web/vision.wasm') });
const vision = createFrameVision(cv, analyze);
const course = JSON.parse(read('../examples/demo-course.json'));
assert.equal(course.anchors.length, 8);
const sampled = sampleLoop(course.anchors);
assert.equal(sampled.length, course.path.length);
assert(sampled.every((point, index) =>
    point.every((value, axis) => Math.abs(value - course.path[index][axis]) < 1e-8)));
const { pose: start } = JSON.parse(read('../examples/demo-pose.json'));
const setup = { course, anchor_path: course.path, view: null };
const preview = (settings, pose) => JSON.parse(synthetic_preview(JSON.stringify(settings), JSON.stringify(pose), 0));
const positionError = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
const headingError = (a, b) => Math.abs(Math.atan2(Math.sin(a.yaw - b.yaw), Math.cos(a.yaw - b.yaw)));

const { view } = preview(setup, start);
const oblique = { ...view, x: view.x + 0.3, heading_deg: 97, tilt_deg: 64 };
const fixture = { x: 0.41, y: start.y, yaw: 0.18 };
const projected = preview({ ...setup, view: oblique }, fixture);
const observed = vision.observeSynthetic(projected.frame, JSON.stringify(projected.course));
assert(observed.tags.filter(tag => tag.id < 30).length >= 3, 'Oblique fixture lost its floor anchors');
assert(observed.tags.some(tag => tag.id >= 30), 'Oblique fixture lost its kart tags');
for (const tag of observed.tags) {
    const expected = projected.frame.tags.find(projectedTag => projectedTag.id === tag.id);
    assert(expected, 'Detector decoded an unexpected ID ' + tag.id);
    for (const [i, corner] of tag.corners.entries()) {
        const [x, y] = expected.corners[i];
        assert(Math.hypot(corner[0] - x, corner[1] - y) < 2, 'Incorrect decoded corner for tag ' + tag.id);
    }
}
assert(observed.pose, 'Oblique fixture lacked a valid pose fit');
assert(positionError(observed.pose, fixture) < 0.02, 'Oblique pose position error exceeded 20 mm');
assert(headingError(observed.pose, fixture) < 0.06, 'Oblique pose yaw error exceeded 0.06 rad');
console.log('Synthetic oblique frame: decoded tags and corner order, fit position within 20 mm and yaw within 0.06 rad.');

function run(settings, pose = start) {
    const trial = new SyntheticTrial(JSON.stringify(settings), JSON.stringify(pose));
    const calibration = trial.course();
    for (let frameNumber = 0; frameNumber < 3000; frameNumber += 1) {
        const frame = JSON.parse(trial.frame());
        const observation = vision.observeSynthetic(frame, calibration);
        if (trial.advance(JSON.stringify(observation.pose))) return JSON.parse(trial.finish());
    }
    trial.free();
    throw new Error('Synthetic camera run exceeded its frame budget');
}

const nominal = run(setup);
assert.equal(nominal.result.status, 'completed', JSON.stringify(nominal.result.metrics));
assert(nominal.min_clearance_m > 0, 'Modeled footprint left the lane');
assert(nominal.result.metrics.completed_laps >= 1);
let progress = 0;
for (const command of nominal.result.commands) {
    assert(command.course_progress_m >= progress - 1e-8, 'Lap progress reversed at the seam');
    progress = command.course_progress_m;
}
const repeat = run(setup);
assert.equal(repeat.result.commands.length, nominal.result.commands.length);
for (const [i, frame] of nominal.result.commands.entries()) {
    const other = repeat.result.commands[i];
    assert(positionError(frame.actual_pose, other.actual_pose) < 1e-8);
    assert(headingError(frame.actual_pose, other.actual_pose) < 1e-8);
    assert(Math.abs(frame.command.speed - other.command.speed) < 1e-8);
    assert(Math.abs(frame.command.steering - other.command.steering) < 1e-8);
}
console.log('Synthetic feedback lap: ' + (nominal.result.elapsed_ms / 1000).toFixed(2) + ' s, '
    + (nominal.min_clearance_m * 100).toFixed(1) + ' cm modeled clearance, deterministic repeat.');

const blackout = run({ ...setup, faults: { delay_ms: 0, hide: 'kart', from_ms: 2000, duration_ms: 500 } });
assert.equal(blackout.result.status, 'tracking_lost');
assert(blackout.tracking_stop.settled);
assert(blackout.tracking_stop.distance_m > 0);
const stopAt = blackout.tracking_stop.requested_at_ms;
const last = blackout.result.commands.findLast(frame => frame.detection_captured_ms !== undefined);
assert(stopAt >= last.detection_captured_ms + 250 && stopAt < last.detection_captured_ms + 270);
assert(blackout.result.commands.filter(frame => frame.at_ms >= stopAt).every(frame => frame.command.speed === 0));

const delayed = run({ ...setup, faults: { delay_ms: 300, hide: null, from_ms: 0, duration_ms: 0 } });
assert.equal(delayed.result.status, 'tracking_lost');
assert.equal(delayed.result.metrics.distance_m, 0);
const outOfView = run({ ...setup, view: { ...view, x: view.x + 20 } });
assert.equal(outOfView.result.status, 'tracking_lost');
assert.equal(outOfView.result.metrics.distance_m, 0);
console.log('Synthetic faults: kart blackout commanded a neutral stop; 300 ms delay and an out-of-view start prevented motion.');

const selected = nominal.result.commands[Math.floor(nominal.result.commands.length / 2)].actual_pose;
const restarted = run({ ...setup, view: { ...view, x: view.x + 0.15 } }, selected);
assert.equal(restarted.result.status, 'completed');
assert.equal(restarted.result.commands[0].actual_speed_mps, 0);
assert.equal(restarted.result.commands[0].actual_steering_rad, 0);
assert(positionError(restarted.result.commands[0].actual_pose, selected) < 1e-12);
assert(headingError(restarted.result.commands[0].actual_pose, selected) < 1e-12);
console.log('Synthetic restart: a panned camera completed a new lap from the selected rear-axle pose at rest.');

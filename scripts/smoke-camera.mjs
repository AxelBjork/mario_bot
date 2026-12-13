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
const oblique = { ...view, x: view.x + 0.3, heading_deg: 97, tilt_deg: 62 };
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

function run(settings, pose = start, source = 'observeSynthetic') {
    const trial = new SyntheticTrial(JSON.stringify(settings), JSON.stringify(pose));
    const calibration = trial.course();
    for (let frameNumber = 0; frameNumber < 3000; frameNumber += 1) {
        const frame = JSON.parse(trial.frame());
        const observation = vision[source](frame, calibration);
        if (trial.advance(JSON.stringify(observation.pose))) return JSON.parse(trial.finish());
    }
    trial.free();
    throw new Error('Synthetic camera run exceeded its frame budget');
}

let explicitStart = performance.now();
const nominal = run(setup);
const pixelsMs = performance.now() - explicitStart;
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

explicitStart = performance.now();
const editorRun = run({ ...setup, skip_clearance: true }, start, 'observeProjected');
const projectedMs = performance.now() - explicitStart;
assert.equal(editorRun.result.status, 'completed');
assert.equal(editorRun.min_clearance_m, null);
assert(editorRun.result.commands.every(frame => frame.estimated_pose), 'Nominal course lost tracking');
explicitStart = performance.now();
const scored = run(setup, start, 'observeProjected');
const scoredMs = performance.now() - explicitStart;
assert(scored.min_clearance_m > 0);
assert.deepEqual(scored.result, editorRun.result);
console.log('Projected editor lap: ' + (editorRun.result.elapsed_ms / 1000).toFixed(2) + ' s simulated, '
    + pixelsMs.toFixed(0) + ' ms rendered vs ' + projectedMs.toFixed(0) + ' ms projected in warmed Node/WASM.');
console.log('Projected with full footprint scoring: ' + scoredMs.toFixed(0) + ' ms.');

const runWithLimits = planner_limits => run({ ...setup, skip_clearance: true, planner_limits },
    start, 'observeProjected').result;
assert.deepEqual(runWithLimits({}), editorRun.result);
const speedLimited = runWithLimits({ speed_mps: 0.32 });
assert.equal(speedLimited.status, 'completed');
assert.equal(Math.max(...speedLimited.commands.map(frame => Math.abs(frame.command.speed))), 0.32);
const cornerLimited = runWithLimits({ corner_accel_g: 0.15 });
assert.equal(cornerLimited.status, 'completed');
const movingTargets = result => result.commands.map(frame => frame.command.speed).filter(speed => speed > 0);
assert.equal(Math.max(...movingTargets(cornerLimited)), Math.max(...movingTargets(editorRun.result)));
assert(Math.min(...movingTargets(cornerLimited)) < Math.min(...movingTargets(editorRun.result)));
assert.equal(runWithLimits({ corner_accel_g: 0.022 }).status, 'completed');
const fullPace = runWithLimits({ speed_mps: 1.58, corner_accel_g: 0.6 });
assert.equal(fullPace.status, 'completed');
assert.equal(fullPace.metrics.recoveries_completed, 0);
for (const [limits, message] of [
    [{ speed_mps: 0 }, /Speed limit/],
    [{ corner_accel_g: 0.601 }, /Cornering limit/],
]) {
    assert.throws(() => runWithLimits(limits), message);
}
console.log('Projected planner limits verified for straight speed, corner speed, and validation.');

const sharp = [[0, 0], [.65, 0], [1.3, 0], [1.3, 1.3], [0, 1.3], [-1.3, 1.3], [-1.3, 0], [-.65, 0]];
for (const planner_limits of [{}, { speed_mps: 1.58, corner_accel_g: 0.60 }]) {
    const crossingTimes = [];
    for (const side of [1, -1]) {
        const path = sharp.map(([x, y]) => [x, side * y]);
        const recovery = run({ ...setup, course: { ...course, path, lane_width: 0.42 }, planner_limits },
            { x: 0, y: 0, yaw: 0 }, 'observeProjected').result;
        const frames = recovery.commands;
        assert.equal(recovery.status, 'completed');
        assert.equal(recovery.metrics.recoveries_completed, 4);
        assert(recovery.elapsed_ms < 25000);
        const rollingRejoins = frames.filter((frame, i) =>
            frames[i - 1]?.recovery_active && !frame.recovery_active
            && frame.actual_speed_mps > 0.10 && frame.command.speed > 0);
        assert.equal(rollingRejoins.length, 4, 'Recovery should rejoin while moving forward');

        let approach;
        let direction = 1;
        for (const [i, frame] of frames.entries()) {
            if (frame.recovery_active && !frames[i - 1]?.recovery_active) approach = i;
            if (!frame.recovery_active || frame.command.speed * direction >= 0) continue;
            assert(frames[i - 1].requested_pwm * direction > 0 && frame.requested_pwm * direction < 0,
                'Reversal must command opposing PWM in the next control tick');
            assert(frame.actual_speed_mps * direction > 0, 'Command should lead the physical reversal');
            if (direction === 1) {
                assert(Number.isInteger(approach));
                assert(frames.slice(approach, i).every(sample => sample.actual_speed_mps > 0.02),
                    'Kart stopped before committing to reverse');
                approach = undefined;
            }

            let firstSlow = i;
            while (firstSlow > 0 && frames[firstSlow - 1].actual_speed_mps * direction < 0.02) firstSlow--;
            const movingOpposite = frames.findIndex((sample, j) => j >= i
                && sample.actual_speed_mps * direction <= -0.02);
            assert(movingOpposite > i && movingOpposite - i <= 25, 'Expected one prompt physical reversal');
            const crossing = frames.slice(firstSlow, movingOpposite + 1);
            assert(crossing.some(sample => sample.longitudinal_accel_g * direction < 0),
                'Expected measured braking acceleration through the crossing');
            const signs = crossing.map(sample => Math.sign(sample.actual_speed_mps)).filter(Boolean);
            assert.equal(signs.filter((sign, j) => j > 0 && sign !== signs[j - 1]).length, 1,
                'Physical speed must cross zero once per reversal');
            crossingTimes.push(crossing.filter(sample => Math.abs(sample.actual_speed_mps) <= 0.02).length
                * recovery.step_ms);
            direction = -direction;
        }
    }
    crossingTimes.sort((a, b) => a - b);
    assert.equal(crossingTimes.length, 16);
    const median = (crossingTimes[7] + crossingTimes[8]) / 2;
    // The former neutral-first native planner spent a median 370–380 ms in this band.
    assert(median <= 185, 'Reversal must halve time spent near standstill: ' + median + ' ms');
    console.log('Projected mirrored laps rejoined while moving and spent '
        + median + ' ms median within ±0.02 m/s per reversal.');
}

// Shifting the outer anchor creates a tight bend spread across sampled segments.
const editedAnchors = course.anchors.map(([x, y], i) => [i === 2 ? x + 0.45 : x, y]);
const editedCourse = { ...course, anchors: editedAnchors, path: sampleLoop(editedAnchors) };
for (const planner_limits of [{}, { speed_mps: 1.58, corner_accel_g: 0.60 }]) {
    const edited = run({ ...setup, course: editedCourse, skip_clearance: true, planner_limits },
        start, 'observeProjected').result;
    assert.equal(edited.status, 'completed');
    assert.equal(edited.metrics.recoveries_completed, 1);
    const entry = edited.commands.findIndex(frame => frame.recovery_active);
    const reversal = edited.commands.findIndex(frame => frame.requested_pwm < 0);
    assert(entry > 0 && reversal > entry);
    assert(edited.commands[entry].actual_speed_mps > 0.2, 'The kart should enter recovery already moving');
    assert(edited.commands.slice(entry, reversal).every(frame => frame.requested_pwm > 0),
        'The rolling approach should keep drive until the first reversal request');
    assert(edited.commands.slice(entry, reversal + 1).every(frame => frame.actual_speed_mps > 0),
        'The kart must keep rolling until the first reversal request');
}
console.log('An edited smooth bend reached its first reversal without a stop at either pace.');

const stretched = { ...course, path: course.path.map(([x, y]) => [x > 0 ? x * 3 : x, y]) };
const lost = run({ ...setup, course: stretched, skip_clearance: true, seed: { at_ms: 0, pose: start } },
    null, 'observeProjected');
assert.equal(lost.result.status, 'tracking_lost');
assert(lost.result.metrics.distance_m > 0.5);
assert(lost.tracking_stop.settled);
assert(lost.result.commands.filter(frame => frame.at_ms >= lost.tracking_stop.requested_at_ms)
    .every(frame => frame.command.speed === 0));
console.log('An edited track started with visual feedback and stopped when it left the fixed camera view.');

// Two former rolling-entry regressions and two mirrored failure modes.
const edits = [[5, .45, .45], [7, .60, .60], [3, -.60, .60], [3, -.60, -.60]];
if (process.env.KART_SWEEP) {
    for (const distance of [.15, .30, .45, .5, .60]) {
        for (let i = 0; i < course.anchors.length; i++) {
            for (const x of [-1, 0, 1]) for (const y of [-1, 0, 1]) {
                if (x || y) edits.push([i, x * distance, y * distance]);
            }
        }
    }
}
for (const [index, dx, dy] of edits) {
    const anchors = course.anchors.map(([x, y], i) => i === index ? [x + dx, y + dy] : [x, y]);
    const edit = { ...course, anchors, path: sampleLoop(anchors) };
    const { result } = run({ ...setup, course: edit, skip_clearance: true, seed: { at_ms: 0, pose: start } },
        null, 'observeProjected');
    assert.equal(result.status, 'completed', JSON.stringify({index, dx, dy, status:result.status}));
    // A verified rejoin can cross the finish by up to a quarter lap.
    const rejoined = result.commands.at(-2)?.recovery_active && !result.commands.at(-1).recovery_active;
    assert(result.metrics.completed_laps >= 1 && result.metrics.completed_laps < (rejoined ? 1.27 : 1.02),
        JSON.stringify({index,dx,dy,rejoined,laps:result.metrics.completed_laps}));
}
console.log(edits.length + ' projected anchor edits completed.');

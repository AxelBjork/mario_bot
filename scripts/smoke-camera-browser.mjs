import { execFileSync } from 'node:child_process';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const { chromium, devices } = require(process.env.MARIO_PLAYWRIGHT_MODULE || 'playwright');
const url = process.argv[2] || 'https://localhost:8444/';
const browser = await chromium.launch();
const selector = '#camera-coverage[data-source="projected"]';
const scrub = (page, value) => page.locator('#timeline').evaluate((input, value) => {
    input.value = value;
    input.dispatchEvent(new Event('input'));
}, value);
const ready = page => page.waitForFunction(() => !document.querySelector('#restart-lap').disabled);
const speedLimit = page => page.getByRole('slider', { name: 'Speed limit (m/s)' });
const corneringLimit = page => page.getByRole('slider', { name: 'Cornering limit (g)' });
const setLimit = (slider, value) => slider.evaluate((input, value) => {
    input.value = value;
    input.dispatchEvent(new Event('input'));
}, value);
const runButton = page => page.getByRole('button', { name: 'Run track', exact: true });
const targetSpeed = async (page, time) => {
    await scrub(page, time);
    return parseFloat(await page.locator('#speed').textContent());
};
try {
    const page = await browser.newPage({ ignoreHTTPSErrors: true, viewport: { width: 1280, height: 900 } });
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    const firstLog = page.waitForResponse('**/api/runs');
    const submissions = [];
    page.on('request', request => {
        if (request.url().endsWith('/api/runs')) submissions.push(request);
    });
    await page.goto(url);
    const logged = await firstLog;
    assert.equal(logged.status(), 204, await logged.text());
    const { run_id, projected } = logged.request().postDataJSON();
    const frame = projected.result.commands[57];
    assert.equal(frame.at_ms, 1140);
    if (process.env.MARIO_SIM_LOG_ROOT) {
        const path = join(process.env.MARIO_SIM_LOG_ROOT, run_id);
        const lines = async name => (await readFile(join(path, name), 'utf8')).trim().split('\n');
        const sessionFile = join(path, 'session.json');
        const session = JSON.parse(await readFile(sessionFile, 'utf8'));
        assert.equal(session.schema_version, 1);
        assert.equal(session.events[0].kind, 'arm');
        assert.equal(session.events.at(-1).kind, 'stop');
        assert.equal(session.events.filter(e => e.kind === 'tick').length, projected.result.commands.length);
        if (process.env.MARIO_REPLAY_SERVER) {
            const replay = execFileSync(process.env.MARIO_REPLAY_SERVER, ['replay', sessionFile], { encoding: 'utf8' });
            const ticks = replay.trim().split('\n').map(line => JSON.parse(line));
            assert.equal(ticks.length, projected.result.commands.length);
            for (const [i, tick] of ticks.entries()) {
                const expected = projected.result.commands[i];
                assert.equal(tick.at_ms, expected.at_ms);
                assert.deepEqual(tick.recorded, expected.command);
                for (const key of ['speed', 'steering']) {
                    assert(Math.abs(tick.computed[key] - tick.recorded[key]) < 1e-9, 'Replay diverged at tick ' + i);
                }
            }
        }
        const samples = await lines('samples.csv');
        assert.equal(samples.length, projected.result.commands.length + 2);
        const columns = samples[0].split(',');
        const field = key => Number(samples[58].split(',')[columns.indexOf(key)]);
        assert.equal(field('pose_age_ms'), 40);
        assert(Math.abs(field('longitudinal_accel_g') - frame.longitudinal_accel_g) < 1e-12);
        assert.equal((await lines('observations.csv')).length, projected.camera.frames.length + 1);
        assert.equal((await lines('tags.csv')).length,
            1 + projected.camera.frames.reduce((n, f) => n + f.tags.length, 0));
        assert.equal(JSON.parse(await readFile(join(path, 'metadata.json'))).source, 'projected_camera');
    }
    const invalid = structuredClone(projected);
    invalid.result.commands[1].at_ms = 0;
    assert.equal((await page.request.post(new URL('/api/runs', url).href, {
        data: { run_id, projected: invalid },
    })).status(), 422);
    const inconsistent = structuredClone(projected);
    inconsistent.camera.frames[0].pose.x += 1;
    assert.equal((await page.request.post(new URL('/api/runs', url).href, {
        data: { run_id, projected: inconsistent },
    })).status(), 422);
    const coverage = page.locator(selector);
    await coverage.waitFor();
    assert.match(await coverage.textContent(), /[1-9] floor tags · [1-9] kart tags/);
    assert.equal(await page.locator('#map canvas, #camera-panel, #mode-pan, #zoom-in, #camera-toggle').count(), 0);
    assert.equal(await page.locator('#track-points [data-point]').count(), 8);
    const floor = async () => page.locator('#floor-tags [data-tag]').evaluateAll(nodes =>
        nodes.map(node => node.getAttribute('transform')));
    const anchors = await floor();
    assert.equal(anchors.length, 6);
    const map = page.locator('#map');
    const viewport = await map.getAttribute('viewBox');
    const footprint = () => page.locator('#camera-footprint').getAttribute('d');
    const initialFootprint = await footprint();
    assert.match(initialFootprint, /^M .+ Z$/);
    const route = () => page.locator('#track-center').getAttribute('d');
    const ghost = page.locator('#ghost-track');
    const draftRoute = () => page.locator('#ghost-center').getAttribute('d');
    const runTrack = runButton(page);
    const toolbarPlayback = page.locator('.map-buttons #track-reset + #playback-toggle');
    const initialRoute = await route();
    assert.equal(await page.locator('#speed-limit-value').textContent(), '1.50 m/s');
    assert.equal(await page.locator('#cornering-limit-value').textContent(), '0.300 g');
    assert.equal(await page.locator('.map-stage #actual-speed').count(), 1);
    assert.equal(await page.locator('.map-stage #lateral-accel').count(), 1);
    assert.match(await page.locator('.map-stage #forward-accel').textContent(), /^-?[0-9.]+ g$/);
    assert.match(await page.locator('#requested-pwm').textContent(), /^-?[0-9.]+%$/);
    assert(await page.locator('#reversal-legend').isHidden());
    assert.match(await page.locator('#speed-profile-line').getAttribute('d'), /^M 0\.00 /);
    assert.match(await page.locator('#peak-speed').textContent(), /^Peak [0-9.]+ m\/s$/);
    assert(await runTrack.isHidden());
    assert.equal(await toolbarPlayback.textContent().then(text => text.trim()), 'Pause');
    await toolbarPlayback.click();
    assert.equal(await toolbarPlayback.textContent().then(text => text.trim()), 'Play');
    await toolbarPlayback.click();
    assert.equal(await toolbarPlayback.textContent().then(text => text.trim()), 'Pause');
    await scrub(page, frame.at_ms);
    const metric = page.locator('#trace-metric');
    const chart = page.locator('#trace-primary b');
    assert.equal(await chart.textContent(), frame.actual_speed_mps.toFixed(2) + ' m/s');
    for (const [name, expected] of [
        ['steering', (frame.actual_steering_rad * 180 / Math.PI).toFixed(1) + '°'],
        ['pwm', ((frame.left_pwm + frame.right_pwm) * 50).toFixed(1) + '%'],
        ['current', frame.left_current_a.toFixed(2) + ' A'],
        ['acceleration', frame.longitudinal_accel_g.toFixed(3) + ' g'],
        ['error', (frame.cross_track_error_m * 1000).toFixed(1) + ' mm'],
        ['age', '40 ms'],
    ]) {
        await metric.selectOption(name);
        assert.equal(await chart.textContent(), expected);
    }
    await page.locator('.speed-trace').click();
    assert(Math.abs(Number(await page.locator('#timeline').inputValue()) - projected.result.elapsed_ms / 2) <= 20);
    await metric.selectOption('speed');
    assert.equal(submissions.length, 1, 'Scrubbing and changing charts must not log a new lap');
    if (process.env.MARIO_TEST_3D) {
        await page.locator('#map.in-scene').waitFor();
        assert.equal(await page.locator('.map-surface canvas:not(#media-map)').count(), 1);
    }
    await speedLimit(page).press('End');
    assert.equal(await speedLimit(page).getAttribute('aria-valuetext'), '1.58 m/s');
    await speedLimit(page).press('ArrowRight');
    assert.equal(await speedLimit(page).getAttribute('aria-valuetext'), '1.58 m/s');
    await corneringLimit(page).press('Home');
    assert.equal(await corneringLimit(page).getAttribute('aria-valuetext'), '0.015 g');
    await corneringLimit(page).press('ArrowRight');
    assert.equal(await corneringLimit(page).getAttribute('aria-valuetext'), '0.016 g');
    await setLimit(speedLimit(page), '0.32');
    await setLimit(corneringLimit(page), '0.030');
    assert.equal(await page.locator('#status').textContent(), 'Draft settings');
    const editTime = await page.locator('#elapsed').textContent();
    await page.waitForTimeout(200);
    assert.equal(await page.locator('#elapsed').textContent(), editTime);
    assert(await ghost.isHidden());
    assert.equal(await runTrack.getAttribute('id'), 'playback-toggle');
    assert(await toolbarPlayback.isEnabled());
    await runTrack.click();
    await ready(page);
    assert.equal(await route(), initialRoute);
    assert.equal(await targetSpeed(page, 1000), 0.32);
    await page.getByRole('button', { name: 'Run from here' }).click();
    await ready(page);
    assert.equal(await targetSpeed(page, 400), 0.32);
    await page.getByRole('button', { name: 'Reset limits' }).click();
    assert.equal(await page.locator('#speed-limit-value').textContent(), '1.50 m/s');
    assert.equal(await page.locator('#cornering-limit-value').textContent(), '0.300 g');
    await runTrack.click();
    await ready(page);

    await scrub(page, 1800);
    const heldTime = await page.locator('#elapsed').textContent();
    await page.locator('#track-points [data-point="2"]').press('ArrowUp');
    assert.equal(await route(), initialRoute);
    assert(await ghost.isVisible());
    assert.notEqual(await draftRoute(), initialRoute);
    await page.waitForTimeout(240);
    assert.equal(await page.locator('#elapsed').textContent(), heldTime);
    assert.equal(await page.locator('#status').textContent(), 'Draft track');
    assert.deepEqual(await floor(), anchors);
    await page.getByRole('button', { name: 'Reset track' }).click();
    assert(await ghost.isHidden());
    assert.equal(await route(), initialRoute);
    const handle = await page.locator('#track-points [data-point="5"] .point-hit').boundingBox();
    const xHandle = handle.x + handle.width / 2;
    const yHandle = handle.y + handle.height / 2;
    await page.mouse.move(xHandle, yHandle);
    await page.mouse.down();
    await page.mouse.move(xHandle - 8, yHandle - 12, { steps: 4 });
    await page.mouse.up();
    assert.equal(await route(), initialRoute);
    const editedRoute = await draftRoute();
    assert.notEqual(editedRoute, initialRoute);
    assert.deepEqual(await floor(), anchors);
    assert.equal(await map.getAttribute('viewBox'), viewport);
    assert.equal(await footprint(), initialFootprint);
    await runTrack.click();
    await ready(page);
    assert(await ghost.isHidden());
    assert.equal(await route(), editedRoute);
    await scrub(page, 0);
    assert.match(await page.locator('#elapsed').textContent(), /^0\.0$/);

    await page.getByRole('button', { name: 'Reset track' }).click();
    assert.equal(await route(), editedRoute);
    assert.equal(await draftRoute(), initialRoute);
    await runTrack.click();
    await ready(page);
    assert.equal(await route(), initialRoute);
    const blank = await map.evaluate(svg => new DOMPoint(0, 0).matrixTransform(svg.getScreenCTM()).toJSON());
    await page.mouse.move(blank.x, blank.y);
    await page.mouse.down();
    await page.mouse.move(blank.x + 10, blank.y + 10);
    await page.mouse.up();
    assert.equal(await map.getAttribute('viewBox'), viewport);
    assert.equal(await route(), initialRoute);

    await scrub(page, 3000);
    const kartPose = async () => (await page.locator('#kart').getAttribute('transform'))
        .match(/-?\d+(?:\.\d+)?(?:e[+-]?\d+)?/gi).map(Number);
    const selected = await kartPose();
    await page.getByRole('button', { name: 'Run from here' }).click();
    await ready(page);
    await scrub(page, 0);
    assert.equal(await page.locator('#actual-speed').textContent(), '0.00 m/s');
    assert((await kartPose()).every((value, i) => Math.abs(value - selected[i]) < 1e-10));

    const timing = await coverage.evaluate(node => ({ ...node.dataset }));
    console.log('Chromium worker startup ' + timing.startupMs + ' ms, warm lap ' + timing.computeMs + ' ms.');

    const [onLane, translated] = await map.evaluate(svg => [0.3, 1.65].map(x =>
        new DOMPoint(x, 0.78).matrixTransform(svg.getScreenCTM()).toJSON()));
    await page.mouse.move(onLane.x, onLane.y);
    await page.mouse.down();
    await page.mouse.move(translated.x, translated.y, { steps: 4 });
    await page.mouse.up();
    assert(await ghost.isVisible());
    assert.equal(await route(), initialRoute);
    await runTrack.click();
    await ready(page);
    assert(await page.locator('#tracking-stop').isVisible());
    const lost = submissions.at(-1);
    assert.equal((await lost.response()).status(), 204);
    const loss = lost.postDataJSON();
    assert.equal(loss.projected.result.status, 'tracking_lost');
    if (process.env.MARIO_SIM_LOG_ROOT) {
        const events = await readFile(join(process.env.MARIO_SIM_LOG_ROOT, loss.run_id, 'events.csv'), 'utf8');
        assert(events.includes(loss.projected.camera.tracking_stop_ms.toFixed(1) + ',tracking_stop'));
        assert(events.trim().endsWith(',tracking_lost'));
    }
    await scrub(page, await page.locator('#timeline').getAttribute('max'));
    assert.equal(await page.locator('#status').textContent(), 'Tracking lost');
    assert.deepEqual(await floor(), anchors);
    assert.equal(await footprint(), initialFootprint);
    assert.equal(await map.getAttribute('viewBox'), viewport);
    assert.deepEqual(errors, []);
    await page.close();

    const mobile = await browser.newPage({ ...devices['Pixel 7'], ignoreHTTPSErrors: true });
    // Hold the initial calculation until a touch drag is already active.
    let releaseWorker;
    const workerGate = new Promise(resolve => { releaseWorker = resolve; });
    await mobile.route('**/sim-pkg/kart_phone_bg.wasm', async route => {
        await workerGate;
        await route.continue();
    });
    await mobile.goto(url, { waitUntil: 'domcontentloaded' });
    const touch = await mobile.context().newCDPSession(mobile);
    const sendTouch = (type, touchPoints) => touch.send('Input.dispatchTouchEvent', { type, touchPoints });
    const mobileHandle = mobile.locator('#track-points [data-point="4"] .point-hit');
    await mobileHandle.waitFor();
    const handleBox = await mobileHandle.boundingBox();
    const finger = { x: handleBox.x + handleBox.width / 2, y: handleBox.y + handleBox.height / 2 };
    const mobileRoute = await mobile.locator('#track-center').getAttribute('d');
    await sendTouch('touchStart', [finger]);
    releaseWorker();
    await mobile.locator(selector).waitFor();
    assert.equal(await mobile.locator('#playback-toggle').getAttribute('data-playing'), 'false');
    for (let step = 1; step <= 5; step++) {
        await sendTouch('touchMove', [{ x: finger.x + 2 * step, y: finger.y + 8 * step }]);
    }
    await sendTouch('touchEnd', []);
    assert(await mobile.locator('#ghost-track').isVisible());
    assert.equal(await mobile.locator('#track-center').getAttribute('d'), mobileRoute);
    assert.equal(await mobile.locator('#status').textContent(), 'Draft track');
    assert.equal(await mobile.locator('#playback-toggle').getAttribute('data-playing'), 'false');
    assert.equal(await mobile.evaluate(() => scrollY), 0);

    const lanePoint = await mobile.locator('#map').evaluate(svg =>
        new DOMPoint(0.3, 0.78).matrixTransform(svg.getScreenCTM()).toJSON());
    const beforeLaneDrag = await mobile.locator('#ghost-center').getAttribute('d');
    await sendTouch('touchStart', [{ x: lanePoint.x, y: lanePoint.y }]);
    for (let step = 1; step <= 5; step++) {
        await sendTouch('touchMove', [{ x: lanePoint.x + 4 * step, y: lanePoint.y + 5 * step }]);
    }
    await sendTouch('touchEnd', []);
    const movedDraft = await mobile.locator('#ghost-center').getAttribute('d');
    assert.notEqual(movedDraft, beforeLaneDrag);
    assert.equal(await mobile.locator('#track-center').getAttribute('d'), mobileRoute);
    const mobileMap = await mobile.locator('#map').boundingBox();
    assert(mobileMap.x >= 0 && mobileMap.x + mobileMap.width <= mobile.viewportSize().width);
    const mobileSlider = speedLimit(mobile);
    await mobileSlider.scrollIntoViewIfNeeded();
    const sliderBox = await mobileSlider.boundingBox();
    const thumb = {
        x: sliderBox.x + 8.5 + (sliderBox.width - 17) * (1.50 - 0.15) / (1.58 - 0.15),
        y: sliderBox.y + sliderBox.height / 2,
    };
    const scrollBeforeSliderDrag = await mobile.evaluate(() => scrollY);
    await sendTouch('touchStart', [thumb]);
    for (let step = 1; step <= 5; step++) {
        await sendTouch('touchMove', [{ x: thumb.x - 12 * step, y: thumb.y }]);
    }
    await sendTouch('touchEnd', []);
    assert(Number(await mobileSlider.inputValue()) < 1.45);
    assert.equal(await mobile.evaluate(() => scrollY), scrollBeforeSliderDrag);
    await setLimit(speedLimit(mobile), '0.32');
    assert.equal(await mobile.locator('#track-center').getAttribute('d'), mobileRoute);
    assert(await mobile.locator('#ghost-track').isVisible());
    assert.equal(await runButton(mobile).getAttribute('id'), 'playback-toggle');
    await runButton(mobile).tap();
    await ready(mobile);
    assert.equal(await mobile.locator('#track-center').getAttribute('d'), movedDraft);
    assert(await mobile.locator('#ghost-track').isHidden());
    assert.equal(await targetSpeed(mobile, 1000), 0.32);
    assert.match(await mobile.locator('.map-stage #forward-accel').textContent(), /^-?[0-9.]+ g$/);
    for (const width of [320, 390, 540]) {
        await mobile.setViewportSize({ width, height: 800 });
        const overflowing = await mobile.locator('.motor-readouts th').evaluateAll(cells => cells
            .filter(cell => {
                const bounds = cell.getBoundingClientRect();
                const text = document.createRange();
                text.selectNodeContents(cell);
                return Array.from(text.getClientRects()).some(line =>
                    line.left < bounds.left - 1 || line.right > bounds.right + 1);
            })
            .map(cell => cell.textContent));
        assert.deepEqual(overflowing, [], 'Motor labels must fit at ' + width + ' px');
    }
    await mobile.close();

    const sharp = [[0, 0], [.65, 0], [1.3, 0], [1.3, 1.3], [0, 1.3], [-1.3, 1.3], [-1.3, 0], [-.65, 0]];
    const reversing = await browser.newPage({ ignoreHTTPSErrors: true });
    const sharpLap = await reversing.request.post(new URL('/api/simulate', url).href, {
        data: { path: sharp, lane_width: 0.42, start: { x: 0, y: 0, yaw: 0 } },
    });
    assert(sharpLap.ok());
    const result = await sharpLap.json();
    assert.equal(result.status, 'completed');
    await reversing.route('**/sim-camera-worker.js*', route => route.abort());
    await reversing.route('**/api/demo', async route => {
        const response = await route.fetch();
        const data = await response.json();
        await route.fulfill({
            response,
            json: { ...data, course: { ...data.course, path: sharp, anchors: sharp, lane_width: 0.42 }, result },
        });
    });
    await reversing.goto(url);
    await reversing.locator('#reversal-legend').waitFor();
    assert.equal(await reversing.locator('#reversal-markers line').count(), 8);
    const brakingFrame = result.commands.find(frame =>
        frame.requested_pwm < -0.02 && frame.actual_speed_mps > 0.05 && frame.longitudinal_accel_g < -0.01);
    assert(brakingFrame);
    await scrub(reversing, brakingFrame.at_ms);
    assert.match(await reversing.locator('#requested-pwm').textContent(), /^-[0-9.]+%$/);
    assert.match(await reversing.locator('#forward-accel').textContent(), /^-[0-9.]+ g$/);
    const spike = result.commands.find(frame =>
        frame.requested_pwm < -0.02 && frame.actual_speed_mps > 0.05 && frame.longitudinal_accel_g < -0.10);
    assert(spike);
    await scrub(reversing, spike.at_ms);
    const reading = await reversing.locator('#forward-accel').textContent();
    assert(Number.parseFloat(reading) < 0 && Number.parseFloat(reading) > spike.longitudinal_accel_g / 2);
    await scrub(reversing, 0);
    await scrub(reversing, spike.at_ms);
    assert.equal(await reversing.locator('#forward-accel').textContent(), reading);
    await reversing.close();

    const fallback = await browser.newPage({ ignoreHTTPSErrors: true });
    await fallback.route('**/sim-pkg/kart_phone.js', route => route.abort());
    await fallback.route('**/kart-v5.glb', route => route.abort());
    await fallback.goto(url);
    await fallback.locator('#camera-coverage[data-source="fallback"]').waitFor();
    assert.match(await fallback.locator('#camera-coverage').textContent(), /Fast preview/);
    assert(await fallback.locator('#trace-metric option[value="age"]').isHidden());
    assert.equal(await fallback.locator('#map-model').textContent(), 'SVG map');
    let releaseResult;
    const resultGate = new Promise(resolve => { releaseResult = resolve; });
    await fallback.route('**/api/simulate', async route => {
        const response = await route.fetch();
        await resultGate;
        await route.fulfill({ response });
    }, { times: 1 });
    await setLimit(speedLimit(fallback), '0.28');
    const staleRequest = fallback.waitForRequest('**/api/simulate');
    await runButton(fallback).click();
    assert.equal((await staleRequest).postDataJSON().planner_limits.speed_mps, 0.28);
    await setLimit(speedLimit(fallback), '0.32');
    await setLimit(corneringLimit(fallback), '0.030');
    const staleResponse = fallback.waitForResponse('**/api/simulate');
    releaseResult();
    await staleResponse;
    await fallback.waitForTimeout(150);
    assert.equal(await fallback.locator('#status').textContent(), 'Draft settings');

    const fallbackRequest = fallback.waitForRequest('**/api/simulate');
    await runButton(fallback).click();
    assert.deepEqual((await fallbackRequest).postDataJSON().planner_limits,
        { speed_mps: 0.32, corner_accel_g: 0.03 });
    await ready(fallback);
    assert.equal(await targetSpeed(fallback, 1000), 0.32);
    await scrub(fallback, 2000);
    const restartRequest = fallback.waitForRequest('**/api/simulate');
    await fallback.getByRole('button', { name: 'Run from here' }).click();
    assert.deepEqual((await restartRequest).postDataJSON().planner_limits,
        { speed_mps: 0.32, corner_accel_g: 0.03 });
    await ready(fallback);
    await scrub(fallback, 0);
    assert.equal(await fallback.locator('#actual-speed').textContent(), '0.00 m/s');
    await fallback.close();
    // Deliver an already-computed worker response after a newer edit cancels it.
    const stale = await browser.newPage({ ignoreHTTPSErrors: true });
    await stale.addInitScript(() => {
        window.Worker = class extends Worker {
            set onmessage(handler) {
                super.onmessage = event => {
                    if (event.data.kind === 'result') window.releaseLap = () => handler(event);
                    else handler(event);
                };
            }
        };
    });
    let staleLogs = 0;
    stale.on('request', request => { if (request.url().endsWith('/api/runs')) staleLogs++; });
    await stale.goto(url);
    await stale.waitForFunction(() => window.releaseLap !== undefined);
    await setLimit(speedLimit(stale), '0.32');
    await stale.evaluate(() => window.releaseLap());
    await stale.waitForTimeout(100);
    assert.equal(staleLogs, 0);
    assert.equal(await stale.locator('#status').textContent(), 'Draft settings');
    await stale.close();
    console.log('Chromium verified track and limit edits, restart, fallback, longitudinal g and reversal markers.');
} finally {
    await browser.close();
}

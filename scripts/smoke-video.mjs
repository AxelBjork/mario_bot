import assert from 'node:assert/strict';
import { checkClips } from './smoke-clips.mjs';
import { readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { execFileSync } from 'node:child_process';
import { createRequire } from 'node:module';
import { initSync, synthetic_preview } from '../web/sim-pkg/kart_phone.js';

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.MARIO_PLAYWRIGHT_MODULE || 'playwright');
const [url, logs, server] = process.argv.slice(2);
const browser = await chromium.launch({ args: ['--enable-unsafe-swiftshader'] });
const page = await browser.newPage({ ignoreHTTPSErrors: true, viewport: { width: 1370, height: 940 } });
const errors = [];
page.on('pageerror', (e) => errors.push(e.message));
const source = (value) => page.selectOption('#video-source', value);
const wait = (selector, text) =>
  page.waitForFunction(
    ([selector, text]) => document.querySelector(selector).textContent.includes(text),
    [selector, text],
    { timeout: 10000 },
  );
const trace = async (action) => {
  const log = page.waitForResponse(
    (r) => r.url().endsWith('/api/runs') && r.request().postDataJSON().projected?.camera?.video,
    { timeout: 45000 },
  );
  await action();
  const response = await log;
  assert.equal(response.status(), 204, await response.text());
  const { run_id, projected } = response.request().postDataJSON();
  if (logs) {
    const path = join(logs, run_id);
    const load = async (file) => JSON.parse(await readFile(join(path, file)));
    const captures = await load('camera.json');
    assert.equal(captures.frames.length, projected.camera.frames.length);
    assert.equal(captures.video.source, projected.camera.video.source);
    const session = await load('session.json');
    assert.equal(
      session.profile.profile_id,
      captures.video.source === 'scene' ? 'synthetic-3d-v1' : 'synthetic-markers-v1',
    );
    if (server) {
      const replay = execFileSync(server, ['replay', join(path, 'session.json')], { encoding: 'utf8' });
      for (const tick of replay
        .trim()
        .split('\n')
        .map((line) => JSON.parse(line))) {
        for (const key of ['speed', 'steering'])
          assert(Math.abs(tick.computed[key] - tick.recorded[key]) < 1e-9);
      }
    }
  }
  const frames = projected.camera.frames;
  const timings = frames.map((f) => f.processing_ms).sort((a, b) => a - b);
  const percentile = (p) => timings[Math.ceil(timings.length * p) - 1].toFixed(1);
  console.log(
    projected.camera.video.source,
    projected.result.status,
    frames.length,
    'frames. Processing median',
    percentile(0.5),
    'ms, p95',
    percentile(0.95),
    'ms.',
  );
  return projected;
};

try {
  await page.goto(url);
  await page.waitForSelector('#video-source:enabled');
  await checkClips(page);
  await page.evaluate(() => (document.querySelector('#video-mode').value = 'batch'));
  const markers = await trace(() => source('markers'));
  assert.equal(markers.result.status, 'completed');
  assert(markers.camera.frames.every((f) => f.tags.length && f.view && f.motion));
  assert(new Set(markers.camera.frames.map((f) => f.view.x)).size > 40);
  await page.click('#playback-toggle');
  await page.locator('#timeline').evaluate((el) => {
    el.value = 1200;
    el.dispatchEvent(new Event('input'));
  });
  await wait('#sensor-time', '1.20');
  const download = page.waitForEvent('download');
  await page.click('#video-save');
  const file = await (await download).path();
  const repeat = await trace(() => page.setInputFiles('#video-load', file));
  assert.deepEqual(repeat.result.commands, markers.result.commands);
  await page.evaluate(() => {
    document.querySelector('#video-hide').value = 'kart';
    document.querySelector('#cam-noise').value = 4;
    document.querySelector('#cam-compression').value = 10;
    document.querySelector('#cam-blur').value = 2;
  });
  const loss = await trace(() => page.click('#video-run'));
  assert.equal(loss.result.status, 'tracking_lost');
  assert(loss.camera.tracking_stop_ms >= 1500);
  await page.evaluate(() => {
    document.querySelector('#video-hide').value = '';
    for (const key of ['noise', 'blur', 'compression']) document.querySelector('#cam-' + key).value = 0;
  });
  if (process.env.MARIO_TEST_3D) {
    const scene = await trace(() => source('scene'));
    assert.equal(scene.result.status, 'completed');
    assert(scene.camera.frames.some((f) => f.errors.position_mm < 10));
  }
  await page.evaluate(() => (document.querySelector('#video-mode').value = 'interactive'));
  if ((await page.inputValue('#video-source')) === 'markers') await page.click('#video-run');
  else await source('markers');
  await wait('#video-report', 'interactive');
  await wait('#sensor-time', '0.10');
  await page.click('#video-pause');
  await page.waitForTimeout(300);
  const paused = await page.textContent('#sensor-time');
  await page.waitForTimeout(200);
  assert.equal(await page.textContent('#sensor-time'), paused);
  await page.selectOption('#motion-preset', 'manual');
  await page.locator('#cam-x').press('End');
  const manual = await trace(() => page.click('#video-pause'));
  assert.equal(manual.result.status, 'tracking_lost');
  assert.equal(manual.camera.frames[0].motion.preset, 'handheld');
  assert.equal(manual.camera.frames.at(-1).motion.x, 5);
  const recording = page.waitForEvent('download');
  await page.click('#video-save');
  const recorded = await (await recording).path();
  const rerun = await trace(() => page.setInputFiles('#video-load', recorded));
  assert.deepEqual(rerun.result.commands, manual.result.commands);
  await page.click('#video-run');
  await page.click('#video-stop');
  let uploads = 0;
  page.on('request', (request) => {
    if (request.url().endsWith('/api/recordings')) uploads++;
  });
  await source('camera');

  const read = (path) => readFile(new URL(path, import.meta.url));
  initSync({ module: await read('../web/sim-pkg/kart_phone_bg.wasm') });
  const course = JSON.parse(await read('../examples/demo-course.json'));
  const { pose } = JSON.parse(await read('../examples/demo-pose.json'));
  const fixture = JSON.parse(
    synthetic_preview(JSON.stringify({ course, anchor_path: course.path }), JSON.stringify(pose), 0),
  );
  await page.evaluate(async (frame) => {
    const cv = await (await import('/vision.js')).default();
    const { createFrameVision } = await import('/frame-vision.js');
    const image = createFrameVision(cv).pixels(frame);
    const canvas = document.createElement('canvas');
    Object.assign(canvas, { width: frame.width, height: frame.height });
    const ctx = canvas.getContext('2d');
    setInterval(() => ctx.putImageData(image, 0, 0), 40);
    navigator.mediaDevices.getUserMedia = async () => {
      const stream = canvas.captureStream(25);
      stream.getVideoTracks()[0].getSettings = () => ({
        deviceId: 'live',
        facingMode: 'environment',
        resizeMode: 'none',
        zoom: 1,
      });
      return stream;
    };
    window.makeMovie = async () => {
      const stream = canvas.captureStream(25);
      const recorder = new MediaRecorder(stream, { mimeType: 'video/webm' });
      const chunks = [];
      recorder.ondataavailable = (e) => chunks.push(e.data);
      const done = new Promise((resolve) => (recorder.onstop = resolve));
      recorder.start();
      await new Promise((resolve) => setTimeout(resolve, 2000));
      recorder.stop();
      await done;
      stream.getTracks().forEach((t) => t.stop());
      const data = new DataTransfer();
      data.items.add(new File(chunks, 'movie.webm', { type: 'video/webm' }));
      const input = document.querySelector('#movie');
      input.files = data.files;
      const file = input.files[0];
      input.dispatchEvent(new Event('change'));
      return Array.from(new Uint8Array(await file.arrayBuffer()));
    };
  }, fixture.frame);
  fixture.course.stream = {
    deviceId: 'different-origin',
    width: 960,
    height: 720,
    facingMode: 'environment',
    resizeMode: 'none',
    zoom: 1,
  };
  await page.setInputFiles('#media-course', {
    name: 'fixture.json',
    mimeType: 'application/json',
    buffer: Buffer.from(JSON.stringify(fixture.course)),
  });
  await wait('#media-hint', 'Course loaded');
  await page.click('#camera-open');
  await wait('#video-report', 'Stream mismatch');
  await page.check('#same-lens');
  await wait('#mock-target', 'Mock target');
  await wait('#video-report', 'Rear axle');
  await wait('#clip-state', 'Buffering');
  const measure = async () =>
    page.evaluate(async () => {
      const samples = [];
      const stats = document.querySelector('#sensor-stats');
      const observer = new MutationObserver(() => {
        const match = stats.textContent.match(/(\d+) ms age/);
        if (match) samples.push(Number(match[1]));
      });
      observer.observe(stats, { childList: true });
      const seconds = 6;
      await new Promise((resolve) => setTimeout(resolve, seconds * 1000));
      observer.disconnect();
      samples.sort((a, b) => a - b);
      return {
        fps: samples.length / seconds,
        median: samples[Math.floor(samples.length / 2)],
        p95: samples[Math.floor(samples.length * 0.95)],
      };
    });
  const enabled = await measure();
  await wait('#clip-state', 'Buffering');
  await page.click('#media-stop');
  await page.waitForSelector('#clip-panel:visible');
  await page.click('#clip-preview');
  await page.waitForFunction(() => document.querySelector('#clip-player').currentTime > 0);
  const duration = await page.evaluate(() => document.querySelector('#clip-player').duration);
  assert(duration > 4 && duration < 120);
  assert.equal(uploads, 0);
  await page.route('**/api/recordings', (route) => route.fulfill({ status: 429, body: 'Busy' }), {
    times: 1,
  });
  await page.click('#clip-save');
  await wait('#movie-status', 'Save unconfirmed');
  const posted = page.waitForResponse((r) => r.url().endsWith('/api/recordings') && r.status() === 201);
  await page.click('#clip-save');
  const live = await (await posted).json();
  assert.match(live.name, /^live\/[^/]+\.(mp4|webm)$/);
  await wait('#movie-status', 'Saved and verified');
  await page.click('#clip-save');
  await wait('#movie-status', 'Already saved and verified');
  await page.click('#clip-discard');
  await page.uncheck('#clip-enabled');
  await page.click('#camera-open');
  await wait('#sensor-stats', 'ms age');
  const disabled = await measure();
  console.log('Generated camera performance, buffering on', enabled, 'off', disabled);
  assert(enabled.fps > 0 && disabled.fps > 0);
  assert.equal(uploads, 3);
  assert.equal(await page.evaluate(() => localStorage.getItem('kart.liveBuffer')), 'off');
  await page.check('#clip-enabled');
  await wait('#clip-state', 'Buffering');
  // A camera interruption should keep the clip even when the stream is gone.
  await page.evaluate(() =>
    document.querySelector('#media-input').srcObject.getVideoTracks()[0].dispatchEvent(new Event('ended')),
  );
  await page.waitForSelector('#clip-panel:visible');
  await wait('#video-report', 'Camera ended');
  const prompt = page.waitForEvent('dialog');
  const switchCamera = page.click('#camera-open');
  await (await prompt).dismiss();
  await switchCamera;
  assert(await page.isVisible('#clip-panel'));
  await page.click('#clip-discard');
  await source('file');
  assert(await page.evaluate(() => !document.querySelector('#media-input').srcObject));
  if (logs) {
    await page.uncheck('#save-movie');
    await page.setInputFiles('#movie', join(logs, '../../videos', live.name));
    await wait('#video-report', 'Rear axle');
    await page.click('#analyze-file');
    await wait('#media-hint', 'Analyzed');
    await page.check('#save-movie');
  }
  uploads = 0;
  const saved = page.waitForResponse((response) => response.url().endsWith('/api/recordings'));
  const original = Buffer.from(await page.evaluate(() => window.makeMovie()));
  const receipt = await (await saved).json();
  await wait('#movie-status', 'Saved and verified');
  assert.equal(receipt.bytes, original.length);
  if (logs) assert.deepEqual(await readFile(join(logs, '../../videos', receipt.name)), original);
  await wait('#mock-target', 'Mock target');
  await page.click('#movie-next');
  await page.waitForFunction(() => document.querySelector('#media-input').paused);
  await page.click('#movie-reset');
  await wait('#video-report', 'Rear axle');
  await page.waitForFunction(() => Number.isFinite(document.querySelector('#media-input').duration));
  const inspect = async () => {
    await page.click('#analyze-file');
    await wait('#media-hint', 'Analyzed');
    return page.textContent('#mock-target');
  };
  const first = await inspect();
  assert.match(first, /Mock target/);
  assert.equal(await inspect(), first);
  const clip = { name: 'another-name.webm', mimeType: 'video/webm', buffer: original };
  await page.setInputFiles('#movie', clip);
  await wait('#movie-status', 'Already saved and verified');
  await page.uncheck('#save-movie');
  await page.setInputFiles('#movie', clip);
  await wait('#movie-status', 'Local playback only');
  await wait('#video-report', 'Rear axle');
  assert.equal(uploads, 2);
  await page.setViewportSize({ width: 390, height: 844 });
  assert(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
  await source('fast');
  assert(await page.evaluate(() => !document.querySelector('#media-input').getAttribute('src')));
  assert.deepEqual(errors, []);
  console.log(
    'Video lab passed moving pixels, playback, scenario repeat, faults, camera stream, verified WebM upload, retry and local playback.',
  );
} catch (error) {
  console.error(
    errors,
    await page.evaluate(() =>
      [
        'clip-state',
        'clip-error',
        'movie-status',
        'video-report',
        'status',
        'media-hint',
        'mock-target',
        'sensor-time',
      ].map((id) => document.getElementById(id).textContent),
    ),
  );
  throw error;
} finally {
  await browser.close();
}

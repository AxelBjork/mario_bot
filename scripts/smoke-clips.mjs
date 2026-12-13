import assert from 'node:assert/strict';
import { ClipBuffer, ClipHealth } from '../web/clip-buffer.js';

const rolling = new ClipBuffer();
const tiny = new ClipBuffer(12);
for (let i = 0; i < 1300; i++) {
  const packet = {
    timestamp: i * 100000,
    duration: 100000,
    type: i % 10 ? 'delta' : 'key',
    data: new Uint8Array(1),
  };
  rolling.push(packet);
  tiny.push(packet);
  assert(tiny.bytes <= 12 && tiny.packets[0].type === 'key');
  assert(rolling.duration <= 120);
}
for (const seconds of [30, 60, 120]) {
  const packets = rolling.select(seconds);
  assert.equal(packets[0].type, 'key');
  assert.equal(packets[0].timestamp, (130 - seconds) * 1e6);
  assert.equal(packets.length, seconds * 10);
}
for (const overload of ['detector', 'encoder']) {
  const health = new ClipHealth(0);
  for (const time of [3000, 6000]) {
    health.ages = Array(30).fill(overload === 'detector' ? 160 : 25);
    health.attempts = 30;
    health.skipped = overload === 'encoder' ? 10 : 0;
    assert.equal(health.check(time), time === 6000 ? 'suspend' : undefined);
    assert.equal(health.fps, 10);
  }
}

// Exercise a real worker with accelerated media timestamps, independently of
// the simulated track. No uploaded fixtures or wall-clock two-minute wait.
export async function checkClips(page) {
  for (const mode of ['unavailable', 'vp8', 'auto']) {
    const result = await page.evaluate(async (mode) => {
      const setup =
        mode === 'unavailable'
          ? 'self.VideoEncoder = undefined;'
          : mode === 'vp8'
            ? 'const probe = VideoEncoder.isConfigSupported.bind(VideoEncoder); VideoEncoder.isConfigSupported = options => options.codec === "vp8" ? probe(options) : Promise.resolve({supported:false});'
            : '';
      const source = await (await fetch('/clip-worker.js')).text();
      const url = URL.createObjectURL(new Blob([setup, '\n', source], { type: 'text/javascript' }));
      const worker = new Worker(url, { type: 'module' });
      const message = (data, transfer = []) =>
        new Promise((resolve, reject) => {
          worker.onerror = (e) => reject(Error(e.message));
          worker.onmessage = ({ data }) => {
            if (data.kind === 'tick') return;
            if (data.kind === 'error') reject(Error(data.message));
            else resolve(data);
          };
          worker.postMessage(data, transfer);
        });
      try {
        const first = await message({ kind: 'start', width: 320, height: 240 });
        if (first.kind === 'stopped') return first.reason;
        const canvas = document.createElement('canvas');
        Object.assign(canvas, { width: 320, height: 240 });
        const ctx = canvas.getContext('2d');
        for (let i = 0; i < 1250; i++) {
          ctx.fillStyle = i % 2 ? 'navy' : 'green';
          ctx.fillRect(0, 0, 320, 240);
          ctx.fillStyle = 'white';
          ctx.fillText(String(i), 50, 50);
          const frame = new VideoFrame(canvas, { timestamp: i * 100000, duration: 100000 });
          const ack = await message({ kind: 'frame', frame }, [frame]);
          if (ack.kind !== 'ack') throw Error(JSON.stringify(ack));
          if (ack.skipped) await new Promise((resolve) => setTimeout(resolve, 2));
        }
        const { duration, bytes } = await message({ kind: 'stop' });
        const clips = [];
        for (const seconds of [30, 60, 120]) {
          const clip = await message({ kind: 'package', seconds });
          const player = document.createElement('video');
          player.muted = true;
          player.src = URL.createObjectURL(new Blob([clip.data], { type: clip.type }));
          await player.play();
          await new Promise((resolve, reject) => {
            player.onseeked = resolve;
            player.onerror = reject;
            player.currentTime = seconds / 2;
          });
          player.pause();
          clips.push({ seconds, duration: player.duration, type: clip.type });
          URL.revokeObjectURL(player.src);
        }
        return { duration, bytes, clips };
      } finally {
        worker.terminate();
        URL.revokeObjectURL(url);
      }
    }, mode);
    if (mode === 'unavailable') {
      assert.match(result, /unavailable/);
      continue;
    }
    assert(
      result.duration > 117 && result.duration <= 120 && result.bytes <= 48 * 1024 ** 2,
      JSON.stringify(result),
    );
    for (const clip of result.clips) {
      assert(clip.duration > clip.seconds - 2 && clip.duration <= clip.seconds + 0.01, JSON.stringify(clip));
      if (mode === 'vp8') assert.equal(clip.type, 'video/webm');
    }
    console.log(
      result.clips[0].type,
      'rolling clip durations',
      result.clips.map((c) => c.duration),
    );
  }
}

// Bundled as a dedicated worker. No camera, audio or network access is needed here.
import {
  BufferTarget,
  EncodedPacket,
  EncodedVideoPacketSource,
  Mp4OutputFormat,
  Output,
  WebMOutputFormat,
} from 'mediabunny';
import { ClipBuffer } from './clip-buffer.js';

const buffer = new ClipBuffer();
let encoder,
  codec,
  config,
  stopping = false,
  keyAt = -Infinity,
  lastTick = -1;

function output(chunk, metadata) {
  if (metadata?.decoderConfig) config = metadata.decoderConfig;
  const data = new Uint8Array(chunk.byteLength);
  chunk.copyTo(data);
  buffer.push({
    type: chunk.type,
    timestamp: chunk.timestamp,
    duration: chunk.duration || 66667,
    data,
    config,
  });
  const tick = Math.floor(chunk.timestamp / 1e6);
  if (tick !== lastTick) {
    lastTick = tick;
    postMessage({ kind: 'tick', duration: buffer.duration });
  }
}

async function start({ width, height }) {
  if (typeof VideoEncoder === 'undefined') return stop('Video encoding unavailable.');
  for (const hardwareAcceleration of ['prefer-hardware', 'no-preference']) {
    for (const format of ['avc1.420028', 'vp8']) {
      const options = {
        codec: format,
        width,
        height,
        bitrate: 2500000,
        framerate: 15,
        latencyMode: 'realtime',
        hardwareAcceleration,
      };
      if (format !== 'vp8') options.avc = { format: 'avc' };
      try {
        const { supported } = await VideoEncoder.isConfigSupported(options);
        if (stopping) return;
        if (!supported) continue;
        codec = format === 'vp8' ? 'vp8' : 'avc';
        encoder = new VideoEncoder({ output, error: () => stop('Encoder stopped unexpectedly.') });
        encoder.configure(options);
        postMessage({ kind: 'ready' });
        return;
      } catch {
        if (encoder && encoder.state !== 'closed') encoder.close();
      }
    }
  }
  await stop('No supported recording codec.');
}

function encode(frame) {
  try {
    if (stopping) return;
    if (encoder.encodeQueueSize >= 2) return postMessage({ kind: 'ack', skipped: true });
    const keyFrame = frame.timestamp - keyAt >= 1000000;
    encoder.encode(frame, { keyFrame });
    if (keyFrame) keyAt = frame.timestamp;
    postMessage({ kind: 'ack' });
  } catch {
    stop('Could not encode camera frames.');
  } finally {
    frame.close();
  }
}

async function stop(reason) {
  if (stopping) return;
  stopping = true;
  if (encoder?.state === 'configured') {
    try {
      await encoder.flush();
    } catch {
      reason ||= 'Last frames could not be encoded.';
    }
    if (encoder.state !== 'closed') encoder.close();
  }
  postMessage({ kind: 'stopped', reason, duration: buffer.duration, bytes: buffer.bytes });
}

async function packageClip(seconds) {
  const packets = buffer.select(seconds);
  const first = packets[0];
  const mp4 = codec === 'avc';
  const target = new BufferTarget();
  const output = new Output({ format: mp4 ? new Mp4OutputFormat() : new WebMOutputFormat(), target });
  const source = new EncodedVideoPacketSource(codec);
  output.addVideoTrack(source);
  await output.start();
  for (let i = 0; i < packets.length; i++) {
    const p = packets[i];
    const duration = packets[i + 1] ? packets[i + 1].timestamp - p.timestamp : p.duration;
    const packet = new EncodedPacket(
      p.data,
      p.type,
      (p.timestamp - first.timestamp) / 1e6,
      duration / 1e6,
      i,
    );
    await source.add(
      packet,
      i === 0 || p.config !== packets[i - 1].config ? { decoderConfig: p.config } : undefined,
    );
  }
  await output.finalize();
  postMessage({ kind: 'clip', data: target.buffer, type: mp4 ? 'video/mp4' : 'video/webm' }, [target.buffer]);
}

self.onmessage = ({ data }) => {
  switch (data.kind) {
    case 'start':
      start(data).catch(() => stop('Encoder unavailable.'));
      break;
    case 'frame':
      encode(data.frame);
      break;
    case 'stop':
      stop(data.reason);
      break;
    case 'package':
      packageClip(data.seconds).catch((e) => postMessage({ kind: 'error', message: e.message }));
      break;
  }
};

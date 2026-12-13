import { liveClips } from './live-clips.js';
import { CameraFeed, compatible } from './camera.js';

const el = (id) => document.getElementById(id);
const hint = (message) => (el('media-hint').textContent = message);
const target = (message) => (el('mock-target').textContent = message);
const now = () => performance.now();

// The File is streamed separately from the local decoder. Closing playback
// or losing codec support must not discard an upload in progress.
function saveRecording(file, live = false) {
  const status = el('movie-status');
  const picker = el('movie');
  const save = el('save-movie');
  status.hidden = false;
  status.removeAttribute('data-error');
  if (!live && !save.checked) {
    status.textContent = 'Local playback only · no copy sent.';
    return;
  }
  function failed(reason) {
    status.setAttribute('data-error', '');
    status.textContent =
      'Save unconfirmed. ' +
      reason +
      (live ? ' Tap Save to server to retry.' : ' Keep the original and select it again to retry.');
  }
  if (file.size > 4 * 1024 ** 3) return failed('Video exceeds 4 GiB.');
  if (picker.disabled) return failed('Another upload is in progress.');
  return new Promise((resolve) => {
    let verified = false;
    const request = new XMLHttpRequest();
    request.open('POST', '/api/recordings');
    request.setRequestHeader('X-Save-Recording', '1');
    if (live) request.setRequestHeader('X-Recording-Source', 'live');
    request.upload.onprogress = ({ loaded }) => {
      status.textContent = 'Uploading ' + Math.floor((100 * loaded) / file.size) + '% · keep this page open.';
    };
    request.upload.onload = () => {
      status.textContent = 'Verifying on the server… Keep this page open.';
    };
    request.onerror = () => failed('Connection lost.');
    request.onabort = () => failed('Upload interrupted.');
    request.onload = () => {
      if (request.status !== 201 && request.status !== 200) return failed(request.responseText);
      try {
        const { name, bytes, duplicate } = JSON.parse(request.responseText);
        if (bytes !== file.size || !name) return failed('Unexpected server receipt.');
        verified = true;
        status.textContent =
          (duplicate ? 'Already saved and verified' : 'Saved and verified') +
          ' on the server · ' +
          bytes.toLocaleString() +
          ' bytes · ' +
          name;
      } catch {
        failed('Invalid server receipt.');
      }
    };
    request.onloadend = () => {
      picker.disabled = save.disabled = false;
      resolve(verified);
    };
    picker.disabled = save.disabled = true;
    status.textContent = 'Uploading… Keep this page open.';
    try {
      request.send(file);
    } catch {
      picker.disabled = save.disabled = false;
      failed('Could not send this video.');
      resolve(false);
    }
  });
}

// The simulator never imports the radio or requests Bluetooth access.
export function mediaLab(note) {
  const video = el('media-input');
  const device = el('camera-device');
  const clips = liveClips(video, (blob) => saveRecording(blob, true));
  const feed = new CameraFeed(video, el('sensor-overlay'), receive, failed);
  const canvas = el('media-map');
  const ctx = canvas.getContext('2d');
  let kind,
    course,
    controller,
    wasm,
    history,
    latest,
    total,
    epoch,
    lastTime,
    generation = 0;

  function map(pose) {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    if (!course) return;
    const points = course.path.concat(Object.values(course.floor.tags).map((t) => [t.x, t.y]));
    const xs = points.map((p) => p[0]),
      ys = points.map((p) => p[1]);
    const cx = (Math.min(...xs) + Math.max(...xs)) / 2,
      cy = (Math.min(...ys) + Math.max(...ys)) / 2;
    const scale = Math.min(
      820 / Math.max(0.1, Math.max(...xs) - Math.min(...xs)),
      590 / Math.max(0.1, Math.max(...ys) - Math.min(...ys)),
    );
    const X = (x) => 480 + (x - cx) * scale,
      Y = (y) => 360 - (y - cy) * scale;
    ctx.beginPath();
    for (const [x, y] of course.path) ctx.lineTo(X(x), Y(y));
    ctx.closePath();
    ctx.lineJoin = 'round';
    ctx.lineWidth = course.lane_width * scale;
    ctx.strokeStyle = '#425878';
    ctx.stroke();
    ctx.lineWidth = 3;
    ctx.strokeStyle = '#f8ca49';
    ctx.stroke();
    ctx.font = '24px system-ui';
    ctx.fillStyle = '#b9e2ff';
    for (const [id, p] of Object.entries(course.floor.tags)) {
      ctx.fillRect(X(p.x) - 7, Y(p.y) - 7, 14, 14);
      ctx.fillText(id, X(p.x) + 12, Y(p.y));
    }
    if (pose) {
      ctx.save();
      ctx.translate(X(pose.x), Y(pose.y));
      ctx.rotate(-pose.yaw);
      ctx.fillStyle = '#64ffab';
      ctx.beginPath();
      ctx.moveTo(24, 0);
      ctx.lineTo(-14, -14);
      ctx.lineTo(-14, 14);
      ctx.fill();
      ctx.restore();
    }
  }

  function reset() {
    controller?.free();
    controller = null;
    lastTime = null;
    latest = null;
    target('Mock output only · waiting for a valid pose');
    map();
  }
  function close() {
    generation++;
    clips.stop();
    feed.stop();
    el('confirm-lens').hidden = true;
    el('same-lens').checked = false;
    feed.setCourse(course);
    reset();
    history = [];
    total = 0;
    epoch = now();
    el('sensor-stats').textContent = '';
    el('sensor-time').textContent = 'Ready';
  }
  function failed(message) {
    close();
    note(message);
  }
  function open(source) {
    kind = source;
    const file = kind === 'file';
    device.hidden = el('camera-open').hidden = file;
    video.controls = file;
    el('clip-controls').hidden = file;
    el('media-stop').textContent = file ? 'Close' : 'Stop camera';
    el('save-option').hidden = el('movie-picker').hidden = el('movie-controls').hidden = !file;
    hint(
      'Load a calibrated course JSON from the phone app for pose and mock commands.' +
        (file ? '' : ' Recent footage stays here until you save it. Reloading clears it.'),
    );
    note(file ? 'Choose a local recording.' : 'Select Start camera to grant access.');
    setCourse();
  }
  function setCourse() {
    // A recording carries no live device identity. Require matching dimensions.
    feed.finishAnalysis();
    let calibrated = course;
    if (course && kind === 'file') calibrated = { ...course, stream: undefined };
    if (course?.stream && kind === 'camera' && feed.stream && el('same-lens').checked) {
      calibrated = { ...course, stream: { ...course.stream, deviceId: feed.stream.deviceId } };
    }
    feed.setCourse(calibrated);
    reset();
  }
  function receive(frame, dropped, processing) {
    const file = kind === 'file';
    const at = file ? frame.captured_ms : now();
    if (!file) clips.observe(at - frame.captured_ms);
    if (lastTime != null && at < lastTime) reset();
    lastTime = at;
    if (file) {
      history.push(at / 1000);
      if (history.length > 600) history.shift();
    }
    // Camera identifiers can differ between HTTPS origins. Allow an explicit
    // mock-only match of the identifier, retaining zoom, crop and size checks.
    el('confirm-lens').hidden = !!(
      file ||
      !course?.stream ||
      feed.stream.deviceId === course.stream.deviceId
    );
    const match = compatible(feed.course, feed.stream);
    if (!match) frame.pose = null;
    if (!file && (at - frame.captured_ms >= 250 || at < frame.captured_ms)) frame.pose = null;
    const pose = frame.pose;
    map(pose);
    el('sensor-time').textContent =
      (frame.captured_ms / 1000).toFixed(2) + ' s · ' + frame.width + ' × ' + frame.height;
    note(
      !course
        ? 'Detecting tags · no calibration'
        : !match
          ? 'Stream mismatch. Check calibration and dimensions.'
          : pose
            ? 'Rear axle ' +
              pose.x.toFixed(3) +
              ', ' +
              pose.y.toFixed(3) +
              ' m · ' +
              ((pose.yaw * 180) / Math.PI).toFixed(1) +
              '°'
            : 'Need two floor tags and a kart fit',
    );
    el('sensor-stats').textContent =
      frame.tags.length +
      ' tags · ' +
      processing.toFixed(1) +
      ' ms processing · ' +
      ((++total * 1000) / Math.max(1, now() - epoch)).toFixed(1) +
      ' fps · ' +
      dropped +
      ' dropped' +
      (file ? '' : ' · ' + Math.round(at - frame.captured_ms) + ' ms age');
    try {
      if (!controller && pose) {
        controller = new wasm.LiveController(JSON.stringify(course), 'local-video', undefined);
        controller.arm(frame.captured_ms);
      }
      if (!controller) return;
      if (pose && controller.observe(at, frame.captured_ms, JSON.stringify(pose))) latest = frame.captured_ms;
      const tick = JSON.parse(controller.tick(at));
      target(
        tick.state === 'armed' && latest != null
          ? 'Mock target · ' +
              tick.target.speed.toFixed(2) +
              ' m/s · ' +
              ((tick.target.steering * 180) / Math.PI).toFixed(1) +
              '° · pose age ' +
              Math.round(at - latest) +
              ' ms'
          : 'Mock stopped · ' + tick.state + ' · restart or seek to reset',
      );
    } catch (error) {
      failed(error.message);
    }
  }
  async function start(file) {
    if (!file && !clips.prepare()) {
      if (feed.stream) device.value = feed.stream.deviceId;
      return;
    }
    close();
    const id = generation;
    setCourse();
    note('Opening video…');
    await feed.start({ file, device: device.value, onSeek: reset });
    if (id !== generation || file || !feed.stream) return;
    clips.start();
    const devices = await navigator.mediaDevices.enumerateDevices().catch(() => []);
    if (id !== generation) return;
    device.replaceChildren(new Option('Default rear camera', ''));
    for (const d of devices.filter((d) => d.kind === 'videoinput')) {
      device.add(new Option(d.label || 'Camera ' + device.length, d.deviceId));
    }
    device.value = feed.stream.deviceId;
  }
  el('same-lens').onchange = setCourse;
  el('media-course').onchange = async (e) => {
    const [file] = e.target.files;
    e.target.value = '';
    if (!file) return;
    try {
      const text = await file.text();
      if (!wasm) {
        const module = await import('./sim-pkg/kart_phone.js');
        await module.default();
        wasm = module;
      }
      wasm.validate_course(text);
      course = JSON.parse(text);
      el('same-lens').checked = false;
      setCourse();
      hint(
        'Course loaded · ' +
          course.camera.width +
          ' × ' +
          course.camera.height +
          ' · ' +
          Object.keys(course.floor.tags).length +
          ' floor anchors',
      );
    } catch (error) {
      hint(error.message);
    }
  };
  el('camera-open').onclick = () => start().catch((e) => failed(e.message));
  device.onchange = el('camera-open').onclick;
  el('media-stop').onclick = () => failed('Closed');
  el('save-movie').onchange = () => {
    el('movie-action').textContent = el('save-movie').checked ? 'Open & save video' : 'Open locally';
  };
  el('movie').onchange = (e) => {
    const [file] = e.target.files;
    e.target.value = '';
    if (!file) return;
    start(file).catch((e) => failed(e.message));
    saveRecording(file);
  };
  const analyze = el('analyze-file');
  function analyzing(active) {
    analyze.textContent = active ? 'Cancel analysis' : 'Analyze at 10 Hz';
    for (const id of ['movie-reset', 'movie-back', 'movie-next', 'movie-rate']) el(id).disabled = active;
  }
  analyze.onclick = () => {
    if (feed.analysis) return feed.finishAnalysis();
    try {
      reset();
      total = 0;
      epoch = now();
      history = [];
      feed.analyzeFile((message) => {
        analyzing(false);
        hint(message);
      });
      analyzing(true);
      hint('Analyzing a fixed sample every 100 ms…');
    } catch (error) {
      hint(error.message);
    }
  };
  el('movie-rate').onchange = (e) => {
    video.playbackRate = Number(e.target.value);
  };
  el('movie-reset').onclick = () => {
    if (feed.fileUrl) {
      video.currentTime = 0;
      video.play().catch((e) => failed(e.message));
    }
  };
  el('movie-back').onclick = () => {
    if (!feed.fileUrl) return;
    video.pause();
    const t = video.currentTime;
    const previous = history.filter((v) => v < (lastTime ?? t * 1000) / 1000 - 0.001);
    video.currentTime = Math.max(0, previous.at(-1) ?? t - 1 / 30);
  };
  el('movie-next').onclick = () => {
    if (!feed.fileUrl) return;
    video.pause();
    const id = generation;
    video.requestVideoFrameCallback(() => {
      if (id === generation) video.pause();
    });
    video.play().catch((e) => {
      if (id === generation) failed(e.message);
    });
  };
  video.addEventListener('loadedmetadata', () => {
    if (feed.fileUrl) video.playbackRate = Number(el('movie-rate').value);
  });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden && (feed.stream || feed.fileUrl)) failed('Video closed while hidden');
  });
  setInterval(() => {
    if (kind === 'camera' && controller && latest != null && now() - latest >= 250) {
      controller.tick(now());
      latest = null;
      target('Mock stopped · stale pose · restart to reset');
      map();
    }
  }, 50);
  return { open, close };
}

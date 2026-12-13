import init, { start, hub_protocol, hub_feedback, motor_packet, LiveController } from './pkg/kart_phone.js';
import { CameraFeed, compatible } from './camera.js';
import { courseEditor, download } from './course.js';
import { connectHub, mockHub } from './hub.js';
import { MotorGuard } from './motor.js';

const el = id => document.getElementById(id);
const clock = () => performance.now();
const status = text => el('status').textContent = text;
const notice = text => el('notice').textContent = text;
let guard, physical = false, connecting = false, connection = 0;
let course, latest, editor, live, manual, timer, recording, protocol;
let held = null, accepted = 0;
const feed = new CameraFeed(el('video'), el('overlay'), observation, cameraFailed);

function cameraFailed(message) {
    stop(message);
    latest = null;
    el('camera').textContent = 'Start camera';
    el('tracking').textContent = message;
    el('pose').textContent = 'No camera';
}

function observation(frame, dropped, processing) {
    const now = clock();
    const age = now - frame.captured_ms;
    if (age < 0 || age >= 250) frame.pose = null;
    latest = frame;
    el('tracking').textContent = frame.width + ' × ' + frame.height + ' · ' + frame.tags.length
        + ' tags · ' + Math.round(age) + ' ms age · ' + Math.round(processing) + ' ms processing · ' + dropped + ' dropped';
    const pose = frame.pose;
    el('pose').textContent = pose ? 'Rear axle ' + pose.x.toFixed(3) + ', ' + pose.y.toFixed(3)
        + ' m · ' + (pose.yaw * 180 / Math.PI).toFixed(1) + '°'
        : !course ? 'Load a course for tracking' : compatible(course, feed.stream)
            ? 'Need two floor tags and a valid kart fit' : 'Stream mismatch. Check lens, zoom, crop and dimensions.';
    editor.draw(pose);
    if (live && guard.state === 'armed' && pose) {
        try {
            if (live.observe(now, frame.captured_ms, JSON.stringify(pose))) accepted++;
            else el('pose').textContent += ' · fix rejected';
        } catch (error) { stop(error.message); }
    }
}

function report(data) {
    const f = data?.feedback;
    if (f && live && guard.state === 'armed') {
        try { live.feedback(clock(), JSON.stringify(f)); }
        catch (error) { stop(error.message); }
    }
    guard.report(data);
    el('ble').textContent = guard.link.name + (f ? ' · ' + f.volts.toFixed(2) + ' V · PU3 ' + f.steering
        + ' · ' + (f.healthy ? 'healthy' : 'check battery, errors and motor type') : ' · invalid status');
}

function stop(reason = 'Operator stop') {
    held = null;
    if (guard?.active) guard.stop(reason);
    el('confirm').checked = false;
}

function controlTick() {
    try {
        if (document.hidden) return stop('Page hidden');
        if (!guard.check() || guard.state !== 'armed') return;
        const now = clock();
        if (manual) {
            if (held === null) return stop('Released');
            guard.submit(manual, now);
            return;
        }
        const { state, target, reference, pose, captured } = JSON.parse(live.tick(now));
        if (state !== 'armed') return stop('Tracking or controller fault');
        if (!pose || accepted < 2) return; // Require two fresh fixes after setup.
        if (target.speed <= 0 || (!reference.pf5 && !reference.pf6)) return stop('No feasible forward target');
        el('target').textContent = target.speed.toFixed(2) + ' m/s · ' + (target.steering * 180 / Math.PI).toFixed(1)
            + '° · PF5 ' + reference.pf5 + ' · PF6 ' + reference.pf6 + ' · PU3 ' + reference.steering;
        guard.submit(reference, now, captured + 250);
    } catch (error) { stop(error.message); }
}

const hooks = {
    armed() {
        if (document.hidden || (manual && held === null)) return stop('Arming cancelled');
        accepted = 0;
        live?.arm(clock());
        status((physical ? 'BuWizz' : 'Mock') + (manual ? ' · Bench pulse' : ' · Automatic'));
        timer = setInterval(controlTick, 40);
        controlTick();
    },
    stopping(reason) {
        clearInterval(timer);
        status('Stopping · ' + reason);
        held = null;
        live?.stop(clock(), reason);
    },
    written(reference, at, error) {
        live?.written(clock(), at, JSON.stringify(reference), error);
    },
    finished(reason, offline, failure) {
        status('Disarmed · ' + (offline ? 'Offline' : guard.link.name));
        notice(offline ? 'Stop unconfirmed. Check hub power. ' + (failure || reason) : reason);
        el('target').textContent = offline ? 'Output unknown' : 'Brake requested';
        if (live) {
            recording = live.recording();
            live.free();
            live = null;
            el('record').disabled = false;
        }
        manual = null;
        if (offline) el('ble').textContent = 'Disconnected';
        lock(false);
    },
};

function lock(running) {
    el('status').dataset.live = running;
    for (const button of document.querySelectorAll('.manual button')) button.disabled = running && !manual;
    el('editor').disabled = running || editor.busy();
    for (const id of ['connect', 'arm', 'camera', 'profile', 'confirm']) el(id).disabled = running;
    el('confirm').checked = false;
    el('record').disabled = running || !recording;
    if (running) el('setup').open = false;
}

function begin(reference = null) {
    if (guard.state !== 'disarmed' || connecting || editor.busy() || document.hidden) return;
    try {
        notice('');
        if (physical && !el('confirm').checked) throw Error('Confirm the physical test area before each arm');
        if (!reference) {
            if (!compatible(course, feed.stream) || !latest?.pose || clock() - latest.captured_ms >= 150) {
                throw Error('Wait for a fresh tracked pose on this course');
            }
            if (physical && (!course.stream?.deviceId || feed.stream.facingMode !== 'environment')) {
                throw Error('Physical automatic mode requires this calibrated rear camera');
            }
            live = new LiveController(JSON.stringify(course), String(course.id || crypto.randomUUID()),
                physical ? el('profile').value : undefined);
        }
        manual = reference;
        guard.start({ servo: !reference || !!reference.steering, manual: !!reference });
        lock(true);
        if (!manual) window.scrollTo(0, 0);
        status('Arming · ' + guard.link.name);
    } catch (error) {
        live?.free();
        live = manual = held = null;
        el('confirm').checked = false;
        notice(error.message);
    }
}

function disconnected(message) {
    const active = guard.active || guard.state === 'stopping';
    guard.disconnect(message);
    el('ble').textContent = 'Disconnected';
    if (!active) {
        status('Disarmed · Offline');
        notice(message);
    }
    el('confirm').checked = false;
}

async function linkHub(useRadio) {
    if (guard?.active || guard?.state === 'stopping') return;
    const generation = ++connection;
    connecting = true;
    guard?.link.close();
    el('controls').disabled = true;
    el('connect').disabled = true;
    el('confirm').checked = false;
    notice('');
    let ready = false, initial;
    const receive = data => {
        if (generation !== connection) return;
        if (ready) report(data);
        else initial = data;
    };
    try {
        const link = useRadio ? await connectHub(protocol, hub_feedback, receive, reason => {
            if (generation === connection && ready) disconnected(reason);
        }) : mockHub(receive);
        if (generation !== connection || document.hidden) {
            link.close();
            return;
        }
        physical = useRadio;
        el('profile').value = ''; // A new connection can be a different kart.
        guard = new MotorGuard(link, protocol, motor_packet, hooks);
        ready = true;
        status('Disarmed · ' + link.name);
        el('connect').textContent = physical ? 'Disconnect' : 'Connect BuWizz';
        el('arm').textContent = physical ? 'Arm physical automatic' : 'Arm mock automatic';
        el('profile-label').hidden = el('confirm-label').hidden = !physical;
        el('ble').textContent = 'Waiting for PU3 status';
        if (initial) report(initial);
    } catch (error) {
        if (generation !== connection) return;
        await linkHub(false);
        notice(error.message);
    } finally {
        if (generation === connection) {
            connecting = false;
            el('connect').disabled = false;
            el('controls').disabled = editor.busy();
        }
    }
}

function suspend() {
    stop('Page hidden');
    feed.stop();
    cameraFailed('Camera off · restart capture');
    if (connecting) {
        connection++;
        connecting = false;
        el('connect').disabled = false;
        status('Disarmed · Offline');
    }
}

function bind() {
    el('camera').onclick = () => {
        latest = null;
        el('camera').textContent = 'Restart camera';
        el('tracking').textContent = 'Opening rear camera…';
        el('pose').textContent = 'Waiting for a camera frame';
        editor.draw();
        feed.start();
    };
    el('connect').onclick = () => linkHub(!physical);
    el('arm').onclick = () => begin();
    el('stop').onclick = () => stop();
    el('stop').onpointerdown = () => stop();
    el('record').onclick = () => download('kart-session.json', recording);
    for (const button of document.querySelectorAll('.manual button')) {
        button.oncontextmenu = event => event.preventDefault();
        button.onpointerdown = event => {
            if (!event.isPrimary || event.button || held !== null || guard.state !== 'disarmed') return;
            event.preventDefault();
            button.setPointerCapture(event.pointerId);
            held = event.pointerId;
            begin({ pf5: 0, pf6: 0, steering: 0, [button.dataset.channel]: Number(button.dataset.value) });
        };
        button.onpointerup = button.onpointercancel = button.onlostpointercapture = event => {
            if (event.pointerId === held) stop('Released');
        };
    }
    window.addEventListener('keydown', e => { if (e.key === 'Escape') stop(); });
    window.addEventListener('blur', () => stop('Focus lost'));
    window.addEventListener('pagehide', suspend);
    document.addEventListener('visibilitychange', () => { if (document.hidden) suspend(); });
    setInterval(() => {
        if (guard && !guard.healthy && clock() - guard.reportAt >= 200 && guard.state !== 'offline') {
            el('ble').textContent = 'Waiting for fresh status';
        }
    }, 250);
}

try {
    await init();
    start();
    protocol = JSON.parse(hub_protocol());
    editor = courseEditor(feed, () => latest, next => {
        course = next;
        latest = null;
        feed.setCourse(next);
    });
    el('editor').disabled = false;
    bind();
    await linkHub(false);
} catch (error) {
    status('Disarmed · startup failed');
    notice(error.message);
}

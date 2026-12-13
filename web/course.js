import { compatible } from './camera.js';
import { validate_course } from './pkg/kart_phone.js';

const el = id => document.getElementById(id);
const storageKey = 'mario-bot-course-v1';
const json = value => JSON.stringify(value, null, 2);

export function download(name, text) {
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob([text], { type: 'application/json' }));
    link.download = name;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 5000);
}

async function solve(api, body) {
    const response = await fetch('/api/' + api, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body), signal: AbortSignal.timeout(60000),
    });
    if (!response.ok) throw Error(await response.text());
    return response.json();
}

function checkFloor(floor) {
    const tags = Object.entries(floor?.tags ?? {});
    if (!Number.isFinite(floor?.tag_size) || floor.tag_size <= 0 || tags.length < 2 ||
        tags.some(([id, t]) => !/^(0|[1-9]\d*)$/.test(id) || Number(id) >= 587 ||
            ![t.x, t.y, t.yaw].every(v => Number.isFinite(v) && Math.abs(v) < 10000))) {
        throw Error('Use at least two distinct floor tags with metric positions and yaw in radians');
    }
}

export function courseEditor(feed, latest, apply) {
    let course = { path: [] };
    const board = [], scan = [];
    let boardStream, boardSize, scanSize;
    let busy = false;
    const canvas = el('map-view');
    const ctx = canvas.getContext('2d');
    const message = text => el('setup-status').textContent = text;
    el('rig').value = json({ wheelbase: null, kart_width: null, max_steer: null, speed: null,
        lookahead: null, corner_accel_mps2: null, markers: { 25: [] } });
    function draw(pose) {
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        if (!course.floor) return;
        const tags = Object.entries(course.floor.tags);
        const points = tags.map(([, p]) => [p.x, p.y]).concat(course.path);
        const xs = points.map(p => p[0]), ys = points.map(p => p[1]);
        const cx = (Math.min(...xs) + Math.max(...xs)) / 2;
        const cy = (Math.min(...ys) + Math.max(...ys)) / 2;
        const scale = Math.min(544 / Math.max(.1, Math.max(...xs) - Math.min(...xs)),
            276 / Math.max(.1, Math.max(...ys) - Math.min(...ys)));
        const X = x => 320 + (x - cx) * scale, Y = y => 180 - (y - cy) * scale;
        ctx.font = '18px system-ui';
        ctx.fillStyle = '#9ee5bf';
        for (const [id, p] of tags) {
            ctx.fillRect(X(p.x) - 5, Y(p.y) - 5, 10, 10);
            ctx.fillText(id, X(p.x) + 8, Y(p.y) - 6);
        }
        ctx.strokeStyle = ctx.fillStyle = '#f4ca89';
        ctx.lineWidth = 3;
        ctx.beginPath();
        for (const [x, y] of course.path) {
            ctx.lineTo(X(x), Y(y));
            ctx.fillRect(X(x) - 3, Y(y) - 3, 6, 6);
        }
        ctx.closePath();
        ctx.stroke();
        if (pose) {
            ctx.save();
            ctx.translate(X(pose.x), Y(pose.y));
            ctx.rotate(-pose.yaw);
            ctx.fillStyle = '#fff';
            ctx.beginPath();
            ctx.moveTo(17, 0); ctx.lineTo(-8, -8); ctx.lineTo(-8, 8);
            ctx.fill();
            ctx.restore();
        }
        canvas.onclick = event => {
            if (el('editor').disabled || !el('setup').open || course.path.length >= 4096) return;
            const rect = canvas.getBoundingClientRect();
            const x = (event.clientX - rect.left) * 640 / rect.width;
            const y = (event.clientY - rect.top) * 360 / rect.height;
            course.path.push([cx + (x - 320) / scale, cy - (y - 180) / scale]);
            dirty();
        };
    }

    function dirty() {
        apply(null);
        draw();
        el('course-state').textContent = course.path.length + ' points · Apply changes before driving';
    }

    function load(next) {
        validate_course(JSON.stringify(next));
        checkFloor(next.floor);
        course = next;
        board.length = scan.length = 0;
        el('rig').value = json(course.rig);
        el('floor').value = json(course.floor);
        el('lane').value = course.lane_width;
        el('course').value = json(course);
        el('cal-status').textContent = 'Lens ' + course.camera.width + ' × ' + course.camera.height;
        el('scan-status').textContent = Object.keys(course.floor.tags).length + ' floor markers';
        el('course-state').textContent = course.path.length + ' points · ' + course.rig.speed + ' m/s limit';
        apply(structuredClone(course));
        draw();
        localStorage.setItem(storageKey, JSON.stringify(course));
        message('Course saved on this browser.');
    }

    function capture() {
        const frame = latest();
        if (!frame || performance.now() - frame.captured_ms >= 250) throw Error('Wait for a fresh camera frame');
        return frame.tags;
    }

    function button(id, action) {
        el(id).onclick = async () => {
            if (busy) return;
            try {
                message('');
                await action();
            } catch (error) {
                message(error.message);
            }
        };
    }
    async function request(endpoint, body) {
        busy = el('editor').disabled = true;
        el('controls').disabled = true;
        message('Solving geometry…');
        try {
            return await solve(endpoint, body);
        } finally {
            busy = el('editor').disabled = el('controls').disabled = false;
        }
    }

    for (const id of ['rig','lane','floor','course']) el(id).oninput = dirty;
    button('cal-view', () => {
        const tags = capture().filter(t => t.id < 12);
        const size = [Number(el('board-size').value), Number(el('board-pitch').value)];
        if (tags.length < 4 || board.length >= 100) throw Error('Use at least four board tags, up to 100 views');
        if (board.length && (json(feed.stream) !== json(boardStream) || json(size) !== json(boardSize))) {
            throw Error('Camera or board changed. Clear the calibration views.');
        }
        boardStream = feed.stream;
        boardSize = size;
        board.push(tags);
        el('cal-status').textContent = board.length + ' board views';
    });
    button('clear-cal', () => { board.length = 0; el('cal-status').textContent = 'Board views cleared'; });
    button('calibrate', async () => {
        if (board.length < 8) throw Error('Capture at least eight different board views');
        const [tag_size, pitch] = boardSize;
        const { width, height } = boardStream;
        course.camera = await request('calibrate', { width, height, tag_size, pitch, views: board });
        course.stream = boardStream;
        scan.length = 0;
        el('cal-status').textContent = 'Calibrated ' + width + ' × ' + height;
        message('Lens updated. Verify floor geometry and apply the course.');
        dirty();
    });
    button('scan-view', () => {
        if (!compatible(course, feed.stream)) throw Error('Calibrate this camera first');
        const tags = capture().filter(t => t.id >= 12 && t.id <= 24);
        if (tags.length < 2 || scan.length >= 48) throw Error('Use at least two floor tags (12–24), up to 48 views');
        const size = Number(el('tag-size').value);
        if (scan.length && scanSize !== size) throw Error('Tag size changed. Clear scan views.');
        scanSize = size;
        scan.push(tags);
        el('scan-status').textContent = scan.length + ' scan views';
    });
    button('clear-scan', () => { scan.length = 0; el('scan-status').textContent = 'Scan views cleared'; });
    function setFloor(floor) {
        checkFloor(floor);
        course.floor = floor;
        course.path = [];
        el('floor').value = json(floor);
        dirty();
        message('Floor updated. Draw the route on the map.');
    }
    button('map', async () => {
        if (scan.length < 2) throw Error('Capture at least two overlapping views');
        setFloor(await request('map', { camera: course.camera, tag_size: scanSize, views: scan }));
    });
    button('apply-floor', () => setFloor(JSON.parse(el('floor').value)));
    button('undo', () => { course.path.pop(); dirty(); });
    button('clear-path', () => { course.path = []; dirty(); });
    button('save-course', () => {
        if (json(JSON.parse(el('floor').value)) !== json(course.floor)) throw Error('Apply the new floor map first');
        load({ ...course, rig: JSON.parse(el('rig').value), lane_width: Number(el('lane').value) });
    });
    button('load-course', () => load(JSON.parse(el('course').value)));
    button('export-course', () => download('course.json', json(course)));
    try {
        const saved = localStorage.getItem(storageKey);
        if (saved) load(JSON.parse(saved));
    } catch (error) { message(error.message); }
    return { draw, busy: () => busy };
}

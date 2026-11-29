// Bridge between the Emscripten image buffers and the Rust worker bindings.
import initRust, { analyze } from './pkg/kart_phone.js';
import createVision from './vision.js';

const [cv] = await Promise.all([createVision(), initRust()]);
const capacity = 128;
const detections = cv._malloc(capacity * 9 * 8);
let rgba = 0;
let imageBytes = 0;
let canvas;
let context;

function fit(camera, points, pixels) {
    const coordinates = camera.length + points.length + pixels.length;
    const start = cv._malloc((coordinates + 6) * 8);
    try {
        cv.HEAPF64.set(camera, start / 8);
        cv.HEAPF64.set(points, start / 8 + camera.length);
        cv.HEAPF64.set(pixels, start / 8 + camera.length + points.length);
        const output = start + coordinates * 8;
        const ok = cv._fit_pose(start, start + camera.length * 8,
            start + (camera.length + points.length) * 8, points.length / 3, output);
        return ok ? cv.HEAPF64.slice(output / 8, output / 8 + 6) : undefined;
    } finally {
        cv._free(start);
    }
}

self.onmessage = ({ data }) => {
    const { frame, captured, course } = data;
    const { width, height } = frame;
    try {
        if (!canvas || width !== canvas.width || height !== canvas.height) {
            canvas = new OffscreenCanvas(width, height);
            context = canvas.getContext('2d', { willReadFrequently: true });
        }
        context.drawImage(frame, 0, 0);
        const pixels = context.getImageData(0, 0, width, height).data;
        if (pixels.length !== imageBytes) {
            cv._free(rgba);
            imageBytes = pixels.length;
            rgba = cv._malloc(imageBytes);
        }
        cv.HEAPU8.set(pixels, rgba);
        const count = cv._detect_tags(rgba, width, height, detections, capacity);
        if (count < 0) throw new Error('Tag detector failed');
        const corners = cv.HEAPF64.subarray(detections / 8, detections / 8 + count * 9);
        self.postMessage(analyze(corners, captured, width, height, course, fit));
    } catch (error) {
        self.postMessage(JSON.stringify({ error: String(error) }));
    } finally {
        frame.close();
    }
};

self.postMessage('ready');

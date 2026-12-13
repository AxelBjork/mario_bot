import initRust, { analyze } from './pkg/kart_phone.js';
import createVision from './vision.js';
import { createFrameVision, qualify } from './frame-vision.js';

const [cv] = await Promise.all([createVision(), initRust()]);
const vision = createFrameVision(cv, analyze);
let canvas;
let context;
let calibration, course;

self.onmessage = ({ data }) => {
    if (data.kind === 'course') {
        calibration = data.course;
        course = calibration && JSON.parse(calibration);
        return;
    }
    const { frame, captured, revision } = data;
    const start = performance.now();
    try {
        const { width, height } = frame;
        if (!canvas || width !== canvas.width || height !== canvas.height) {
            canvas = new OffscreenCanvas(width, height);
            context = canvas.getContext('2d', { willReadFrequently: true });
            // Transparent pixels in a dropped or blank frame must erase earlier tags.
            context.globalCompositeOperation = 'copy';
        }
        context.drawImage(frame, 0, 0);
        const image = context.getImageData(0, 0, width, height);
        const observation = qualify(vision.observeImage(image, captured, calibration), course);
        self.postMessage({ observation, revision, processing: performance.now() - start });
    } catch (error) {
        self.postMessage({ error: String(error) });
    } finally {
        frame.close();
    }
};

self.postMessage('ready');

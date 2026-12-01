import initRust, { analyze } from './pkg/kart_phone.js';
import createVision from './vision.js';
import { createFrameVision } from './frame-vision.js';

const [cv] = await Promise.all([createVision(), initRust()]);
const vision = createFrameVision(cv, analyze);
let canvas;
let context;

self.onmessage = ({ data }) => {
    const { frame, captured, course } = data;
    try {
        const { width, height } = frame;
        if (!canvas || width !== canvas.width || height !== canvas.height) {
            canvas = new OffscreenCanvas(width, height);
            context = canvas.getContext('2d', { willReadFrequently: true });
        }
        context.drawImage(frame, 0, 0);
        const image = context.getImageData(0, 0, width, height);
        const calibration = course === undefined ? undefined : JSON.stringify(course);
        self.postMessage(JSON.stringify(vision.observeImage(image, captured, calibration)));
    } catch (error) {
        self.postMessage(JSON.stringify({ error: String(error) }));
    } finally {
        frame.close();
    }
};

self.postMessage('ready');

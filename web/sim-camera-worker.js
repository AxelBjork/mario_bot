import initRust, { analyze, synthetic_preview, SyntheticTrial } from './sim-pkg/kart_phone.js';
import createVision from './vision.js';
import { createFrameVision } from './frame-vision.js';

const [cv] = await Promise.all([createVision(), initRust()]);
const vision = createFrameVision(cv, analyze);
let trialId;

function image(id, frame, observation, pixels, view, lens) {
    self.postMessage({ kind: 'image', id, frame, observation, pixels, view, lens }, [pixels.buffer]);
}

async function calculate({ id, setup, pose }) {
    trialId = id;
    let trial = new SyntheticTrial(JSON.stringify(setup), JSON.stringify(pose));
    try {
        const course = trial.course();
        const lens = JSON.parse(course).camera;
        const view = JSON.parse(trial.view());
        const started = performance.now();
        const frames = [];
        while (trialId === id) {
            const frame = JSON.parse(trial.frame());
            const begin = performance.now();
            const observation = vision.observeSynthetic(frame, course);
            frames.push({
                frame, tags: observation.tags, pose: observation.pose,
                processing_ms: performance.now() - begin,
            });
            if (trial.advance(JSON.stringify(observation.pose))) {
                const finished = JSON.parse(trial.finish());
                trial = undefined;
                self.postMessage({
                    kind: 'result', id, ...finished, frames, view, lens,
                    wall_ms: performance.now() - started,
                });
                return;
            }
            if (frames.length % 8 === 0) {
                self.postMessage({ kind: 'progress', id, at_ms: frame.at_ms });
                // Yield so a cancellation can interrupt a long run.
                await new Promise(resolve => setTimeout(resolve, 0));
            }
        }
    } finally {
        trial?.free();
        if (trialId === id) trialId = undefined;
    }
}

self.onmessage = async ({ data }) => {
    const { id } = data;
    try {
        if (data.kind === 'cancel') {
            if (trialId === id) trialId = undefined;
        } else if (data.kind === 'preview') {
            const { frame, course, view } = JSON.parse(synthetic_preview(
                JSON.stringify(data.setup), JSON.stringify(data.pose), data.at_ms,
            ));
            const observation = vision.observeSynthetic(frame, JSON.stringify(course));
            image(id, frame, observation, vision.copyPixels(), view, course.camera);
        } else if (data.kind === 'playback') {
            image(id, data.frame, data.observation, vision.renderPixels(data.frame), data.view, data.lens);
        } else if (data.kind === 'run') {
            await calculate(data);
        }
    } catch (error) {
        self.postMessage({ kind: 'error', id, message: error.message || String(error) });
    }
};
self.postMessage({ kind: 'ready' });

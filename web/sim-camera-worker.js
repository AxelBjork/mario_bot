import initRust, { analyze, SyntheticTrial } from './sim-pkg/kart_phone.js';
import createVision from './vision.js';
import { createFrameVision } from './frame-vision.js';

const [cv] = await Promise.all([createVision(), initRust()]);
const vision = createFrameVision(cv, analyze);
let trialId;

async function calculate({ id, setup, pose }) {
    trialId = id;
    let trial = new SyntheticTrial(JSON.stringify(setup), JSON.stringify(pose));
    try {
        const course = trial.course();
        const started = performance.now();
        const frames = [];
        while (trialId === id) {
            const frame = JSON.parse(trial.frame());
            const observation = vision.observeProjected(frame, course);
            frames.push({ at_ms: frame.at_ms, pose: observation.pose, tags: observation.tags });
            if (trial.advance(JSON.stringify(observation.pose))) {
                const finished = JSON.parse(trial.finish());
                trial = undefined;
                self.postMessage({
                    kind: 'result', id, ...finished, frames, delay_ms: setup.faults?.delay_ms ?? 0,
                    wall_ms: performance.now() - started,
                });
                return;
            }
            if (frames.length % 16 === 0) {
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
        } else if (data.kind === 'run') {
            await calculate(data);
        }
    } catch (error) {
        self.postMessage({ kind: 'error', id, message: error.message || String(error) });
    }
};
self.postMessage({ kind: 'ready' });

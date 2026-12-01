import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const markerPath = process.argv[2];
if (!markerPath) throw new Error('Pass the BMP produced by smoke-native.py');

const rustModule = await import(path.join(root, 'web/pkg/kart_phone.js'));
rustModule.initSync({ module: fs.readFileSync(path.join(root, 'web/pkg/kart_phone_bg.wasm')) });
if (typeof rustModule.start !== 'function' || typeof rustModule.analyze !== 'function') {
    throw new Error('Rust phone WASM is missing the browser vision exports');
}
rustModule.start();
const rustResult = JSON.parse(rustModule.analyze(
    Float64Array.from([23, 10, 10, 80, 10, 80, 80, 10, 80]),
    1234,
    96,
    96,
    undefined,
    () => undefined,
));
if (rustResult.kind !== 'observations' || rustResult.tags[0]?.id !== 23 || rustResult.pose !== null) {
    throw new Error('Rust phone WASM did not preserve a dummy tag observation');
}
console.log('Rust phone WASM: initialized, ran its startup guard, and processed dummy worker observations.');

const bmp = fs.readFileSync(markerPath);
const markerWidth = bmp.readUInt32LE(18);
const signedHeight = bmp.readInt32LE(22);
const markerHeight = Math.abs(signedHeight);
const bitsPerPixel = bmp.readUInt16LE(28);
const pixelOffset = bmp.readUInt32LE(10);
if (bmp.toString('ascii', 0, 2) !== 'BM' || bitsPerPixel !== 24 || markerWidth !== 96 || markerHeight !== 96) {
    throw new Error('The native marker endpoint did not return a 96x96 24-bit BMP');
}

// The endpoint crops to the tag. Add a quiet zone so the detector sees the
// printed marker on a white floor rather than touching the image boundary.
const margin = 32;
const width = markerWidth + 2 * margin;
const height = markerHeight + 2 * margin;
const rgba = new Uint8Array(width * height * 4);
rgba.fill(255);
const stride = Math.floor((markerWidth * 3 + 3) / 4) * 4;
for (let y = 0; y < height; y += 1) {
    if (y < margin || y >= margin + markerHeight) continue;
    const markerY = y - margin;
    const fileY = signedHeight < 0 ? markerY : markerHeight - 1 - markerY;
    for (let x = margin; x < margin + markerWidth; x += 1) {
        const markerX = x - margin;
        const source = pixelOffset + fileY * stride + markerX * 3;
        const target = (y * width + x) * 4;
        rgba[target] = bmp[source + 2];
        rgba[target + 1] = bmp[source + 1];
        rgba[target + 2] = bmp[source];
        rgba[target + 3] = 255;
    }
}

const { default: createVision } = await import(path.join(root, 'web/vision.js'));
const vision = await createVision({ wasmBinary: fs.readFileSync(path.join(root, 'web/vision.wasm')) });
const rgbaPtr = vision._malloc(rgba.length);
const detectionsPtr = vision._malloc(8 * 9 * Float64Array.BYTES_PER_ELEMENT);
try {
    vision.HEAPU8.set(rgba, rgbaPtr);
    const count = vision._detect_tags(rgbaPtr, width, height, detectionsPtr, 8);
    if (count !== 1) throw new Error(`OpenCV WASM found ${count} tags; expected one.`);
    const detection = vision.HEAPF64.slice(detectionsPtr / 8, detectionsPtr / 8 + 9);
    if (detection[0] !== 23) throw new Error(`OpenCV WASM returned tag ID ${detection[0]}; expected 23.`);
    console.log(`Emscripten OpenCV WASM: detected AprilTag ${detection[0]} from native OpenCV output.`);

    const posePtr = vision._malloc(35 * Float64Array.BYTES_PER_ELEMENT);
    try {
        const cameraOffset = posePtr / 8;
        const objectsOffset = cameraOffset + 9;
        const pixelsOffset = objectsOffset + 12;
        const outputOffset = pixelsOffset + 8;
        vision.HEAPF64.set([800, 800, 80, 80, 0, 0, 0, 0, 0], cameraOffset);
        vision.HEAPF64.set([
            -0.05, 0.05, 0, 0.05, 0.05, 0, 0.05, -0.05, 0, -0.05, -0.05, 0,
        ], objectsOffset);
        vision.HEAPF64.set([0, 160, 160, 160, 160, 0, 0, 0], pixelsOffset);
        const poseOk = vision._fit_pose(
            posePtr,
            posePtr + 9 * 8,
            posePtr + (9 + 12) * 8,
            4,
            posePtr + (9 + 12 + 8) * 8,
        );
        const fitted = vision.HEAPF64.slice(outputOffset, outputOffset + 6);
        if (poseOk !== 1 || Math.abs(fitted[5] - 0.5) > 0.01) {
            throw new Error(`OpenCV WASM pose fit failed or returned z=${fitted[5]}.`);
        }
        console.log(`Emscripten OpenCV WASM: planar pose fit returned z=${fitted[5].toFixed(3)} m.`);
    } finally {
        vision._free(posePtr);
    }
} finally {
    vision._free(detectionsPtr);
    vision._free(rgbaPtr);
}

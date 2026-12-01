// One pixel-to-observation path for a live frame or a rendered frame.
export function createFrameVision(cv, analyze) {
    const capacity = 128;
    const detections = cv._malloc(capacity * 9 * 8);
    const projected = cv._malloc(capacity * 9 * 8);
    let rgba = 0;
    let imageBytes = 0;

    function imageBuffer(width, height) {
        const bytes = width * height * 4;
        if (bytes !== imageBytes) {
            cv._free(rgba);
            rgba = cv._malloc(bytes);
            imageBytes = bytes;
        }
        return rgba;
    }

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

    function observe(width, height, captured, course) {
        const count = cv._detect_tags(rgba, width, height, detections, capacity);
        if (count < 0) throw new Error('Tag detector failed.');
        const corners = cv.HEAPF64.slice(detections / 8, detections / 8 + count * 9);
        return JSON.parse(analyze(corners, captured, width, height, course, fit));
    }

    function render({ width, height, tags }) {
        imageBuffer(width, height);
        if (tags.length > capacity) throw new Error('Too many synthetic tags in one view.');
        for (const [index, tag] of tags.entries()) {
            cv.HEAPF64.set([tag.id, ...tag.corners.flat()], projected / 8 + index * 9);
        }
        if (!cv._render_tags(rgba, width, height, projected, tags.length)) {
            throw new Error('Synthetic tag projection could not be rendered.');
        }
    }

    function copyPixels() {
        return new Uint8ClampedArray(cv.HEAPU8.subarray(rgba, rgba + imageBytes));
    }

    return {
        observeImage({ data, width, height }, captured, course) {
            cv.HEAPU8.set(data, imageBuffer(width, height));
            return observe(width, height, captured, course);
        },
        observeSynthetic(frame, course) {
            render(frame);
            return observe(frame.width, frame.height, frame.at_ms, course);
        },
        renderPixels(frame) {
            render(frame);
            return copyPixels();
        },
        copyPixels,
    };
}

// Share the pose fit between camera images and synthetic corner observations.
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

    return {
        pixels(frame) {
            render(frame);
            const bytes = new Uint8ClampedArray(cv.HEAPU8.buffer, rgba, imageBytes);
            return new ImageData(bytes.slice(), frame.width, frame.height);
        },
        observeImage({ data, width, height }, captured, course) {
            const address = imageBuffer(width, height);
            cv.HEAPU8.set(data, address);
            return observe(width, height, captured, course);
        },
        observeSynthetic(frame, course) {
            render(frame);
            return observe(frame.width, frame.height, frame.at_ms, course);
        },
        observeProjected(frame, course) {
            const { width, height, tags, at_ms } = frame;
            const visible = tags.filter(({ corners }) => corners.every(([x, y], i) => {
                const [nextX, nextY] = corners[(i + 1) % 4];
                return x >= 3 && x < width - 3 && y >= 3 && y < height - 3
                    && Math.hypot(nextX - x, nextY - y) >= 12;
            }));
            const corners = Float64Array.from(visible.flatMap(({ id, corners }) => [id, ...corners.flat()]));
            return JSON.parse(analyze(corners, at_ms, width, height, course, fit));
        },
    };
}

// Both browser entry points require the same minimum geometry for control.
export function qualify(frame, course) {
    const ids = frame.tags.map(tag => tag.id);
    if (!course || frame.width !== course.camera.width || frame.height !== course.camera.height ||
        new Set(ids).size !== ids.length || ids.filter(id => course.floor.tags[id]).length < 2) {
        frame.pose = null;
    }
    return frame;
}

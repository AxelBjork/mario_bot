export function compatible(course, stream) {
    return (
        stream &&
        course?.camera?.width === stream.width &&
        course.camera.height === stream.height &&
        (!course.stream || Object.keys(stream).every((key) => course.stream[key] === stream[key]))
    );
}

// Each restart owns a new worker. Only one bitmap can be in flight and
// one waiting, so a slow detector cannot build up stale observations.
export class CameraFeed {
    constructor(video, overlay, receive, failed) {
        Object.assign(this, { video, overlay, receive, failed });
        this.generation = 0;
    }

    setCourse(course) {
        this.course = course;
        this.revision = (this.revision ?? 0) + 1;
        this.pending?.frame.close();
        this.pending = null;
        this.sendCourse();
    }

    sendCourse() {
        if (this.ready) {
            const course = compatible(this.course, this.stream) ? JSON.stringify(this.course) : undefined;
            this.worker.postMessage({ kind: 'course', course, revision: this.revision });
        }
    }

    stop() {
        this.generation++;
        this.finishAnalysis();
        this.ready = false;
        this.worker?.terminate();
        if (this.callback != null) this.video.cancelVideoFrameCallback(this.callback);
        this.callback = null;
        this.video.onerror = this.video.onseeking = this.video.onseeked = null;
        if (this.fileUrl) {
            this.video.pause();
            this.video.removeAttribute('src');
            this.video.load();
            URL.revokeObjectURL(this.fileUrl);
            this.fileUrl = null;
        }
        this.worker = null;
        this.pending?.frame.close();
        this.pending = null;
        this.video.srcObject?.getTracks().forEach((track) => track.stop());
        this.video.srcObject = null;
        this.stream = null;
        this.overlay.width = 0;
    }

    async start({ device, file, onSeek } = {}) {
        this.stop();
        const generation = this.generation;
        const fail = (message) => {
            if (generation !== this.generation) return;
            this.stop();
            this.failed(message);
        };
        try {
            const { video } = this;
            let track;
            if (file) {
                this.fileUrl = URL.createObjectURL(file);
                video.onerror = () => fail('Cannot decode this video in this browser.');
                video.src = this.fileUrl;
                video.onseeking = () => {
                    if (this.analysis) return;
                    this.setCourse(this.course);
                    this.overlay.width = 0;
                    onSeek?.();
                };
            } else {
                const source = await navigator.mediaDevices.getUserMedia({
                    audio: false,
                    video: {
                        ...(device
                            ? { deviceId: { exact: device } }
                            : { facingMode: { ideal: 'environment' } }),
                        width: { ideal: 1280 },
                        height: { ideal: 960 },
                    },
                });
                if (generation !== this.generation) {
                    source.getTracks().forEach((track) => track.stop());
                    return;
                }
                video.srcObject = source;
                [track] = source.getVideoTracks();
                track.onended = () => fail('Camera ended');
                track.onmute = () => fail('Camera muted');
            }
            await video.play();
            if (generation !== this.generation) return;
            const describe = () => {
                const { deviceId, facingMode, resizeMode, zoom } = track?.getSettings() ?? {};
                return {
                    width: video.videoWidth,
                    height: video.videoHeight,
                    deviceId: deviceId ?? '',
                    facingMode: facingMode ?? '',
                    resizeMode: resizeMode ?? '',
                    zoom: zoom ?? 1,
                };
            };
            this.stream = describe();
            const signature = JSON.stringify(this.stream);
            this.busy = false;
            this.dropped = 0;
            const worker = (this.worker = new Worker('/worker.js', { type: 'module' }));
            worker.onerror = () => fail('Camera worker failed. Check the browser WASM build.');
            worker.onmessage = ({ data }) => {
                if (generation !== this.generation) return;
                if (data === 'ready') {
                    this.ready = true;
                    this.sendCourse();
                    return;
                }
                this.busy = false;
                if (data.error) return fail(data.error);
                if (data.revision === this.revision) {
                    const frame = data.observation;
                    drawTags(this.overlay, frame, this.course);
                    this.receive(frame, this.dropped, data.processing);
                    if (this.analysis && data.revision === this.revision) {
                        this.analysis.next += 100;
                        this.seekSample();
                    }
                }
                this.flush();
            };
            let creating = false;
            const next = async (now, meta) => {
                if (generation !== this.generation) return;
                if (signature !== JSON.stringify(describe()))
                    return fail('Camera settings changed. Restart capture.');
                this.callback = video.requestVideoFrameCallback(next);
                if (this.analysis || video.seeking) return;
                if (!this.ready || creating) {
                    this.dropped++;
                    return;
                }
                creating = true;
                const revision = this.revision;
                try {
                    const captured = file
                        ? meta.mediaTime * 1000
                        : (meta.captureTime ?? meta.presentationTime ?? now);
                    const frame = await createImageBitmap(video);
                    if (generation !== this.generation || revision !== this.revision) {
                        frame.close();
                        return;
                    }
                    if (this.pending) {
                        this.pending.frame.close();
                        this.dropped++;
                    }
                    this.pending = { frame, captured, revision, source: file ? 'file' : 'camera' };
                    this.flush();
                } catch (error) {
                    fail(error.message);
                } finally {
                    creating = false;
                }
            };
            this.callback = video.requestVideoFrameCallback(next);
        } catch (error) {
            fail(error.message);
        }
    }

    // Offline file analysis advances the media clock only once the detector
    // returns. Keep file seeks separate from user seeks, which reset tracking.
    analyzeFile(done) {
        const video = this.video;
        if (!this.fileUrl || !this.ready || !Number.isFinite(video.duration)) {
            throw Error('Wait for a seekable video with a known duration.');
        }
        video.pause();
        video.controls = false;
        this.setCourse(this.course);
        this.dropped = 0;
        this.analysis = { next: 0, done };
        const revision = this.revision;
        video.onseeked = async () => {
            if (!this.analysis || revision !== this.revision) return;
            try {
                const captured = this.analysis.next;
                const frame = await createImageBitmap(video);
                if (!this.analysis || revision !== this.revision) return frame.close();
                this.pending = { frame, captured, revision, source: 'file' };
                this.flush();
            } catch (error) {
                if (this.analysis && revision === this.revision) this.finishAnalysis(error.message);
            }
        };
        this.seekSample();
    }

    seekSample() {
        const { next } = this.analysis;
        if (next >= this.video.duration * 1000) {
            this.finishAnalysis('Analyzed ' + next / 100 + ' samples at 10 Hz.');
        } else {
            this.video.currentTime = next / 1000;
        }
    }

    finishAnalysis(message = 'Analysis cancelled') {
        if (!this.analysis) return;
        const { done } = this.analysis;
        this.analysis = null;
        this.video.onseeked = null;
        this.video.controls = true;
        this.setCourse(this.course);
        done(message);
    }

    flush() {
        if (!this.busy && this.pending && this.ready) {
            this.busy = true;
            this.worker.postMessage(this.pending, [this.pending.frame]);
            this.pending = null;
        }
    }
}

export function drawTags(overlay, { tags, width, height, heading, pose }, course) {
    overlay.width = width;
    overlay.height = height;
    const ctx = overlay.getContext('2d');
    ctx.font = 'bold 22px system-ui';
    ctx.lineWidth = 3;
    ctx.shadowColor = '#071a37';
    ctx.shadowBlur = 3;
    for (const { id, corners } of tags) {
        ctx.fillStyle = ctx.strokeStyle = course?.rig.markers[id] ? '#ffd580' : '#5df7ce';
        ctx.beginPath();
        for (const [x, y] of corners) ctx.lineTo(x, y);
        ctx.closePath();
        ctx.stroke();
        ctx.fillText(id, corners[0][0], corners[0][1] - 5);
    }
    if (pose && heading) {
        const [[x, y], [u, v]] = heading;
        ctx.translate(u, v);
        ctx.rotate(Math.atan2(v - y, u - x));
        ctx.strokeStyle = '#08ebff';
        ctx.lineWidth = 4;
        ctx.beginPath();
        ctx.moveTo(-Math.hypot(u - x, v - y), 0);
        ctx.lineTo(0, 0);
        ctx.lineTo(-10, -7);
        ctx.moveTo(0, 0);
        ctx.lineTo(-10, 7);
        ctx.stroke();
    }
}

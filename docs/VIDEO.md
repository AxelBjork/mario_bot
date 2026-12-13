# Camera testing in the HTTPS simulator

Use the **Video source** selector at `https://localhost:8444/`. The simulator never connects to a motor. It renders synthetic video in the browser, or reads a local camera or recording. Physical driving remains on the [phone app](PHONE.md) at port 8443.

## Start a trial

Follow the [toolchain and certificate instructions](TECH_STACK.md) first. Run from the repository root.

```sh
npm --prefix web ci
npm --prefix web run build
scripts/build-web.sh
cargo run --locked -p kart-sim -- serve
```

Open the trusted HTTPS URL. For a phone on the LAN, bind the simulator with `--address 0.0.0.0:8444` and use a certificate trusted for the desktop's LAN address. Camera access uses the device running the browser. There is no remote video relay.

| Source | What drives the display |
| --- | --- |
| Fast simulation | Projected corners with a fixed camera when WASM is installed. The labeled native fallback uses simulated ground truth. |
| Synthetic 3D | A perspective render of the track, marker planes and V5 visual model. Requires WebGL 2 and the Three.js build. |
| Synthetic markers | OpenCV rasterizes the tags onto a white background. Use this to isolate perspective and detector errors. |
| Live camera | The browser’s camera with a local rolling buffer and optional clip upload after stopping. |
| Video file | A recording played locally using its media clock. Selecting it also saves a server copy by default. |

### Try moving the camera

1. Choose **Synthetic 3D**. A handheld trial starts. Watch the moving footprint and detected anchors beside the actual camera pixels. The cyan arrow shows the fitted rear-axle heading. The virtual operator follows with lag and seeded movement.
2. While the trial is running, adjust height, pan, tilt, roll or position. Pause to set multiple sliders, then resume. **Manual** sets the position in floor coordinates. Zero pan points north. **Trackside** pans from a stationary base, **Follow kart** follows smoothly and **Walk around** varies camera angle and elevation. **Fixed** uses the original overview camera.
3. After the run, use **Lap playback** or click the error graph. Blue bars mark changes in the set of detected floor IDs. Red bars mark missing or unaccepted measurements. Kart and camera errors compare the fitted pose to ground truth at capture. Pose age on a successful frame is the simulated time to controller acceptance. Processing time and fps are measured on the browser host.
4. With detections enabled, playback shows actual sampled frames. Hide detections for interpolated 3D playback up to the configured display rate. These extra views never enter the controller. **Run video** starts a fresh trial with the current controls.
5. Under **Timing and image effects**, choose a kart blackout at 1500 ms with a 400 ms duration. Inspect the last good fix, the tracking stop and the remaining travel. A 250 ms gap in accepted captures latches neutral. Reacquisition alone cannot restart a trial.

### Reproduce a scenario

**Interactive** aims to keep pace with simulated time, slowing down if rendering or detection takes longer. **Deterministic** processes every scheduled sample without waiting for wall time. Both use a fixed simulation clock. The default 100 ms detection period is adjustable to 40 or 200 ms when aligned to physics control ticks. Simulated latency is configured separately. Drop every N skips one detector measurement per N captures, with zero disabling drops.

**Save scenario** downloads the completed run's source settings, reference course, start, edited path, limits and per-capture operator inputs. **Load scenario** re-runs them on the matching base course in deterministic mode. Keep the same browser build and renderer for numerical comparisons. Rasterization and JPEG codecs can vary between devices. The simulator also saves numerical traces under ignored `runs/sim-server/`. Inspect `camera.json` for the camera trajectory, detected corners, timing and errors. Replay controller inputs offline with the [existing session command](../DESIGN.md#controller-replay).

### Use a webcam or recording

Select **Live camera** and press **Start camera**, or select **Video file** and open a local clip. The detector displays IDs even without calibration. Use **Load course** with a course exported by the [phone setup page](PHONE.md) to enable the map and simulated forward commands. Use the same lens, crop and dimensions. For a camera identified differently on another HTTPS origin, the simulator offers an explicit lens confirmation. This only substitutes the device ID for mock testing. Files require matching dimensions and rely on the operator to check the original lens and crop.

Ordinary playback uses a bounded queue and can skip frames. Use pause, seek, restart or slow motion to inspect a recording. The forward button pauses on the next presented frame. Back goes to the previous observed timestamp or uses a 1/30 s estimate without history. A manual seek resets tracking. **Analyze at 10 Hz** samples a seekable file with known duration from zero in 100 ms steps. It waits for the detector between seeks and preserves controller state through that pass. Accurate sampling depends on the browser decoder and the recording's timestamps.

Closing the source, switching modes or hiding the page stops local video capture. Real-video observations stay in the browser.

### Save recent live footage

1. Select **Live camera** and **Start camera**. **Keep last 2 minutes** starts enabled and remembers your preference in this browser. Check for the green **Buffering** indicator. Only camera pixels are recorded, without audio, tag overlays or the map.
2. Select **Stop camera**. Choose the last 30 seconds, last minute or entire buffer. Short recordings use the entire available clip. The default is the last minute when available. Boundaries align to keyframes, so a clip can be about a second shorter.
3. Optionally select **Preview**, then **Save to server**. Keep the page open until **Saved and verified** appears. If the connection drops, tap **Save to server** again. **Discard** releases the local copy. It leaves saved clips intact.

The buffer lives in memory. An interrupted camera or a switch to another source stops capture and leaves available footage in **Live camera** while the page remains loaded. Restarting prompts before replacing unsaved footage. A reload, tab close or browser eviction loses the local buffer. Unsupported browsers can still run detection. A slow detector or overloaded encoder can reduce or stop recording.

The server keeps up to **1 GiB** of these clips under `live/` in the recordings directory. Each verified new clip replaces the oldest live clips as needed. The save panel shows current usage. Copy valuable clips out of `live/` before rotation. To analyze one on the desktop, open it in **Video file** with the save checkbox cleared.

### Keep a copy of a selected video

In **Video file**, **Open & save video** sends the original file, including any audio and metadata, to the simulator over HTTPS. Clear **Save the original on this server** before selecting a clip for local playback only. The server accepts MP4, MOV, WebM and AVI containers up to 4 GiB each. Playback depends on browser codec support and runs independently of the upload.

Keep the page open until **Saved and verified** appears with the byte count and filename. If the connection drops, select the same file again. Uploads restart from the beginning. An exact match reports **Already saved and verified** and keeps the existing copy. Keep the phone original until you have a separate backup.

The default location is Git-ignored `recordings/videos/` under the server working directory. To keep videos outside the checkout even during a full cleanup, set the directory when starting the simulator, for example

```sh
MARIO_RECORDINGS_DIR="$PWD/../mario_bot-recordings" cargo run --locked -p kart-sim -- serve
```

Only run the simulator on a trusted network. Anyone who can reach it can submit files. New live uploads can trigger rotation. Manually uploaded originals have no automatic deletion or storage quota. There is no download route. Monitor available disk space.

## Model and test limits

- The virtual camera uses 960 × 720 pixels and 780 px focal lengths. The six synthetic floor tags are 160 mm across. The default handheld preset starts near 3.85 m above the floor for coverage of this sparse layout. The height is a simulation assumption.
- The 3D renderer raises the two top markers to a virtual 320 mm rack above the V5 driver's helmet. The marker-only fixture retains its original mounting geometry. The model's body can occlude tags in 3D. A uniform horizontal motion smear, brightness multiplier, seeded noise, radial lens mismatch, JPEG loss and a central obstruction approximate image degradation. They do not predict a particular phone's optics.
- Synthetic images go through the same OpenCV detector and Rust geometry as the phone. Synthetic trials use the simulation plant and its recovery policy. Real video uses the forward-only mock controller. Neither trial measures physical steering or stopping.

### Reproduce the checks

After building the assets, run `node scripts/smoke-moving.mjs` for the stationary kart and moving laps. For the full checks install Playwright with Chromium, then run the following command. Set the module variable to an absolute directory if Playwright is installed outside Node's search path.

```sh
MARIO_PLAYWRIGHT_MODULE=playwright MARIO_TEST_3D=1 KART_SWEEP=1 BLE_PYTHON=/usr/bin/python3 scripts/smoke-toolchains.sh
```

On 2026-12-13 in the Ubuntu x86-64 development container, Node 22.23.2 and Rust 1.100.1 used rebuilt Rust WASM and existing OpenCV browser assets (`REUSE_VISION_WASM=1`). The 6 s marker-only stationary test used the demo starting pose, Walk around, seed 1 and 10 Hz. Of 60 frames, 59 produced a pose. Peak error over those fits was 17.68 mm and 0.008 rad. At 2.2 s two floor markers were detected without a usable camera fit. Handheld, walking, trackside and follow trials completed. Long blackout and 300 ms delay tests stopped.

The optional `KART_SWEEP=1` check completed all 18 marker-only handheld laps. It varied the seed (1, 17, 101), downward tilt (67°, 74°, 81°) and added shake (0° or 0.75°). Height was 3.85 m and the stand-off was adjusted to centre the view at each tilt.

Headless Chromium with software WebGL completed a moving 3D lap. One timed pass of the 960 × 720 demo with handheld motion, seed 1 and image effects off measured the following time inside the worker. This includes rendering, detection, fitting and advancing the simulated plant. It excludes worker startup, transfer to the page and display.

| Renderer | Captures | Median | 95th percentile |
| --- | ---: | ---: | ---: |
| Synthetic markers | 65 | 8.9 ms | 10.8 ms |
| Synthetic 3D | 66 | 33.1 ms | 37.3 ms |

A manual move out of coverage and the subsequent saved scenario replay produced identical commands through tracking loss. The [browser checks](../scripts/smoke-video.mjs) also exercised scenario replay, blackout, simulated webcam input, local WebM decoding and repeated timed analysis. The webcam fixture was a generated canvas stream. These checks leave real handheld accuracy, camera throughput, lighting and hardware latency open.

On 2026-12-13, headless Chromium uploaded a two-second WebM from a generated canvas over loopback HTTPS. The saved bytes matched the original. Selecting the same clip under a second name reused the existing file. Local-only playback and simulated camera input made no upload requests. The [HTTPS checks](../scripts/smoke-sim.py) also exercised a synthetic MP4 header with a 2 MiB payload, invalid input, concurrent uploads, an oversized request, an interrupted transfer and a conflicting file on disk. These tests used temporary storage. A phone upload over Wi-Fi and a full 4 GiB transfer remain unverified.

### Live clip validation

On 2026-12-13, headless desktop Chromium 160 in the Linux development container ran two six-second measurements on the same generated 960 × 720, 25 fps tag fixture. The [browser test](../scripts/smoke-video.mjs) observed 25 detection results per second in both cases. Median frame age was 10 ms with buffering and 9 ms without it. The respective 95th percentiles were 17 and 16 ms. The test previewed, uploaded, retried and analyzed a saved clip. It also checked camera interruption and cancellation of a restart that would discard footage.

A separate real-time 125-second trial used a generated 1280 × 960 moving pattern without tags at 30 fps in a 390 × 844 viewport. It produced playable clips of 29.96, 59.24 and 119.96 seconds. The full MP4 saved successfully to isolated test storage. The [worker checks](../scripts/smoke-clips.mjs) exercised MP4 and WebM seeking with accelerated timestamps, unsupported encoding, memory eviction and recording slowdown. The server rotation test used an eight-byte quota with four-byte fixtures and protected an original and an unrelated file. These desktop measurements do not establish phone battery use, thermal behavior or detection latency. A five-minute Android Chrome comparison on the same lens, lighting and course remains open. Target less than 5% throughput loss and less than 10 ms additional median detection age.

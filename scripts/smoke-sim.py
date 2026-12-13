#!/usr/bin/env python3
"""Verify the standalone simulator and its HTTPS API without hardware."""

import csv
import hashlib
import http.client
import json
import math
import os
from pathlib import Path
import select
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: smoke-sim.py KART_SIM")
    binary = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory(prefix="mario-sim-smoke-") as directory:
        root = Path(directory)
        repo = Path(__file__).resolve().parents[1]
        if os.environ.get("MARIO_PLAYWRIGHT_MODULE"):
            (root / "web").symlink_to(repo / "web", target_is_directory=True)
        subprocess.run([binary, "--output-dir", "output"], cwd=root, check=True)
        batch = json.loads((root / "output/result.json").read_text())
        ET.parse(root / "output/result.svg")
        assert batch["status"] == "completed"
        assert batch["metrics"]["requested_laps"] == 3
        assert batch["elapsed_ms"] == len(batch["commands"]) * batch["step_ms"]
        subprocess.run([binary, "--laps", "1", "--output-dir", "one-lap"], cwd=root, check=True)
        lap = json.loads((root / "one-lap/result.json").read_text())
        assert_completed_lap(lap)

        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
             "-subj", "/CN=localhost", "-addext", "subjectAltName=IP:127.0.0.1",
             "-keyout", "key.pem", "-out", "cert.pem"],
            cwd=root, check=True, capture_output=True,
        )
        tls = ssl.create_default_context(cafile=str(root / "cert.pem"))
        with subprocess.Popen(
            [binary, "serve", "--address", "127.0.0.1:0", "--cert", "cert.pem", "--key", "key.pem"],
            cwd=root, stderr=subprocess.PIPE, text=True,
            env={**os.environ, "MARIO_RECORDINGS_DIR": str(root / "videos")},
        ) as server:
            try:
                if not select.select([server.stderr], [], [], 5)[0]:
                    raise RuntimeError("kart-sim did not start within 5 seconds")
                startup = server.stderr.readline().strip()
                prefix = "Kart simulator listening at "
                if not startup.startswith(prefix):
                    raise RuntimeError(f"kart-sim failed to start: {startup}")
                url = startup.removeprefix(prefix).rstrip("/")
                logs = root / "runs/sim-server"
                check_api(url, tls, lap, logs)
                if os.environ.get("MARIO_PLAYWRIGHT_MODULE"):
                    replay = binary.with_name("kart-server")
                    subprocess.run(["node", "scripts/smoke-video.mjs", url, logs,
                                    *([replay] if replay.exists() else [])],
                                   cwd=repo, check=True, timeout=120)
            finally:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()

    print("Simulation CLI and HTTPS verified with certificate validation and an edited track.")


def check_api(base, tls, lap, logs):
    def request(path, body=None, expected=200, headers=None):
        if isinstance(body, dict):
            body = json.dumps(body).encode()
        req = urllib.request.Request(
            base + path, data=body, headers=headers or {"content-type": "application/json"}
        )
        try:
            response = urllib.request.urlopen(req, context=tls, timeout=5)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            content = response.read()
            assert response.status == expected, (response.status, content[:200])
            return content

    assert b"Kart simulation" in request("/")
    assert b"/api/simulate" in request("/app.js")
    assert b"#map" in request("/app.css")
    videos = logs.parents[1] / "videos"
    upload = "/api/recordings"
    headers = {"X-Save-Recording": "1", "Content-Type": "video/mp4"}
    # A container signature and payload large enough to cross the JSON limit.
    payload = bytes.fromhex("000000186674797069736f6d") + bytes(2 * 1024 * 1024)
    request(upload, b"missing header", 403)
    request(upload, b"invalid container", 415, headers)
    # Send just a header and a short prefix to test the size limit and a disconnect.
    host = urllib.parse.urlsplit(base).netloc
    connection = http.client.HTTPSConnection(host, context=tls, timeout=5)
    try:
        connection.request("POST", upload, payload[:20], {**headers, "Content-Length": str(4 * 1024**3 + 1)})
        assert connection.getresponse().status == 413
    finally:
        connection.close()
    connection = http.client.HTTPSConnection(host, context=tls, timeout=5)
    try:
        connection.request("POST", upload, payload[:20], {**headers, "Content-Length": "100"})
        for _ in range(100):
            if list(videos.glob("*.part")):
                break
            time.sleep(.02)
        assert list(videos.glob("*.part"))
        request(upload, payload[:20], 429, headers)
    finally:
        connection.close()
    for _ in range(100):
        if not list(videos.glob("*.part")):
            break
        time.sleep(.02)
    assert not list(videos.glob("*"))
    receipt = json.loads(request(upload, payload, 201, headers))
    name = hashlib.sha256(payload).hexdigest() + ".mp4"
    assert receipt == {"name": name, "bytes": len(payload), "duplicate": False}
    path = videos / name
    assert path.read_bytes() == payload and path.stat().st_mode & 0o077 == 0
    inode = path.stat().st_ino
    assert json.loads(request(upload, payload, 200, headers))["duplicate"]
    assert path.stat().st_ino == inode
    request(upload, expected=405)
    request(upload + "/" + name, expected=404)
    path.write_bytes(b"existing file")
    request(upload, payload, 500, headers)
    assert path.read_bytes() == b"existing file" and list(videos.iterdir()) == [path]

    usage = upload + "/live"
    live_headers = {**headers, "X-Recording-Source": "live"}
    assert json.loads(request(usage)) == {"used": 0, "limit": 1024**3}
    live = json.loads(request(upload, payload, 201, live_headers))
    assert live["name"].startswith("live/") and live["name"].endswith("_" + name)
    assert (videos / live["name"]).read_bytes() == payload
    assert json.loads(request(upload, payload, 200, live_headers))["duplicate"]
    request(upload, b"invalid container", 415, live_headers)
    request(upload, payload[:20], 400, {**headers, "X-Recording-Source": "../live"})
    request(usage + "/" + Path(live["name"]).name, expected=404)
    assert json.loads(request(usage))["used"] == len(payload)
    assert path.read_bytes() == b"existing file"

    baseline = json.loads(request("/api/demo"))
    assert baseline["result"] == lap
    assert not logs.exists(), "GET must not record a run"
    request("/api/runs", {"run_id": "../badbadbadbadbadbad"}, 422)
    run_id = "1234567890abcdef"
    request("/api/runs", {"run_id": run_id}, 204)
    recorded = logs / run_id
    timestamp = recorded.stat().st_mtime_ns
    request("/api/runs", {"run_id": run_id}, 204)
    assert recorded.stat().st_mtime_ns == timestamp and list(logs.iterdir()) == [recorded]
    assert {f.name for f in recorded.iterdir()} == {"metadata.json", "samples.csv", "events.csv"}
    meta = json.loads((recorded / "metadata.json").read_text())
    assert meta["run_id"] == run_id and meta["source"] == "fast_preview"
    with (recorded / "samples.csv").open() as f:
        samples = list(csv.DictReader(f))
    assert len(samples) == lap["metrics"]["command_count"] + 1
    assert float(samples[-1]["at_ms"]) == lap["elapsed_ms"]
    assert samples[-1]["requested_pwm"] == samples[-1]["requested_speed_mps"] == ""
    assert float(samples[-1]["actual_x_m"]) == lap["final_pose"]["x"]
    assert all(float(row["longitudinal_accel_g"]) == tick["longitudinal_accel_g"]
               for row, tick in zip(samples, lap["commands"]))
    request("/runs/sim-server/" + run_id + "/samples.csv", expected=404)
    assert set(baseline["course"]) == {"rig", "path", "anchors", "lane_width", "physics"}
    assert baseline["course"]["physics"] == lap["physics"]
    assert math.isclose(math.degrees(lap["physics"]["steering"]["max_angle_rad"]), 25)
    assert max(abs(x) for x, _ in baseline["course"]["path"]) <= 1.68
    assert max(abs(y) for _, y in baseline["course"]["path"]) <= 0.84
    y_min = min(y for _, y in baseline["course"]["path"])
    y_max = max(y for _, y in baseline["course"]["path"])
    paper = baseline["floor"]["tag_size"] * 0.625 * math.sqrt(2)
    lane_and_paper = baseline["course"]["lane_width"] / 2 + paper
    assert all(floor["y"] < y_min - lane_and_paper or floor["y"] > y_max + lane_and_paper
               for floor in baseline["floor"]["tags"].values())
    assert lap["metrics"]["recoveries_completed"] == 0
    assert all(frame["command"]["speed"] >= 0 and not frame["recovery_active"]
               for frame in lap["commands"])

    edit = {key: baseline["course"][key] for key in ("path", "lane_width")}
    assert json.loads(request("/api/simulate", edit)) == lap
    bounds = baseline["planner_limit_options"]
    assert bounds["speed_mps"] == {"default": 1.5, "min": 0.15, "max": 1.58}
    assert math.isclose(bounds["corner_accel_g"]["default"], 2.943 / 9.81)
    assert bounds["corner_accel_g"]["min"] == .015
    assert bounds["corner_accel_g"]["max"] == .6
    slow = json.loads(request("/api/simulate", {**edit, "planner_limits": {"speed_mps": .32}}))
    assert_completed_lap(slow, min_speed_mps=.30)
    assert max(abs(frame["command"]["speed"]) for frame in slow["commands"]) == .32
    gentle = json.loads(request("/api/simulate", {**edit, "planner_limits": {"corner_accel_g": .15}}))
    assert_completed_lap(gentle)
    targets = [frame["command"]["speed"] for frame in gentle["commands"] if frame["command"]["speed"] > 0]
    original = [frame["command"]["speed"] for frame in lap["commands"] if frame["command"]["speed"] > 0]
    assert max(targets) == max(original)
    assert min(targets) < min(original)
    very_gentle = json.loads(request("/api/simulate", {**edit, "planner_limits": {"corner_accel_g": .022}}))
    assert_completed_lap(very_gentle)
    fast = json.loads(request("/api/simulate", {**edit, "planner_limits": {"speed_mps": 1.58, "corner_accel_g": .6}}))
    assert_completed_lap(fast, min_speed_mps=1.50)
    assert fast["metrics"]["recoveries_completed"] == 0
    for limits, message in [({"speed_mps": 1.59}, b"Speed limit"), ({"corner_accel_g": .601}, b"Cornering limit")]:
        assert message in request("/api/simulate", {**edit, "planner_limits": limits}, expected=422)

    edit["path"][3][1] += 0.04
    edited = json.loads(request("/api/simulate", edit))
    assert_completed_lap(edited)
    assert edited["commands"] != lap["commands"]
    assert json.loads(request("/api/simulate", {**edit, "rig": {"speed": 1000}})) == edited

    translated = {**edit, "path": [[x + 2, y - 1] for x, y in edit["path"]]}
    moved = json.loads(request("/api/simulate", translated))
    assert_completed_lap(moved)
    original_pose = edited["initial_detection"]["pose"]
    moved_pose = moved["initial_detection"]["pose"]
    assert math.isclose(moved_pose["x"], original_pose["x"] + 2, abs_tol=1e-10)
    assert math.isclose(moved_pose["y"], original_pose["y"] - 1, abs_tol=1e-10)
    assert math.isclose(moved_pose["yaw"], original_pose["yaw"], abs_tol=1e-10)

    rotated = {**edit, "path": [[-y, x] for x, y in edit["path"]]}
    turned = json.loads(request("/api/simulate", rotated))
    assert_completed_lap(turned)
    turned_pose = turned["initial_detection"]["pose"]
    assert math.isclose(turned_pose["x"], -original_pose["y"], abs_tol=1e-10)
    assert math.isclose(turned_pose["y"], original_pose["x"], abs_tol=1e-10)
    heading_delta = turned_pose["yaw"] - original_pose["yaw"]
    assert math.isclose(math.remainder(heading_delta, math.tau), math.pi / 2, abs_tol=1e-10)

    rectangle = [[0, 0], [.65, 0], [1.3, 0], [1.3, 1.3], [0, 1.3],
                 [-1.3, 1.3], [-1.3, 0], [-.65, 0]]
    for sign in [1, -1]:
        sharp = {"path": [[x, y * sign] for x, y in rectangle], "lane_width": .42}
        before = set(logs.iterdir())
        recovered = json.loads(request("/api/simulate", sharp))
        directory, = set(logs.iterdir()) - before
        with (directory / "events.csv").open() as f:
            events = list(csv.DictReader(f))
        assert [e["event"] for e in events].count("reversal_request") == 8
        assert [e["event"] for e in events].count("speed_zero_crossing") == 8
        assert events[-1]["event"] == "completed"
        assert_completed_lap(recovered)
        assert recovered["metrics"]["recoveries_completed"] == 4
        reverse_time_m_s = sum(
            max(0, -frame["actual_speed_mps"])
            for frame in recovered["commands"] if frame["recovery_active"]
        )
        assert reverse_time_m_s * recovered["step_ms"] / 1000 >= 1.0
        final = recovered["final_pose"]
        assert math.hypot(final["x"], final["y"]) < .04

    request("/api/simulate", {**edit, "path": [[0, 0], [0, 0], [1, 0]]}, 422)
    request("/api/simulate", b"{", 400)
    request("/api/simulate", b" " * (1024 * 1024 + 1), 413)
    assert json.loads(request("/api/demo"))["result"] == lap
    assert not any(d.name.startswith(".") for d in logs.iterdir())
    # Simulate a disk error. The preview must still be usable.
    logs.rename(logs.with_name("saved"))
    logs.touch()
    assert json.loads(request("/api/simulate", edit)) == edited
    request("/api/runs", {"run_id": run_id}, 500)
    logs.unlink()
    logs.with_name("saved").rename(logs)


def assert_completed_lap(result, min_speed_mps=.40):
    assert result["status"] == "completed"
    assert result["metrics"]["requested_laps"] == 1
    assert 1 <= result["metrics"]["completed_laps"] < 1.01
    step = result["step_ms"]
    seed_time = result["initial_detection"]["at_ms"]
    commands = result["commands"]
    assert len(commands) == result["metrics"]["command_count"]
    assert commands[0]["at_ms"] == seed_time
    assert commands[-1]["at_ms"] + step == seed_time + result["elapsed_ms"]
    assert result["elapsed_ms"] == len(commands) * step
    physics = result["physics"]
    assert step == physics["simulation"]["control_dt_s"] * 1000
    assert not result["disturbances"]
    assert any(frame["actual_speed_mps"] > min_speed_mps for frame in commands)
    assert all(frame["estimated_pose"] == frame["actual_pose"] for frame in commands)
    assert any(abs(frame["left_current_a"] - frame["right_current_a"]) > 0.005
               for frame in commands)
    pwm_limit = physics["drive"]["max_pwm"]
    current_limit = physics["drive"]["current_limit_a"]
    delay_ms = physics["simulation"]["command_delay_s"] * 1000
    for frame in commands:
        assert abs(frame["actual_steering_rad"]) <= physics["steering"]["max_angle_rad"]
        assert abs(frame["left_pwm"]) <= pwm_limit
        assert abs(frame["right_pwm"]) <= pwm_limit
        assert abs(frame["left_current_a"]) <= current_limit
        assert abs(frame["right_current_a"]) <= current_limit
        if frame["at_ms"] <= seed_time + delay_ms:
            assert frame["actual_speed_mps"] == frame["left_pwm"] == 0
    assert "lateral_accel_g" in result["final_state"]


if __name__ == "__main__":
    main()

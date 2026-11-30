#!/usr/bin/env python3
"""Verify the standalone simulator and its HTTPS API without hardware."""

import json
import math
from pathlib import Path
import select
import ssl
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: smoke-sim.py KART_SIM")
    binary = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory(prefix="mario-sim-smoke-") as directory:
        root = Path(directory)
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
        ) as server:
            try:
                if not select.select([server.stderr], [], [], 5)[0]:
                    raise RuntimeError("kart-sim did not start within 5 seconds")
                startup = server.stderr.readline().strip()
                prefix = "Kart simulator listening at "
                if not startup.startswith(prefix):
                    raise RuntimeError(f"kart-sim failed to start: {startup}")
                check_api(startup.removeprefix(prefix).rstrip("/"), tls, lap)
            finally:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()

    print("Simulation CLI and HTTPS verified with certificate validation and an edited track.")


def check_api(base, tls, lap):
    def request(path, body=None, expected=200):
        if isinstance(body, dict):
            body = json.dumps(body).encode()
        req = urllib.request.Request(
            base + path, data=body, headers={"content-type": "application/json"}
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
    baseline = json.loads(request("/api/demo"))
    assert baseline["result"] == lap
    assert set(baseline["course"]) == {"rig", "path", "lane_width"}

    edit = {key: baseline["course"][key] for key in ("path", "lane_width")}
    assert json.loads(request("/api/simulate", edit)) == lap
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

    request("/api/simulate", {**edit, "path": [[0, 0], [0, 0], [1, 0]]}, 422)
    request("/api/simulate", b"{", 400)
    request("/api/simulate", b" " * (1024 * 1024 + 1), 413)
    assert json.loads(request("/api/demo"))["result"] == lap


def assert_completed_lap(result):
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


if __name__ == "__main__":
    main()

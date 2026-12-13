#!/usr/bin/env python3
"""Start kart-server with temporary TLS and save one generated AprilTag BMP."""

import json
from math import cos, sin
import os
import pathlib
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request


def board(i, tilted=True):
    def project(x, y):
        a = 0.24 + 0.2 * cos(i * 1.5) if tilted else 0
        b = 0.31 * sin(i * 1.1) if tilted else 0
        x -= 0.12 + 0.05 * sin(i)
        y += 0.08 + 0.05 * cos(i)
        x, z = x * cos(b), x * sin(b)
        y, z = y * cos(a) - z * sin(a), y * sin(a) + z * cos(a) + 0.62 + 0.04 * cos(i)
        return [640 + 950 * x / z, 480 - 950 * y / z]

    return [dict(id=j, corners=[
        project(j % 4 * 0.08 + dx * 0.03, -(j // 4) * 0.08 + dy * 0.03)
        for dx, dy in [(-1, 1), (1, 1), (1, -1), (-1, -1)]
    ]) for j in range(12)]


def check_geometry(port, context):
    def post(endpoint, data, expected=200, hint=None):
        request = urllib.request.Request(
            f"https://127.0.0.1:{port}/api/{endpoint}", json.dumps(data).encode(),
            {"Content-Type": "application/json"})
        try:
            response = urllib.request.urlopen(request, context=context, timeout=30)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            body = response.read()
            if response.status != expected:
                raise RuntimeError(f"{endpoint} expected {expected}, got {response.status}: {body}")
            if hint is not None:
                assert hint in body.decode().lower(), body
            if expected == 200:
                return json.loads(body)

    views = [board(i) for i in range(12)]
    calibration = dict(width=1280, height=960, tag_size=0.06, pitch=0.08, views=views)
    camera = post("calibrate", calibration)
    for name, value in dict(fx=950, fy=950, cx=640, cy=480).items():
        assert abs(camera[name] - value) < 0.1, camera
    for invalid, hint in [([views[0]] * 12, "distinct views"),
                          ([board(i, False) for i in range(12)], "tilt"),
                          ([v + v[:1] for v in views[:8]], "distinct board")]:
        post("calibrate", dict(calibration, views=invalid), 422, hint)
    scan = dict(camera=camera, tag_size=0.06, views=[views[0][:8], views[1][4:]])
    floor = post("map", scan)
    for j in range(12):
        pose = floor["tags"][str(j)]
        assert abs(pose["x"] - j % 4 * 0.08) < 0.001, pose
        assert abs(pose["y"] + (j // 4) * 0.08) < 0.001, pose
        assert abs(pose["yaw"]) < 0.001, pose
    post("map", dict(scan, views=[views[0][:4], views[1][4:8]]), 422, "overlap")


def check_legacy_replay(server, temp_dir):
    # A downward-looking camera one metre above the origin. A fresh fix
    # after a 300 ms gap must leave the session stopped even without a tick.
    def tag(i, x, y, z):
        corners = [[x + dx, y + dy, z] for dx, dy in
                   [(-0.04, 0.04), (0.04, 0.04), (0.04, -0.04), (-0.04, -0.04)]]
        return corners, dict(id=i, corners=[
            [640 + 950 * u / (1 - z), 480 - 950 * v / (1 - z)] for u, v, z in corners])

    marker, kart = tag(30, 0, 0, 0.1)
    floor = {i: dict(x=x, y=y, yaw=0) for i, (x, y) in enumerate(
        [(-0.3, 0.2), (0.3, 0.2), (0.3, -0.2), (-0.3, -0.2)])}
    tags = [tag(i, p["x"], p["y"], 0)[1] for i, p in floor.items()] + [kart]
    course = dict(camera=dict(width=1280, height=960, fx=950, fy=950, cx=640, cy=480,
                              distortion=[0] * 5), floor=dict(tag_size=0.08, tags=floor),
                  rig=dict(markers={30: marker}, wheelbase=0.25, kart_width=0.2,
                           speed=1.5, max_steer=0.45, lookahead=0.3),
                  path=[[-2, 0], [2, 0], [2, 1], [-2, 1]], lane_width=0.6)
    events = [dict(kind="vision", at=20, captured=0, tags=tags), dict(kind="tick", at=20),
              dict(kind="write", at=21, speed=40, steering=0),
              dict(kind="vision", at=300, captured=300, tags=tags), dict(kind="tick", at=300)]
    path = temp_dir / "legacy.json"
    path.write_text(json.dumps(dict(course=course, events=events)))
    output = subprocess.check_output([server, "replay", path], text=True)
    first, last = map(json.loads, output.splitlines())
    assert first["computed"]["speed"] > 0, first
    assert last["computed"] is None and last["state"] == "tracking_lost", last


def main() -> int:
    if len(sys.argv) != 3:
        raise SystemExit("usage: smoke-native.py KART_SERVER OUTPUT_BMP")
    server_binary = pathlib.Path(sys.argv[1]).resolve()
    output_bmp = pathlib.Path(sys.argv[2]).resolve()
    root = pathlib.Path(__file__).resolve().parent.parent

    with tempfile.TemporaryDirectory(prefix="mario-bot-smoke-") as temp:
        temp_dir = pathlib.Path(temp)
        cert = temp_dir / "server.pem"
        key = temp_dir / "server-key.pem"
        log = temp_dir / "server.log"
        subprocess.run(
            [
                "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                "-keyout", str(key), "-out", str(cert), "-subj", "/CN=localhost",
                "-days", "1",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]

        with log.open("wb") as server_log:
            server = subprocess.Popen(
                [str(server_binary), "serve", f"127.0.0.1:{port}", str(cert), str(key)],
                cwd=root,
                stdout=subprocess.DEVNULL,
                stderr=server_log,
            )
            try:
                context = ssl._create_unverified_context()
                request = urllib.request.Request(f"https://127.0.0.1:{port}/api/tag/23")
                response = None
                last_error = None
                for _ in range(100):
                    if server.poll() is not None:
                        break
                    try:
                        response = urllib.request.urlopen(request, context=context, timeout=1)
                        break
                    except Exception as error:  # server may still be loading TLS/OpenCV
                        last_error = error
                        time.sleep(0.05)

                if response is None:
                    server_log.flush()
                    details = log.read_text(errors="replace")
                    raise RuntimeError(f"kart-server did not respond: {last_error}\n{details}")

                body = response.read()
                if response.status != 200 or response.headers.get_content_type() != "image/bmp":
                    raise RuntimeError("/api/tag/23 did not return an image/bmp response")
                if body[:2] != b"BM" or len(body) != 54 + 96 * 96 * 3:
                    raise RuntimeError("native OpenCV returned an invalid 96x96 BMP marker")
                if set(body[54:]) != {0, 255}:
                    raise RuntimeError("native OpenCV marker image was not black and white")
                output_bmp.parent.mkdir(parents=True, exist_ok=True)
                output_bmp.write_bytes(body)
                check_geometry(port, context)
                check_legacy_replay(server_binary, temp_dir)
                if os.environ.get("MARIO_PLAYWRIGHT_MODULE"):
                    subprocess.run(["node", "scripts/smoke-phone.mjs", f"https://127.0.0.1:{port}",
                                    str(server_binary)], cwd=root, check=True, timeout=90)
            finally:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()

    print("Native Rust/OpenCV server: HTTPS marker, calibration, floor map and legacy replay passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

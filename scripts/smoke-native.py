#!/usr/bin/env python3
"""Start kart-server with temporary TLS and save one generated AprilTag BMP."""

import pathlib
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.request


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
            finally:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()

    print("Native Rust/OpenCV server: HTTPS tag endpoint generated AprilTag 23.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

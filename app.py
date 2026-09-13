"""Serve the local FlyBrain viewer and its thread-owned FlyGym runtime."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.metadata
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

from flybrain.runtime import FlyRuntime
from flybrain.bench_view import BenchOverview
from flybrain.landmark import LandmarkConfig


HOST = "127.0.0.1"
PORT = 8765
PROJECT_ROOT = Path(__file__).resolve().parent
WEB_ROOT = PROJECT_ROOT / "web"
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/bench-report.css": ("bench-report.css", "text/css; charset=utf-8"),
}
LOCAL_HOSTS = {"127.0.0.1", "localhost"}


def landmark_from_environment(value: str | None = None) -> LandmarkConfig | None:
    """Resolve the one supported constructor-time arena selection."""
    raw = os.environ.get("FLYBRAIN_ARENA", "") if value is None else value
    if not isinstance(raw, str):
        raise ValueError("FLYBRAIN_ARENA must be text when provided.")
    selected = raw.strip().lower()
    if not selected:
        return None
    if selected != "landmark":
        raise ValueError("FLYBRAIN_ARENA must be empty or 'landmark'.")
    return LandmarkConfig(id="beacon")


class FlyBrainServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, handler, runtime: FlyRuntime):
        super().__init__(address, handler)
        self.runtime = runtime
        self.bench = BenchOverview()


class Handler(BaseHTTPRequestHandler):
    server_version = "FlyBrainLocal/0.1"

    def do_GET(self) -> None:
        if not self._request_is_local():
            self._json(403, {"error": "This experiment only accepts local requests."})
            return
        path = urlsplit(self.path).path
        if path == "/api/state":
            self._json(200, self.server.runtime.get_state())
        elif path == "/api/frame.jpg":
            frame, frame_id = self.server.runtime.get_frame_snapshot()
            if frame is None:
                self._json(503, {"error": "A simulation frame is not ready yet."})
            else:
                self._bytes(
                    200,
                    frame,
                    "image/jpeg",
                    cache=False,
                    extra_headers={"X-Frame-Id": str(frame_id)},
                )
        elif path == "/api/arena-frame.jpg":
            frame, frame_id = self.server.runtime.get_arena_frame_snapshot()
            if frame is None:
                self._json(404, {"error": "This runtime has no arena overview frame."})
            else:
                self._bytes(
                    200,
                    frame,
                    "image/jpeg",
                    cache=False,
                    extra_headers={"X-Frame-Id": str(frame_id)},
                )
        elif path == "/api/info":
            self._json(200, self._runtime_info())
        elif path == "/api/bench":
            self._json(200, self.server.bench.snapshot())
        elif path.startswith("/bench/") and path.endswith("/report"):
            run_id = path[len("/bench/"):-len("/report")]
            try:
                report = self.server.bench.report_html(run_id)
            except (OSError, ValueError):
                self._json(404, {"error": "Saved experiment report is unavailable."})
            else:
                self._bytes(200, report, "text/html; charset=utf-8", cache=False)
        elif path in STATIC_FILES:
            filename, content_type = STATIC_FILES[path]
            file_path = (WEB_ROOT / filename).resolve()
            if file_path.parent != WEB_ROOT.resolve() or not file_path.is_file():
                self._json(404, {"error": "Viewer file not found."})
            else:
                self._bytes(200, file_path.read_bytes(), content_type, cache=False)
        else:
            self._json(404, {"error": "Not found."})

    def do_POST(self) -> None:
        if not self._request_is_local():
            self._json(403, {"error": "This experiment only accepts local requests."})
            return
        if urlsplit(self.path).path != "/api/action":
            self._json(404, {"error": "Not found."})
            return
        content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip()
        if content_type != "application/json":
            self._json(415, {"error": "Actions require application/json."})
            return
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._json(400, {"error": "Invalid Content-Length."})
            return
        if content_length <= 0 or content_length > 1024:
            self._json(400, {"error": "Action body must be between 1 and 1024 bytes."})
            return
        try:
            payload = json.loads(self.rfile.read(content_length))
            if not isinstance(payload, dict):
                raise ValueError("Action body must be a JSON object.")
            state = self.server.runtime.command(payload)
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
            self._json(400, {"error": str(exc)})
            return
        except TimeoutError as exc:
            self._json(504, {"error": str(exc)})
            return
        except RuntimeError as exc:
            self._json(503, {"error": str(exc)})
            return
        self._json(200, state)

    def _request_is_local(self) -> bool:
        host = self.headers.get("Host", "").split(":", 1)[0].lower()
        if host not in LOCAL_HOSTS:
            return False
        origin = self.headers.get("Origin")
        if origin:
            parsed = urlsplit(origin)
            try:
                origin_port = parsed.port
            except ValueError:
                return False
            if (
                parsed.scheme != "http"
                or parsed.hostname not in LOCAL_HOSTS
                or origin_port != PORT
            ):
                return False
        return True

    @staticmethod
    def _runtime_info() -> dict:
        return {
            "model": "NeuroMechFly body, 42 position-actuated leg DOFs",
            "capabilities": {
                "locomotion": "Walking body with procedural leg control",
                "wings": "Visible fixed wing geometry; no wing joints or actuators in this configuration",
                "flight": "Not simulated; an articulated flight model is a separate experiment",
                "sensing": "Direct simulator measurements; no calibrated biological sensory encoding",
                "neural_bridge": "Explicit attached owner and ordered motor steps; paused between bounded physics advances",
            },
            "versions": {
                "flygym": importlib.metadata.version("flygym"),
                "mujoco": importlib.metadata.version("mujoco"),
            },
            "control_semantics": "Selecting idle/forward/left/right also resumes; reset pauses at idle.",
            "compute": "MuJoCo CPU physics; offscreen OpenGL renderer device not inferred.",
            "runtime_mode": {
                "physics_timestep_s": 0.0001,
                "controller_rate_hz": 10000,
                "target_frame_rate_hz": 24,
                "pacing": "At most 1x realtime; measured rate is reported.",
            },
            "sources": [
                {
                    "name": "FlyGym",
                    "url": "https://github.com/NeLy-EPFL/flygym",
                    "license": "Apache-2.0",
                },
                {
                    "name": "Hybrid turning tutorial",
                    "url": "https://neuromechfly.org/tutorials/4d_turning_controller/",
                },
            ],
        }

    def _json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self._bytes(status, body, "application/json; charset=utf-8", cache=False)

    def _bytes(
        self,
        status: int,
        body: bytes,
        content_type: str,
        *,
        cache: bool,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "public, max-age=300" if cache else "no-store")
        for name, value in (extra_headers or {}).items():
            self.send_header(name, value)
        if content_type.startswith("text/html"):
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; img-src 'self' blob:; style-src 'self'; "
                "script-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'",
            )
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args) -> None:
        if len(args) >= 2 and str(args[1]).startswith(("4", "5")):
            print(f"{self.address_string()} - {format % args}")


def main() -> None:
    runtime = FlyRuntime(landmark=landmark_from_environment())
    runtime.start()
    server = FlyBrainServer((HOST, PORT), Handler, runtime)
    print(f"FlyBrain is available at http://{HOST}:{PORT}")
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        runtime.stop()


if __name__ == "__main__":
    main()

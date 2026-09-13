"""Serve the local full-MaleCNS neural observatory on 127.0.0.1:8767."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from flybrain.neural_runtime import NeuralRuntime


HOST = "127.0.0.1"
PORT = 8767
PROJECT_ROOT = Path(__file__).resolve().parent
WEB_ROOT = PROJECT_ROOT / "web"
STATIC_FILES = {
    "/": ("brain.html", "text/html; charset=utf-8"),
    "/brain.html": ("brain.html", "text/html; charset=utf-8"),
    "/brain.js": ("brain.js", "text/javascript; charset=utf-8"),
    "/brain.css": ("brain.css", "text/css; charset=utf-8"),
    "/anatomy.js": ("anatomy.js", "text/javascript; charset=utf-8"),
}
LOCAL_HOSTS = {"127.0.0.1", "localhost"}


class BrainServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, handler, runtime: NeuralRuntime):
        super().__init__(address, handler)
        self.runtime = runtime


class Handler(BaseHTTPRequestHandler):
    server_version = "FlyBrainNeuralLocal/0.1"

    def do_GET(self) -> None:
        if not self._request_is_local():
            self._json(403, {"error": "This neural service only accepts local requests."})
            return
        parsed = urlsplit(self.path)
        path = parsed.path
        try:
            if path == "/api/state":
                self._json(200, self.server.runtime.get_state())
            elif path == "/api/history":
                query = parse_qs(parsed.query, keep_blank_values=True)
                if set(query) - {"limit"} or len(query.get("limit", ["120"])) != 1:
                    raise ValueError("history accepts one optional limit parameter")
                raw_limit = query.get("limit", ["120"])[0]
                if not raw_limit.isascii() or not raw_limit.isdecimal():
                    raise ValueError("history limit must be a positive integer")
                self._json(200, self.server.runtime.get_history(int(raw_limit)))
            elif path == "/api/info":
                self._json(200, self.server.runtime.get_info())
            elif path == "/api/anatomy/manifest":
                self._json(200, self.server.runtime.get_anatomy_manifest())
            elif path == "/api/anatomy/activity":
                self._json(200, self.server.runtime.get_anatomy_activity())
            elif path.startswith("/api/anatomy/assets/"):
                self._bytes(200, self.server.runtime.get_anatomy_asset(path[len("/api/anatomy/assets/"):]),
                            "application/octet-stream")
            elif path == "/api/body-frame.jpg":
                body, content_type = self.server.runtime.get_body_frame()
                self._bytes(200, body, content_type)
            elif path == "/api/body-arena-frame.jpg":
                body, content_type = self.server.runtime.get_body_frame(arena=True)
                self._bytes(200, body, content_type)
            elif path.startswith("/runs/") and path.endswith("/report"):
                run_id = path[len("/runs/"):-len("/report")]
                self._json(200, self.server.runtime.report(run_id))
            elif path in STATIC_FILES:
                filename, content_type = STATIC_FILES[path]
                file_path = (WEB_ROOT / filename).resolve()
                if file_path.parent != WEB_ROOT.resolve() or not file_path.is_file():
                    self._json(404, {"error": "Neural viewer file not found."})
                else:
                    self._bytes(200, file_path.read_bytes(), content_type)
            else:
                self._json(404, {"error": "Not found."})
        except ValueError as error:
            self._json(400, {"error": str(error)})
        except FileNotFoundError:
            self._json(404, {"error": "Saved neural run report is unavailable."})
        except RuntimeError as error:
            self._json(503, {"error": str(error)})

    def do_POST(self) -> None:
        if not self._request_is_local():
            self._json(403, {"error": "This neural service only accepts local requests."})
            return
        if urlsplit(self.path).path != "/api/action":
            self._json(404, {"error": "Not found."})
            return
        if self.headers.get("Content-Type", "").split(";", 1)[0].strip() != "application/json":
            self._json(415, {"error": "Actions require application/json."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._json(400, {"error": "Invalid Content-Length."})
            return
        if length < 1 or length > 32_768:
            self._json(400, {"error": "Action body must be between 1 and 32768 bytes."})
            return
        try:
            payload = json.loads(self.rfile.read(length))
            self._json(200, self.server.runtime.command(payload))
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as error:
            self._json(400, {"error": str(error)})
        except TimeoutError as error:
            self._json(504, {"error": str(error)})
        except RuntimeError as error:
            self._json(503, {"error": str(error)})

    def _request_is_local(self) -> bool:
        host_header = self.headers.get("Host", "")
        try:
            parsed_host = urlsplit("//" + host_header)
            host = parsed_host.hostname
            port = parsed_host.port
        except ValueError:
            return False
        if host not in LOCAL_HOSTS or port not in (None, PORT):
            return False
        origin = self.headers.get("Origin")
        if origin:
            try:
                parsed_origin = urlsplit(origin)
                origin_port = parsed_origin.port
            except ValueError:
                return False
            if parsed_origin.scheme != "http" or parsed_origin.hostname not in LOCAL_HOSTS or origin_port != PORT:
                return False
        return self.client_address[0] in LOCAL_HOSTS

    def _json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, separators=(",", ":"), allow_nan=False).encode("utf-8")
        self._bytes(status, body, "application/json; charset=utf-8")

    def _bytes(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; style-src 'self'; script-src 'self'; connect-src 'self'")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_: object) -> None:
        pass


def main() -> None:
    runtime = NeuralRuntime()
    runtime.start()
    server = BrainServer((HOST, PORT), Handler, runtime)
    print(f"Full MaleCNS neural observatory: http://{HOST}:{PORT}")
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        server.server_close()
        runtime.stop()


if __name__ == "__main__":
    main()

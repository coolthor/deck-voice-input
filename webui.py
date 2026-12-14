"""Tiny local HTTP API + settings page for voice_input (stdlib only, 127.0.0.1)."""
import json, os, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

WEB = Path(__file__).resolve().parent / "web"


def serve(sh, cfg, config_path, combo_mask, port=8765, host="127.0.0.1"):
    def save(data):
        tmp = Path(str(config_path) + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, config_path)
        sh.reload.set()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json; charset=utf-8"):
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body)

        def _body(self):
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n) or b"{}")

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                return self._send(200, (WEB / "index.html").read_bytes(), "text/html; charset=utf-8")
            if self.path == "/api/status":
                return self._send(200, sh.status())
            if self.path == "/api/config":
                return self._send(200, json.loads(Path(config_path).read_text(encoding="utf-8")))
            self._send(404, {"error": "not found"})

        def do_POST(self):
            # only same-origin pages may change settings (blocks other websites in the browser)
            origin = self.headers.get("Origin")
            if origin and origin not in (f"http://127.0.0.1:{port}", f"http://localhost:{port}"):
                return self._send(403, {"error": "bad origin"})
            try:
                body = self._body()
            except Exception:
                return self._send(400, {"error": "bad json"})
            cur = json.loads(Path(config_path).read_text(encoding="utf-8"))
            if self.path == "/api/config":
                try:
                    combo_mask(body.get("button", cur.get("button", "L4")))
                except KeyError as e:
                    return self._send(400, {"error": f"未知按鍵 {e}"})
                cur.update({k: v for k, v in body.items() if not k.startswith("_")})
                save(cur); return self._send(200, {"ok": True})
            if self.path == "/api/enabled":
                cur["enabled"] = bool(body.get("enabled")); save(cur)
                return self._send(200, {"ok": True, "enabled": cur["enabled"]})
            if self.path == "/api/capture":
                with sh.lock:
                    sh.capture = {"active": True, "mask": 0, "result": None, "t": time.time()}
                sh.reload.set()
                return self._send(200, {"ok": True})
            self._send(404, {"error": "not found"})

    srv = ThreadingHTTPServer((host, port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(time.strftime("%H:%M:%S"), f"settings UI on http://{host}:{port}", flush=True)
    return srv

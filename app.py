from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse
import json, threading, time

WEB = Path(__file__).resolve().parent / "web"
lock = threading.Lock()
scan = {}
latest = {"angle": None, "distance": None, "updated": None}

class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB), **kwargs)
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()
    def reply(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/scan":
            with lock:
                pts = [{"angle": a, "distance": d} for a, d in sorted(scan.items())]
                last = dict(latest)
            return self.reply({"scan": pts, "latest": last, "count": len(pts)})
        if path == "/api/health":
            return self.reply({"ok": True, "device": "ESP32 LiDAR receiver"})
        return super().do_GET()
    def do_POST(self):
        path = urlparse(self.path).path
        n = int(self.headers.get("Content-Length", "0"))
        if n <= 0 or n > 1000000:
            return self.reply({"ok": False, "error": "Invalid body"}, 400)
        try:
            payload = json.loads(self.rfile.read(n))
        except Exception:
            return self.reply({"ok": False, "error": "Expected JSON"}, 400)
        if path == "/api/reset":
            with lock:
                scan.clear()
                latest.update(angle=None, distance=None, updated=time.time())
            return self.reply({"ok": True})
        if path != "/api/scan":
            return self.reply({"ok": False, "error": "Unknown endpoint"}, 404)
        items = payload if isinstance(payload, list) else payload.get("scan", [payload])
        accepted = 0
        with lock:
            for p in items:
                try:
                    a = round((float(p["angle"]) % 360) * 2) / 2
                    a %= 360
                    d = float(p["distance"])
                    if not 0 < d <= 1000:
                        continue
                    scan[a] = d
                    latest.update(angle=a, distance=d, updated=time.time())
                    accepted += 1
                except (KeyError, TypeError, ValueError):
                    pass
        return self.reply({"ok": True, "accepted": accepted, "total": len(scan)})
    def log_message(self, fmt, *args):
        print(fmt % args)

if __name__ == "__main__":
    print("\\nESP32 2D LiDAR Wall Mapper")
    print("Laptop dashboard: http://localhost:8000")
    print("ESP32 POST URL: http://<LAPTOP-IP>:8000/api/scan")
    print("Press Ctrl+C to stop.\\n")
    ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()

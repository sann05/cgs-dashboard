#!/usr/bin/env python3
"""CGS dashboard: a local page that tracks a Capital Growth System portfolio.

    python3 server.py [--port 8787]

Serves static/ on 127.0.0.1 only. All data work happens in the browser
(static/data.js): each person's browser fetches their own wallets' positions
from the protocols' APIs and keeps wallets, manual rows, settings and history
in its localStorage. Besides the files, the server answers three requests:

/keys.json gives the page the WalletConnect project ID from .env
(WALLETCONNECT_PROJECT_ID); unset hides the WalletConnect button.

/zerion/v1/wallets/{address}/positions/ is passed on to api.zerion.io with the
visitor's own Zerion API key. The server has no key of its own: the page sends
the key once (PUT /zerion/key), the server hands it back as a cookie of that
browser (HttpOnly, SameSite=Strict, Path=/zerion/) and from then on reads it
from each request; without it Zerion is asked nothing. The key is not stored
or logged here and never travels in a URL. functions/zerion/[[path]].js does
the same on the hosted copy.

/api/seed hands the settings an earlier version kept in data/ (config.json,
manual.json, history.jsonl) to a browser that has none yet, so upgrading
loses nothing. Without data/ it returns 404 and the
page starts empty.
"""
import argparse
import base64
import json
import os
import re
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
STATIC = ROOT / "static"

ZERION = "https://api.zerion.io/"
KEY = re.compile(r"[A-Za-z0-9_-]{16,128}")
POSITIONS = re.compile(r"/zerion/v1/wallets/0x[0-9a-fA-F]{40}/positions/?")
KEPT = 400 * 86400  # seconds; browsers keep a cookie 400 days at most


def read_json(path):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def env(name):
    value = os.environ.get(name, "")
    path = ROOT / ".env"
    if not value and path.exists():
        for line in path.read_text().splitlines():
            if line.startswith(f"{name}="):
                value = line.split("=", 1)[1].strip().strip("'\"")
    return value


def cookie(key, max_age):
    # no Secure: this copy is plain http on 127.0.0.1
    return f"zerion_key={key}; Path=/zerion/; Max-Age={max_age}; HttpOnly; SameSite=Strict"


def seed():
    config, manual = read_json(DATA / "config.json"), read_json(DATA / "manual.json")
    if config is None and manual is None:
        return None
    history = []
    if (DATA / "history.jsonl").exists():
        history = [json.loads(line) for line in (DATA / "history.jsonl").read_text().splitlines() if line.strip()]
    return {"config": config, "manual": manual, "history": history}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def send(self, code, body, ctype="application/json; charset=utf-8", headers=None):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/keys.json":
            return self.send(200, {"walletconnect": env("WALLETCONNECT_PROJECT_ID")})
        if path == "/zerion/key":
            return self.send(200, {"set": bool(self.zerion_key())})
        if POSITIONS.fullmatch(path):
            return self.zerion()
        if path == "/api/seed":
            s = seed()
            return self.send(200, s) if s else self.send(404, {"error": "no saved data"})
        rel = "index.html" if path == "/" else path.lstrip("/")
        file = (STATIC / rel).resolve()
        if STATIC not in file.parents or not file.is_file():
            return self.send(404, {"error": "not found"})
        ctype = {".html": "text/html", ".css": "text/css", ".js": "text/javascript",
                 ".svg": "image/svg+xml"}.get(file.suffix, "application/octet-stream")
        self.send(200, file.read_bytes(), ctype + "; charset=utf-8")

    def do_PUT(self):
        if self.path != "/zerion/key":
            return self.send(404, {"error": "not found"})
        try:
            body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 4096)))
            key = str(body.get("key") or "").strip()
        except (ValueError, AttributeError):
            key = ""
        if not KEY.fullmatch(key):
            return self.send(400, {"error": "not a Zerion API key"})
        self.send(200, {"set": True}, headers={"Set-Cookie": cookie(key, KEPT)})

    def do_DELETE(self):
        if self.path != "/zerion/key":
            return self.send(404, {"error": "not found"})
        self.send(200, {"set": False}, headers={"Set-Cookie": cookie("", 0)})

    def zerion_key(self):
        m = re.search(r"(?:^|;\s*)zerion_key=([^;]*)", self.headers.get("Cookie") or "")
        return m[1] if m and KEY.fullmatch(m[1]) else ""

    def zerion(self):
        key = self.zerion_key()
        if not key:
            return self.send(401, {"error": "no Zerion key in this browser"})
        auth = base64.b64encode(f"{key}:".encode()).decode()
        req = urllib.request.Request(ZERION + self.path.removeprefix("/zerion/"),
                                     headers={"Authorization": f"Basic {auth}", "Accept": "application/json", "User-Agent": "cgs-dashboard"})
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                status, body, got = r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            status, body, got = e.code, e.read(), e.headers
        except OSError as e:
            return self.send(502, {"error": str(e)})
        # RateLimit-Reset lets the page tell a spent daily quota from the one-a-second limit
        self.send(status, body, headers={k: v for k, v in got.items() if re.match(r"ratelimit-|retry-after$", k, re.I)})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8787)
    args = ap.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"CGS dashboard → http://localhost:{args.port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()

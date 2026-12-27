#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""bishengyun-shortvideo-2 / serve_range.py

Range-capable static file server for the preview (8100) and frozen render page (8110).

WHY: `python -m http.server` does NOT support HTTP Range. Chromium's <video> then cannot seek:
`video.currentTime = t` is silently ignored (stays at 0) and a `seeked` event may still fire —
the page looks like it scrubs, but the picture is frozen on frame 0 (V5 incident, 2026-12-24).
Use this server for anything that serves video to a browser (preview page or render page).

Usage:
  python serve_range.py --dir preview --port 8100
  python serve_range.py --dir preview_render --port 8110
"""
import argparse
import json
import mimetypes
import os
import re
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

RANGE_RE = re.compile(r"bytes=(\d*)-(\d*)$")
mimetypes.add_type("video/mp4", ".mp4")
mimetypes.add_type("image/jpeg", ".jpg")
mimetypes.add_type("application/javascript", ".js")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    root = "."
    quiet = False

    def log_message(self, fmt, *args):
        if not self.quiet:
            sys.stderr.write("[serve_range] %s - %s\n" % (self.address_string(), fmt % args))

    def _resolve(self):
        path = urllib.parse.urlsplit(self.path).path
        path = urllib.parse.unquote(path)
        rel = path.lstrip("/")
        base = os.path.realpath(self.root)
        full = os.path.realpath(os.path.join(base, rel))
        if full != base and not full.startswith(base + os.sep):
            return None  # path traversal
        if os.path.isdir(full):
            full = os.path.join(full, "index.html")
        return full if os.path.isfile(full) else None

    def _common(self, extra=None):
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()

    def _serve(self, head_only):
        full = self._resolve()
        if not full:
            body = b"404 not found\n"
            self.send_response(404)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self._common()
            if not head_only:
                self.wfile.write(body)
            return
        size = os.path.getsize(full)
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        rng = self.headers.get("Range")
        start, end, partial = 0, size - 1, False
        if rng and size > 0:
            m = RANGE_RE.match(rng.strip())
            if m:
                a, b = m.group(1), m.group(2)
                if a == "" and b != "":  # suffix range: last N bytes
                    n = int(b)
                    start, end = max(0, size - n), size - 1
                else:
                    start = int(a) if a else 0
                    end = int(b) if b else size - 1
                    end = min(end, size - 1)
                if start > end or start >= size:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self._common()
                    return
                partial = True
        length = end - start + 1 if size > 0 else 0
        self.send_response(206 if partial else 200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        if partial:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self._common()
        if head_only:
            return
        with open(full, "rb") as f:
            f.seek(start)
            remaining = length
            while remaining > 0:
                chunk = f.read(min(256 * 1024, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    def do_GET(self):
        self._serve(False)

    def do_HEAD(self):
        self._serve(True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True, help="document root")
    ap.add_argument("--port", type=int, default=8100)
    ap.add_argument("--bind", default="127.0.0.1")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    root = os.path.realpath(a.dir)
    Handler.root = root
    Handler.quiet = a.quiet
    srv = ThreadingHTTPServer((a.bind, a.port), Handler)
    srv.daemon_threads = True
    print(json.dumps({"status": "serving", "dir": root, "url": f"http://{a.bind}:{a.port}/index.html", "range": True}), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

"""A loopback-only rescan view, bound to a single CLI-selected comparison."""

from __future__ import annotations

import secrets
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

from .model import ReviewError
from .render import html_report


def make_server(scan, port=0, language="en"):
    if not 0 <= port <= 65535:
        raise ReviewError("Use a port between 0 and 65535.")
    token = "/" + secrets.token_urlsafe(24) + "/"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            return  # Do not log the private report URL.

        def do_GET(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                self.send_error(403)
                return
            if self.path not in {token, token + "report.html"}:
                self.send_error(404)
                return
            offline = self.path.endswith(".html")
            try:
                body = html_report(
                    scan(), live="" if offline else "rescan", language=language
                ).encode()
            except (ReviewError, OSError) as exc:
                self.send_error(422, "Review failed")
                print(f"Review failed: {exc}", file=sys.stderr)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            if offline:
                self.send_header("Content-Disposition", 'attachment; filename="diffwisp.html"')
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except ConnectionError:
                return

    class LocalServer(HTTPServer):
        def get_request(self):
            sock, address = super().get_request()
            sock.settimeout(10)
            return sock, address

    server = LocalServer(("127.0.0.1", port), Handler)
    return server, f"http://127.0.0.1:{server.server_port}{token}"


def serve(scan, *, port=0, language="en", launch=False):
    server, url = make_server(scan, port, language)
    with server:
        print(f"Diffwisp · {url}\nPress Ctrl+C to stop.", flush=True)
        if launch:
            webbrowser.open(url)
        server.serve_forever()

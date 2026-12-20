"""Loopback dashboard. Report contents stay on the reviewer's computer."""

import io
import json
import sqlite3
import tempfile
from contextlib import closing
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import store

STATIC = Path(__file__).with_name("static")
ASSETS = {
    "/": ("index.html", "text/html"),
    "/style.css": ("style.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
}


class Handler(BaseHTTPRequestHandler):
    def respond(self, data, status=200, mime="application/json"):
        if mime == "application/json":
            data = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'",
        )
        self.end_headers()
        self.wfile.write(data)

    def handle_request(self):
        try:
            host = self.headers.get("Host", "").split(":")[0]
            if host not in ("127.0.0.1", "localhost"):
                return self.respond({"error": "Use localhost"}, HTTPStatus.FORBIDDEN)
            target = urlsplit(self.path)
            path = target.path
            params = {k: values[0] for k, values in parse_qs(target.query).items()}
            if self.command == "GET" and path in ASSETS:
                file, mime = ASSETS[path]
                return self.respond((STATIC / file).read_bytes(), mime=mime)
            if self.command == "POST" and self.headers.get("X-Triage") != "1":
                return self.respond({"error": "Missing local request header"}, 403)
            with closing(store.connect(self.server.database)) as db:
                if self.command == "GET":
                    db.execute("BEGIN")
                    if path == "/api/state":
                        week = int(params["week"]) if "week" in params else None
                        return self.respond(store.snapshot(db, week))
                    if path == "/api/issue":
                        page = max(0, int(params.get("page", 0)))
                        return self.respond(
                            store.details(db, int(params["id"]), int(params["week"]), page * 20)
                        )
                    if path == "/api/trace":
                        return self.respond({"trace": store.trace(db, params["id"])})
                elif path == "/api/import":
                    return self.upload(db, params["name"])
                elif path == "/api/reset":
                    store.reset(db)
                    return self.respond({"ok": True})
            self.respond({"error": "Unknown endpoint"}, 404)
        except (KeyError, ValueError, OverflowError) as e:
            self.respond({"error": f"Invalid request: {e}"}, 400)
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except (sqlite3.Error, OSError):
            self.respond(
                {"error": "Local storage error. Check disk space and database access."}, 500
            )

    def upload(self, db, name):
        remaining = int(self.headers.get("Content-Length", "-1"))
        if remaining < 0:
            raise ValueError("Missing file length")
        # Finish the upload before acquiring the write lock. Bound memory for large files.
        with tempfile.SpooledTemporaryFile(max_size=1024 * 1024) as spool:
            while remaining:
                chunk = self.rfile.read(min(remaining, 1024 * 1024))
                if not chunk:
                    raise ValueError("Incomplete upload")
                spool.write(chunk)
                remaining -= len(chunk)
            spool.seek(0)
            with io.TextIOWrapper(spool, encoding="utf-8-sig", errors="replace") as lines:
                result = store.ingest(db, Path(name).name, lines)
        self.respond(result)

    do_GET = handle_request
    do_POST = handle_request


def server(database, port=8000):
    http = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    http.database = database
    return http

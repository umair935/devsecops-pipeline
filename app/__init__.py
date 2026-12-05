"""A small link shortener used as the workload for the security pipeline."""
from __future__ import annotations

import hmac
import os
import re
import secrets
import sqlite3
from urllib.parse import urlsplit

from flask import Flask, abort, g, jsonify, redirect, request

CODE_RE = re.compile(r"^[A-Za-z0-9_-]{4,32}$")
MAX_URL_LENGTH = 2048


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.update(
        DATABASE=os.environ.get("DATABASE", "/data/links.db"),
        API_KEY=os.environ.get("API_KEY", ""),
        MAX_CONTENT_LENGTH=16 * 1024,
    )
    if config:
        app.config.update(config)
    if not app.config["API_KEY"]:
        raise RuntimeError("Set the API_KEY environment variable.")

    def db() -> sqlite3.Connection:
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DATABASE"])
            g.db.row_factory = sqlite3.Row
        return g.db

    @app.teardown_appcontext
    def close_db(_exc):
        conn = g.pop("db", None)
        if conn is not None:
            conn.close()

    with app.app_context():
        db().execute(
            "CREATE TABLE IF NOT EXISTS links ("
            " code TEXT PRIMARY KEY, url TEXT NOT NULL, clicks INTEGER NOT NULL DEFAULT 0,"
            " created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
        )
        db().commit()

    def require_api_key() -> None:
        given = request.headers.get("X-API-Key", "")
        if not hmac.compare_digest(given.encode(), app.config["API_KEY"].encode()):
            abort(401, "Missing or wrong X-API-Key header")

    @app.after_request
    def security_headers(resp):
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return resp

    @app.errorhandler(400)
    @app.errorhandler(401)
    @app.errorhandler(404)
    @app.errorhandler(409)
    @app.errorhandler(413)
    def json_error(err):
        return jsonify(error=err.description), err.code

    @app.get("/health")
    def health():
        db().execute("SELECT 1")
        return {"status": "ok"}

    @app.post("/links")
    def create_link():
        require_api_key()
        body = request.get_json(silent=True) or {}
        url = str(body.get("url", "")).strip()
        problem = validate_url(url)
        if problem:
            abort(400, problem)
        code = body.get("code") or secrets.token_urlsafe(5)
        if not isinstance(code, str) or not CODE_RE.match(code):
            abort(400, "code must be 4-32 letters, digits, '-' or '_'")
        try:
            db().execute("INSERT INTO links (code, url) VALUES (?, ?)", (code, url))
            db().commit()
        except sqlite3.IntegrityError:
            abort(409, "That code is already taken")
        return {"code": code, "url": url, "short_url": request.host_url + code}, 201

    @app.get("/links/<code>")
    def link_stats(code: str):
        require_api_key()
        row = db().execute("SELECT code, url, clicks, created_at FROM links WHERE code = ?", (code,)).fetchone()
        if row is None:
            abort(404, "No such link")
        return dict(row)

    @app.get("/<code>")
    def follow(code: str):
        if not CODE_RE.match(code):
            abort(404, "No such link")
        row = db().execute("SELECT url FROM links WHERE code = ?", (code,)).fetchone()
        if row is None:
            abort(404, "No such link")
        db().execute("UPDATE links SET clicks = clicks + 1 WHERE code = ?", (code,))
        db().commit()
        return redirect(row["url"], code=302)

    return app


def validate_url(url: str) -> str | None:
    """Only absolute http(s) URLs with a host; rejects javascript:, data: and the like."""
    if not url:
        return "url is required"
    if len(url) > MAX_URL_LENGTH:
        return f"url is longer than {MAX_URL_LENGTH} characters"
    if any(ch in url for ch in "\r\n\t") or " " in url:
        return "url must not contain whitespace"
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        return "only http and https URLs are allowed"
    if not parts.hostname:
        return "url must include a host"
    if parts.username or parts.password:
        return "url must not contain credentials"
    return None

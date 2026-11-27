"""Camada HTTP (stdlib): rotas JSON + páginas estáticas."""
from __future__ import annotations

import json
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from .service import NotAuthenticated, PrivacyNoticeService, ValidationError

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
PAGES = {"/": "index.html", "/admin": "admin.html"}


def make_server(service: PrivacyNoticeService, host: str = "127.0.0.1", port: int = 8000):
    class Handler(BaseHTTPRequestHandler):
        routes = {
            ("GET", "/api/users"): "api_users",
            ("POST", "/api/login"): "api_login",
            ("POST", "/api/logout"): "api_logout",
            ("GET", "/api/notice"): "api_notice",
            ("POST", "/api/notice/accept"): "api_accept",
            ("GET", "/api/admin/users"): "api_admin_users",
            ("GET", "/api/admin/settings"): "api_admin_get_settings",
            ("PUT", "/api/admin/settings"): "api_admin_put_settings",
        }

        # --- helpers -------------------------------------------------------
        def _user_id(self):
            cookie = SimpleCookie(self.headers.get("Cookie", ""))
            morsel = cookie.get("user_id")
            return int(morsel.value) if morsel and morsel.value.isdigit() else None

        def _require_user(self) -> int:
            user_id = self._user_id()
            if user_id is None:
                raise NotAuthenticated()
            return user_id

        def _json_body(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            data = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(data, dict):
                raise ValidationError("Corpo da requisição inválido.")
            return data

        def _send(self, status, body: bytes, content_type: str, headers=None):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            for key, value in (headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def _send_json(self, status, payload, headers=None):
            self._send(status, json.dumps(payload).encode(), "application/json; charset=utf-8", headers)

        # --- dispatch ------------------------------------------------------
        def _dispatch(self, method: str):
            path = urlparse(self.path).path
            if method == "GET" and path in PAGES:
                body = (STATIC_DIR / PAGES[path]).read_bytes()
                return self._send(200, body, "text/html; charset=utf-8")
            handler_name = self.routes.get((method, path))
            if not handler_name:
                return self._send_json(404, {"error": "Não encontrado."})
            try:
                status, payload, headers = getattr(self, handler_name)()
                self._send_json(status, payload, headers)
            except NotAuthenticated:
                self._send_json(401, {"error": "Faça login."})
            except (ValidationError, json.JSONDecodeError) as exc:
                self._send_json(400, {"error": str(exc) or "JSON inválido."})
            except Exception:  # noqa: BLE001 - nunca vazar detalhes internos
                self._send_json(500, {"error": "Erro interno."})

        def do_GET(self):
            self._dispatch("GET")

        def do_POST(self):
            self._dispatch("POST")

        def do_PUT(self):
            self._dispatch("PUT")

        # --- endpoints do usuário -----------------------------------------
        def api_users(self):
            return 200, service.users.all(), None

        def api_login(self):
            user_id = service.login(self._json_body().get("user_id"))
            cookie = f"user_id={user_id}; Path=/; HttpOnly; SameSite=Lax"
            return 200, {"ok": True}, {"Set-Cookie": cookie}

        def api_logout(self):
            return 200, {"ok": True}, {"Set-Cookie": "user_id=; Path=/; Max-Age=0"}

        def api_notice(self):
            return 200, service.notice_for(self._require_user()), None

        def api_accept(self):
            service.accept(self._require_user())
            return 200, {"ok": True}, None

        # --- endpoints do painel admin (sem autenticação nesta demo) --------
        def api_admin_users(self):
            return 200, service.users_status(), None

        def api_admin_get_settings(self):
            return 200, service.get_settings(), None

        def api_admin_put_settings(self):
            return 200, service.update_settings(self._json_body()), None

    return ThreadingHTTPServer((host, port), Handler)

import http.cookiejar
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from app.db import AcceptanceRepository, Database, SettingsRepository, UserRepository
from app.server import make_server
from app.service import NotAuthenticated, PrivacyNoticeService, ValidationError


def build(db_path):
    db = Database(db_path)
    db.init()
    return PrivacyNoticeService(UserRepository(db), SettingsRepository(db), AcceptanceRepository(db))


class BaseCase(unittest.TestCase):
    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.service = build(self.db_path)

    def tearDown(self):
        os.remove(self.db_path)


class ServiceTests(BaseCase):
    def test_new_user_sees_notice(self):
        self.assertTrue(self.service.notice_for(1)["show"])

    def test_notice_hidden_after_accept(self):
        self.service.accept(1)
        self.assertFalse(self.service.notice_for(1)["show"])
        self.assertTrue(self.service.has_accepted(1))

    def test_accept_is_idempotent(self):
        self.service.accept(1)
        self.service.accept(1)
        self.assertEqual(len(self.service.acceptances.accepted_map("1.0")), 1)

    def test_disabled_feature_hides_notice(self):
        cfg = self.service.get_settings()
        self.service.update_settings({**cfg, "enabled": False})
        self.assertFalse(self.service.notice_for(1)["show"])

    def test_new_version_requires_new_acceptance(self):
        self.service.accept(1)
        cfg = self.service.get_settings()
        self.service.update_settings({**cfg, "version": "2.0"})
        self.assertTrue(self.service.notice_for(1)["show"])

    def test_admin_grid_shows_status(self):
        self.service.accept(2)
        status = {u["id"]: u["accepted"] for u in self.service.users_status()}
        self.assertEqual(status, {1: False, 2: True, 3: False})

    def test_invalid_settings_rejected(self):
        with self.assertRaises(ValidationError):
            self.service.update_settings({"version": "", "title": "x", "content": "y"})

    def test_unknown_user_cannot_accept_or_login(self):
        with self.assertRaises(NotAuthenticated):
            self.service.accept(999)
        with self.assertRaises(ValidationError):
            self.service.login(999)


class ApiTests(BaseCase):
    def setUp(self):
        super().setUp()
        self.server = make_server(self.service, port=0)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def call(self, method, path, payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"})
        try:
            with self.opener.open(req) as res:
                return res.status, json.load(res)
        except urllib.error.HTTPError as err:
            return err.code, json.load(err)

    def test_notice_requires_login(self):
        self.assertEqual(self.call("GET", "/api/notice")[0], 401)

    def test_full_flow(self):
        self.assertEqual(self.call("POST", "/api/login", {"user_id": 1})[0], 200)
        self.assertTrue(self.call("GET", "/api/notice")[1]["show"])
        self.assertEqual(self.call("POST", "/api/notice/accept")[0], 200)
        self.assertFalse(self.call("GET", "/api/notice")[1]["show"])
        users = self.call("GET", "/api/admin/users")[1]
        self.assertTrue(next(u for u in users if u["id"] == 1)["accepted"])

    def test_invalid_login(self):
        self.assertEqual(self.call("POST", "/api/login", {"user_id": 999})[0], 400)

    def test_admin_can_toggle_feature(self):
        self.call("POST", "/api/login", {"user_id": 1})
        cfg = self.call("GET", "/api/admin/settings")[1]
        self.call("PUT", "/api/admin/settings", {**cfg, "enabled": False})
        self.assertFalse(self.call("GET", "/api/notice")[1]["show"])


if __name__ == "__main__":
    unittest.main()

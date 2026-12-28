"""HTTP contract of the single-user paper console."""

import os
import secrets
import sys
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest import mock
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import paper_auth
import paper_server


class PaperAuthTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password = secrets.token_urlsafe()
        cls.config = {
            "PAPER_AUTH_USER": "测试",
            "PAPER_AUTH_PASSWORD_HASH": paper_auth.password_hash(cls.password),
        }
        cls.server = paper_server.ThreadingHTTPServer(("127.0.0.1", 0), paper_server.PaperRequestHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def setUp(self):
        with mock.patch.dict(os.environ, self.config):
            self.server.auth = paper_auth.load_auth("127.0.0.1", True)
        self.cookie = ""

    def request(self, path, body=None, csrf=True, ip="192.0.2.1"):
        headers = {"Cookie": self.cookie, "X-Real-IP": ip}
        if csrf:
            headers["X-Paper-CSRF"] = "1"
        conn = HTTPConnection(*self.server.server_address, timeout=5)
        try:
            conn.request("GET" if body is None else "POST", path, body, headers)
            response = conn.getresponse()
            return response.status, response.headers, response.read()
        finally:
            conn.close()

    def login(self, password=None, **kwargs):
        body = urlencode({"username": "测试", "password": password or self.password})
        return self.request("/login", body, **kwargs)

    def sign_in(self):
        status, headers, _ = self.login()
        self.assertEqual(status, 200)
        cookie = headers["Set-Cookie"]
        self.cookie = cookie.split(";")[0]
        for attribute in ("HttpOnly", "Secure", "Path=/", "SameSite=Lax", "Max-Age=86400"):
            self.assertIn(attribute, cookie)

    def test_public_routes(self):
        status, headers, _ = self.request("/")
        self.assertEqual(status, 303)
        self.assertEqual(headers["Location"], "/login")
        for path in ("/login", "/login.js", "/styles.css"):
            self.assertEqual(self.request(path)[0], 200)
        for path in ("/api/health", "/api/events", "/api/export/state"):
            self.assertEqual(self.request(path)[0], 401)
        self.assertEqual(self.request("/api/init", "{}", csrf=False)[0], 401)

    def test_login_and_logout(self):
        self.sign_in()
        self.assertEqual(self.request("/api/health")[0], 200)
        self.assertIn(b'id="logout">', self.request("/")[2])
        status, headers, _ = self.request("/logout", "{}")
        self.assertEqual(status, 200)
        self.assertIn("Max-Age=0", headers["Set-Cookie"])
        self.assertEqual(self.request("/api/health")[0], 401)

    def test_csrf(self):
        self.assertEqual(self.login(csrf=False)[0], 403)
        self.sign_in()
        for path in ("/api/init", "/logout"):
            self.assertEqual(self.request(path, "{}", csrf=False)[0], 403)
        self.assertEqual(self.request("/api/health")[0], 200)

    def test_invalid_credentials_and_ip_lock(self):
        status, headers, error = self.login("incorrect")
        self.assertEqual(status, 401)
        self.assertNotIn("Set-Cookie", headers)
        wrong_user = self.request("/login", urlencode({"username": "other", "password": self.password}))
        self.assertEqual((wrong_user[0], wrong_user[2]), (401, error))
        for _ in range(3):
            self.assertEqual(self.login("incorrect")[0], 401)
        self.assertEqual(self.login()[0], 429)
        self.assertEqual(self.login(ip="192.0.2.2")[0], 200)
        with mock.patch.object(paper_auth.time, "monotonic", return_value=paper_auth.time.monotonic() + 901):
            self.assertEqual(self.login()[0], 200)

    def test_expiry(self):
        self.sign_in()
        with mock.patch.object(paper_auth.time, "monotonic", return_value=paper_auth.time.monotonic() + 86401):
            self.assertEqual(self.request("/api/health")[0], 401)
            status, headers, _ = self.request("/logout", "{}")
            self.assertEqual(status, 401)
            self.assertEqual(headers.get_content_type(), "application/json")

    def test_startup_guards(self):
        with mock.patch.dict(os.environ, self.config):
            with self.assertRaises(SystemExit):
                paper_auth.load_auth("0.0.0.0", False)
        with mock.patch.dict(os.environ, {}, clear=True):
            self.server.auth = paper_auth.load_auth("127.0.0.1", False)
            self.assertIsNone(self.server.auth)
            self.assertEqual(self.request("/api/health")[0], 200)
            with self.assertRaises(SystemExit):
                paper_auth.load_auth("0.0.0.0", False)
            with self.assertRaises(SystemExit):
                paper_auth.load_auth("127.0.0.1", True)
            os.environ["PAPER_AUTH_USER"] = "test"
            with self.assertRaises(SystemExit):
                paper_auth.load_auth("127.0.0.1", False)
            os.environ["PAPER_AUTH_PASSWORD_HASH"] = "invalid"
            with self.assertRaises(SystemExit):
                paper_auth.load_auth("127.0.0.1", False)

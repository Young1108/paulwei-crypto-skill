"""Single-user authentication for the threaded paper console."""

import getpass
import hashlib
import hmac
import os
import secrets
import threading
import time
from http.cookies import CookieError, SimpleCookie


ITERATIONS = 600_000
SESSION_SECONDS = 24 * 3600
LOCK_SECONDS = 15 * 60
COOKIE_NAME = "paper_session"


def derive(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)


def password_hash(password):
    if not password:
        raise ValueError("密码不能为空")
    salt = secrets.token_bytes(16)
    return f"pbkdf2-sha256:{ITERATIONS}:{salt.hex()}:{derive(password, salt).hex()}"


def load_auth(host, behind_nginx):
    user = os.getenv("PAPER_AUTH_USER")
    encoded = os.getenv("PAPER_AUTH_PASSWORD_HASH")
    if user is None and encoded is None and host == "127.0.0.1" and not behind_nginx:
        return None
    if not user or not user.strip() or not encoded:
        raise SystemExit("必须同时设置 PAPER_AUTH_USER 和 PAPER_AUTH_PASSWORD_HASH")
    if behind_nginx and host != "127.0.0.1":
        raise SystemExit("--behind-nginx 仅支持 127.0.0.1")
    try:
        algorithm, rounds, salt, digest = encoded.split(":")
        salt, digest = bytes.fromhex(salt), bytes.fromhex(digest)
        if (algorithm != "pbkdf2-sha256" or rounds != str(ITERATIONS)
                or len(salt) != 16 or len(digest) != 32):
            raise ValueError
    except ValueError:
        raise SystemExit("PAPER_AUTH_PASSWORD_HASH 格式错误，请用 paper_auth.py 重新生成") from None
    return Auth(user, salt, digest, behind_nginx)


class Auth:
    def __init__(self, user, salt, digest, behind_nginx):
        self.user = user.encode()
        self.salt = salt
        self.digest = digest
        self.behind_nginx = behind_nginx
        self.sessions = {}
        self.failures = {}
        self.lock = threading.Lock()
        # Serialize costly verification without blocking session checks.
        self.verifying = threading.Lock()

    def login(self, ip, username, password):
        if not self.verifying.acquire(blocking=False):
            return 429, None
        try:
            now = time.monotonic()
            self.failures = {key: entry for key, entry in self.failures.items() if entry[1] > now}
            count, _ = self.failures.get(ip, (0, 0))
            if count >= 5:
                return 429, None
            user_ok = hmac.compare_digest(username.encode(), self.user)
            password_ok = hmac.compare_digest(derive(password, self.salt), self.digest)
            if not (user_ok and password_ok):
                self.failures[ip] = (count + 1, time.monotonic() + LOCK_SECONDS)
                return 401, None
            self.failures.pop(ip, None)
            token = secrets.token_urlsafe(32)
            with self.lock:
                self.sessions = {key: expiry for key, expiry in self.sessions.items() if expiry > now}
                self.sessions[token] = now + SESSION_SECONDS
            return 200, token
        finally:
            self.verifying.release()

    def token(self, headers):
        cookies = SimpleCookie()
        try:
            cookies.load(headers.get("Cookie", ""))
        except CookieError:
            return None
        if COOKIE_NAME in cookies:
            return cookies[COOKIE_NAME].value
        return None

    def valid(self, headers):
        token = self.token(headers)
        with self.lock:
            return self.sessions.get(token, 0) > time.monotonic()

    def logout(self, headers):
        with self.lock:
            self.sessions.pop(self.token(headers), None)

    def cookie(self, token):
        secure = "; Secure" if self.behind_nginx else ""
        age = SESSION_SECONDS if token else 0
        return f"{COOKIE_NAME}={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={age}{secure}"


if __name__ == "__main__":
    print(password_hash(getpass.getpass("控制台密码：")))

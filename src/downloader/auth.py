"""Přístupový klíč domácnosti a přihlášení se jménem.

- Klíč se ukládá jen jako hash (scrypt se solí) v tabulce `settings`.
- Prohlížeč dostane podepsanou cookie se jménem uživatele (HMAC-SHA256).
- Doplněk do Chrome posílá `Authorization: Bearer <klíč>` a jméno v `X-User-Name`.
- Změna klíče vymění podpisové tajemství → všechna přihlášení skončí.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
from collections import deque
from dataclasses import dataclass
from urllib.parse import unquote

from downloader.db import Database

KEY_HASH = "access_key_hash"
SESSION_SECRET = "session_secret"  # noqa: S105 – název klíče v DB, ne tajemství
COOKIE_NAME = "dl_session"
COOKIE_MAX_AGE = 365 * 24 * 3600
MIN_KEY_LENGTH = 6
MAX_NAME_LENGTH = 40
EXTENSION_USER = "Doplněk"

_SCRYPT_N, _SCRYPT_R, _SCRYPT_P = 2**14, 8, 1


class AuthError(Exception):
    def __init__(self, message: str, status: int = 401) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def hash_key(key: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(key.encode(), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P)
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${_b64(salt)}${_b64(digest)}"


def verify_key(key: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt, digest = stored.split("$")
        if algo != "scrypt":
            return False
        expected = _unb64(digest)
        actual = hashlib.scrypt(
            key.encode(), salt=_unb64(salt), n=int(n), r=int(r), p=int(p), dklen=len(expected)
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


def clean_name(raw: str | None) -> str:
    name = " ".join(unquote(raw or "").split())[:MAX_NAME_LENGTH]
    if not name:
        raise AuthError("Zadej své jméno", status=422)
    return name


@dataclass
class _Limiter:
    """Jednoduchá ochrana proti hádání klíče: max. 10 chyb za 10 minut z jedné adresy."""

    limit: int = 10
    window: float = 600.0

    def __post_init__(self) -> None:
        self._fails: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def blocked(self, ip: str) -> bool:
        now = time.monotonic()
        with self._lock:
            q = self._fails.get(ip)
            if not q:
                return False
            while q and now - q[0] > self.window:
                q.popleft()
            return len(q) >= self.limit

    def fail(self, ip: str) -> None:
        with self._lock:
            self._fails.setdefault(ip, deque()).append(time.monotonic())

    def reset(self, ip: str) -> None:
        with self._lock:
            self._fails.pop(ip, None)


class AuthService:
    def __init__(self, db: Database) -> None:
        self._db = db
        self.limiter = _Limiter()
        self._bearer_cache: dict[
            str, str
        ] = {}  # sha256(klíč) → hash v DB, ať se scrypt nepočítá stále

    # --- stav -------------------------------------------------------------------

    @property
    def configured(self) -> bool:
        return self._db.get_setting(KEY_HASH) is not None

    def _secret(self) -> bytes:
        s = self._db.get_setting(SESSION_SECRET)
        if s is None:
            s = secrets.token_hex(32)
            self._db.set_setting(SESSION_SECRET, s)
        return bytes.fromhex(s)

    # --- klíč -------------------------------------------------------------------

    def _check_new_key(self, key: str) -> None:
        if len(key) < MIN_KEY_LENGTH:
            raise AuthError(f"Klíč musí mít aspoň {MIN_KEY_LENGTH} znaků", status=422)

    def setup(self, key: str) -> None:
        if self.configured:
            raise AuthError("Přístupový klíč už je nastavený", status=409)
        self._check_new_key(key)
        self._db.set_setting(KEY_HASH, hash_key(key))
        self._db.set_setting(SESSION_SECRET, secrets.token_hex(32))

    def check_key(self, key: str) -> bool:
        stored = self._db.get_setting(KEY_HASH)
        if stored is None:
            return False
        fingerprint = hashlib.sha256(key.encode()).hexdigest()
        if self._bearer_cache.get(fingerprint) == stored:
            return True
        if verify_key(key, stored):
            self._bearer_cache = {fingerprint: stored}
            return True
        return False

    def change_key(self, current: str, new: str) -> None:
        if not self.check_key(current):
            raise AuthError("Současný klíč není správný", status=403)
        self._check_new_key(new)
        self._db.set_setting(KEY_HASH, hash_key(new))
        self._db.set_setting(SESSION_SECRET, secrets.token_hex(32))
        self._bearer_cache.clear()

    # --- přihlášení -------------------------------------------------------------

    def issue(self, name: str) -> str:
        payload = _b64(json.dumps({"u": name, "t": int(time.time())}).encode())
        sig = _b64(hmac.new(self._secret(), payload.encode(), hashlib.sha256).digest())
        return f"{payload}.{sig}"

    def verify_cookie(self, value: str | None) -> str | None:
        if not value or "." not in value or not self.configured:
            return None
        payload, sig = value.rsplit(".", 1)
        expected = _b64(hmac.new(self._secret(), payload.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected):
            return None
        try:
            data = json.loads(_unb64(payload))
            name = str(data["u"])
        except (ValueError, KeyError, TypeError):
            return None
        return name or None

    def login(self, key: str, name: str, ip: str) -> str:
        if not self.configured:
            raise AuthError("Nejdřív nastav přístupový klíč", status=409)
        if self.limiter.blocked(ip):
            raise AuthError("Příliš mnoho pokusů – zkus to za pár minut", status=429)
        clean = clean_name(name)
        if not self.check_key(key):
            self.limiter.fail(ip)
            raise AuthError("Nesprávný přístupový klíč")
        self.limiter.reset(ip)
        return self.issue(clean)

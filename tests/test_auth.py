"""Přístupový klíč, přihlášení, doplněk (Bearer) a jméno u stahování."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from downloader.app import create_app
from downloader.auth import COOKIE_NAME, hash_key, verify_key
from downloader.config import Settings
from tests.fake_server import FakeServer
from tests.helpers import TEST_KEY, setup_auth


def make_app(tmp_path: Path) -> TestClient:
    (tmp_path / "data" / "stazene").mkdir(parents=True, exist_ok=True)
    settings = Settings(
        env="dev",
        host="127.0.0.1",
        port=8080,
        config_dir=tmp_path / "config",
        data_dir=tmp_path / "data",
    )
    return TestClient(create_app(settings, client_factory=FakeServer().client, tick=0.02))


def test_hash_and_verify() -> None:
    h = hash_key("tajny-klic")
    assert h.startswith("scrypt$")
    assert "tajny-klic" not in h
    assert verify_key("tajny-klic", h)
    assert not verify_key("jiny-klic", h)
    assert not verify_key("tajny-klic", "nesmysl")


def test_setup_login_logout_flow(tmp_path: Path) -> None:
    with make_app(tmp_path) as client:
        st = client.get("/api/auth/status").json()
        assert st == {"configured": False, "authenticated": False, "user": None}
        r = client.get("/api/downloads")
        assert r.status_code == 401 and "nastav" in r.json()["detail"]

        assert (
            client.post("/api/auth/setup", json={"key": "abc", "name": "Petr"}).status_code == 422
        )
        setup_auth(client, "Petr")
        assert client.get("/api/auth/status").json()["user"] == "Petr"
        assert client.get("/api/downloads").status_code == 200
        # druhé nastavení klíče už nejde
        assert (
            client.post("/api/auth/setup", json={"key": "x" * 10, "name": "Eva"}).status_code == 409
        )

        client.post("/api/auth/logout")
        assert client.get("/api/downloads").status_code == 401
        assert (
            client.post("/api/auth/login", json={"key": "spatny", "name": "Petr"}).status_code
            == 401
        )
        r = client.post("/api/auth/login", json={"key": TEST_KEY, "name": "  Jana  "})
        assert r.status_code == 200 and r.json()["user"] == "Jana"
        assert (
            client.post("/api/auth/login", json={"key": TEST_KEY, "name": " "}).status_code == 422
        )


def test_cookie_is_httponly_and_tamper_proof(tmp_path: Path) -> None:
    with make_app(tmp_path) as client:
        r = client.post("/api/auth/setup", json={"key": TEST_KEY, "name": "Petr"})
        header = r.headers["set-cookie"].lower()
        assert "httponly" in header and "samesite=lax" in header
        cookie = client.cookies[COOKIE_NAME]
        client.cookies.clear()
        client.cookies.set(COOKIE_NAME, cookie[:-2] + "xx")
        assert client.get("/api/downloads").status_code == 401


def test_bearer_key_for_extension_and_user_name(tmp_path: Path) -> None:
    with make_app(tmp_path) as client:
        setup_auth(client, "Petr")
        client.cookies.clear()
        headers = {"Authorization": f"Bearer {TEST_KEY}", "X-User-Name": "Jana%20N."}
        r = client.post(
            "/api/downloads", json={"urls": ["https://example.com/a.zip"]}, headers=headers
        )
        assert r.status_code == 200
        assert r.json()["added"][0]["user"] == "Jana N."
        r = client.get("/api/downloads", headers={"Authorization": "Bearer spatny-klic"})
        assert r.status_code == 401
        r = client.get("/api/downloads", headers={"Authorization": f"Bearer {TEST_KEY}"})
        assert r.status_code == 200


def test_download_gets_logged_in_user_not_body_user(tmp_path: Path) -> None:
    with make_app(tmp_path) as client:
        setup_auth(client, "Petr")
        r = client.post(
            "/api/downloads", json={"urls": ["https://example.com/a.zip"], "user": "Podvrh"}
        )
        assert r.json()["added"][0]["user"] == "Petr"


def test_change_key_logs_out_other_sessions(tmp_path: Path) -> None:
    with make_app(tmp_path) as client:
        setup_auth(client, "Petr")
        other = TestClient(client.app)
        other.post("/api/auth/login", json={"key": TEST_KEY, "name": "Jana"})
        assert other.get("/api/downloads").status_code == 200

        r = client.post("/api/auth/change-key", json={"current": "spatny", "new": "novy-klic-1"})
        assert r.status_code == 403
        r = client.post("/api/auth/change-key", json={"current": TEST_KEY, "new": "novy-klic-1"})
        assert r.status_code == 200
        assert client.get("/api/downloads").status_code == 200  # tento zůstal přihlášený
        assert other.get("/api/downloads").status_code == 401  # ostatní musí znovu
        r = other.post("/api/auth/login", json={"key": "novy-klic-1", "name": "Jana"})
        assert r.status_code == 200


def test_rename(tmp_path: Path) -> None:
    with make_app(tmp_path) as client:
        setup_auth(client, "Petr")
        r = client.put("/api/auth/me", json={"name": "Petr N."})
        assert r.json()["user"] == "Petr N."
        assert client.get("/api/auth/status").json()["user"] == "Petr N."


def test_too_many_wrong_keys_are_blocked(tmp_path: Path) -> None:
    with make_app(tmp_path) as client:
        setup_auth(client)
        client.app.state.auth.limiter.limit = 3  # type: ignore[attr-defined]
        for _ in range(3):
            assert client.post("/api/auth/login", json={"key": "x", "name": "A"}).status_code == 401
        r = client.post("/api/auth/login", json={"key": TEST_KEY, "name": "A"})
        assert r.status_code == 429


def test_health_and_static_stay_public(tmp_path: Path) -> None:
    with make_app(tmp_path) as client:
        assert client.get("/api/health").status_code == 200
        assert client.get("/").status_code == 200
        assert client.get("/login.html").status_code == 200


def test_reset_key_script(tmp_path: Path) -> None:
    import pytest

    from downloader import reset_key

    mp = pytest.MonkeyPatch()
    mp.setenv("CONFIG_DIR", str(tmp_path / "config"))
    mp.setenv("DATA_DIR", str(tmp_path / "data"))
    try:
        assert reset_key.main() == 1  # databáze ještě není
        with make_app(tmp_path) as client:
            setup_auth(client)
        assert reset_key.main() == 0
        with make_app(tmp_path) as client:
            assert client.get("/api/auth/status").json()["configured"] is False
    finally:
        mp.undo()

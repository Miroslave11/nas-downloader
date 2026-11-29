"""Pomocné funkce pro testy API."""

from fastapi.testclient import TestClient

TEST_KEY = "testovaci-klic"


def setup_auth(client: TestClient, name: str = "Jana") -> None:
    """Nastaví přístupový klíč a přihlásí klienta (cookie zůstane v klientovi)."""
    r = client.post("/api/auth/setup", json={"key": TEST_KEY, "name": name})
    assert r.status_code == 200, r.text

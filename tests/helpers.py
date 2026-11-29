"""Pomocné funkce pro testy API."""

import time
from typing import Any

from fastapi.testclient import TestClient

TEST_KEY = "testovaci-klic"


def setup_auth(client: TestClient, name: str = "Jana") -> None:
    """Nastaví přístupový klíč a přihlásí klienta (cookie zůstane v klientovi)."""
    r = client.post("/api/auth/setup", json={"key": TEST_KEY, "name": name})
    assert r.status_code == 200, r.text


def find_item(client: TestClient, item_id: int) -> dict[str, Any] | None:
    """Stahování z Fronty, nebo z Historie (hotová a zrušená z Fronty hned mizí)."""
    for path in ("/api/downloads", "/api/history?per_page=100"):
        for item in client.get(path).json()["items"]:
            if item["id"] == item_id:
                return item  # type: ignore[no-any-return]
    return None


def wait_status(client: TestClient, item_id: int, status: str) -> dict[str, Any]:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        item = find_item(client, item_id)
        if item and item["status"] == status:
            return item
        time.sleep(0.02)
    raise AssertionError(f"#{item_id} nedosáhl stavu {status}")

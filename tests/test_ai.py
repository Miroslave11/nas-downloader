"""AI přes Claude Code – spouštění (s napodobeninou `claude`) a nastavení."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from downloader.app import create_app
from downloader.config import Settings
from downloader.links.ai import AiError, ClaudeRunner
from tests.helpers import setup_auth

FAKE = str(Path(__file__).with_name("fake_claude.py"))
TOKEN = "sk-ant-oat01-" + "x" * 40  # vymyšlený token ve tvaru výstupu setup-token


def ok_response(data: dict[str, object]) -> str:
    return json.dumps(
        {"type": "result", "is_error": False, "structured_output": data, "total_cost_usd": 0.0003}
    )


def make_runner(tmp_path: Path, token: str | None = TOKEN, timeout: float = 30) -> ClaudeRunner:
    state = tmp_path / "fake"
    state.mkdir(exist_ok=True)
    return ClaudeRunner(
        config_dir=tmp_path / "claude-config",
        token=lambda: token,
        cli_prefix=[sys.executable, FAKE, str(state)],
        timeout=timeout,
    )


def calls(tmp_path: Path) -> list[dict[str, object]]:
    lines = (tmp_path / "fake" / "calls.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(x) for x in lines]


async def test_runner_success_and_safe_flags(tmp_path: Path) -> None:
    runner = make_runner(tmp_path)
    (tmp_path / "fake" / "response.json").write_text(ok_response({"ok": True}))
    result = await runner.test("haiku")
    assert result.data == {"ok": True}
    call = calls(tmp_path)[0]
    argv = call["argv"]
    assert isinstance(argv, list)
    assert argv[argv.index("--tools") + 1] == ""  # žádné nástroje
    for flag in ("--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence"):
        assert flag in argv
    assert argv[argv.index("--model") + 1] == "haiku"
    assert "--bare" not in argv  # bare režim by nečetl token předplatného
    assert call["has_token"] is True
    assert call["prompt"] == "Odpověz ok=true."
    env_keys = call["env_keys"]
    assert isinstance(env_keys, list)
    assert "CLAUDE_CONFIG_DIR" in env_keys
    assert "ANTHROPIC_API_KEY" not in env_keys  # prostředí serveru se nepředává


@pytest.mark.parametrize(
    ("stderr", "result", "message"),
    [
        ("", {"type": "result", "is_error": True, "result": "Claude usage limit reached"}, "limit"),
        (
            "",
            {"type": "result", "is_error": True, "result": "Invalid bearer token (401)"},
            "odmítnut",
        ),
        ("neco se pokazilo", None, "chybou"),
        ("", {"type": "result", "is_error": False, "result": "text"}, "očekávaném tvaru"),
    ],
)
async def test_runner_errors(
    tmp_path: Path, stderr: str, result: dict[str, object] | None, message: str
) -> None:
    runner = make_runner(tmp_path)
    state = tmp_path / "fake"
    if stderr:
        (state / "stderr.txt").write_text(stderr)
        (state / "exit.txt").write_text("1")
    if result is not None:
        (state / "response.json").write_text(json.dumps(result))
    with pytest.raises(AiError, match=message):
        await runner.test("haiku")


async def test_runner_timeout_and_missing_token(tmp_path: Path) -> None:
    runner = make_runner(tmp_path, timeout=0.5)
    (tmp_path / "fake" / "sleep.txt").write_text("5")
    with pytest.raises(AiError, match="neodpověděla"):
        await runner.test("haiku")
    with pytest.raises(AiError, match="Chybí token"):
        await make_runner(tmp_path, token=None).test("haiku")


def test_api_settings_and_test(tmp_path: Path) -> None:
    (tmp_path / "data").mkdir()
    settings = Settings(
        env="dev",
        host="127.0.0.1",
        port=8080,
        config_dir=tmp_path / "config",
        data_dir=tmp_path / "data",
    )
    app = create_app(settings)
    with TestClient(app) as client:
        runner = make_runner(tmp_path)
        runner._token = lambda: app.state.secrets.get("claude_oauth_token")
        app.state.claude = runner
        setup_auth(client)
        st = client.get("/api/ai").json()
        assert st["enabled"] is False and st["has_token"] is False
        assert st["model"] == "haiku" and st["quality_min"] == 1080 and st["quality_prefer"] == 2160
        assert client.put("/api/ai", json={"enabled": True}).status_code == 422  # bez tokenu
        assert client.put("/api/ai", json={"token": "kratky"}).status_code == 422

        r = client.put(
            "/api/ai",
            json={"token": TOKEN, "enabled": True, "model": "sonnet", "quality_min": 720},
        )
        assert r.status_code == 200 and TOKEN not in r.text
        st = r.json()
        assert st["enabled"] and st["has_token"] and st["model"] == "sonnet"
        assert st["quality_min"] == 720 and 360 <= st["token_days_left"] <= 365
        assert client.put("/api/ai", json={"quality_prefer": 999}).status_code == 422

        (tmp_path / "fake" / "response.json").write_text(ok_response({"ok": True}))
        r = client.post("/api/ai/test")
        assert r.status_code == 200 and r.json()["ok"] is True and r.json()["model"] == "sonnet"

        st = client.delete("/api/ai/token").json()
        assert st["has_token"] is False and st["enabled"] is False
        assert client.post("/api/ai/test").status_code == 502
    assert TOKEN not in (tmp_path / "config" / "downloader.db").read_bytes().decode(errors="ignore")


def test_token_is_extracted_from_pasted_output(tmp_path: Path) -> None:
    (tmp_path / "data").mkdir()
    settings = Settings(
        env="dev",
        host="127.0.0.1",
        port=8080,
        config_dir=tmp_path / "config",
        data_dir=tmp_path / "data",
    )
    nl = chr(10)
    pasted = nl.join(
        [
            "Your OAuth token (valid for 1 year):",
            "",
            TOKEN[:30],  # terminál dlouhý token zalomil
            TOKEN[30:],
            "",
            "Store this token securely. You won't be able to see it again.",
        ]
    )
    with TestClient(create_app(settings)) as client:
        setup_auth(client)
        r = client.put("/api/ai", json={"token": pasted})
        assert r.status_code == 200 and r.json()["has_token"]
        assert client.app.state.secrets.get("claude_oauth_token") == TOKEN  # type: ignore[attr-defined]
        r = client.put("/api/ai", json={"token": "ahoj, tohle není token"})
        assert r.status_code == 422 and "sk-ant-" in r.json()["detail"]

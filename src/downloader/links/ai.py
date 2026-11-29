"""Spouštění Claude Code (`claude -p`) s předplatným uživatele.

Bezpečnost: vstup (texty odkazů z cizích webů) je nedůvěryhodný. Claude Code proto běží
- bez jakýchkoli nástrojů (`--tools ""`), bez MCP, bez skillů a bez ukládání relace,
- v prázdné dočasné složce, s vlastní konfigurační složkou v /config/claude,
- s výstupem vynuceným JSON schématem (`--json-schema`).
Token předplatného dostane jen tento proces v proměnné CLAUDE_CODE_OAUTH_TOKEN.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import tempfile
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MODELS = ("haiku", "sonnet", "opus")
DEFAULT_MODEL = "haiku"


class AiError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class AiResult:
    data: dict[str, Any]
    seconds: float
    cost_usd: float | None


def find_cli(explicit: str | None = None) -> str | None:
    return explicit or shutil.which("claude")


async def cli_version(cli: str) -> str | None:
    try:
        proc = await asyncio.create_subprocess_exec(
            cli,
            "--version",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=20)
    except (OSError, TimeoutError):
        return None
    return out.decode(errors="replace").strip().split(" ")[0] or None


def _explain(text: str) -> str:
    low = text.lower()
    if "rate limit" in low or "usage limit" in low or "limit reached" in low:
        return "Vyčerpán limit předplatného Claude – zkus to později"
    if ("invalid" in low and ("token" in low or "api key" in low)) or "401" in low:
        return "Token předplatného byl odmítnut – vytvoř nový příkazem claude setup-token"
    if "expired" in low:
        return "Token předplatného vypršel – vytvoř nový příkazem claude setup-token"
    return "Claude Code skončil chybou: " + text.strip()[:200]


class ClaudeRunner:
    def __init__(
        self,
        *,
        config_dir: Path,
        token: Callable[[], str | None],
        cli: str | None = None,
        cli_prefix: list[str] | None = None,
        timeout: float = 90.0,
    ) -> None:
        self._config_dir = config_dir
        self._token = token
        self._cli = cli
        #: testy: spuštění napodobeniny např. [python, fake_claude.py]
        self._prefix = cli_prefix
        self.timeout = timeout

    @property
    def cli(self) -> str | None:
        return self._prefix[-1] if self._prefix else find_cli(self._cli)

    def _env(self, token: str) -> dict[str, str]:
        keep = ("PATH", "SYSTEMROOT", "TEMP", "TMP", "LANG", "TZ")  # nic dalšího z prostředí
        env = {k: v for k, v in os.environ.items() if k in keep}
        self._config_dir.mkdir(parents=True, exist_ok=True)
        env.update(
            {
                "HOME": str(self._config_dir),
                "USERPROFILE": str(self._config_dir),
                "CLAUDE_CONFIG_DIR": str(self._config_dir),
                "CLAUDE_CODE_OAUTH_TOKEN": token,
                "DISABLE_AUTOUPDATER": "1",
                "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
            }
        )
        return env

    def command(self, model: str, schema: Mapping[str, Any], system: str) -> list[str]:
        cli = self.cli
        if not cli:
            raise AiError("Claude Code není nainstalovaný – nainstaluj ho nebo použij Docker obraz")
        return [
            *(self._prefix or [cli]),
            "-p",
            "--output-format",
            "json",
            "--json-schema",
            json.dumps(schema, ensure_ascii=False),
            "--model",
            model if model in MODELS else DEFAULT_MODEL,
            "--tools",
            "",
            "--strict-mcp-config",
            "--disable-slash-commands",
            "--no-session-persistence",
            "--system-prompt",
            system,
        ]

    async def run(
        self, prompt: str, schema: Mapping[str, Any], *, model: str, system: str
    ) -> AiResult:
        token = self._token()
        if not token:
            raise AiError("Chybí token předplatného – vlož ho v Nastavení → AI")
        cmd = self.command(model, schema, system)
        start = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="nasdl-ai-") as workdir:
            try:
                proc = await asyncio.create_subprocess_exec(
                    *cmd,
                    cwd=workdir,
                    env=self._env(token),
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
            except OSError as exc:
                raise AiError(f"Claude Code nelze spustit ({exc.strerror or exc})") from exc
            try:
                out, err = await asyncio.wait_for(
                    proc.communicate(prompt.encode("utf-8")), timeout=self.timeout
                )
            except TimeoutError as exc:
                proc.kill()
                await proc.wait()
                raise AiError(f"AI neodpověděla do {self.timeout:.0f} s") from exc
        seconds = time.monotonic() - start
        text = out.decode("utf-8", errors="replace")
        try:
            payload = json.loads(text)
        except ValueError as exc:
            raise AiError(_explain(err.decode("utf-8", errors="replace") or text)) from exc
        if payload.get("is_error") or proc.returncode:
            raise AiError(_explain(str(payload.get("result") or err.decode(errors="replace"))))
        data = payload.get("structured_output")
        if not isinstance(data, dict):
            raise AiError("AI nevrátila výsledek v očekávaném tvaru")
        cost = payload.get("total_cost_usd")
        return AiResult(data, seconds, float(cost) if isinstance(cost, int | float) else None)

    async def test(self, model: str) -> AiResult:
        schema = {
            "type": "object",
            "properties": {"ok": {"type": "boolean"}},
            "required": ["ok"],
            "additionalProperties": False,
        }
        return await self.run(
            "Odpověz ok=true.", schema, model=model, system="Jsi testovací kontrola spojení."
        )

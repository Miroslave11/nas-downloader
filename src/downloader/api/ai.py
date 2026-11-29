"""API nastavení AI (Claude přes předplatné) a preferencí kvality pro hromadné odkazy."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from downloader.api.deps import get_db, require_user
from downloader.db import Database
from downloader.links.ai import MODELS, AiError, ClaudeRunner, cli_version
from downloader.links.config import (
    QUALITIES,
    SECRET_TOKEN,
    SETTING_ENABLED,
    SETTING_MODEL,
    SETTING_PREFER_SURROUND,
    SETTING_QUALITY_MIN,
    SETTING_QUALITY_PREFER,
    SETTING_TOKEN_SET_AT,
    ai_enabled,
    ai_model,
    load_preferences,
)
from downloader.secrets_store import SecretStore

router = APIRouter(prefix="/api/ai", dependencies=[Depends(require_user)])

TOKEN_VALIDITY = timedelta(days=365)
# token z `claude setup-token` (např. sk-ant-oat01-…); povolené znaky bez mezer
TOKEN_CHARS = r"[A-Za-z0-9_\-.~+/=]"  # noqa: S105 – regulární výraz, ne heslo
TOKEN_IN_TEXT = re.compile(rf"sk-ant-{TOKEN_CHARS}{{10,}}")
TOKEN_RE = re.compile(rf"^{TOKEN_CHARS}{{20,2000}}$")


def normalize_token(raw: str) -> str | None:
    """Vytáhne token z vloženého textu.

    Terminál dlouhý token často zalomí na víc řádků; někdy se zkopíruje i okolní text
    (`Your OAuth token: …`, `export CLAUDE_CODE_OAUTH_TOKEN=…`, věta pod tokenem).
    Pokračovací řádek zalomeného tokenu obsahuje jen znaky tokenu, věta má mezery.
    """
    lines = [ln.strip().strip("\"'`") for ln in raw.splitlines()]
    for i, line in enumerate(lines):
        start = line.find("sk-ant-")
        if start < 0:
            continue
        token = line[start:].split()[0]
        rest = line[start:][len(token) :]
        if not rest.strip():  # token došel na konec řádku → mohl být zalomen
            for nxt in lines[i + 1 :]:
                if nxt and re.fullmatch(f"{TOKEN_CHARS}+", nxt):
                    token += nxt
                else:
                    break
        token = token.strip("\"'`")
        return token if TOKEN_RE.match(token) else None
    # bez prefixu sk-ant-: jeden „kus“ textu, případně NAZEV=token
    compact = "".join(raw.split()).strip("\"'`")
    if "=" in compact and not compact.endswith("="):
        compact = compact.rsplit("=", 1)[1]
    return compact if TOKEN_RE.match(compact) else None


DbDep = Annotated[Database, Depends(get_db)]


def get_secrets(request: Request) -> SecretStore:
    store: SecretStore = request.app.state.secrets
    return store


def get_runner(request: Request) -> ClaudeRunner:
    runner: ClaudeRunner = request.app.state.claude
    return runner


SecretsDep = Annotated[SecretStore, Depends(get_secrets)]
RunnerDep = Annotated[ClaudeRunner, Depends(get_runner)]


class AiSettingsIn(BaseModel):
    enabled: bool | None = None
    token: str | None = Field(default=None, max_length=4000)
    model: str | None = None
    quality_min: int | None = None
    quality_prefer: int | None = None
    prefer_surround: bool | None = None


async def status(db: Database, secrets: SecretStore, runner: ClaudeRunner) -> dict[str, Any]:
    set_at = db.get_setting(SETTING_TOKEN_SET_AT)
    expires = None
    days_left = None
    if set_at:
        exp = datetime.fromisoformat(set_at) + TOKEN_VALIDITY
        expires = exp.isoformat(timespec="seconds")
        days_left = (exp - datetime.now(UTC)).days
    cli = runner.cli
    prefs = load_preferences(db)
    return {
        "enabled": ai_enabled(db, secrets),
        "switch": db.get_setting(SETTING_ENABLED) == "1",
        "has_token": bool(secrets.get(SECRET_TOKEN)),
        "token_set_at": set_at,
        "token_expires": expires,
        "token_days_left": days_left,
        "model": ai_model(db),
        "models": list(MODELS),
        "quality_min": prefs.quality_min,
        "quality_prefer": prefs.quality_prefer,
        "prefer_surround": prefs.prefer_surround,
        "qualities": list(QUALITIES),
        "cli_available": cli is not None,
        "cli_version": await cli_version(cli) if cli else None,
    }


@router.get("")
async def get_ai(db: DbDep, secrets: SecretsDep, runner: RunnerDep) -> dict[str, Any]:
    return await status(db, secrets, runner)


@router.put("")
async def put_ai(
    body: AiSettingsIn, db: DbDep, secrets: SecretsDep, runner: RunnerDep
) -> dict[str, Any]:
    if body.token:
        token = normalize_token(body.token)
        if token is None:
            raise HTTPException(
                status_code=422,
                detail="V textu jsem nenašel token – zkopíruj celý token, který vypsal "
                "claude setup-token (začíná sk-ant-)",
            )
        secrets.set(SECRET_TOKEN, token)
        db.set_setting(SETTING_TOKEN_SET_AT, datetime.now(UTC).isoformat(timespec="seconds"))
    if body.model is not None:
        if body.model not in MODELS:
            raise HTTPException(status_code=422, detail="Neznámý model")
        db.set_setting(SETTING_MODEL, body.model)
    for key, value in (
        (SETTING_QUALITY_MIN, body.quality_min),
        (SETTING_QUALITY_PREFER, body.quality_prefer),
    ):
        if value is not None:
            if value not in QUALITIES:
                raise HTTPException(status_code=422, detail="Neplatná kvalita")
            db.set_setting(key, str(value))
    if body.prefer_surround is not None:
        db.set_setting(SETTING_PREFER_SURROUND, "1" if body.prefer_surround else "0")
    if body.enabled is not None:
        if body.enabled and not secrets.get(SECRET_TOKEN):
            raise HTTPException(status_code=422, detail="Nejdřív vlož token z claude setup-token")
        db.set_setting(SETTING_ENABLED, "1" if body.enabled else "0")
    return await status(db, secrets, runner)


@router.delete("/token")
async def delete_token(db: DbDep, secrets: SecretsDep, runner: RunnerDep) -> dict[str, Any]:
    secrets.delete(SECRET_TOKEN)
    db.set_setting(SETTING_ENABLED, "0")
    return await status(db, secrets, runner)


@router.post("/test")
async def test_ai(db: DbDep, runner: RunnerDep) -> dict[str, Any]:
    try:
        result = await runner.test(ai_model(db))
    except AiError as exc:
        raise HTTPException(status_code=502, detail=exc.message) from exc
    return {
        "ok": bool(result.data.get("ok")),
        "seconds": round(result.seconds, 1),
        "model": ai_model(db),
    }

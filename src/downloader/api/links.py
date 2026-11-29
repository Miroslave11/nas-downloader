"""API hromadných odkazů: rozbor pravidly a volitelné zpřesnění pomocí AI."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from downloader.api.deps import get_db, get_registry, require_user
from downloader.db import Database
from downloader.hosts import HostRegistry
from downloader.hosts.fastshare import FastsharePlugin
from downloader.links.ai import AiError, ClaudeRunner
from downloader.links.config import ai_enabled, ai_model, load_preferences
from downloader.links.details import DetailsCache, apply_details, fetch_details
from downloader.links.refine import refine
from downloader.links.rules import (
    Group,
    Preferences,
    group_items,
    normalize_url,
    prepare_items,
)
from downloader.models import Status
from downloader.secrets_store import SecretStore

router = APIRouter(prefix="/api/links", dependencies=[Depends(require_user)])

DbDep = Annotated[Database, Depends(get_db)]
RegistryDep = Annotated[HostRegistry, Depends(get_registry)]


class LinkIn(BaseModel):
    url: str = Field(max_length=2000)
    text: str | None = Field(default=None, max_length=500)
    context: str | None = Field(default=None, max_length=1500)


class AnalyzeIn(BaseModel):
    page_title: str | None = Field(default=None, max_length=300)
    page_url: str | None = Field(default=None, max_length=2000)
    links: list[LinkIn] = Field(min_length=1, max_length=500)


def already_map(db: Database) -> dict[str, str]:
    result: dict[str, str] = {}
    for d in db.all():
        if d.status == Status.COMPLETED:
            result[normalize_url(d.url)] = "downloaded"
        elif d.status in (Status.QUEUED, Status.PAUSED, Status.RESOLVING, Status.DOWNLOADING):
            result.setdefault(normalize_url(d.url), "queued")
    return result


def fastshare_only(
    body: AnalyzeIn, registry: HostRegistry
) -> list[tuple[str, str | None, str | None]]:
    plugin = registry.by_name("fastshare")
    return [
        (link.url.strip(), link.text, link.context)
        for link in body.links
        if plugin is not None and plugin.matches(link.url.strip())
    ]


def details_cache(request: Request) -> DetailsCache:
    cache: DetailsCache | None = getattr(request.app.state, "details_cache", None)
    if cache is None:
        cache = request.app.state.details_cache = DetailsCache()
    return cache


def rules_groups(
    links: list[tuple[str, str | None, str | None]],
    prefs: Preferences,
    already: dict[str, str],
    cache: DetailsCache,
) -> tuple[list[Group], int]:
    """Rozbor pravidly doplněný o podrobnosti, které už jsou v mezipaměti."""
    items = prepare_items(links, already)
    known = cache.lookup(url for url, _, _ in links)
    applied = apply_details(items, known)
    return group_items(items, prefs), applied


def _prefs_out(prefs: Preferences) -> dict[str, int | bool]:
    return {
        "quality_min": prefs.quality_min,
        "quality_prefer": prefs.quality_prefer,
        "prefer_surround": prefs.prefer_surround,
    }


@router.post("/analyze")
def analyze_links(
    body: AnalyzeIn, request: Request, db: DbDep, registry: RegistryDep
) -> dict[str, Any]:
    links = fastshare_only(body, registry)
    prefs = load_preferences(db)
    groups, with_details = rules_groups(links, prefs, already_map(db), details_cache(request))
    secrets: SecretStore = request.app.state.secrets
    return {
        "source": "rules",
        "total": len(links),
        "ignored": len(body.links) - len(links),
        "with_details": with_details,
        "ai_enabled": ai_enabled(db, secrets),
        "preferences": _prefs_out(prefs),
        "groups": [g.to_dict() for g in groups],
    }


@router.post("/details")
async def links_details(
    body: AnalyzeIn, request: Request, db: DbDep, registry: RegistryDep
) -> dict[str, Any]:
    """Načte stránky souborů (zvuk, rozlišení, hodnocení, komentáře) a vrátí nový rozbor."""
    plugin = registry.by_name("fastshare")
    if not isinstance(plugin, FastsharePlugin):
        raise HTTPException(status_code=409, detail="Plugin Fastshare není k dispozici")
    links = fastshare_only(body, registry)
    if not links:
        raise HTTPException(status_code=422, detail="Žádné odkazy na Fastshare")
    cache = details_cache(request)
    report = await fetch_details(
        [url for url, _, _ in links], plugin, request.app.state.client_factory, cache
    )
    prefs = load_preferences(db)
    groups, with_details = rules_groups(links, prefs, already_map(db), cache)
    secrets: SecretStore = request.app.state.secrets
    return {
        "source": "details",
        "total": len(links),
        "ignored": len(body.links) - len(links),
        "with_details": with_details,
        "details": {
            "loaded": report.loaded,
            "cached": report.cached,
            "failed": report.failed,
            "skipped": report.skipped,
        },
        "ai_enabled": ai_enabled(db, secrets),
        "preferences": _prefs_out(prefs),
        "groups": [g.to_dict() for g in groups],
    }


@router.post("/refine")
async def refine_links(
    body: AnalyzeIn, request: Request, db: DbDep, registry: RegistryDep
) -> dict[str, Any]:
    secrets: SecretStore = request.app.state.secrets
    if not ai_enabled(db, secrets):
        raise HTTPException(status_code=409, detail="AI je vypnutá – zapni ji v Nastavení → AI")
    runner: ClaudeRunner = request.app.state.claude
    links = fastshare_only(body, registry)
    if not links:
        raise HTTPException(status_code=422, detail="Žádné odkazy na Fastshare")
    prefs = load_preferences(db)
    try:
        groups, result, applied = await refine(
            runner,
            links,
            page_title=body.page_title,
            prefs=prefs,
            already=already_map(db),
            model=ai_model(db),
            details=details_cache(request).lookup(url for url, _, _ in links),
        )
    except AiError as exc:
        raise HTTPException(status_code=502, detail=exc.message) from exc
    return {
        "source": "ai",
        "total": len(links),
        "ignored": len(body.links) - len(links),
        "ai_applied": applied,
        "seconds": round(result.seconds, 1),
        "model": ai_model(db),
        "preferences": _prefs_out(prefs),
        "groups": [g.to_dict() for g in groups],
    }

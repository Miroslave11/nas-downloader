"""Datový model stahování."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Status(StrEnum):
    """Stavový automat jedné položky (viz docs/metaplan.md)."""

    QUEUED = "queued"
    RESOLVING = "resolving"
    DOWNLOADING = "downloading"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELED = "canceled"


#: Stavy, ve kterých na položce právě pracuje správce stahování.
ACTIVE_STATUSES = frozenset({Status.RESOLVING, Status.DOWNLOADING})


@dataclass(frozen=True)
class Download:
    id: int
    url: str
    host: str
    status: Status
    target_dir: str
    filename: str | None
    size_total: int | None
    size_done: int
    error: str | None
    attempts: int
    user_name: str | None
    created_at: str
    started_at: str | None
    finished_at: str | None
    target_id: int | None = None

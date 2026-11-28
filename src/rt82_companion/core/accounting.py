"""Persistent accounting ledger for all attempted hardware display writes.

Every allowed, blocked, cancelled, or failed hardware transfer attempt is
recorded locally. If the ledger file is corrupted or unreadable, the ledger
marks itself unhealthy so the scheduler fails closed instead of silently
resetting daily write budgets.
"""

from __future__ import annotations

import json
import os
import threading
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

from .config import default_app_data_dir

MAX_STORED_RECORDS = 500


class WriteAttemptOutcome(StrEnum):
    """Classification of a hardware transfer attempt."""

    ALLOWED = "allowed"
    BLOCKED_WRITES_DISABLED = "blocked_writes_disabled"
    BLOCKED_TRIGGER_DISALLOWED = "blocked_trigger_disallowed"
    BLOCKED_DUPLICATE = "blocked_duplicate"
    BLOCKED_COOLDOWN = "blocked_cooldown"
    BLOCKED_BUDGET = "blocked_budget"
    BLOCKED_LEDGER_UNHEALTHY = "blocked_ledger_unhealthy"
    BLOCKED_BUSY = "blocked_busy"
    CANCELLED = "cancelled"
    FAILED_TRANSPORT = "failed_transport"


class WriteAttemptRecord(BaseModel):
    """Single immutable audit entry for a hardware transfer attempt."""

    timestamp_utc: str
    day_utc: str
    widget_id: str
    trigger: str
    content_hash: str
    outcome: WriteAttemptOutcome
    transport_name: str
    detail: str = ""


class _LedgerFileModel(BaseModel):
    schema_version: int = 1
    daily_allowed_counts: dict[str, int] = Field(default_factory=dict)
    daily_blocked_counts: dict[str, int] = Field(default_factory=dict)
    daily_failed_counts: dict[str, int] = Field(default_factory=dict)
    last_allowed_utc: str | None = None
    last_allowed_hash: str | None = None
    records: list[WriteAttemptRecord] = Field(default_factory=list)


class WriteLedgerSummary(BaseModel):
    """Compact snapshot of write accounting state for UI and diagnostics."""

    day_utc: str
    is_healthy: bool
    health_error: str | None
    allowed_today: int
    blocked_today: int
    failed_today: int
    total_recorded_attempts: int
    last_allowed_utc: str | None
    last_allowed_hash: str | None
    recent_records: list[WriteAttemptRecord]


class PersistentWriteLedger:
    """Thread-safe, fail-closed persistent write attempt ledger."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path if path is not None else default_app_data_dir() / "write_ledger.json"
        self._lock = threading.Lock()
        self._state = _LedgerFileModel()
        self._is_healthy = True
        self._health_error: str | None = None
        self._load()

    @property
    def is_healthy(self) -> bool:
        with self._lock:
            return self._is_healthy

    @property
    def health_error(self) -> str | None:
        with self._lock:
            return self._health_error

    def _load(self) -> None:
        if not self.path.exists():
            self._state = _LedgerFileModel()
            self._is_healthy = True
            self._health_error = None
            return
        try:
            raw = self.path.read_text(encoding="utf-8")
            self._state = _LedgerFileModel.model_validate_json(raw)
            self._is_healthy = True
            self._health_error = None
        except (OSError, ValidationError, ValueError, json.JSONDecodeError) as exc:
            # Fail-closed: never silently reset write accounting on corrupt storage.
            self._is_healthy = False
            self._health_error = f"Write ledger unreadable or corrupt: {exc}"

    def _persist_locked(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = self.path.with_suffix(".json.tmp")
            tmp_path.write_text(self._state.model_dump_json(indent=2), encoding="utf-8")
            os.replace(tmp_path, self.path)
        except OSError as exc:
            self._is_healthy = False
            self._health_error = f"Failed to persist write ledger: {exc}"

    def allowed_count_for_day(self, now_utc: datetime | None = None) -> int:
        day = (now_utc or datetime.now(UTC)).astimezone(UTC).strftime("%Y-%m-%d")
        with self._lock:
            return self._state.daily_allowed_counts.get(day, 0)

    def last_allowed_timestamp(self) -> datetime | None:
        with self._lock:
            ts = self._state.last_allowed_utc
        if not ts:
            return None
        try:
            return datetime.fromisoformat(ts)
        except ValueError:
            return None

    def last_allowed_hash(self) -> str | None:
        with self._lock:
            return self._state.last_allowed_hash

    def record(
        self,
        *,
        widget_id: str,
        trigger: str,
        content_hash: str,
        outcome: WriteAttemptOutcome,
        transport_name: str,
        detail: str = "",
        now_utc: datetime | None = None,
    ) -> WriteAttemptRecord:
        """Append and persist an audit record for a transfer attempt."""
        ts = (now_utc or datetime.now(UTC)).astimezone(UTC)
        day = ts.strftime("%Y-%m-%d")
        entry = WriteAttemptRecord(
            timestamp_utc=ts.isoformat(),
            day_utc=day,
            widget_id=widget_id,
            trigger=trigger,
            content_hash=content_hash,
            outcome=outcome,
            transport_name=transport_name,
            detail=detail,
        )
        with self._lock:
            if not self._is_healthy:
                # Preserve corrupt file on disk for forensic inspection; keep in-memory audit.
                self._state.records.append(entry)
                return entry

            if outcome == WriteAttemptOutcome.ALLOWED:
                self._state.daily_allowed_counts[day] = (
                    self._state.daily_allowed_counts.get(day, 0) + 1
                )
                self._state.last_allowed_utc = entry.timestamp_utc
                self._state.last_allowed_hash = content_hash
            elif outcome in (
                WriteAttemptOutcome.FAILED_TRANSPORT,
                WriteAttemptOutcome.CANCELLED,
            ):
                self._state.daily_failed_counts[day] = (
                    self._state.daily_failed_counts.get(day, 0) + 1
                )
            else:
                self._state.daily_blocked_counts[day] = (
                    self._state.daily_blocked_counts.get(day, 0) + 1
                )

            self._state.records.append(entry)
            if len(self._state.records) > MAX_STORED_RECORDS:
                self._state.records = self._state.records[-MAX_STORED_RECORDS:]
            self._persist_locked()
        return entry

    def summary(
        self, now_utc: datetime | None = None, recent_limit: int = 20
    ) -> WriteLedgerSummary:
        """Return an immutable summary snapshot for UI and diagnostics."""
        day = (now_utc or datetime.now(UTC)).astimezone(UTC).strftime("%Y-%m-%d")
        with self._lock:
            return WriteLedgerSummary(
                day_utc=day,
                is_healthy=self._is_healthy,
                health_error=self._health_error,
                allowed_today=self._state.daily_allowed_counts.get(day, 0),
                blocked_today=self._state.daily_blocked_counts.get(day, 0),
                failed_today=self._state.daily_failed_counts.get(day, 0),
                total_recorded_attempts=len(self._state.records),
                last_allowed_utc=self._state.last_allowed_utc,
                last_allowed_hash=self._state.last_allowed_hash,
                recent_records=list(self._state.records[-recent_limit:]),
            )

"""Fail-closed hardware transfer scheduler completely decoupled from GUI preview.

This module governs whether a rendered frame may be submitted to a display
transport. It enforces:
  1. Persistent write ledger health (fail-closed if corrupt/unreadable).
  2. Explicit hardware write opt-in (allow_writes=False blocks everything).
  3. Trigger policy (progress ticks and periodic refreshes are always denied).
  4. Content-hash deduplication (identical frames are never re-transferred).
  5. Configurable cooldown window.
  6. Daily write budget enforcement backed by persistent accounting.
  7. Exclusive transfer serialization, cancellation, and failure recovery.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Protocol

from rt82_companion.device.lock import (
    CancellationToken,
    TransferBusyError,
    TransferCancelledError,
    TransferLock,
)

from .accounting import PersistentWriteLedger, WriteAttemptOutcome
from .config import HardwareSafetyConfig, UpdatePolicyConfig


class TransferTrigger(StrEnum):
    """Reason a rendered frame was considered for hardware transfer."""

    MANUAL = "manual"
    TRACK_CHANGE = "track_change"
    PLAYBACK_STATE_CHANGE = "playback_state_change"
    THEME_CHANGE = "theme_change"
    PROGRESS_TICK = "progress_tick"
    PERIODIC_REFRESH = "periodic_refresh"


_ALWAYS_BLOCKED_TRIGGERS = frozenset(
    {TransferTrigger.PROGRESS_TICK, TransferTrigger.PERIODIC_REFRESH}
)


class FrameTransportProtocol(Protocol):
    """Minimal transport interface required by HardwareTransferScheduler."""

    @property
    def name(self) -> str: ...

    def send_frame(
        self,
        frame_bytes: bytes,
        *,
        widget_id: str,
        content_hash: str,
        cancel_token: CancellationToken | None = None,
    ) -> None: ...


@dataclass(frozen=True, slots=True)
class ScheduleDecision:
    """Result of evaluating hardware transfer safeguards."""

    allowed: bool
    outcome: WriteAttemptOutcome
    reason: str
    content_hash: str


def compute_content_hash(frame_bytes: bytes) -> str:
    """Compute a deterministic SHA-256 hex digest for frame deduplication."""
    return hashlib.sha256(frame_bytes).hexdigest()


class HardwareTransferScheduler:
    """Fail-closed gatekeeper and serialized executor for display transfers."""

    def __init__(
        self,
        *,
        safety: HardwareSafetyConfig,
        policy: UpdatePolicyConfig,
        ledger: PersistentWriteLedger,
        transfer_lock: TransferLock | None = None,
    ) -> None:
        self._safety = safety
        self._policy = policy
        self._ledger = ledger
        self._lock = transfer_lock if transfer_lock is not None else TransferLock()

    @property
    def ledger(self) -> PersistentWriteLedger:
        return self._ledger

    @property
    def transfer_lock(self) -> TransferLock:
        return self._lock

    def update_configs(
        self,
        *,
        safety: HardwareSafetyConfig,
        policy: UpdatePolicyConfig,
    ) -> None:
        """Apply updated runtime safety and policy configs."""
        self._safety = safety
        self._policy = policy

    def evaluate(
        self,
        frame_bytes: bytes,
        *,
        trigger: TransferTrigger,
        now_utc: datetime | None = None,
    ) -> ScheduleDecision:
        """Evaluate all fail-closed safeguards without executing I/O."""
        content_hash = compute_content_hash(frame_bytes)
        now = (now_utc or datetime.now(UTC)).astimezone(UTC)

        if not self._ledger.is_healthy:
            return ScheduleDecision(
                allowed=False,
                outcome=WriteAttemptOutcome.BLOCKED_LEDGER_UNHEALTHY,
                reason=self._ledger.health_error or "Write ledger is unhealthy (fail-closed).",
                content_hash=content_hash,
            )

        if not self._safety.allow_writes:
            return ScheduleDecision(
                allowed=False,
                outcome=WriteAttemptOutcome.BLOCKED_WRITES_DISABLED,
                reason="Hardware writes are disabled by safety policy.",
                content_hash=content_hash,
            )

        if trigger in _ALWAYS_BLOCKED_TRIGGERS:
            return ScheduleDecision(
                allowed=False,
                outcome=WriteAttemptOutcome.BLOCKED_TRIGGER_DISALLOWED,
                reason=(
                    f"Trigger '{trigger.value}' is never permitted for hardware transfers "
                    "to avoid unverified flash wear."
                ),
                content_hash=content_hash,
            )

        if (
            self._policy.hardware_trigger_mode == "manual_only"
            and trigger != TransferTrigger.MANUAL
        ):
            return ScheduleDecision(
                allowed=False,
                outcome=WriteAttemptOutcome.BLOCKED_TRIGGER_DISALLOWED,
                reason="Hardware transfer policy is set to manual_only.",
                content_hash=content_hash,
            )

        if self._policy.hardware_trigger_mode == "track_change_only" and trigger not in (
            TransferTrigger.MANUAL,
            TransferTrigger.TRACK_CHANGE,
        ):
            return ScheduleDecision(
                allowed=False,
                outcome=WriteAttemptOutcome.BLOCKED_TRIGGER_DISALLOWED,
                reason=(f"Trigger '{trigger.value}' blocked under track_change_only policy."),
                content_hash=content_hash,
            )

        last_hash = self._ledger.last_allowed_hash()
        if last_hash is not None and last_hash == content_hash:
            return ScheduleDecision(
                allowed=False,
                outcome=WriteAttemptOutcome.BLOCKED_DUPLICATE,
                reason="Frame content hash matches last transferred frame (deduplicated).",
                content_hash=content_hash,
            )

        last_ts = self._ledger.last_allowed_timestamp()
        if last_ts is not None:
            elapsed = (now - last_ts).total_seconds()
            if elapsed < self._policy.hardware_cooldown_seconds:
                remaining = self._policy.hardware_cooldown_seconds - elapsed
                return ScheduleDecision(
                    allowed=False,
                    outcome=WriteAttemptOutcome.BLOCKED_COOLDOWN,
                    reason=(
                        f"Cooldown active ({remaining:.1f}s remaining of "
                        f"{self._policy.hardware_cooldown_seconds:.1f}s)."
                    ),
                    content_hash=content_hash,
                )

        allowed_today = self._ledger.allowed_count_for_day(now)
        if allowed_today >= self._policy.daily_write_budget:
            return ScheduleDecision(
                allowed=False,
                outcome=WriteAttemptOutcome.BLOCKED_BUDGET,
                reason=(
                    f"Daily write budget exhausted ({allowed_today}/"
                    f"{self._policy.daily_write_budget})."
                ),
                content_hash=content_hash,
            )

        return ScheduleDecision(
            allowed=True,
            outcome=WriteAttemptOutcome.ALLOWED,
            reason="All scheduler safeguards satisfied.",
            content_hash=content_hash,
        )

    def submit(
        self,
        frame_bytes: bytes,
        *,
        widget_id: str,
        trigger: TransferTrigger,
        transport: FrameTransportProtocol,
        cancel_token: CancellationToken | None = None,
        now_utc: datetime | None = None,
    ) -> ScheduleDecision:
        """Evaluate safeguards, serialize access, execute transfer, and persist accounting."""
        now = (now_utc or datetime.now(UTC)).astimezone(UTC)
        decision = self.evaluate(frame_bytes, trigger=trigger, now_utc=now)

        if not decision.allowed:
            self._ledger.record(
                widget_id=widget_id,
                trigger=trigger.value,
                content_hash=decision.content_hash,
                outcome=decision.outcome,
                transport_name=transport.name,
                detail=decision.reason,
                now_utc=now,
            )
            return decision

        try:
            with self._lock.acquire_exclusive():
                if cancel_token is not None:
                    cancel_token.raise_if_cancelled()
                transport.send_frame(
                    frame_bytes,
                    widget_id=widget_id,
                    content_hash=decision.content_hash,
                    cancel_token=cancel_token,
                )
        except TransferBusyError as exc:
            busy_decision = ScheduleDecision(
                allowed=False,
                outcome=WriteAttemptOutcome.BLOCKED_BUSY,
                reason=str(exc),
                content_hash=decision.content_hash,
            )
            self._ledger.record(
                widget_id=widget_id,
                trigger=trigger.value,
                content_hash=decision.content_hash,
                outcome=WriteAttemptOutcome.BLOCKED_BUSY,
                transport_name=transport.name,
                detail=str(exc),
                now_utc=now,
            )
            return busy_decision
        except TransferCancelledError as exc:
            cancelled_decision = ScheduleDecision(
                allowed=False,
                outcome=WriteAttemptOutcome.CANCELLED,
                reason=str(exc),
                content_hash=decision.content_hash,
            )
            self._ledger.record(
                widget_id=widget_id,
                trigger=trigger.value,
                content_hash=decision.content_hash,
                outcome=WriteAttemptOutcome.CANCELLED,
                transport_name=transport.name,
                detail=str(exc),
                now_utc=now,
            )
            return cancelled_decision
        except Exception as exc:
            failed_decision = ScheduleDecision(
                allowed=False,
                outcome=WriteAttemptOutcome.FAILED_TRANSPORT,
                reason=f"Transport failure: {exc}",
                content_hash=decision.content_hash,
            )
            self._ledger.record(
                widget_id=widget_id,
                trigger=trigger.value,
                content_hash=decision.content_hash,
                outcome=WriteAttemptOutcome.FAILED_TRANSPORT,
                transport_name=transport.name,
                detail=str(exc),
                now_utc=now,
            )
            return failed_decision

        self._ledger.record(
            widget_id=widget_id,
            trigger=trigger.value,
            content_hash=decision.content_hash,
            outcome=WriteAttemptOutcome.ALLOWED,
            transport_name=transport.name,
            detail="Transfer completed.",
            now_utc=now,
        )
        return decision

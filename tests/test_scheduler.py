"""Tests for persistent write accounting and fail-closed hardware transfer scheduler."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from rt82_companion.core.accounting import PersistentWriteLedger, WriteAttemptOutcome
from rt82_companion.core.config import HardwareSafetyConfig, UpdatePolicyConfig
from rt82_companion.core.scheduler import HardwareTransferScheduler, TransferTrigger
from rt82_companion.device.lock import CancellationToken, TransferLock


class _RecordingTransport:
    def __init__(self, *, fail_with: Exception | None = None) -> None:
        self.name = "recording_mock"
        self.fail_with = fail_with
        self.frames: list[tuple[str, str, bytes]] = []

    def send_frame(
        self,
        frame_bytes: bytes,
        *,
        widget_id: str,
        content_hash: str,
        cancel_token: CancellationToken | None = None,
    ) -> None:
        if cancel_token is not None:
            cancel_token.raise_if_cancelled()
        if self.fail_with is not None:
            raise self.fail_with
        self.frames.append((widget_id, content_hash, frame_bytes))


def test_scheduler_fails_closed_when_writes_disabled(tmp_path: Path) -> None:
    ledger = PersistentWriteLedger(tmp_path / "ledger.json")
    scheduler = HardwareTransferScheduler(
        safety=HardwareSafetyConfig(allow_writes=False),
        policy=UpdatePolicyConfig(hardware_trigger_mode="track_change_only"),
        ledger=ledger,
    )
    transport = _RecordingTransport()

    decision = scheduler.submit(
        b"frame-1",
        widget_id="spotify_now_playing",
        trigger=TransferTrigger.MANUAL,
        transport=transport,
    )

    assert decision.allowed is False
    assert decision.outcome == WriteAttemptOutcome.BLOCKED_WRITES_DISABLED
    assert transport.frames == []
    summary = ledger.summary()
    assert summary.allowed_today == 0
    assert summary.blocked_today == 1


def test_scheduler_always_blocks_progress_ticks_and_periodic_refresh(tmp_path: Path) -> None:
    ledger = PersistentWriteLedger(tmp_path / "ledger.json")
    scheduler = HardwareTransferScheduler(
        safety=HardwareSafetyConfig(allow_writes=True),
        policy=UpdatePolicyConfig(hardware_trigger_mode="track_change_only"),
        ledger=ledger,
    )
    transport = _RecordingTransport()

    for forbidden in (TransferTrigger.PROGRESS_TICK, TransferTrigger.PERIODIC_REFRESH):
        decision = scheduler.submit(
            b"frame-tick",
            widget_id="spotify_now_playing",
            trigger=forbidden,
            transport=transport,
        )
        assert decision.allowed is False
        assert decision.outcome == WriteAttemptOutcome.BLOCKED_TRIGGER_DISALLOWED

    assert transport.frames == []


def test_scheduler_dedupe_cooldown_budget_and_persistent_accounting(tmp_path: Path) -> None:
    ledger_path = tmp_path / "ledger.json"
    t0 = datetime(2026, 11, 29, 10, 0, 0, tzinfo=UTC)

    ledger = PersistentWriteLedger(ledger_path)
    scheduler = HardwareTransferScheduler(
        safety=HardwareSafetyConfig(allow_writes=True),
        policy=UpdatePolicyConfig(
            hardware_cooldown_seconds=15.0,
            daily_write_budget=2,
            hardware_trigger_mode="track_change_only",
        ),
        ledger=ledger,
    )
    transport = _RecordingTransport()

    # 1. First transfer succeeds
    d1 = scheduler.submit(
        b"track-A",
        widget_id="spotify_now_playing",
        trigger=TransferTrigger.TRACK_CHANGE,
        transport=transport,
        now_utc=t0,
    )
    assert d1.allowed is True
    assert len(transport.frames) == 1

    # 2. Identical frame is deduplicated even after cooldown
    d2 = scheduler.submit(
        b"track-A",
        widget_id="spotify_now_playing",
        trigger=TransferTrigger.TRACK_CHANGE,
        transport=transport,
        now_utc=t0 + timedelta(seconds=60),
    )
    assert d2.allowed is False
    assert d2.outcome == WriteAttemptOutcome.BLOCKED_DUPLICATE

    # 3. Different frame within cooldown is blocked
    d3 = scheduler.submit(
        b"track-B",
        widget_id="spotify_now_playing",
        trigger=TransferTrigger.TRACK_CHANGE,
        transport=transport,
        now_utc=t0 + timedelta(seconds=5),
    )
    assert d3.allowed is False
    assert d3.outcome == WriteAttemptOutcome.BLOCKED_COOLDOWN

    # 4. Different frame after cooldown succeeds (hits daily budget 2/2)
    d4 = scheduler.submit(
        b"track-B",
        widget_id="spotify_now_playing",
        trigger=TransferTrigger.TRACK_CHANGE,
        transport=transport,
        now_utc=t0 + timedelta(seconds=20),
    )
    assert d4.allowed is True
    assert len(transport.frames) == 2

    # 5. Restart ledger from disk -> daily count persists -> 3rd write blocked by budget
    reloaded_ledger = PersistentWriteLedger(ledger_path)
    reloaded_scheduler = HardwareTransferScheduler(
        safety=HardwareSafetyConfig(allow_writes=True),
        policy=UpdatePolicyConfig(
            hardware_cooldown_seconds=15.0,
            daily_write_budget=2,
            hardware_trigger_mode="track_change_only",
        ),
        ledger=reloaded_ledger,
    )
    d5 = reloaded_scheduler.submit(
        b"track-C",
        widget_id="spotify_now_playing",
        trigger=TransferTrigger.TRACK_CHANGE,
        transport=transport,
        now_utc=t0 + timedelta(seconds=120),
    )
    assert d5.allowed is False
    assert d5.outcome == WriteAttemptOutcome.BLOCKED_BUDGET

    # 6. Next UTC day resets daily budget
    d6 = reloaded_scheduler.submit(
        b"track-C",
        widget_id="spotify_now_playing",
        trigger=TransferTrigger.TRACK_CHANGE,
        transport=transport,
        now_utc=t0 + timedelta(days=1),
    )
    assert d6.allowed is True
    assert len(transport.frames) == 3


def test_scheduler_fails_closed_on_corrupt_ledger(tmp_path: Path) -> None:
    ledger_path = tmp_path / "ledger.json"
    ledger_path.write_text("CORRUPT{{{", encoding="utf-8")

    ledger = PersistentWriteLedger(ledger_path)
    assert ledger.is_healthy is False

    scheduler = HardwareTransferScheduler(
        safety=HardwareSafetyConfig(allow_writes=True),
        policy=UpdatePolicyConfig(hardware_trigger_mode="track_change_only"),
        ledger=ledger,
    )
    transport = _RecordingTransport()
    decision = scheduler.submit(
        b"frame-1",
        widget_id="spotify_now_playing",
        trigger=TransferTrigger.MANUAL,
        transport=transport,
    )
    assert decision.allowed is False
    assert decision.outcome == WriteAttemptOutcome.BLOCKED_LEDGER_UNHEALTHY
    assert transport.frames == []


def test_scheduler_serializes_busy_cancelled_and_failed_transfers(tmp_path: Path) -> None:
    ledger = PersistentWriteLedger(tmp_path / "ledger.json")
    lock = TransferLock()
    scheduler = HardwareTransferScheduler(
        safety=HardwareSafetyConfig(allow_writes=True),
        policy=UpdatePolicyConfig(hardware_trigger_mode="track_change_only"),
        ledger=ledger,
        transfer_lock=lock,
    )
    transport = _RecordingTransport()

    # Busy lock rejects concurrent transfer
    with lock.acquire_exclusive():
        d_busy = scheduler.submit(
            b"frame-busy",
            widget_id="spotify_now_playing",
            trigger=TransferTrigger.MANUAL,
            transport=transport,
        )
    assert d_busy.allowed is False
    assert d_busy.outcome == WriteAttemptOutcome.BLOCKED_BUSY

    # Cancelled token aborts cleanly and releases lock
    token = CancellationToken()
    token.cancel()
    d_cancel = scheduler.submit(
        b"frame-cancel",
        widget_id="spotify_now_playing",
        trigger=TransferTrigger.MANUAL,
        transport=transport,
        cancel_token=token,
    )
    assert d_cancel.allowed is False
    assert d_cancel.outcome == WriteAttemptOutcome.CANCELLED
    assert lock.is_locked is False

    # Transport error recovers cleanly and does not consume daily allowed count
    failing = _RecordingTransport(fail_with=OSError("USB unplugged"))
    d_fail = scheduler.submit(
        b"frame-fail",
        widget_id="spotify_now_playing",
        trigger=TransferTrigger.MANUAL,
        transport=failing,
    )
    assert d_fail.allowed is False
    assert d_fail.outcome == WriteAttemptOutcome.FAILED_TRANSPORT
    assert lock.is_locked is False
    assert ledger.summary().allowed_today == 0
    assert ledger.summary().failed_today == 2

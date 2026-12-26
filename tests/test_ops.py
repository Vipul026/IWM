"""Phase 6 failure-test matrix (spec §10.2) + ops units.

Covers: stale-data halt (F-04), provider down degraded/halted,
unknown exposure block (F-11), kill switch separation (F-14),
session-closed block, recovery without reconciliation blocked,
alert/log redaction, backup/restore checksum roundtrip (F-12 drill).
"""

from __future__ import annotations

import json
import logging
import sqlite3
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import iwm.api as api
from iwm.alerts import AlertDispatcher, Severity
from iwm.backup import BackupError, create_backup, restore_backup, verify_backup
from iwm.domain import SystemState
from iwm.failure import FailureMachine, InvalidTransition
from iwm.guardian import GuardianState, request_liquidation
from iwm.observability import JsonLogFormatter, Metrics, redact, redact_text
from iwm.session import SessionManager, SessionState

# Monday 2026-12-28; IST = UTC+5:30.
MON_1000_IST = datetime(2026, 12, 28, 4, 30, tzinfo=UTC)
MON_0910_IST = datetime(2026, 12, 28, 3, 40, tzinfo=UTC)
MON_1520_IST = datetime(2026, 12, 28, 9, 50, tzinfo=UTC)
MON_1600_IST = datetime(2026, 12, 28, 10, 30, tzinfo=UTC)
SUN_1000_IST = datetime(2026, 12, 27, 4, 30, tzinfo=UTC)


def _session(at: datetime, holidays: set[date] | None = None) -> SessionManager:
    return SessionManager(holidays=holidays or set(), clock=lambda: at)


def test_session_states_and_entry_gate() -> None:
    assert _session(MON_0910_IST).status().state is SessionState.PRE_OPEN
    open_status = _session(MON_1000_IST).status()
    assert open_status.state is SessionState.OPEN and open_status.entries_allowed
    closing = _session(MON_1520_IST).status()
    assert closing.state is SessionState.CLOSING
    assert closing.square_off_warning and not closing.entries_allowed
    assert _session(MON_1600_IST).status().state is SessionState.CLOSED
    assert _session(SUN_1000_IST).status().state is SessionState.HOLIDAY
    holiday = _session(MON_1000_IST, {date(2026, 12, 28)}).status()
    assert holiday.state is SessionState.HOLIDAY and not holiday.entries_allowed
    assert holiday.next_transition_ist is not None


def test_failure_chain_requires_reconciliation() -> None:
    machine = FailureMachine()
    machine.report_stale_feed()  # F-04: stale feed halts
    assert machine.state is SystemState.TRADING_HALTED
    assert not machine.entries_allowed
    with pytest.raises(InvalidTransition):
        machine.transition(SystemState.NORMAL, reason="skip", reconciled=True)
    machine.begin_recovery()
    with pytest.raises(InvalidTransition):
        machine.transition(SystemState.NORMAL, reason="skip recon", reconciled=True)
    machine.begin_reconciliation()
    with pytest.raises(InvalidTransition):
        machine.transition(SystemState.NORMAL, reason="unattested")  # reconciled=False
    machine.complete_reconciliation(reconciled=True)
    assert machine.state is SystemState.NORMAL and machine.entries_allowed
    assert [r.to_state for r in machine.audit] == [
        SystemState.TRADING_HALTED,
        SystemState.RECOVERY,
        SystemState.RECONCILIATION,
        SystemState.NORMAL,
    ]


def test_provider_down_degraded_then_critical_halts() -> None:
    machine = FailureMachine()
    machine.report_provider_down(critical=False, reason="backup provider in use")
    assert machine.state is SystemState.DEGRADED and machine.degraded_banner
    machine.report_provider_down(critical=True, reason="feed integrity lost")
    assert machine.state is SystemState.TRADING_HALTED


def test_unknown_exposure_and_failed_reconciliation_halt() -> None:
    machine = FailureMachine()
    machine.report_unknown_exposure()  # F-11
    assert machine.state is SystemState.TRADING_HALTED
    machine.begin_recovery()
    machine.begin_reconciliation()
    machine.complete_reconciliation(reconciled=False, reason="unmatched position")
    assert machine.state is SystemState.TRADING_HALTED


def test_kill_switch_blocks_without_liquidating() -> None:
    state = GuardianState()
    state.engage_stop()  # F-14: Stop only
    assert state.kill_switch_engaged
    assert state.disengage_stop(reconciled=False) is False
    assert state.disengage_stop(reconciled=True) is True
    with pytest.raises(Exception, match="separate explicit authorisation"):
        request_liquidation([], separately_authorised=False)


def test_alert_dispatch_redaction_and_disabled_telegram(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    disabled = AlertDispatcher()
    alert = disabled.dispatch(Severity.CRITICAL, "halt", "token=supersecretvalue")
    assert alert.external_delivery == "disabled"
    assert "supersecretvalue" not in alert.message

    sent: list[str] = []
    dispatcher = AlertDispatcher(sender=sent.append)
    info = dispatcher.dispatch(Severity.INFO, "note", "hello")
    assert info.external_delivery == "below_threshold" and not sent
    crit = dispatcher.dispatch(
        Severity.CRITICAL, "halt", "see https://api.telegram.org/bot123:ABC/sendMessage"
    )
    assert crit.external_delivery == "sent" and "123:ABC" not in sent[0]

    def boom(_: str) -> None:
        raise OSError("network down")

    failed = AlertDispatcher(sender=boom).dispatch(Severity.WARNING, "w", "m")
    assert failed.external_delivery == "failed"  # never crashes caller


def test_redaction_and_json_logs_and_metrics() -> None:
    assert "hunter2" not in redact_text("password=hunter2 ok")
    cleaned = redact({"api_key": "abc", "nested": {"note": "Bearer xyz123"}})
    assert cleaned["api_key"] == "[REDACTED]"
    assert "xyz123" not in json.dumps(cleaned)

    record = logging.LogRecord("iwm", logging.WARNING, __file__, 1, "token=abc123", (), None)
    record.fields = {"password": "hunter2"}  # type: ignore[attr-defined]
    line = JsonLogFormatter().format(record)
    assert "abc123" not in line and "hunter2" not in line
    assert json.loads(line)["level"] == "WARNING"

    metrics = Metrics()
    metrics.increment("proposals", 2)
    metrics.observe("latency_ms", 10.0)
    metrics.observe("latency_ms", 30.0)
    snap = metrics.snapshot()
    assert snap["counters"]["proposals"] == 2
    assert snap["observations"]["latency_ms"]["avg"] == 20.0


def test_backup_restore_checksum_roundtrip(tmp_path: Path) -> None:
    db = tmp_path / "iwm.db"
    conn = sqlite3.connect(str(db))
    conn.execute("CREATE TABLE t (v INTEGER)")
    conn.execute("INSERT INTO t VALUES (42)")
    conn.commit()
    conn.close()
    journal = tmp_path / "journal.db"
    journal.write_bytes(b"journal-bytes")

    backup = create_backup([db, journal], tmp_path / "backups")
    manifest = verify_backup(backup)
    assert {e.name for e in manifest.entries} == {"iwm.db", "journal.db"}

    dest = tmp_path / "restored"
    restored = restore_backup(backup, dest)
    assert len(restored) == 2
    check = sqlite3.connect(str(dest / "iwm.db"))
    assert check.execute("SELECT v FROM t").fetchone()[0] == 42
    check.close()
    with pytest.raises(BackupError, match="refusing to overwrite"):
        restore_backup(backup, dest)

    (backup / "journal.db").write_bytes(b"tampered")
    with pytest.raises(BackupError, match="checksum mismatch"):
        verify_backup(backup)


def test_api_ops_endpoints_and_session_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(api, "session_manager", _session(MON_1600_IST))  # closed
    client = TestClient(api.app)
    session = client.get("/system/session").json()
    assert session["state"] == "CLOSED" and session["entries_allowed"] is False

    health = client.get("/system/health").json()
    assert health["live_enabled"] is False
    names = {c["name"] for c in health["components"]}
    assert names == {"api", "data", "session", "failure", "paper_state"}
    assert health["status"] in {"degraded", "halted"}  # closed session / no provider

    rejected = client.post(
        "/paper/proposals",
        json={
            "symbol": "TESTOPS",
            "side": "LONG",
            "entry_paise": 100_000,
            "stop_loss_paise": 98_000,
            "last_price_paise": 100_000,
            "bid_paise": 99_990,
            "ask_paise": 100_010,
        },
    ).json()
    assert rejected["decision"] == "REJECT"
    assert any(r.startswith("SESSION_CLOSED") for r in rejected["reasons"])
    assert rejected["fill"] is None

    alerts = client.get("/alerts").json()
    assert alerts["live_enabled"] is False and isinstance(alerts["alerts"], list)

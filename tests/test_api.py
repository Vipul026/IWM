from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

import iwm.api as api
from iwm.api import app
from iwm.session import SessionManager

client = TestClient(app)


def test_health_and_state() -> None:
    assert client.get("/health").json()["mode"] == "paper"
    state = client.get("/system/state").json()
    assert state["live_enabled"] is False


def test_paper_proposal_flow(monkeypatch: pytest.MonkeyPatch) -> None:
    # Monday 2026-12-28 10:00 IST = 04:30 UTC: session OPEN.
    open_clock = SessionManager(
        holidays=set(), clock=lambda: datetime(2026, 12, 28, 4, 30, tzinfo=UTC)
    )
    monkeypatch.setattr(api, "session_manager", open_clock)
    r = client.post(
        "/paper/proposals",
        json={
            "symbol": "TESTAPI",
            "side": "LONG",
            "entry_paise": 100_000,
            "stop_loss_paise": 98_000,
            "last_price_paise": 100_000,
            "bid_paise": 99_990,
            "ask_paise": 100_010,
            "atr_paise": 2_000,
        },
    )
    body = r.json()
    assert body["decision"] == "APPROVE", body
    assert body["quantity"] > 0
    assert body["fill"] is not None


def test_cors_allows_local_terminal_origin_only() -> None:
    allowed = client.get("/health", headers={"Origin": "http://127.0.0.1:5173"})
    assert allowed.headers.get("access-control-allow-origin") == "http://127.0.0.1:5173"
    denied = client.get("/health", headers={"Origin": "https://evil.example"})
    assert denied.headers.get("access-control-allow-origin") is None

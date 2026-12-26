from fastapi.testclient import TestClient

from iwm.api import app

client = TestClient(app)


def test_health_and_state() -> None:
    assert client.get("/health").json()["mode"] == "paper"
    state = client.get("/system/state").json()
    assert state["live_enabled"] is False


def test_paper_proposal_flow() -> None:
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

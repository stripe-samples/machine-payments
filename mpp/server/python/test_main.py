import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from mpp import Challenge
from mpp.methods.tempo import ChargeIntent
from mpp.store import MemoryStore


@pytest.fixture(autouse=True)
def _set_env(monkeypatch):
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_fake")
    monkeypatch.setenv("TEMPO_DEPOSIT_ADDRESS", "0xtest_deposit_address")


def test_app_is_fastapi():
    from main import app

    assert isinstance(app, FastAPI)


@pytest.mark.asyncio
async def test_get_paid_returns_402_without_payment():
    from main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/paid")

    assert response.status_code == 402
    challenge = Challenge.from_www_authenticate(response.headers["WWW-Authenticate"])
    assert challenge.request["amount"] == "10000"


def test_charge_intent_uses_replay_store():
    from main import server

    charge = server.method.intents["charge"]
    assert isinstance(charge, ChargeIntent)
    assert isinstance(charge._store, MemoryStore)

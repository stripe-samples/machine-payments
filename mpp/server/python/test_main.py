from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from mpp import Challenge, Credential
from mpp.errors import VerificationError
from mpp.methods.tempo import ChargeIntent
from mpp.methods.tempo.intents import MatchedTransferLog


@pytest.fixture(autouse=True)
def _set_env(monkeypatch):
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_fake")
    monkeypatch.setenv("TEMPO_DEPOSIT_ADDRESS", "0x" + "11" * 20)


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
    challenge = Challenge.from_www_authenticate(response.headers["www-authenticate"])
    assert challenge.request["amount"] == "10000"  # $0.01 in atomic USDC units


@pytest.mark.asyncio
async def test_payment_hash_cannot_be_reused(monkeypatch):
    from main import server

    intent = server.method.intents["charge"]
    assert isinstance(intent, ChargeIntent)
    fetch_receipt = AsyncMock(return_value={})
    monkeypatch.setattr(intent, "_assert_rpc_chain_id", AsyncMock(return_value=None))
    monkeypatch.setattr(intent, "_fetch_transaction_receipt", fetch_receipt)
    matched_transfer = MatchedTransferLog(kind="transfer", sender="0x" + "22" * 20)
    monkeypatch.setattr(
        intent, "_verify_receipt_transfers", Mock(return_value=[matched_transfer])
    )

    challenge = await server.charge(authorization=None, amount="0.01")
    assert isinstance(challenge, Challenge)
    credential = Credential(
        challenge.to_echo(),  # pyright: ignore[reportCallIssue]
        {"type": "hash", "hash": "0x" + "ab" * 32},
    )

    try:
        first = await server.charge(
            authorization=credential.to_authorization(), amount="0.01"
        )
        assert isinstance(first, tuple)

        with pytest.raises(VerificationError, match="Transaction hash already used"):
            await server.charge(
                authorization=credential.to_authorization(), amount="0.01"
            )
    finally:
        await intent.aclose()

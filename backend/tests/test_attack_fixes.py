"""Inputs and actions found by attacking a local copy of the app.

Each case used to end in a server error (HTTP 500) or let one demo visitor
disturb the others. Now each gets a clear refusal.
"""

import pytest
from httpx import AsyncClient

from app.core.config import settings

ORIGIN = {"Origin": settings.CORS_ORIGINS[0]}


def _auth(token):
    return {**ORIGIN, "Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "amount", ["-500", "0", "NaN", "Infinity", "1e309", "999999999999999999999"]
)
async def test_bill_amount_must_be_a_real_positive_amount(
    client: AsyncClient, create_user_fixture, amount
):
    _, token = await create_user_fixture("amounts@example.com", "Amounts")
    res = await client.post(
        "/api/v1/bills",
        json={"title": "Rent", "amount": amount, "due_date": "2027-01-10"},
        headers=_auth(token),
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_bill_edit_cannot_make_the_amount_negative(
    client: AsyncClient, create_user_fixture
):
    _, token = await create_user_fixture("edit@example.com", "Edit")
    made = await client.post(
        "/api/v1/bills",
        json={"title": "Water", "amount": "300.00", "due_date": "2027-01-10"},
        headers=_auth(token),
    )
    assert made.status_code == 201
    res = await client.patch(
        f"/api/v1/bills/{made.json()['id']}", json={"amount": "-5"}, headers=_auth(token)
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_loan_payment_rejects_infinite_amount(
    client: AsyncClient, create_user_fixture
):
    _, token = await create_user_fixture("loan@example.com", "Loan")
    loan = await client.post(
        "/api/v1/loans",
        json={
            "loan_name": "Bike",
            "principal_amount": "10000",
            "interest_rate": "12",
            "tenure_months": 12,
            "start_date": "2026-01-01",
        },
        headers=_auth(token),
    )
    assert loan.status_code == 201
    res = await client.post(
        f"/api/v1/loans/{loan.json()['id']}/payments",
        json={"payment_date": "2026-02-01", "principal_paid": "1e309", "interest_paid": "0"},
        headers=_auth(token),
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_null_character_in_text_is_refused(client: AsyncClient, create_user_fixture):
    _, token = await create_user_fixture("nul@example.com", "Nul")
    res = await client.post(
        "/api/v1/bills",
        json={"title": "x\u0000y", "amount": "10.00", "due_date": "2027-01-10"},
        headers=_auth(token),
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_shared_demo_account_cannot_sign_everyone_out_or_be_renamed(
    client: AsyncClient, create_user_fixture, monkeypatch
):
    _, demo_token = await create_user_fixture("demo.parent@example.com", "Demo Parent")
    _, own_token = await create_user_fixture("visitor2@example.com", "Visitor")
    monkeypatch.setattr(settings, "APP_ENV", "demo")
    monkeypatch.setattr(settings, "DEMO_LOCKED_EMAILS", ["demo.parent@example.com"])

    res = await client.post("/api/v1/auth/logout-all", headers=_auth(demo_token))
    assert res.status_code == 403
    res = await client.patch("/api/v1/me", json={"display_name": "HACKED"}, headers=_auth(demo_token))
    assert res.status_code == 403
    # The demo session still works, so nobody else was signed out.
    assert (await client.get("/api/v1/me", headers=_auth(demo_token))).status_code == 200

    # A visitor's own account keeps both features.
    res = await client.patch("/api/v1/me", json={"display_name": "Me"}, headers=_auth(own_token))
    assert res.status_code == 200
    res = await client.post("/api/v1/auth/logout-all", headers=_auth(own_token))
    assert res.status_code == 204


@pytest.mark.asyncio
async def test_loan_with_null_interest_rate_is_not_a_server_error(
    client: AsyncClient, create_user_fixture
):
    _, token = await create_user_fixture("nullrate@example.com", "Null Rate")
    body = {
        "loan_name": "Car",
        "principal_amount": "5000",
        "interest_rate": None,
        "tenure_months": 12,
    }
    # A bank loan needs a rate: a clear 422, not a crash.
    res = await client.post("/api/v1/loans", json=body, headers=_auth(token))
    assert res.status_code == 422
    # A loan to a friend may leave it empty and gets 0%.
    lent = {
        **body,
        "direction": "LENT",
        "counterparty_name": "Ravi",
        "start_date": "2026-01-01",
        "due_date": "2026-06-01",
    }
    res = await client.post("/api/v1/loans", json=lent, headers=_auth(token))
    assert res.status_code == 201, res.text


@pytest.mark.asyncio
async def test_marking_someone_elses_notification_read_says_not_found(
    client: AsyncClient, create_user_fixture
):
    _, token = await create_user_fixture("notif@example.com", "Notif")
    res = await client.patch(
        "/api/v1/notifications/00000000-0000-0000-0000-000000000001/read",
        headers=_auth(token),
    )
    assert res.status_code == 404


@pytest.mark.asyncio
async def test_wrong_passwords_are_limited_per_account_whatever_the_address(
    client: AsyncClient, create_user_fixture
):
    """Live, proxies can make every request look like a new address. Guessing
    one account's password must still be slowed down."""
    await create_user_fixture("guess.me@example.com", "Guess Me")
    wrong = {"email": "guess.me@example.com", "password": "NotThePassword1!"}
    for i in range(5):
        res = await client.post(
            "/api/v1/auth/login",
            json=wrong,
            headers={**ORIGIN, "X-Forwarded-For": f"203.0.113.{i + 1}"},
        )
        assert res.status_code == 401
    # A sixth guess from yet another address is refused...
    res = await client.post(
        "/api/v1/auth/login",
        json=wrong,
        headers={**ORIGIN, "X-Forwarded-For": "203.0.113.99"},
    )
    assert res.status_code == 429
    assert "Retry-After" in res.headers
    # ...and so is the right password, until the wait is over.
    right = {"email": "guess.me@example.com", "password": "SecurePass123!"}
    res = await client.post(
        "/api/v1/auth/login", json=right, headers={**ORIGIN, "X-Forwarded-For": "203.0.113.100"}
    )
    assert res.status_code == 429
    # Other accounts are not affected.
    await create_user_fixture("bystander@example.com", "Bystander")
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": "bystander@example.com", "password": "SecurePass123!"},
        headers={**ORIGIN, "X-Forwarded-For": "203.0.113.101"},
    )
    assert res.status_code == 200


@pytest.mark.asyncio
async def test_wrong_passwords_cannot_lock_everyone_out_of_the_shared_demo_login(
    client: AsyncClient, create_user_fixture, monkeypatch
):
    await create_user_fixture("demo.parent@example.com", "Demo Parent")
    monkeypatch.setattr(settings, "APP_ENV", "demo")
    monkeypatch.setattr(settings, "DEMO_LOCKED_EMAILS", ["demo.parent@example.com"])
    wrong = {"email": "demo.parent@example.com", "password": "NotThePassword1!"}
    for i in range(6):
        res = await client.post(
            "/api/v1/auth/login",
            json=wrong,
            headers={**ORIGIN, "X-Forwarded-For": f"203.0.113.{i + 1}"},
        )
        assert res.status_code == 401
    right = {"email": "demo.parent@example.com", "password": "SecurePass123!"}
    res = await client.post(
        "/api/v1/auth/login", json=right, headers={**ORIGIN, "X-Forwarded-For": "203.0.113.50"}
    )
    assert res.status_code == 200

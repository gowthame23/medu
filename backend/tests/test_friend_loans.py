"""
Friend loans (LENT) and the two-option "mark paid" settlement.

Reference case: Rs 10,000 lent to Rahul on 2026-02-01, due 2026-03-01,
late fee Rs 100 per day. Paid back 2026-03-06 = 5 days late = Rs 500 fee.
"""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from httpx import AsyncClient

from app.core.dates import local_today
from app.services.liability import calculate_late_fee, days_late, settlement_mode


# Unit tests


def test_days_late():
    due = date(2026, 3, 1)
    assert days_late(due, date(2026, 2, 25)) == 0  # early
    assert days_late(due, date(2026, 3, 1)) == 0  # on the due date is on time
    assert days_late(due, date(2026, 3, 6)) == 5
    assert days_late(None, date(2026, 3, 6)) == 0  # no due date, never late


def test_late_fee_rules():
    assert calculate_late_fee("PER_DAY", Decimal("100.00"), 5) == Decimal("500.00")
    assert calculate_late_fee("PER_DAY", Decimal("100.00"), 0) == Decimal("0.00")
    # PER_MONTH counts started 30-day periods.
    assert calculate_late_fee("PER_MONTH", Decimal("250.00"), 1) == Decimal("250.00")
    assert calculate_late_fee("PER_MONTH", Decimal("250.00"), 30) == Decimal("250.00")
    assert calculate_late_fee("PER_MONTH", Decimal("250.00"), 31) == Decimal("500.00")
    assert calculate_late_fee("NONE", Decimal("0.00"), 40) == Decimal("0.00")


def test_settlement_mode():
    assert settlement_mode(Decimal("0.00"), Decimal("0.00")) == "ON_TIME"
    assert settlement_mode(Decimal("500.00"), Decimal("0.00")) == "CHARGED"
    assert settlement_mode(Decimal("500.00"), Decimal("500.00")) == "WAIVED_FULL"
    assert settlement_mode(Decimal("500.00"), Decimal("300.00")) == "WAIVED_PARTIAL"


# Helpers


async def _headers(create_user_fixture, email: str) -> dict:
    _, token = await create_user_fixture(email, email.split("@")[0])
    return {"Authorization": f"Bearer {token}"}


async def _lend(client: AsyncClient, headers: dict, **overrides) -> dict:
    body = {
        "loan_name": "Bike repair",
        "principal_amount": "10000.00",
        "direction": "LENT",
        "counterparty_name": "Rahul",
        "start_date": "2026-02-01",
        "due_date": "2026-03-01",
        "late_fee_type": "PER_DAY",
        "late_fee_amount": "100.00",
    }
    body.update(overrides)
    res = await client.post("/api/v1/loans", json=body, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()


async def _settle(client, headers, loan_id, paid_date="2026-03-06", **extra):
    return await client.post(
        f"/api/v1/loans/{loan_id}/settle",
        json={"paid_date": paid_date, **extra},
        headers=headers,
    )


# Creating loans


@pytest.mark.asyncio
async def test_create_lent_loan(client: AsyncClient, create_user_fixture):
    headers = await _headers(create_user_fixture, "lend_create@test.com")
    loan = await _lend(client, headers)
    assert loan["direction"] == "LENT"
    assert loan["counterparty_name"] == "Rahul"
    assert loan["due_date"] == "2026-03-01"
    assert loan["late_fee_type"] == "PER_DAY"
    assert loan["late_fee_amount"] == "100.00"
    assert Decimal(loan["interest_rate"]) == 0  # friend loans default to 0%
    assert loan["tenure_months"] == 1  # Feb 1 -> Mar 1
    assert loan["is_settled"] is False


@pytest.mark.asyncio
async def test_existing_borrowed_loans_unchanged(client: AsyncClient, create_user_fixture):
    headers = await _headers(create_user_fixture, "borrow_default@test.com")
    res = await client.post(
        "/api/v1/loans",
        json={
            "loan_name": "Home loan",
            "principal_amount": "100000.00",
            "interest_rate": "8.5",
            "tenure_months": 12,
        },
        headers=headers,
    )
    assert res.status_code == 201
    loan = res.json()
    assert loan["direction"] == "BORROWED"
    assert loan["late_fee_type"] == "NONE"
    assert loan["counterparty_name"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "body",
    [
        # LENT needs a person and a due date
        {"direction": "LENT", "due_date": "2026-03-01"},
        {"direction": "LENT", "counterparty_name": "Rahul"},
        {"direction": "LENT", "counterparty_name": "   ", "due_date": "2026-03-01"},
        # BORROWED needs rate and tenure
        {"direction": "BORROWED", "interest_rate": "8.5"},
        # late fee rules
        {"direction": "LENT", "counterparty_name": "R", "due_date": "2026-03-01",
         "late_fee_type": "NONE", "late_fee_amount": "50.00"},
        {"direction": "LENT", "counterparty_name": "R", "due_date": "2026-03-01",
         "late_fee_type": "PER_DAY", "late_fee_amount": "0.00"},
        {"direction": "BORROWED", "interest_rate": "8.5", "tenure_months": 12,
         "late_fee_type": "PER_DAY", "late_fee_amount": "50.00"},  # no due date
        {"direction": "LENT", "counterparty_name": "R", "start_date": "2026-03-05",
         "due_date": "2026-03-01"},  # due before start
        {"direction": "SOMETHING", "interest_rate": "8.5", "tenure_months": 12},
    ],
)
async def test_invalid_loans_refused(client: AsyncClient, create_user_fixture, body):
    headers = await _headers(create_user_fixture, "lend_invalid@test.com")
    res = await client.post(
        "/api/v1/loans",
        json={"loan_name": "x", "principal_amount": "1000.00", **body},
        headers=headers,
    )
    assert res.status_code == 422, res.text


# Settlement


@pytest.mark.asyncio
async def test_preview_shows_days_late_and_fee(client: AsyncClient, create_user_fixture):
    headers = await _headers(create_user_fixture, "lend_preview@test.com")
    loan = await _lend(client, headers)
    res = await client.get(
        f"/api/v1/loans/{loan['id']}/settlement-preview?paid_date=2026-03-06",
        headers=headers,
    )
    assert res.status_code == 200
    p = res.json()
    assert p["days_late"] == 5
    assert p["calculated_late_fee"] == "500.00"
    assert p["principal_due"] == "10000.00"


@pytest.mark.asyncio
async def test_option1_charge_late_fee(client: AsyncClient, create_user_fixture):
    headers = await _headers(create_user_fixture, "lend_charge@test.com")
    loan = await _lend(client, headers)
    res = await _settle(client, headers, loan["id"])
    assert res.status_code == 201, res.text
    s = res.json()
    assert s["settlement_mode"] == "CHARGED"
    assert s["calculated_late_fee"] == "500.00"
    assert s["waived_fee"] == "0.00"
    assert s["charged_late_fee"] == "500.00"
    assert s["total_collected"] == "10500.00"
    assert s["summary_text"] == (
        "Amount ₹10,000.00 + Late fee ₹500.00 (5 days late) = Paid ₹10,500.00"
    )

    # The loan is closed: nothing pending, marked settled.
    after = (await client.get(f"/api/v1/loans/{loan['id']}", headers=headers)).json()
    assert after["remaining_principal"] == "0.00"
    assert after["is_settled"] is True


@pytest.mark.asyncio
async def test_option2_waive_full_fee(client: AsyncClient, create_user_fixture):
    headers = await _headers(create_user_fixture, "lend_waive@test.com")
    loan = await _lend(client, headers)
    res = await _settle(
        client, headers, loan["id"], waived_fee="500.00", note="Friend grace - Rahul"
    )
    assert res.status_code == 201
    s = res.json()
    assert s["settlement_mode"] == "WAIVED_FULL"
    assert s["charged_late_fee"] == "0.00"
    assert s["total_collected"] == "10000.00"
    assert s["note"] == "Friend grace - Rahul"
    assert s["summary_text"] == (
        "Amount ₹10,000.00 + Late fee ₹500.00 (5 days late)"
        " - Reduced for you ₹500.00 = Paid ₹10,000.00"
    )

    loans = (await client.get("/api/v1/loans", headers=headers)).json()
    assert loans[0]["remaining_principal"] == "0.00"
    assert loans[0]["is_settled"] is True


@pytest.mark.asyncio
async def test_option2_reduce_fee(client: AsyncClient, create_user_fixture):
    headers = await _headers(create_user_fixture, "lend_reduce@test.com")
    loan = await _lend(client, headers)
    res = await _settle(client, headers, loan["id"], waived_fee="300.00")
    assert res.status_code == 201
    s = res.json()
    assert s["settlement_mode"] == "WAIVED_PARTIAL"
    assert s["waived_fee"] == "300.00"
    assert s["charged_late_fee"] == "200.00"
    assert s["total_collected"] == "10200.00"


@pytest.mark.asyncio
async def test_paid_on_time(client: AsyncClient, create_user_fixture):
    headers = await _headers(create_user_fixture, "lend_ontime@test.com")
    loan = await _lend(client, headers)
    res = await _settle(client, headers, loan["id"], paid_date="2026-03-01")
    assert res.status_code == 201
    s = res.json()
    assert s["settlement_mode"] == "ON_TIME"
    assert s["days_late"] == 0
    assert s["total_collected"] == "10000.00"
    assert "paid on time" in s["summary_text"]


@pytest.mark.asyncio
async def test_partial_repayment_then_settle(client: AsyncClient, create_user_fixture):
    # Rahul gave back 4,000 early; the settlement closes the remaining 6,000.
    headers = await _headers(create_user_fixture, "lend_partial@test.com")
    loan = await _lend(client, headers)
    res = await client.post(
        f"/api/v1/loans/{loan['id']}/payments",
        json={"payment_date": "2026-02-15", "principal_paid": "4000.00", "interest_paid": "0.00"},
        headers=headers,
    )
    assert res.status_code == 201
    s = (await _settle(client, headers, loan["id"], waived_fee="500.00")).json()
    assert s["principal_settled"] == "6000.00"
    assert s["total_collected"] == "6000.00"


@pytest.mark.asyncio
async def test_settlement_refusals(client: AsyncClient, create_user_fixture):
    headers = await _headers(create_user_fixture, "lend_refuse@test.com")
    loan = await _lend(client, headers)

    # Cannot waive more than the fee.
    res = await _settle(client, headers, loan["id"], waived_fee="600.00")
    assert res.status_code == 422
    assert "WAIVED_EXCEEDS_FEE" in res.text

    # No future dates, no dates before the loan started.
    # Tomorrow as the app sees it (Asia/Kolkata); the test machine may be on UTC.
    future = (local_today("Asia/Kolkata") + timedelta(days=1)).isoformat()
    assert (await _settle(client, headers, loan["id"], paid_date=future)).status_code == 422
    assert (await _settle(client, headers, loan["id"], paid_date="2026-01-15")).status_code == 422

    # Settle once; a second time is a conflict and changes nothing.
    assert (await _settle(client, headers, loan["id"])).status_code == 201
    again = await _settle(client, headers, loan["id"], waived_fee="500.00")
    assert again.status_code == 409
    assert "LOAN_ALREADY_SETTLED" in again.text

    # After settling, no more payments can be added.
    res = await client.post(
        f"/api/v1/loans/{loan['id']}/payments",
        json={"payment_date": "2026-03-10", "principal_paid": "1.00", "interest_paid": "0.00"},
        headers=headers,
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_get_settlement_returns_saved_details_and_enforces_owner(
    client: AsyncClient, create_user_fixture
):
    owner = await _headers(create_user_fixture, "lend_get_owner@test.com")
    other = await _headers(create_user_fixture, "lend_get_other@test.com")
    loan = await _lend(client, owner)

    # Not settled yet -> 404
    assert (await client.get(f"/api/v1/loans/{loan['id']}/settlement", headers=owner)).status_code == 404

    settled = await _settle(
        client, owner, loan["id"], waived_fee="300.00", note="Friend discount"
    )
    assert settled.status_code == 201
    expected = settled.json()

    fetched = await client.get(f"/api/v1/loans/{loan['id']}/settlement", headers=owner)
    assert fetched.status_code == 200
    data = fetched.json()
    assert data == expected
    assert data["calculated_late_fee"] == "500.00"
    assert data["waived_fee"] == "300.00"
    assert data["charged_late_fee"] == "200.00"
    assert data["total_collected"] == "10200.00"
    assert data["note"] == "Friend discount"
    assert "Reduced for you ₹300.00" in data["summary_text"]

    # Another user always gets 404
    assert (await client.get(f"/api/v1/loans/{loan['id']}/settlement", headers=other)).status_code == 404

    # Deleting the loan hides the settlement too -> 404
    assert (await client.delete(f"/api/v1/loans/{loan['id']}", headers=owner)).status_code == 204
    assert (await client.get(f"/api/v1/loans/{loan['id']}/settlement", headers=owner)).status_code == 404


@pytest.mark.asyncio
async def test_cannot_settle_someone_elses_loan(client: AsyncClient, create_user_fixture):
    owner = await _headers(create_user_fixture, "lend_owner@test.com")
    other = await _headers(create_user_fixture, "lend_other@test.com")
    loan = await _lend(client, owner)
    assert (await _settle(client, other, loan["id"])).status_code == 404
    assert (await client.get(f"/api/v1/loans/{loan['id']}/settlement", headers=other)).status_code == 404
    preview = await client.get(
        f"/api/v1/loans/{loan['id']}/settlement-preview?paid_date=2026-03-06",
        headers=other,
    )
    assert preview.status_code == 404

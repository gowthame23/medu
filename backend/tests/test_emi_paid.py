"""
"I paid this month's EMI": the server splits the EMI into interest and principal,
lowers the balance, and records at most one EMI per calendar month.
"""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from httpx import AsyncClient

from app.services.liability import calculate_monthly_emi, split_emi


def _month_back(d: date, months: int) -> date:
    """Same day-of-month (capped at 28) `months` calendar months earlier."""
    y, m = d.year, d.month - months
    while m <= 0:
        m += 12
        y -= 1
    return date(y, m, min(d.day, 28))


# Unit tests


def test_split_emi_first_month():
    emi = calculate_monthly_emi(Decimal("100000.00"), Decimal("12"), 12)  # 8884.88
    principal, interest = split_emi(Decimal("100000.00"), Decimal("12"), emi)
    assert interest == Decimal("1000.00")  # one month at 1%
    assert principal == emi - Decimal("1000.00")


def test_split_emi_last_month_only_repays_what_is_left():
    principal, interest = split_emi(Decimal("500.00"), Decimal("12"), Decimal("8884.88"))
    assert principal == Decimal("500.00")
    assert interest == Decimal("5.00")


def test_split_emi_zero_rate():
    principal, interest = split_emi(Decimal("1200.00"), Decimal("0"), Decimal("100.00"))
    assert (principal, interest) == (Decimal("100.00"), Decimal("0.00"))


# API tests


async def _borrowed(client, headers, principal="100000.00", rate="12", months=12, start=None):
    res = await client.post(
        "/api/v1/loans",
        json={
            "loan_name": "Car loan",
            "principal_amount": principal,
            "interest_rate": rate,
            "tenure_months": months,
            "start_date": (start or _month_back(date.today(), 3)).isoformat(),
        },
        headers=headers,
    )
    assert res.status_code == 201, res.text
    return res.json()


@pytest.mark.asyncio
async def test_emi_paid_lowers_balance_and_is_once_per_month(
    client: AsyncClient, create_user_fixture
):
    _, token = await create_user_fixture("emi_owner@test.com", "EMI Owner")
    h = {"Authorization": f"Bearer {token}"}
    loan = await _borrowed(client, h)
    today = date.today().isoformat()

    res = await client.post(f"/api/v1/loans/{loan['id']}/emi-paid", json={"payment_date": today}, headers=h)
    assert res.status_code == 201, res.text
    paid = res.json()
    assert Decimal(paid["interest_paid"]) == Decimal("1000.00")
    assert Decimal(paid["principal_paid"]) + Decimal(paid["interest_paid"]) == Decimal(loan["monthly_emi"])
    assert Decimal(paid["remaining_balance"]) == Decimal("100000.00") - Decimal(paid["principal_paid"])

    detail = (await client.get(f"/api/v1/loans/{loan['id']}", headers=h)).json()
    assert detail["remaining_principal"] == paid["remaining_balance"]
    assert detail["last_payment_date"] == today
    listed = (await client.get("/api/v1/loans", headers=h)).json()
    assert listed[0]["last_payment_date"] == today

    # A second tap in the same month is refused, and nothing changes.
    again = await client.post(f"/api/v1/loans/{loan['id']}/emi-paid", json={"payment_date": today}, headers=h)
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "EMI_ALREADY_RECORDED"
    detail2 = (await client.get(f"/api/v1/loans/{loan['id']}", headers=h)).json()
    assert detail2["remaining_principal"] == paid["remaining_balance"]

    # Catching up on last month is allowed, and its interest is on the lower balance.
    last_month = _month_back(date.today(), 1).isoformat()
    res2 = await client.post(f"/api/v1/loans/{loan['id']}/emi-paid", json={"payment_date": last_month}, headers=h)
    assert res2.status_code == 201
    assert Decimal(res2.json()["interest_paid"]) < Decimal("1000.00")


@pytest.mark.asyncio
async def test_last_emi_closes_the_balance(client: AsyncClient, create_user_fixture):
    _, token = await create_user_fixture("emi_last@test.com", "EMI Last")
    h = {"Authorization": f"Bearer {token}"}
    loan = await _borrowed(client, h, principal="1000.00", months=1)

    first = await client.post(
        f"/api/v1/loans/{loan['id']}/emi-paid",
        json={"payment_date": _month_back(date.today(), 1).isoformat()},
        headers=h,
    )
    assert first.status_code == 201
    assert first.json()["remaining_balance"] == "0.00"

    after = await client.post(
        f"/api/v1/loans/{loan['id']}/emi-paid", json={"payment_date": date.today().isoformat()}, headers=h
    )
    assert after.status_code == 409
    assert after.json()["error"]["code"] == "LOAN_PAID_OFF"


@pytest.mark.asyncio
async def test_emi_paid_refuses_bad_requests(client: AsyncClient, create_user_fixture):
    _, token = await create_user_fixture("emi_rules@test.com", "EMI Rules")
    _, other = await create_user_fixture("emi_other@test.com", "EMI Other")
    h = {"Authorization": f"Bearer {token}"}
    loan = await _borrowed(client, h)
    url = f"/api/v1/loans/{loan['id']}/emi-paid"

    future = (date.today() + timedelta(days=5)).isoformat()
    assert (await client.post(url, json={"payment_date": future}, headers=h)).status_code == 422
    before_start = (date.fromisoformat(loan["start_date"]) - timedelta(days=1)).isoformat()
    assert (await client.post(url, json={"payment_date": before_start}, headers=h)).status_code == 422

    # Someone else's loan: same 404 as a loan that does not exist.
    res = await client.post(
        url, json={"payment_date": date.today().isoformat()}, headers={"Authorization": f"Bearer {other}"}
    )
    assert res.status_code == 404

    lent = await client.post(
        "/api/v1/loans",
        json={
            "direction": "LENT",
            "loan_name": "Bike repair",
            "counterparty_name": "Kiran",
            "principal_amount": "5000.00",
            "start_date": _month_back(date.today(), 1).isoformat(),
            "due_date": (date.today() + timedelta(days=10)).isoformat(),
        },
        headers=h,
    )
    assert lent.status_code == 201
    res = await client.post(
        f"/api/v1/loans/{lent.json()['id']}/emi-paid", json={"payment_date": date.today().isoformat()}, headers=h
    )
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "NOT_AN_EMI_LOAN"

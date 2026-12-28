"""
Prepayment and EMI recalculation must use the months LEFT on a loan,
not the loan's full original tenure.

Reference loan: Rs 10,00,000 at 8.5% for 120 months, EMI 12,398.57.
After 12 EMIs, 108 months are left.
"""

from datetime import date
from decimal import Decimal

import pytest
from httpx import AsyncClient

from app.services.liability import (
    calculate_monthly_emi,
    generate_amortization_schedule,
    months_elapsed,
    months_to_payoff,
    remaining_months_keeping_end_date,
)

PRINCIPAL = Decimal("1000000.00")
RATE = Decimal("8.5")
TENURE = 120
EMI = Decimal("12398.57")


def _principal_paid_in_first(months: int, start: date) -> Decimal:
    schedule, _, _ = generate_amortization_schedule(PRINCIPAL, RATE, TENURE, start, EMI)
    return sum((row.principal_paid for row in schedule[:months]), Decimal("0.00"))


# Unit tests


def test_months_elapsed_counts_emis_due():
    start = date(2026, 1, 15)
    assert months_elapsed(start, date(2026, 1, 20)) == 0  # first EMI is due 2026-02-15
    assert months_elapsed(start, date(2026, 2, 14)) == 0
    assert months_elapsed(start, date(2026, 2, 15)) == 1
    assert months_elapsed(start, date(2027, 1, 15)) == 12
    assert months_elapsed(start, date(2025, 6, 1)) == 0  # loan not started yet
    # Day 31 start: EMIs fall on the 28th, same as the amortization schedule.
    assert months_elapsed(date(2026, 1, 31), date(2026, 2, 28)) == 1


def test_months_to_payoff_matches_schedule():
    months, interest = months_to_payoff(PRINCIPAL, RATE, EMI)
    _, _, schedule_interest = generate_amortization_schedule(
        PRINCIPAL, RATE, TENURE, date(2026, 1, 1), EMI
    )
    assert months == TENURE
    assert abs(interest - schedule_interest) <= Decimal("1.00")


def test_months_to_payoff_refuses_emi_below_interest():
    with pytest.raises(ValueError):
        months_to_payoff(PRINCIPAL, RATE, Decimal("100.00"))


def test_remaining_months_after_one_year():
    start = date(2026, 1, 1)
    balance = PRINCIPAL - _principal_paid_in_first(12, start)
    left = remaining_months_keeping_end_date(
        TENURE, start, EMI, RATE, balance, as_of=date(2027, 1, 1)
    )
    assert left == 108


def test_remaining_months_respects_earlier_reduce_tenure_prepayment():
    # An earlier REDUCE_TENURE prepayment of 3,00,000 moved the end date closer.
    # A later REDUCE_EMI must keep that closer end date, not stretch back to 108.
    start = date(2026, 1, 1)
    balance = PRINCIPAL - _principal_paid_in_first(12, start) - Decimal("300000.00")
    left = remaining_months_keeping_end_date(
        TENURE, start, EMI, RATE, balance, as_of=date(2027, 1, 1)
    )
    expected, _ = months_to_payoff(balance, RATE, EMI)
    assert left == expected
    assert left < 108


# API tests


async def _loan_one_year_in(client: AsyncClient, headers: dict, start: date) -> str:
    res = await client.post(
        "/api/v1/loans",
        json={
            "loan_name": "Test Loan",
            "principal_amount": str(PRINCIPAL),
            "interest_rate": str(RATE),
            "tenure_months": TENURE,
            "start_date": start.isoformat(),
        },
        headers=headers,
    )
    assert res.status_code == 201
    assert res.json()["monthly_emi"] == str(EMI)
    loan_id = res.json()["id"]

    # Record the principal of the first 12 EMIs as one payment.
    res = await client.post(
        f"/api/v1/loans/{loan_id}/payments",
        json={
            "payment_date": date(start.year + 1, start.month, 1).isoformat(),
            "principal_paid": str(_principal_paid_in_first(12, start)),
            "interest_paid": "0.00",
        },
        headers=headers,
    )
    assert res.status_code == 201
    return loan_id


async def _loan(client: AsyncClient, headers: dict, loan_id: str) -> dict:
    res = await client.get(f"/api/v1/loans/{loan_id}", headers=headers)
    assert res.status_code == 200
    return res.json()


@pytest.mark.asyncio
async def test_reduce_emi_prepayment_uses_months_left(
    client: AsyncClient, create_user_fixture
):
    _, token = await create_user_fixture("prepay_emi@test.com", "Prepay EMI")
    headers = {"Authorization": f"Bearer {token}"}
    start = date(2026, 1, 1)
    loan_id = await _loan_one_year_in(client, headers, start)

    res = await client.post(
        f"/api/v1/loans/{loan_id}/prepayments",
        json={
            "prepayment_date": "2027-01-01",
            "lump_sum_amount": "100000.00",
            "effect": "REDUCE_EMI",
        },
        headers=headers,
    )
    assert res.status_code == 201

    loan = await _loan(client, headers, loan_id)
    remaining = Decimal(loan["remaining_principal"])
    right = calculate_monthly_emi(remaining, RATE, 108)  # months left
    wrong = calculate_monthly_emi(remaining, RATE, 120)  # the old bug
    assert Decimal(loan["monthly_emi"]) == right
    assert right != wrong

    # The new EMI clears the balance in exactly the 108 months that were left.
    months, _ = months_to_payoff(remaining, RATE, right)
    assert months == 108


@pytest.mark.asyncio
async def test_rate_change_keeps_end_date(client: AsyncClient, create_user_fixture):
    _, token = await create_user_fixture("rate_change@test.com", "Rate Change")
    headers = {"Authorization": f"Bearer {token}"}
    today = date.today()
    start = date(today.year - 1, today.month, 1)  # exactly 12 EMIs due today
    loan_id = await _loan_one_year_in(client, headers, start)

    res = await client.patch(
        f"/api/v1/loans/{loan_id}", json={"interest_rate": "9.0"}, headers=headers
    )
    assert res.status_code == 200
    loan = res.json()
    remaining = Decimal(loan["remaining_principal"])
    assert Decimal(loan["monthly_emi"]) == calculate_monthly_emi(
        remaining, Decimal("9.0"), 108
    )


@pytest.mark.asyncio
async def test_tenure_shorter_than_elapsed_is_refused(
    client: AsyncClient, create_user_fixture
):
    _, token = await create_user_fixture("tenure_short@test.com", "Tenure Short")
    headers = {"Authorization": f"Bearer {token}"}
    today = date.today()
    start = date(today.year - 1, today.month, 1)
    loan_id = await _loan_one_year_in(client, headers, start)

    res = await client.patch(
        f"/api/v1/loans/{loan_id}", json={"tenure_months": 10}, headers=headers
    )
    assert res.status_code == 422
    assert "TENURE_ALREADY_ELAPSED" in res.text


@pytest.mark.asyncio
async def test_simulator_starts_from_todays_balance(
    client: AsyncClient, create_user_fixture
):
    _, token = await create_user_fixture("sim_today@test.com", "Sim Today")
    headers = {"Authorization": f"Bearer {token}"}
    loan_id = await _loan_one_year_in(client, headers, date(2026, 1, 1))

    res = await client.post(
        f"/api/v1/loans/{loan_id}/simulate-prepayment",
        json={
            "prepayment_amount": "100000.00",
            "prepayment_month": 1,
            "effect": "REDUCE_TENURE",
        },
        headers=headers,
    )
    assert res.status_code == 200
    sim = res.json()
    # Without the prepayment, 108 months are left (the old code said 120).
    assert sim["original_tenure_months"] == 108
    assert sim["new_tenure_months"] < 108
    assert sim["months_saved"] == 108 - sim["new_tenure_months"]
    assert Decimal(sim["interest_saved"]) > Decimal("0.00")
    assert sim["new_monthly_emi"] == str(EMI)

    # REDUCE_EMI: same 108 months, smaller EMI.
    res = await client.post(
        f"/api/v1/loans/{loan_id}/simulate-prepayment",
        json={
            "prepayment_amount": "100000.00",
            "prepayment_month": 1,
            "effect": "REDUCE_EMI",
        },
        headers=headers,
    )
    assert res.status_code == 200
    sim = res.json()
    assert sim["new_tenure_months"] == 108
    assert sim["months_saved"] == 0
    assert Decimal(sim["new_monthly_emi"]) < EMI
    assert Decimal(sim["interest_saved"]) > Decimal("0.00")


@pytest.mark.asyncio
async def test_simulator_refuses_month_beyond_loan(
    client: AsyncClient, create_user_fixture
):
    _, token = await create_user_fixture("sim_month@test.com", "Sim Month")
    headers = {"Authorization": f"Bearer {token}"}
    loan_id = await _loan_one_year_in(client, headers, date(2026, 1, 1))

    res = await client.post(
        f"/api/v1/loans/{loan_id}/simulate-prepayment",
        json={"prepayment_amount": "1000.00", "prepayment_month": 109},
        headers=headers,
    )
    assert res.status_code == 422
    assert "PREPAYMENT_MONTH_EXCEEDS_TENURE" in res.text

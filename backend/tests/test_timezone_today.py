"""Local-timezone 'today' checks at just after midnight in Asia/Kolkata."""

from datetime import datetime, timezone

import pytest
from httpx import AsyncClient

# 2027-01-10 19:00 UTC == 2027-01-11 00:30 Asia/Kolkata (UTC is Jan 10, India is Jan 11).
JUST_AFTER_MIDNIGHT_IST = datetime(2027, 1, 10, 19, 0, tzinfo=timezone.utc)


@pytest.mark.asyncio
async def test_bill_radar_uses_user_and_family_timezone_after_ist_midnight(
    client: AsyncClient, create_user_fixture, monkeypatch
):
    monkeypatch.setattr("app.core.dates.utc_now", lambda: JUST_AFTER_MIDNIGHT_IST)

    _, ist_tok = await create_user_fixture("radar_ist@test.com", "IST User")
    _, utc_tok = await create_user_fixture("radar_utc@test.com", "UTC User")
    ist_h = {"Authorization": f"Bearer {ist_tok}"}
    utc_h = {"Authorization": f"Bearer {utc_tok}"}

    assert (
        await client.patch("/api/v1/me", json={"timezone": "UTC"}, headers=utc_h)
    ).status_code == 200

    # Due 2027-01-18 is within 7 days of 2027-01-11 (IST), outside 7 days of 2027-01-10 (UTC).
    bill_body = {"title": "Water", "amount": "300.00", "due_date": "2027-01-18"}
    ist_bill = (await client.post("/api/v1/bills", json=bill_body, headers=ist_h)).json()
    await client.post("/api/v1/bills", json=bill_body, headers=utc_h)

    ist_radar = (
        await client.get("/api/v1/bills/radar?horizon_days=7", headers=ist_h)
    ).json()
    utc_radar = (
        await client.get("/api/v1/bills/radar?horizon_days=7", headers=utc_h)
    ).json()
    assert [b["id"] for b in ist_radar] == [ist_bill["id"]]
    assert utc_radar == []

    # Family radar uses the family's timezone, not the requester's personal timezone.
    ist_fam = (
        await client.post(
            "/api/v1/families",
            json={"group_name": "IST Home", "timezone": "Asia/Kolkata"},
            headers=utc_h,
        )
    ).json()
    utc_fam = (
        await client.post(
            "/api/v1/families",
            json={"group_name": "UTC Home", "timezone": "UTC"},
            headers=ist_h,
        )
    ).json()

    ist_fam_bill = (
        await client.post(
            f"/api/v1/families/{ist_fam['id']}/bills", json=bill_body, headers=utc_h
        )
    ).json()
    await client.post(
        f"/api/v1/families/{utc_fam['id']}/bills", json=bill_body, headers=ist_h
    )

    fam_radar_ist = (
        await client.get(
            f"/api/v1/families/{ist_fam['id']}/bills/radar?horizon_days=7",
            headers=utc_h,
        )
    ).json()
    fam_radar_utc = (
        await client.get(
            f"/api/v1/families/{utc_fam['id']}/bills/radar?horizon_days=7",
            headers=ist_h,
        )
    ).json()
    assert [b["id"] for b in fam_radar_ist] == [ist_fam_bill["id"]]
    assert fam_radar_utc == []


@pytest.mark.asyncio
async def test_loans_use_user_timezone_after_ist_midnight(
    client: AsyncClient, create_user_fixture, monkeypatch
):
    monkeypatch.setattr("app.core.dates.utc_now", lambda: JUST_AFTER_MIDNIGHT_IST)

    _, ist_tok = await create_user_fixture("loan_ist@test.com", "IST Loan")
    _, utc_tok = await create_user_fixture("loan_utc@test.com", "UTC Loan")
    ist_h = {"Authorization": f"Bearer {ist_tok}"}
    utc_h = {"Authorization": f"Bearer {utc_tok}"}

    assert (
        await client.patch("/api/v1/me", json={"timezone": "UTC"}, headers=utc_h)
    ).status_code == 200

    # Default start_date uses the user's local date.
    ist_emi = (
        await client.post(
            "/api/v1/loans",
            json={
                "loan_name": "Bank",
                "principal_amount": "10000.00",
                "interest_rate": "12",
                "tenure_months": 12,
            },
            headers=ist_h,
        )
    ).json()
    utc_emi = (
        await client.post(
            "/api/v1/loans",
            json={
                "loan_name": "Bank",
                "principal_amount": "10000.00",
                "interest_rate": "12",
                "tenure_months": 12,
            },
            headers=utc_h,
        )
    ).json()
    assert ist_emi["start_date"] == "2027-01-11"
    assert utc_emi["start_date"] == "2027-01-10"

    # Paying/settling on 2027-01-11 is valid in Asia/Kolkata but refused as future in UTC.
    lent_payload = {
        "direction": "LENT",
        "loan_name": "Book",
        "counterparty_name": "Asha",
        "principal_amount": "500.00",
        "start_date": "2027-01-01",
        "due_date": "2027-01-05",
    }
    ist_lent = (
        await client.post("/api/v1/loans", json=lent_payload, headers=ist_h)
    ).json()
    utc_lent = (
        await client.post("/api/v1/loans", json=lent_payload, headers=utc_h)
    ).json()

    settle_ist = await client.post(
        f"/api/v1/loans/{ist_lent['id']}/settle",
        json={"paid_date": "2027-01-11"},
        headers=ist_h,
    )
    settle_utc = await client.post(
        f"/api/v1/loans/{utc_lent['id']}/settle",
        json={"paid_date": "2027-01-11"},
        headers=utc_h,
    )
    assert settle_ist.status_code == 201
    assert settle_utc.status_code == 422
    assert settle_utc.json()["error"]["code"] == "PAID_DATE_IN_FUTURE"

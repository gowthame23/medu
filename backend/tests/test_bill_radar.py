import pytest
from datetime import date, timedelta
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_radar_shows_unpaid_bills_due_soon(client: AsyncClient, create_user_fixture):
    _, token = await create_user_fixture("radar_user@example.com", "Radar Tester")
    headers = {"Authorization": f"Bearer {token}"}

    tomorrow = date.today() + timedelta(days=1)
    bill_res = await client.post(
        "/api/v1/bills",
        json={
            "title": "Electricity Bill",
            "amount": "1250.00",
            "due_date": tomorrow.isoformat(),
            "consumer_number": "CA12345678",
            "category": "utility",
        },
        headers=headers,
    )
    assert bill_res.status_code == 201
    bill_id = bill_res.json()["id"]

    radar = await client.get("/api/v1/bills/radar?horizon_days=7", headers=headers)
    assert radar.status_code == 200
    assert [b["id"] for b in radar.json()] == [bill_id]
    assert radar.json()[0]["bill_status"] == "UNPAID"

    # Self-reported payment: paid, but not verified by the biller.
    mark = await client.post(f"/api/v1/bills/{bill_id}/mark-paid", headers=headers)
    assert mark.status_code == 200
    assert mark.json()["bill_status"] == "PAID_UNVERIFIED"
    assert mark.json()["is_paid"] is True

    # Paid bills leave the radar.
    radar_after = await client.get("/api/v1/bills/radar?horizon_days=7", headers=headers)
    assert radar_after.json() == []

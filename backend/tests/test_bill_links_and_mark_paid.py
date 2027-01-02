import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "bad_url",
    [
        "http://netflix.com/youraccount",
        "javascript:alert(1)",
        "data:text/html,<h1>x</h1>",
        "upi://pay?pa=test@upi",
        "https://localhost/pay",
        "https://intranet",
        "https://user:pass@netflix.com/account",
        "https://user@netflix.com/account",
        "https://netflix..com/account",
        "https://" + ("a" * 495) + ".com",
    ],
)
async def test_rejects_unsafe_or_invalid_website_url(
    client: AsyncClient, create_user_fixture, bad_url: str
):
    _, token = await create_user_fixture("urlcheck@example.com", "URL User")
    headers = {"Authorization": f"Bearer {token}"}

    res = await client.post(
        "/api/v1/bills",
        json={
            "title": "Bad Link Bill",
            "amount": "649.00",
            "due_date": "2027-01-10",
            "website_url": bad_url,
        },
        headers=headers,
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_bill_link_amount_varies_update_and_copy_to_next_bill(
    client: AsyncClient, create_user_fixture
):
    _, token = await create_user_fixture("netflix@example.com", "Netflix User")
    headers = {"Authorization": f"Bearer {token}"}

    # Create with valid https link, amount_varies=True, and monthly recurrence
    create_res = await client.post(
        "/api/v1/bills",
        json={
            "title": "Electricity",
            "amount": "2000.00",
            "due_date": "2027-01-15",
            "website_url": "HTTPS://BESCOM.KARNATAKA.GOV.IN/pay",
            "amount_varies": True,
            "recurrence_interval": "MONTHLY",
        },
        headers=headers,
    )
    assert create_res.status_code == 201
    bill = create_res.json()
    assert bill["website_url"] == "https://BESCOM.KARNATAKA.GOV.IN/pay"
    assert bill["amount_varies"] is True

    # Edit via PATCH preserves or updates fields and allows clearing website_url
    patch_res = await client.patch(
        f"/api/v1/bills/{bill['id']}",
        json={"website_url": "https://www.netflix.com/youraccount", "amount_varies": False},
        headers=headers,
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["website_url"] == "https://www.netflix.com/youraccount"
    assert patch_res.json()["amount_varies"] is False

    # Mark paid with updated amount (649.00) and YEARLY coverage
    mark_res = await client.post(
        f"/api/v1/bills/{bill['id']}/mark-paid",
        json={"amount": "649.00", "covers": "YEARLY"},
        headers=headers,
    )
    assert mark_res.status_code == 200
    paid_bill = mark_res.json()
    assert paid_bill["is_paid"] is True
    assert paid_bill["amount"] == "649.00"

    # Next year's bill exists, reused the new amount and copied website_url + amount_varies
    all_bills = (await client.get("/api/v1/bills", headers=headers)).json()
    next_bills = [b for b in all_bills if b["id"] != bill["id"]]
    assert len(next_bills) == 1
    nxt = next_bills[0]
    assert nxt["amount"] == "649.00"
    assert nxt["due_date"] == "2028-01-15"
    assert nxt["recurrence_interval"] == "YEARLY"
    assert nxt["website_url"] == "https://www.netflix.com/youraccount"
    assert nxt["amount_varies"] is False


@pytest.mark.asyncio
async def test_quarterly_calendar_months_and_month_end_anchor(
    client: AsyncClient, create_user_fixture
):
    _, token = await create_user_fixture("quarter@example.com", "Quarter User")
    headers = {"Authorization": f"Bearer {token}"}

    # Jan 31 -> 3 calendar months = Apr 30 (NOT +91 days = May 2)
    b1 = (
        await client.post(
            "/api/v1/bills",
            json={
                "title": "Water Quarter",
                "amount": "900.00",
                "due_date": "2027-01-31",
                "recurrence_interval": "QUARTERLY",
            },
            headers=headers,
        )
    ).json()
    assert (
        await client.post(
            f"/api/v1/bills/{b1['id']}/mark-paid",
            json={"covers": "QUARTERLY"},
            headers=headers,
        )
    ).status_code == 200

    bills_after_1 = (await client.get("/api/v1/bills", headers=headers)).json()
    apr_bill = next(b for b in bills_after_1 if b["id"] != b1["id"])
    assert apr_bill["due_date"] == "2027-04-30"

    # Second quarter preserves original anchor day 31 -> Jul 31
    assert (
        await client.post(
            f"/api/v1/bills/{apr_bill['id']}/mark-paid",
            json={"covers": "QUARTERLY"},
            headers=headers,
        )
    ).status_code == 200
    bills_after_2 = (await client.get("/api/v1/bills", headers=headers)).json()
    jul_bill = next(b for b in bills_after_2 if b["id"] not in (b1["id"], apr_bill["id"]))
    assert jul_bill["due_date"] == "2027-07-31"


@pytest.mark.asyncio
async def test_custom_next_due_date_once_duplicate_and_privacy_isolation(
    client: AsyncClient, create_user_fixture
):
    p1_user, p1_tok = await create_user_fixture("p1step1@example.com", "Person 1")
    _, p2_tok = await create_user_fixture("p2step1@example.com", "Person 2")
    p1 = {"Authorization": f"Bearer {p1_tok}"}
    p2 = {"Authorization": f"Bearer {p2_tok}"}

    # Person 1 creates a private bill
    priv = (
        await client.post(
            "/api/v1/bills",
            json={
                "title": "Private Gym",
                "amount": "1500.00",
                "due_date": "2027-02-10",
                "recurrence_interval": "MONTHLY",
            },
            headers=p1,
        )
    ).json()

    # Person 2 gets 404 on Person 1's private bill
    assert (
        await client.post(f"/api/v1/bills/{priv['id']}/mark-paid", headers=p2)
    ).status_code == 404

    # Custom next_due_date on or before old due_date rejected
    bad_date = await client.post(
        f"/api/v1/bills/{priv['id']}/mark-paid",
        json={"covers": "MONTHLY", "next_due_date": "2027-02-10"},
        headers=p1,
    )
    assert bad_date.status_code == 422

    # ONCE creates no next bill
    ok_once = await client.post(
        f"/api/v1/bills/{priv['id']}/mark-paid",
        json={"covers": "ONCE"},
        headers=p1,
    )
    assert ok_once.status_code == 200
    assert len((await client.get("/api/v1/bills", headers=p1)).json()) == 1

    # Second mark-paid on same bill is refused (409)
    dup = await client.post(
        f"/api/v1/bills/{priv['id']}/mark-paid",
        json={"covers": "ONCE"},
        headers=p1,
    )
    assert dup.status_code == 409

    # Family checks: member marks own payment, cannot mark under another member's name
    fam = (
        await client.post(
            "/api/v1/families",
            json={"group_name": "Step1 Family"},
            headers=p1,
        )
    ).json()
    inv = (
        await client.post(
            f"/api/v1/families/{fam['id']}/invitations",
            json={"email": "p2step1@example.com"},
            headers=p1,
        )
    ).json()
    await client.post(
        "/api/v1/invitations/accept", json={"token": inv["invite_token"]}, headers=p2
    )

    fbill = (
        await client.post(
            f"/api/v1/families/{fam['id']}/bills",
            json={
                "title": "Home Wi-Fi",
                "amount": "799.00",
                "due_date": "2027-02-05",
                "website_url": "https://www.jio.com/selfcare/recharge/fiber/",
                "amount_varies": False,
                "recurrence_interval": "MONTHLY",
            },
            headers=p1,
        )
    ).json()

    # Person 2 cannot record payment under Person 1's user_id
    spoof = await client.post(
        f"/api/v1/families/{fam['id']}/bills/{fbill['id']}/mark-paid",
        json={"paid_by_user_id": str(p1_user.id), "covers": "MONTHLY"},
        headers=p2,
    )
    assert spoof.status_code == 403

    # Person 2 marks their own payment with updated amount and custom next_due_date
    own_ok = await client.post(
        f"/api/v1/families/{fam['id']}/bills/{fbill['id']}/mark-paid",
        json={"amount": "849.00", "covers": "MONTHLY", "next_due_date": "2027-03-08"},
        headers=p2,
    )
    assert own_ok.status_code == 200
    assert own_ok.json()["paid_by_display_name"] == "Person 2 (Self-Reported)"
    assert own_ok.json()["amount"] == "849.00"

    fbills = (await client.get(f"/api/v1/families/{fam['id']}/bills", headers=p1)).json()
    next_fbill = next(b for b in fbills if b["id"] != fbill["id"])
    assert next_fbill["due_date"] == "2027-03-08"
    assert next_fbill["amount"] == "849.00"
    assert next_fbill["website_url"] == "https://www.jio.com/selfcare/recharge/fiber/"


@pytest.mark.asyncio
async def test_editing_the_due_date_moves_the_repeat_day(client: AsyncClient, create_user_fixture):
    _, token = await create_user_fixture("edit-day@example.com", "Editor")
    headers = {"Authorization": f"Bearer {token}"}
    body = {"title": "Rent", "amount": "100.00", "due_date": "2027-01-05", "recurrence_interval": "MONTHLY"}
    bill = (await client.post("/api/v1/bills", json=body, headers=headers)).json()
    res = await client.patch(f"/api/v1/bills/{bill['id']}", json={"due_date": "2027-01-20"}, headers=headers)
    assert res.status_code == 200
    assert (await client.post(f"/api/v1/bills/{bill['id']}/mark-paid", headers=headers)).status_code == 200
    bills = (await client.get("/api/v1/bills", headers=headers)).json()
    assert [b["due_date"] for b in bills if not b["is_paid"]] == ["2027-02-20"]


@pytest.mark.asyncio
async def test_optional_payment_date_and_time(client: AsyncClient, create_user_fixture):
    _, token = await create_user_fixture("paid-when@example.com", "Payer")
    headers = {"Authorization": f"Bearer {token}"}

    async def add(title):
        body = {"title": title, "amount": "10.00", "due_date": "2027-01-15"}
        return (await client.post("/api/v1/bills", json=body, headers=headers)).json()["id"]

    timed = await add("Timed")
    res = await client.post(f"/api/v1/bills/{timed}/mark-paid", json={"paid_on": "2026-12-30", "paid_time": "10:32"}, headers=headers)
    assert res.status_code == 200
    assert res.json()["paid_time"] == "10:32"
    assert res.json()["paid_at"].startswith("2026-12-30T05:02")  # 10:32 India time in UTC

    plain = await add("Offline")
    res = await client.post(f"/api/v1/bills/{plain}/mark-paid", headers=headers)
    assert res.status_code == 200 and res.json()["paid_time"] is None

    later = await add("Future")
    for bad in ({"paid_on": "2099-01-01"}, {"paid_time": "25:00"}):
        assert (await client.post(f"/api/v1/bills/{later}/mark-paid", json=bad, headers=headers)).status_code == 422

"""Only members of a family can see its bills, and an outsider cannot tell
whether a family exists."""

import uuid

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_non_member_cannot_read_family_bills(client: AsyncClient, create_user_fixture):
    _, token_a = await create_user_fixture("family_a_owner@test.com", "Family A Owner")
    _, token_b = await create_user_fixture("outsider_b@test.com", "Outsider B")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    fam = await client.post(
        "/api/v1/families",
        json={"group_name": "Family A", "timezone": "UTC"},
        headers=headers_a,
    )
    assert fam.status_code == 201
    family_id = fam.json()["id"]

    assert (await client.get(f"/api/v1/families/{family_id}/bills", headers=headers_a)).status_code == 200
    for path in ("bills", "bills/radar", "payments", "members"):
        res = await client.get(f"/api/v1/families/{family_id}/{path}", headers=headers_b)
        assert res.status_code == 404, path

    create_res = await client.post(
        f"/api/v1/families/{family_id}/bills",
        json={"title": "Outsider Bill", "amount": "100.00", "due_date": "2027-01-15"},
        headers=headers_b,
    )
    assert create_res.status_code == 404


@pytest.mark.asyncio
async def test_unknown_family_gives_same_404(client: AsyncClient, create_user_fixture):
    _, token = await create_user_fixture("prober@test.com", "Probe User")
    headers = {"Authorization": f"Bearer {token}"}
    res = await client.get(f"/api/v1/families/{uuid.uuid4()}/bills", headers=headers)
    assert res.status_code == 404

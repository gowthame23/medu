"""Step 3 tests: payment proof_reference saving, image upload validation, privacy, demo block."""

import pytest
from httpx import AsyncClient

from app.core.config import settings

TINY_PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
TINY_JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"


@pytest.mark.asyncio
async def test_mark_paid_saves_and_returns_proof_reference(
    client: AsyncClient, create_user_fixture
):
    _, token = await create_user_fixture("proof_owner@example.com", "Proof Owner")
    headers = {"Authorization": f"Bearer {token}"}

    # Personal bill stores stripped proof_reference on PaymentTransaction.
    bill = (
        await client.post(
            "/api/v1/bills",
            json={"title": "Fiber", "amount": "999.00", "due_date": "2027-01-10"},
            headers=headers,
        )
    ).json()

    marked = await client.post(
        f"/api/v1/bills/{bill['id']}/mark-paid",
        json={"proof_reference": "  UTR77201938475  "},
        headers=headers,
    )
    assert marked.status_code == 200
    assert marked.json()["proof_reference"] == "UTR77201938475"

    listed = (await client.get("/api/v1/bills", headers=headers)).json()
    assert listed[0]["proof_reference"] == "UTR77201938475"

    # Family bill stores and returns proof_reference in bill list and payment history.
    group = (
        await client.post(
            "/api/v1/families", json={"group_name": "Proof Home"}, headers=headers
        )
    ).json()
    gid = group["id"]
    fbill = (
        await client.post(
            f"/api/v1/families/{gid}/bills",
            json={"title": "Power", "amount": "1500.00", "due_date": "2027-01-12"},
            headers=headers,
        )
    ).json()

    fmarked = await client.post(
        f"/api/v1/families/{gid}/bills/{fbill['id']}/mark-paid",
        json={"proof_reference": "BBPS9876543210"},
        headers=headers,
    )
    assert fmarked.status_code == 200
    assert fmarked.json()["proof_reference"] == "BBPS9876543210"

    history = (
        await client.get(f"/api/v1/families/{gid}/payments", headers=headers)
    ).json()
    assert history[0]["proof_reference"] == "BBPS9876543210"

    # Too-long proof reference is rejected cleanly (422).
    bill2 = (
        await client.post(
            "/api/v1/bills",
            json={"title": "Gas", "amount": "800.00", "due_date": "2027-01-15"},
            headers=headers,
        )
    ).json()
    too_long = await client.post(
        f"/api/v1/bills/{bill2['id']}/mark-paid",
        json={"proof_reference": "X" * 101},
        headers=headers,
    )
    assert too_long.status_code == 422


@pytest.mark.asyncio
async def test_bill_proof_image_upload_magic_bytes_size_privacy_and_demo_block(
    client: AsyncClient, create_user_fixture, monkeypatch
):
    _, owner_token = await create_user_fixture("img_owner@example.com", "Image Owner")
    _, outsider_token = await create_user_fixture("img_outsider@example.com", "Outsider")
    _, demo_token = await create_user_fixture("demo.parent@example.com", "Demo Parent")

    as_owner = {"Authorization": f"Bearer {owner_token}"}
    as_outsider = {"Authorization": f"Bearer {outsider_token}"}

    # Personal bill upload + retrieval (PNG and JPEG)
    bill = (
        await client.post(
            "/api/v1/bills",
            json={"title": "Broadband", "amount": "799.00", "due_date": "2027-01-10"},
            headers=as_owner,
        )
    ).json()
    assert bill["has_proof"] is False

    # Spoofed extension/content-type with non-image bytes -> 422
    bad = await client.post(
        f"/api/v1/bills/{bill['id']}/proof",
        files={"file": ("fake.png", b"<svg>alert(1)</svg>", "image/png")},
        headers=as_owner,
    )
    assert bad.status_code == 422

    # Oversized > 1 MB -> 422
    oversized = TINY_PNG + (b"0" * 1_048_600)
    big = await client.post(
        f"/api/v1/bills/{bill['id']}/proof",
        files={"file": ("huge.png", oversized, "image/png")},
        headers=as_owner,
    )
    assert big.status_code == 422

    # Valid PNG stored and returned with nosniff header
    up_png = await client.post(
        f"/api/v1/bills/{bill['id']}/proof",
        files={"file": ("receipt.png", TINY_PNG, "image/png")},
        headers=as_owner,
    )
    assert up_png.status_code == 200
    assert up_png.json()["content_type"] == "image/png"
    assert up_png.json()["file_size"] == len(TINY_PNG)

    fetched = await client.get(f"/api/v1/bills/{bill['id']}/proof", headers=as_owner)
    assert fetched.status_code == 200
    assert fetched.headers["content-type"] == "image/png"
    assert fetched.headers["x-content-type-options"] == "nosniff"
    assert fetched.content == TINY_PNG

    listed = (await client.get("/api/v1/bills", headers=as_owner)).json()
    assert listed[0]["has_proof"] is True

    # Replacing with valid JPEG updates bytes/type
    up_jpg = await client.post(
        f"/api/v1/bills/{bill['id']}/proof",
        files={"file": ("receipt.jpg", TINY_JPEG, "application/octet-stream")},
        headers=as_owner,
    )
    assert up_jpg.status_code == 200
    assert up_jpg.json()["content_type"] == "image/jpeg"
    fetched_jpg = await client.get(f"/api/v1/bills/{bill['id']}/proof", headers=as_owner)
    assert fetched_jpg.content == TINY_JPEG

    # Outsider gets 404 on upload and download
    assert (
        await client.get(f"/api/v1/bills/{bill['id']}/proof", headers=as_outsider)
    ).status_code == 404
    assert (
        await client.post(
            f"/api/v1/bills/{bill['id']}/proof",
            files={"file": ("receipt.png", TINY_PNG, "image/png")},
            headers=as_outsider,
        )
    ).status_code == 404

    # Family bill proof + demo login upload block in APP_ENV="demo"
    monkeypatch.setattr(settings, "APP_ENV", "demo")
    monkeypatch.setattr(settings, "DEMO_LOCKED_EMAILS", ["demo.parent@example.com"])
    demo_headers = {
        "Origin": settings.CORS_ORIGINS[0],
        "Authorization": f"Bearer {demo_token}",
    }
    me = (await client.get("/api/v1/me", headers=demo_headers)).json()
    assert me["is_demo_account"] is True

    demo_group = (
        await client.post(
            "/api/v1/families",
            json={"group_name": "Demo Proof Home"},
            headers=demo_headers,
        )
    ).json()
    demo_bill = (
        await client.post(
            f"/api/v1/families/{demo_group['id']}/bills",
            json={"title": "Demo Water", "amount": "500.00", "due_date": "2027-01-12"},
            headers=demo_headers,
        )
    ).json()

    blocked = await client.post(
        f"/api/v1/families/{demo_group['id']}/bills/{demo_bill['id']}/proof",
        files={"file": ("receipt.png", TINY_PNG, "image/png")},
        headers=demo_headers,
    )
    assert blocked.status_code == 403

    # Outsider still gets 404 on family bill proof
    assert (
        await client.get(
            f"/api/v1/families/{demo_group['id']}/bills/{demo_bill['id']}/proof",
            headers=as_outsider,
        )
    ).status_code == 404


@pytest.mark.asyncio
async def test_delete_bill_proof_permissions_and_demo_block(
    client: AsyncClient, create_user_fixture, monkeypatch
):
    _, owner_token = await create_user_fixture("del_owner@example.com", "Del Owner")
    _, member_token = await create_user_fixture("del_member@example.com", "Del Member")
    _, outsider_token = await create_user_fixture("del_outsider@example.com", "Del Outsider")
    _, demo_token = await create_user_fixture("demo.parent@example.com", "Demo Parent")

    as_owner = {"Authorization": f"Bearer {owner_token}"}
    as_member = {"Authorization": f"Bearer {member_token}"}
    as_outsider = {"Authorization": f"Bearer {outsider_token}"}

    # Personal proof delete resets has_proof and blocks outsiders (404).
    bill = (
        await client.post(
            "/api/v1/bills",
            json={"title": "Mobile", "amount": "399.00", "due_date": "2027-01-10"},
            headers=as_owner,
        )
    ).json()
    assert (
        await client.post(
            f"/api/v1/bills/{bill['id']}/proof",
            files={"file": ("receipt.png", TINY_PNG, "image/png")},
            headers=as_owner,
        )
    ).status_code == 200
    assert (
        await client.delete(f"/api/v1/bills/{bill['id']}/proof", headers=as_outsider)
    ).status_code == 404
    assert (
        await client.delete(f"/api/v1/bills/{bill['id']}/proof", headers=as_owner)
    ).status_code == 204
    assert (
        await client.get(f"/api/v1/bills/{bill['id']}/proof", headers=as_owner)
    ).status_code == 404
    assert (await client.get("/api/v1/bills", headers=as_owner)).json()[0]["has_proof"] is False

    # Family proof delete works for members and is blocked for demo logins in demo mode.
    group = (
        await client.post(
            "/api/v1/families", json={"group_name": "Del Home"}, headers=as_owner
        )
    ).json()
    gid = group["id"]
    inv = (
        await client.post(
            f"/api/v1/families/{gid}/invitations",
            json={"email": "del_member@example.com"},
            headers=as_owner,
        )
    ).json()
    await client.post(
        "/api/v1/invitations/accept", json={"token": inv["invite_token"]}, headers=as_member
    )
    fbill = (
        await client.post(
            f"/api/v1/families/{gid}/bills",
            json={"title": "Water", "amount": "500.00", "due_date": "2027-01-11"},
            headers=as_owner,
        )
    ).json()
    assert (
        await client.post(
            f"/api/v1/families/{gid}/bills/{fbill['id']}/proof",
            files={"file": ("receipt.jpg", TINY_JPEG, "image/jpeg")},
            headers=as_member,
        )
    ).status_code == 200
    assert (
        await client.delete(
            f"/api/v1/families/{gid}/bills/{fbill['id']}/proof", headers=as_outsider
        )
    ).status_code == 404
    assert (
        await client.delete(
            f"/api/v1/families/{gid}/bills/{fbill['id']}/proof", headers=as_member
        )
    ).status_code == 204

    monkeypatch.setattr(settings, "APP_ENV", "demo")
    monkeypatch.setattr(settings, "DEMO_LOCKED_EMAILS", ["demo.parent@example.com"])
    demo_headers = {
        "Origin": settings.CORS_ORIGINS[0],
        "Authorization": f"Bearer {demo_token}",
    }
    demo_bill = (
        await client.post(
            "/api/v1/bills",
            json={"title": "Demo Rent", "amount": "12000.00", "due_date": "2027-01-12"},
            headers=demo_headers,
        )
    ).json()
    assert (
        await client.delete(
            f"/api/v1/bills/{demo_bill['id']}/proof", headers=demo_headers
        )
    ).status_code == 403


"""Step 2 tests: member roles, invitation cancellation, outsider 404s, and demo safety."""

import uuid

import pytest
from httpx import AsyncClient

from app.core.config import settings


@pytest.mark.asyncio
async def test_member_permissions_and_invitation_cancellation(
    client: AsyncClient, create_user_fixture
):
    admin_user, admin_token = await create_user_fixture(
        "admin_step2@example.com", "Admin User"
    )
    member_user, member_token = await create_user_fixture(
        "member_step2@example.com", "Member User"
    )
    guest_user, guest_token = await create_user_fixture(
        "guest_step2@example.com", "Guest User"
    )
    outsider_user, outsider_token = await create_user_fixture(
        "outsider_step2@example.com", "Outsider User"
    )

    as_admin = {"Authorization": f"Bearer {admin_token}"}
    as_member = {"Authorization": f"Bearer {member_token}"}
    as_guest = {"Authorization": f"Bearer {guest_token}"}
    as_outsider = {"Authorization": f"Bearer {outsider_token}"}

    group = (
        await client.post(
            "/api/v1/families",
            json={"group_name": "House 2", "timezone": "Asia/Kolkata"},
            headers=as_admin,
        )
    ).json()
    gid = group["id"]

    # Admin invites member + guest.
    inv_member = (
        await client.post(
            f"/api/v1/families/{gid}/invitations",
            json={"email": "member_step2@example.com"},
            headers=as_admin,
        )
    ).json()
    await client.post(
        "/api/v1/invitations/accept",
        json={"token": inv_member["invite_token"]},
        headers=as_member,
    )

    inv_pending = (
        await client.post(
            f"/api/v1/families/{gid}/invitations",
            json={"email": "guest_step2@example.com"},
            headers=as_admin,
        )
    ).json()

    # Non-admin member gets 403 on all admin-only member/invitation endpoints.
    assert (
        await client.post(
            f"/api/v1/families/{gid}/invitations",
            json={"email": "anyone@example.com"},
            headers=as_member,
        )
    ).status_code == 403
    assert (
        await client.get(f"/api/v1/families/{gid}/invitations", headers=as_member)
    ).status_code == 403
    assert (
        await client.delete(
            f"/api/v1/families/{gid}/invitations/{inv_pending['id']}",
            headers=as_member,
        )
    ).status_code == 403
    assert (
        await client.patch(
            f"/api/v1/families/{gid}/members/{admin_user.id}",
            json={"role": "MEMBER"},
            headers=as_member,
        )
    ).status_code == 403
    assert (
        await client.delete(
            f"/api/v1/families/{gid}/members/{admin_user.id}",
            headers=as_member,
        )
    ).status_code == 403

    # Outsider gets 404 everywhere.
    for method, path, body in (
        ("get", f"/api/v1/families/{gid}/invitations", None),
        ("post", f"/api/v1/families/{gid}/invitations", {"email": "x@example.com"}),
        ("delete", f"/api/v1/families/{gid}/invitations/{inv_pending['id']}", None),
        ("patch", f"/api/v1/families/{gid}/members/{member_user.id}", {"role": "ADMIN"}),
        ("delete", f"/api/v1/families/{gid}/members/{member_user.id}", None),
        ("post", f"/api/v1/families/{gid}/leave", None),
    ):
        kwargs = {"headers": as_outsider}
        if body is not None:
            kwargs["json"] = body
        res = await getattr(client, method)(path, **kwargs)
        assert res.status_code == 404, (method, path)

    # Admin lists pending invites and cancels guest's invite.
    listed = (
        await client.get(f"/api/v1/families/{gid}/invitations", headers=as_admin)
    ).json()
    assert any(i["id"] == inv_pending["id"] and i["status"] == "PENDING" for i in listed)

    cancel_res = await client.delete(
        f"/api/v1/families/{gid}/invitations/{inv_pending['id']}", headers=as_admin
    )
    assert cancel_res.status_code == 204
    # Cancelling again or unknown id gives 404.
    assert (
        await client.delete(
            f"/api/v1/families/{gid}/invitations/{inv_pending['id']}",
            headers=as_admin,
        )
    ).status_code == 404
    assert (
        await client.delete(
            f"/api/v1/families/{gid}/invitations/{uuid.uuid4()}", headers=as_admin
        )
    ).status_code == 404
    # Revoked token cannot be accepted by guest.
    assert (
        await client.post(
            "/api/v1/invitations/accept",
            json={"token": inv_pending["invite_token"]},
            headers=as_guest,
        )
    ).status_code == 409

    # Role promote / demote + member leave works for normal users.
    promoted = await client.patch(
        f"/api/v1/families/{gid}/members/{member_user.id}",
        json={"role": "ADMIN"},
        headers=as_admin,
    )
    assert promoted.status_code == 200
    assert promoted.json()["role"] == "ADMIN"

    demoted = await client.patch(
        f"/api/v1/families/{gid}/members/{member_user.id}",
        json={"role": "MEMBER"},
        headers=as_admin,
    )
    assert demoted.status_code == 200
    assert demoted.json()["role"] == "MEMBER"

    # Member count on GET /families reflects all members before and after leave.
    groups_before = (await client.get("/api/v1/families", headers=as_admin)).json()
    assert groups_before[0]["member_count"] == 2

    # Member leaves family cleanly.
    assert (
        await client.post(f"/api/v1/families/{gid}/leave", headers=as_member)
    ).status_code == 204
    remaining = (
        await client.get(f"/api/v1/families/{gid}/members", headers=as_admin)
    ).json()
    assert [m["user_id"] for m in remaining] == [str(admin_user.id)]
    groups_after = (await client.get("/api/v1/families", headers=as_admin)).json()
    assert groups_after[0]["member_count"] == 1


@pytest.mark.asyncio
async def test_demo_logins_cannot_be_removed_leave_or_change_role(
    client: AsyncClient, create_user_fixture, monkeypatch
):
    parent_user, parent_token = await create_user_fixture(
        "demo.parent@example.com", "Person 1"
    )
    partner_user, partner_token = await create_user_fixture(
        "demo.partner@example.com", "Person 2"
    )
    family_user, family_token = await create_user_fixture(
        "demo.family@example.com", "Family"
    )
    visitor_user, visitor_token = await create_user_fixture(
        "visitor.joined@example.com", "Visitor"
    )

    monkeypatch.setattr(settings, "APP_ENV", "demo")
    monkeypatch.setattr(
        settings,
        "DEMO_LOCKED_EMAILS",
        ["demo.parent@example.com", "demo.partner@example.com", "demo.family@example.com"],
    )
    origin = {"Origin": settings.CORS_ORIGINS[0]}
    as_parent = {**origin, "Authorization": f"Bearer {parent_token}"}
    as_partner = {**origin, "Authorization": f"Bearer {partner_token}"}
    as_family = {**origin, "Authorization": f"Bearer {family_token}"}
    as_visitor = {**origin, "Authorization": f"Bearer {visitor_token}"}

    group = (
        await client.post(
            "/api/v1/families",
            json={"group_name": "Demo Family", "timezone": "Asia/Kolkata"},
            headers=as_parent,
        )
    ).json()
    gid = group["id"]

    for email, headers in (
        ("demo.partner@example.com", as_partner),
        ("demo.family@example.com", as_family),
        ("visitor.joined@example.com", as_visitor),
    ):
        inv = (
            await client.post(
                f"/api/v1/families/{gid}/invitations",
                json={"email": email},
                headers=as_parent,
            )
        ).json()
        assert (
            await client.post(
                "/api/v1/invitations/accept",
                json={"token": inv["invite_token"]},
                headers=headers,
            )
        ).status_code == 200

    members = (
        await client.get(f"/api/v1/families/{gid}/members", headers=as_parent)
    ).json()
    assert all(
        m["is_demo_account"] is (m["email"] != "visitor.joined@example.com")
        for m in members
    )

    # All three demo logins are blocked from removal, role changes, and leaving.
    for target_id in (parent_user.id, partner_user.id, family_user.id):
        assert (
            await client.patch(
                f"/api/v1/families/{gid}/members/{target_id}",
                json={"role": "ADMIN"},
                headers=as_parent,
            )
        ).status_code == 403
        assert (
            await client.delete(
                f"/api/v1/families/{gid}/members/{target_id}",
                headers=as_parent,
            )
        ).status_code == 403

    for caller_headers in (as_parent, as_partner, as_family):
        assert (
            await client.post(f"/api/v1/families/{gid}/leave", headers=caller_headers)
        ).status_code == 403

    # A normal visitor in the same demo family CAN still leave or be removed.
    assert (
        await client.patch(
            f"/api/v1/families/{gid}/members/{visitor_user.id}",
            json={"role": "ADMIN"},
            headers=as_parent,
        )
    ).status_code == 200
    assert (
        await client.post(f"/api/v1/families/{gid}/leave", headers=as_visitor)
    ).status_code == 204

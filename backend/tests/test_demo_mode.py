"""The public demo mode: production security, but sandbox payments and console email allowed."""

import pytest
from httpx import AsyncClient

from app.core.config import Settings, settings

STRONG = "secure-demo-secret-key-minimum-32-chars-long"


def test_demo_allows_sandbox_and_console_providers():
    s = Settings(
        APP_ENV="demo",
        SECRET_KEY=STRONG,
        WEBHOOK_SECRET=STRONG,
        ENABLE_SANDBOX_PAYMENTS=True,
        EMAIL_PROVIDER="console",
    )
    assert s.is_hosted
    assert s.ENABLE_SANDBOX_PAYMENTS


def test_demo_still_requires_strong_secrets():
    with pytest.raises(ValueError, match="requires a strong SECRET_KEY"):
        Settings(APP_ENV="demo", SECRET_KEY="dev-insecure-key", WEBHOOK_SECRET=STRONG)
    with pytest.raises(ValueError, match="requires a strong WEBHOOK_SECRET"):
        Settings(APP_ENV="demo", SECRET_KEY=STRONG, WEBHOOK_SECRET="short")


def test_production_still_refuses_sandbox_payments():
    with pytest.raises(ValueError, match="ENABLE_SANDBOX_PAYMENTS cannot be true"):
        Settings(APP_ENV="production", SECRET_KEY=STRONG, WEBHOOK_SECRET=STRONG, ENABLE_SANDBOX_PAYMENTS=True)


def test_development_is_not_hosted():
    assert not Settings(APP_ENV="development").is_hosted


@pytest.mark.parametrize(
    "given, expected",
    [
        (
            "postgresql://u:p@ep-x.neon.tech/mend?sslmode=require&channel_binding=require",
            "postgresql+asyncpg://u:p@ep-x.neon.tech/mend?ssl=require",
        ),
        ("postgres://u:p@host:5432/mend", "postgresql+asyncpg://u:p@host:5432/mend"),
        ("postgresql+asyncpg://u:p@host/mend", "postgresql+asyncpg://u:p@host/mend"),
        ("sqlite+aiosqlite:///./mend.db", "sqlite+aiosqlite:///./mend.db"),
    ],
)
def test_database_url_is_normalised_for_asyncpg(given, expected):
    assert Settings(DATABASE_URL=given).DATABASE_URL == expected


@pytest.mark.asyncio
async def test_demo_rejects_missing_origin_and_hides_test_code_endpoint(client: AsyncClient, monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "demo")
    res = await client.post("/api/v1/auth/login", json={"email": "a@example.com", "password": "Password123!"})
    assert res.status_code == 403
    res = await client.get("/api/v1/verification/test-last-code", params={"email": "a@example.com"})
    assert res.status_code == 404


@pytest.mark.asyncio
async def test_demo_account_password_cannot_be_changed(client: AsyncClient, create_user_fixture, monkeypatch):
    _, token = await create_user_fixture("demo.parent@example.com", "Demo Parent")
    _, other_token = await create_user_fixture("visitor@example.com", "Visitor")
    monkeypatch.setattr(settings, "APP_ENV", "demo")
    monkeypatch.setattr(settings, "DEMO_LOCKED_EMAILS", ["Demo.Parent@example.com"])
    headers = {"Origin": settings.CORS_ORIGINS[0]}
    body = {"current_password": "SecurePass123!", "new_password": "AnotherPass456!"}

    res = await client.post(
        "/api/v1/auth/change-password", json=body, headers={**headers, "Authorization": f"Bearer {token}"}
    )
    assert res.status_code == 403
    assert "demo account" in res.json()["error"]["message"]

    # A visitor's own account can still change its password.
    res = await client.post(
        "/api/v1/auth/change-password", json=body, headers={**headers, "Authorization": f"Bearer {other_token}"}
    )
    assert res.status_code == 204


@pytest.mark.asyncio
async def test_family_account_has_no_private_space(client: AsyncClient, create_user_fixture):
    _, family = await create_user_fixture("demo.family@example.com", "Demo Family")
    _, person = await create_user_fixture("demo.parent@example.com", "Demo Parent")
    as_family = {"Authorization": f"Bearer {family}"}
    as_person = {"Authorization": f"Bearer {person}"}

    for path in ("/api/v1/bills", "/api/v1/bills/radar", "/api/v1/loans"):
        assert (await client.get(path, headers=as_family)).status_code == 403
        assert (await client.get(path, headers=as_person)).status_code == 200

    assert (await client.get("/api/v1/me", headers=as_family)).json()["has_private_space"] is False
    assert (await client.get("/api/v1/me", headers=as_person)).json()["has_private_space"] is True


@pytest.mark.asyncio
async def test_family_bill_says_who_paid_it(client: AsyncClient, create_user_fixture):
    user, token = await create_user_fixture("payer@example.com", "Payer")
    headers = {"Authorization": f"Bearer {token}"}
    family = (await client.post("/api/v1/families", json={"group_name": "Home"}, headers=headers)).json()
    bills = f"/api/v1/families/{family['id']}/bills"
    body = {"title": "Water", "amount": "420.00", "due_date": "2027-01-15"}
    bill = (await client.post(bills, json=body, headers=headers)).json()
    assert bill["paid_by_user_id"] is None

    res = await client.post(f"{bills}/{bill['id']}/mark-paid", headers=headers)
    assert res.status_code == 200
    assert res.json()["paid_by_user_id"] == str(user.id)


@pytest.mark.asyncio
async def test_family_login_records_who_paid_offline(client: AsyncClient, create_user_fixture):
    _, admin = await create_user_fixture("one@example.com", "Person 1")
    family_user, family = await create_user_fixture("demo.family@example.com", "Family")
    one = {"Authorization": f"Bearer {admin}"}
    shared = {"Authorization": f"Bearer {family}"}

    group = (await client.post("/api/v1/families", json={"group_name": "Home"}, headers=one)).json()
    base = f"/api/v1/families/{group['id']}"
    invite = (await client.post(f"{base}/invitations", json={"email": "demo.family@example.com"}, headers=one)).json()
    await client.post("/api/v1/invitations/accept", json={"token": invite["invite_token"]}, headers=shared)
    body = {"title": "Water", "amount": "420.00", "due_date": "2027-01-15"}
    bill_one_id = (await client.post(f"{base}/bills", json=body, headers=one)).json()["id"]
    bill_one = f"{base}/bills/{bill_one_id}"
    members = (await client.get(f"{base}/members", headers=one)).json()
    person_id = next(m["user_id"] for m in members if not m["is_family_account"])

    # A member can mark their own payment, even when a shared family login exists.
    assert (await client.post(f"{bill_one}/mark-paid", headers=one)).status_code == 200

    # New bill for the family login test: the family login must name a person, not itself.
    bill = f"{base}/bills/{(await client.post(f'{base}/bills', json=body, headers=one)).json()['id']}"
    assert (await client.post(f"{bill}/mark-paid", headers=shared)).status_code == 422
    own = {"paid_by_user_id": str(family_user.id)}
    assert (await client.post(f"{bill}/mark-paid", json=own, headers=shared)).status_code == 422

    res = await client.post(f"{bill}/mark-paid", json={"paid_by_user_id": person_id}, headers=shared)
    assert res.status_code == 200
    assert res.json()["paid_by_user_id"] == person_id
    assert res.json()["paid_by_display_name"] == "Person 1 (Self-Reported)"

    # The family login can pay online too, as long as it names who is paying.
    rent = (await client.post(f"{base}/bills", json={**body, "title": "Rent"}, headers=one)).json()
    pay = f"{base}/bills/{rent['id']}/pay"
    assert (await client.post(pay, headers=shared)).status_code == 422
    res = await client.post(pay, json={"paid_by_user_id": person_id}, headers=shared)
    assert res.status_code == 200
    assert res.json()["paid_by_display_name"] == "Person 1"

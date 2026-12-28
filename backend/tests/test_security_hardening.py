"""Regression tests for the December 2026 security review fixes."""

import hashlib
import hmac
import json
import time
from datetime import timedelta
from types import SimpleNamespace

import jwt
import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core.config import settings
from app.core.rate_limit import get_client_ip
from app.core.security import DUMMY_PASSWORD_HASH, create_access_token, hash_password
from app.models.user import RefreshToken

PASSWORD = "SecurePass123!"


def _origin():
    return {"Origin": settings.CORS_ORIGINS[0]}


async def _login(client: AsyncClient, email: str, ip: str, **extra_headers):
    return await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": PASSWORD},
        headers={"X-Forwarded-For": ip, **extra_headers},
    )


# Access tokens die with the session


@pytest.mark.asyncio
async def test_change_password_invalidates_existing_access_tokens(client, create_user_fixture):
    await create_user_fixture("tv_change@example.com", "TV Change")
    token = (await _login(client, "tv_change@example.com", "198.51.100.201")).json()["access_token"]
    auth = {"Authorization": f"Bearer {token}"}
    assert (await client.get("/api/v1/me", headers=auth)).status_code == 200

    res = await client.post(
        "/api/v1/auth/change-password",
        json={"current_password": PASSWORD, "new_password": "BrandNewPass456!"},
        headers={**auth, **_origin()},
    )
    assert res.status_code == 204
    # The access token issued before the change no longer works.
    assert (await client.get("/api/v1/me", headers=auth)).status_code == 401


@pytest.mark.asyncio
async def test_logout_all_invalidates_existing_access_tokens(client, create_user_fixture):
    await create_user_fixture("tv_logoutall@example.com", "TV LogoutAll")
    token = (await _login(client, "tv_logoutall@example.com", "198.51.100.202")).json()["access_token"]
    auth = {"Authorization": f"Bearer {token}"}
    assert (await client.post("/api/v1/auth/logout-all", headers={**auth, **_origin()})).status_code == 204
    assert (await client.get("/api/v1/me", headers=auth)).status_code == 401

    # Signing in again issues a token with the new version, which works.
    token2 = (await _login(client, "tv_logoutall@example.com", "198.51.100.203")).json()["access_token"]
    assert (await client.get("/api/v1/me", headers={"Authorization": f"Bearer {token2}"})).status_code == 200


@pytest.mark.asyncio
async def test_only_access_type_tokens_are_accepted(client, create_user_fixture):
    user, _ = await create_user_fixture("tv_type@example.com", "TV Type")
    forged = jwt.encode(
        {"sub": str(user.id), "type": "refresh", "ver": 0, "exp": int(time.time()) + 600},
        settings.SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    res = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {forged}"})
    assert res.status_code == 401
    good = create_access_token(str(user.id), user.email, expires_delta=timedelta(minutes=5))
    assert (await client.get("/api/v1/me", headers={"Authorization": f"Bearer {good}"})).status_code == 200


# Login hardening


def test_dummy_hash_uses_the_same_argon2_parameters_as_real_hashes():
    # Different parameters verify in a different time and reveal which emails exist.
    params = lambda h: h.split("$")[3]  # noqa: E731  e.g. "m=19456,t=2,p=1"
    assert params(DUMMY_PASSWORD_HASH) == params(hash_password("anything-at-all"))


@pytest.mark.asyncio
async def test_login_with_very_long_user_agent_is_stored_truncated(client, create_user_fixture, db_session):
    user, _ = await create_user_fixture("long_ua@example.com", "Long UA")
    res = await _login(client, "long_ua@example.com", "198.51.100.204", **{"User-Agent": "X" * 2000})
    assert res.status_code == 200
    rows = (await db_session.execute(select(RefreshToken).where(RefreshToken.user_id == user.id))).scalars().all()
    assert rows and all(len(r.user_agent) <= 255 for r in rows)


@pytest.mark.asyncio
async def test_rate_limit_response_keeps_retry_after_header(client):
    body = {"email": "retry_after@example.com", "password": "WrongPassword123!"}
    headers = {"X-Forwarded-For": "198.51.100.205"}
    for _ in range(5):
        await client.post("/api/v1/auth/login", json=body, headers=headers)
    res = await client.post("/api/v1/auth/login", json=body, headers=headers)
    assert res.status_code == 429
    assert int(res.headers["Retry-After"]) >= 1


@pytest.mark.asyncio
async def test_validation_errors_do_not_echo_submitted_secrets(client):
    secret = "short-pw"  # under the 10-character minimum
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": "echo@example.com", "password": secret, "display_name": "Echo"},
        headers={"X-Forwarded-For": "198.51.100.206"},
    )
    assert res.status_code == 422
    assert secret not in res.text


# Client IP behind proxies


def _request(peer: str, xff: str | None):
    headers = {"X-Forwarded-For": xff} if xff else {}
    return SimpleNamespace(client=SimpleNamespace(host=peer), headers=headers)


def test_client_ip_with_trusted_hops(monkeypatch):
    monkeypatch.setattr(settings, "FORWARDED_TRUSTED_HOPS", 2)
    # Client-forged entry on the left is ignored; the client is 2nd from the right.
    assert get_client_ip(_request("10.0.0.5", "6.6.6.6, 203.0.113.7, 76.76.21.9")) == "203.0.113.7"
    # Only one entry (the edge proxy overwrote the header): use it.
    assert get_client_ip(_request("10.0.0.5", "203.0.113.7")) == "203.0.113.7"
    assert get_client_ip(_request("10.0.0.5", None)) == "10.0.0.5"


def test_client_ip_ignores_forwarded_header_from_untrusted_peer(monkeypatch):
    monkeypatch.setattr(settings, "FORWARDED_TRUSTED_HOPS", 0)
    assert get_client_ip(_request("203.0.113.50", "1.2.3.4")) == "203.0.113.50"
    assert get_client_ip(_request("127.0.0.1", "1.2.3.4")) == "1.2.3.4"


# Input bounds


@pytest.mark.asyncio
async def test_unbounded_inputs_are_rejected(client, create_user_fixture):
    _, token = await create_user_fixture("bounds@example.com", "Bounds")
    auth = {"Authorization": f"Bearer {token}", **_origin()}

    assert (await client.get("/api/v1/bills/radar?horizon_days=100000000", headers=auth)).status_code == 422
    assert (await client.get("/api/v1/bills/radar?horizon_days=-1", headers=auth)).status_code == 422

    bill = await client.post(
        "/api/v1/bills",
        json={"title": "Water", "amount": "100.00", "due_date": "2030-01-01"},
        headers=auth,
    )
    assert bill.status_code == 201
    res = await client.patch(f"/api/v1/bills/{bill.json()['id']}", json={"consumer_number": "9" * 101}, headers=auth)
    assert res.status_code == 422



# Test-only endpoint and webhook


@pytest.mark.asyncio
async def test_code_lookup_endpoint_is_off_outside_testing(client, monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "development")
    res = await client.get("/api/v1/verification/test-last-code", params={"email": "x@example.com"})
    assert res.status_code == 404


@pytest.mark.asyncio
async def test_webhook_with_malformed_transaction_id_returns_400(client):
    body = json.dumps({"event_id": "evt_bad_txn", "event_type": "payment.failed", "transaction_id": "not-a-uuid"})
    ts = str(int(time.time()))
    sig = hmac.new(settings.WEBHOOK_SECRET.encode(), f"{ts}.".encode() + body.encode(), hashlib.sha256).hexdigest()
    res = await client.post(
        "/api/v1/payments/webhook",
        content=body,
        headers={"X-Signature": sig, "X-Timestamp": ts, "Content-Type": "application/json"},
    )
    assert res.status_code == 400


@pytest.mark.asyncio
async def test_logout_clears_the_refresh_cookie_in_the_browser(client, create_user_fixture):
    await create_user_fixture("cookie_clear@example.com", "Cookie Clear")
    login = await _login(client, "cookie_clear@example.com", "198.51.100.207")
    client.cookies.set("mend_refresh_token", login.cookies.get("mend_refresh_token"))
    res = await client.post("/api/v1/auth/logout", headers=_origin())
    assert res.status_code == 204
    set_cookie = res.headers.get("set-cookie", "")
    assert "mend_refresh_token=" in set_cookie and "Max-Age=0" in set_cookie
    assert "Path=/api/v1/auth" in set_cookie and "HttpOnly" in set_cookie

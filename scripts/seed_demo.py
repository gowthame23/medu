"""Fill a running Mend deployment with clearly labelled sample data for the public demo.

It goes through the public HTTP API (no direct database access), so it uses the same
validation, privacy rules and Origin check as a real visitor.

Usage:
    DEMO_PASSWORD='...' python scripts/seed_demo.py --base-url https://your-app.vercel.app

Creates (only if the demo parent has no family yet, unless --force):
  - three demo logins in one family group: a shared family login (family bills only)
    and two personal ones, parent and partner
  - shared family bills (electricity, broadband, rent, water, streaming)
  - the parent's private bills and loans (never visible to the partner)
  - one friend loan the parent lent, already past its return date

Only the Python standard library is used.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import date, timedelta

FAMILY = ("demo.family@example.com", "Family")
PARENT = ("demo.parent@example.com", "Person 1")
PARTNER = ("demo.partner@example.com", "Person 2")


class Api:
    def __init__(self, base_url: str, origin: str):
        self.base = base_url.rstrip("/") + "/api/v1"
        self.origin = origin.rstrip("/")

    def call(self, method: str, path: str, body=None, token: str | None = None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        # The backend rejects mutating requests from unknown origins.
        req.add_header("Origin", self.origin)
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                raw = resp.read()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")
            raise SystemExit(f"{method} {path} failed with {e.code}: {detail}") from None

    def register_and_login(self, email: str, name: str, password: str) -> str:
        # Registration answers the same way for new and existing emails, so it is safe to repeat.
        self.call("POST", "/auth/register", {"email": email, "password": password, "display_name": name})
        return self.call("POST", "/auth/login", {"email": email, "password": password})["access_token"]


def money(value: float) -> str:
    return f"{value:.2f}"


# Payment pages for some sample bills, so the demo shows the Pay button.
DEMO_LINKS = {
    "Broadband": "https://www.airtel.in/broadband-bill-payment",
    "Streaming plan": "https://www.netflix.com/youraccount",
    "Phone recharge": "https://www.jio.com/selfcare/recharge/mobility/",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", required=True, help="Site URL that serves /api/v1 (the frontend or the API itself)")
    parser.add_argument("--origin", help="Origin header to send; defaults to --base-url")
    parser.add_argument("--force", action="store_true", help="Add data even if the demo family already exists")
    args = parser.parse_args()

    password = os.environ.get("DEMO_PASSWORD")
    if not password or len(password) < 10:
        sys.exit("Set DEMO_PASSWORD (at least 10 characters) in the environment.")

    api = Api(args.base_url, args.origin or args.base_url)
    today = date.today()

    family_login = api.register_and_login(*FAMILY, password)
    parent = api.register_and_login(*PARENT, password)
    partner = api.register_and_login(*PARTNER, password)
    print("Demo users ready.")

    families = api.call("GET", "/families", token=parent)
    seeded = bool(families)
    if not seeded:
        families = [api.call("POST", "/families", {"group_name": "Demo Household"}, token=parent)]
    fid = families[0]["id"]

    # Also runs on an existing demo, so a login added later still joins.
    for (email, name), token in ((PARTNER, partner), (FAMILY, family_login)):
        if any(f["id"] == fid for f in api.call("GET", "/families", token=token)):
            continue
        invite = api.call("POST", f"/families/{fid}/invitations", {"email": email}, token=parent)
        api.call("POST", "/invitations/accept", {"token": invite["invite_token"]}, token=token)
        print(f"{name} joined the family.")

    # The partner's private bill, so each personal login has something of its own.
    if not api.call("GET", "/bills", token=partner):
        api.call(
            "POST",
            "/bills",
            {
                "title": "Phone recharge",
                "website_url": DEMO_LINKS["Phone recharge"],
                "amount": money(299),
                "due_date": (today + timedelta(days=1)).isoformat(),
                "category": "telecom",
                "recurrence_interval": "MONTHLY",
            },
            token=partner,
        )

    if seeded and not args.force:
        print("The demo family already has its sample data; nothing else added.")
        return

    shared_bills = [
        ("Electricity", 2450, 3, "utility", "MONTHLY"),
        ("Broadband", 799, 6, "telecom", "MONTHLY"),
        ("House rent", 18000, 11, "housing", "MONTHLY"),
        ("Water", 420, 15, "utility", "MONTHLY"),
        ("Streaming plan", 199, 20, "subscription", "MONTHLY"),
    ]
    for title, amount, due_in, category, recurrence in shared_bills:
        api.call(
            "POST",
            f"/families/{fid}/bills",
            {
                "title": title,
                "amount": money(amount),
                "due_date": (today + timedelta(days=due_in)).isoformat(),
                "category": category,
                "recurrence_interval": recurrence,
                "website_url": DEMO_LINKS.get(title),
            },
            token=parent,
        )
    print(f"Added {len(shared_bills)} shared family bills.")

    # The bills screen opens on "Next 7 days", so one bill is due tomorrow.
    private_bills = [("Credit card", 6300, 9, "other"), ("Gym membership", 1200, 1, "subscription")]
    for title, amount, due_in, category in private_bills:
        api.call(
            "POST",
            "/bills",
            {
                "title": title,
                "amount": money(amount),
                "due_date": (today + timedelta(days=due_in)).isoformat(),
                "category": category,
                "recurrence_interval": "MONTHLY",
            },
            token=parent,
        )
    loans = [
        ("Home loan", 2500000, "8.50", 240, today.replace(day=1) - timedelta(days=730)),
        ("Car loan", 600000, "9.20", 60, today.replace(day=1) - timedelta(days=365)),
    ]
    for name, principal, rate, months, start in loans:
        api.call(
            "POST",
            "/loans",
            {
                "loan_name": name,
                "principal_amount": money(principal),
                "interest_rate": rate,
                "tenure_months": months,
                "start_date": start.replace(day=1).isoformat(),
            },
            token=parent,
        )
    print("Added the parent's private bills and loans.")

    # Money lent to a friend, 5 days past the promised date, to show "Mark paid".
    api.call(
        "POST",
        "/loans",
        {
            "direction": "LENT",
            "loan_name": "Bike repair",
            "counterparty_name": "Kiran",
            "principal_amount": money(10000),
            "start_date": (today - timedelta(days=35)).isoformat(),
            "due_date": (today - timedelta(days=5)).isoformat(),
            "late_fee_type": "PER_DAY",
            "late_fee_amount": money(100),
        },
        token=parent,
    )
    print("Added one friend loan.")
    print(f"Done. Log in as {FAMILY[0]}, {PARENT[0]} or {PARTNER[0]}.")


if __name__ == "__main__":
    main()

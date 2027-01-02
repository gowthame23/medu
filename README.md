# Mend

A money app for a household. Track bills, pay them (in a test mode), share family bills with your partner, and keep your own loans private.

Built with Next.js and FastAPI.

## Try it

- App: https://mend-chi-sooty.vercel.app (the login page has Family, Person 1 and Person 2 buttons)

The free server sleeps when nobody uses it, so the first load can take about a minute. Online it runs in demo mode: test payments only, and the demo logins can't change their password.

[DEPLOY.md](DEPLOY.md) explains how it is hosted (Vercel, Render and Neon). To try it on your laptop, run it (see below), then run `scripts/seed_demo.py`. That creates three logins in one family:

| User | Email | Sees |
| --- | --- | --- |
| Family | demo.family@example.com | family bills only |
| Person 1 | demo.parent@example.com | family bills, plus their own bills and loans |
| Person 2 | demo.partner@example.com | family bills, plus their own bills, never Person 1's |

On your laptop, the password is whatever you set in `DEMO_PASSWORD`.

| Bills | Family | Loans |
| :---: | :---: | :---: |
| ![Bills](docs/screenshots/bills-dashboard.png) | ![Family](docs/screenshots/family-dashboard.png) | ![Loans](docs/screenshots/loans-vault.png) |

## What it does

- Keeps track of monthly, yearly and one-time bills, shows what is due this week, and marks late bills as overdue.
- A "Me / Family" switch. Family bills are shared through an invite link. Your own bills and loans stay private.
- Pays bills through a test-mode UPI flow. A bill can never be paid twice, even if you tap twice.
- Family bills show who paid, online or offline.
- "Pay with UPI" opens a demo payment page; no real gateway is involved.
- History: your payments in total and month by month. Picking a member's name shows only their family payments.
- In the demo, the shared Family login can pay online or record a payment made outside Mend, and must choose who paid.
- Bank loans: EMI, interest per day, and how much you save by paying extra early.
- Money lent to friends, with an optional late fee you can charge or let go.

## How it's built

| Part | Tools |
| --- | --- |
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS |
| Backend | Python, FastAPI, SQLAlchemy, Alembic |
| Database | PostgreSQL online (Neon), SQLite on your laptop |
| Tests | pytest, Playwright |

```mermaid
flowchart LR
    Browser["Next.js app"] --> API["FastAPI"]
    API --> DB["PostgreSQL or SQLite"]
```

A few choices worth explaining:

- **Money is never a float.** Amounts are stored as exact decimals and handled as whole paise in the browser, so ₹0.10 + ₹0.20 is always ₹0.30.
- **Never records a bill as paid twice:** blocked by a one-time key per payment, a database row lock, and a database rule that allows only one active payment per bill.
- **Private means private.** A database rule makes each bill belong to either a person or a family, never both. Someone outside the family gets "not found", not "not allowed", so they can't even tell the bill exists.
- **Safer logins.** The short-lived login token lives only in memory, never in browser storage. The longer refresh token is an httpOnly cookie, swapped for a new one on every use. If an old one is reused, every session for that user is ended.

## Run it on your laptop

You need Python 3.11 and Node.js 24. No database install is needed.

```powershell
# Terminal 1: backend
py -3.11 -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r backend\requirements-dev.txt
cd backend
copy .env.example .env
python -m alembic upgrade head
uvicorn app.main:app --port 8000
```

```powershell
# Terminal 2: frontend
npm install
npm run dev
```

Open http://localhost:3000. To add the demo family:

```powershell
$env:DEMO_PASSWORD = "ChooseAPassword123"
python scripts/seed_demo.py --base-url http://localhost:3000
```

On a laptop, emails are printed in the terminal. In production the app refuses to start if test settings (test payments, printed emails, default secret keys) are still turned on.

## Tests

```powershell
python -m pytest backend/tests -q
npm run build        # npm test and the browser test both need the built app
npm test
npm run test:e2e
```

Two extra checks you can run by hand:

- `python scripts/verify_postgres.py` runs the migrations against a real PostgreSQL database (set `TEST_DATABASE_URL` first).
- `node scripts/verify_csp_browser.mjs` opens the app at localhost:3000 (start it first) in a browser and checks the security headers.

GitHub Actions runs the backend tests on PostgreSQL 16 and builds, lints and type-checks the frontend on every push.

Last run: 140 backend tests passed on SQLite (1 PostgreSQL-only test skipped). The browser test walks through signing up, verifying email, adding a bill and paying it, with no errors.

## Good to know

- **No real money.** Payments use a test (sandbox) UPI provider, and bill fetching (BBPS) is simulated.
- **Not tried against real services yet:** real email and SMS sending.
- **Invite links are shared by hand.** The app doesn't email them.
- **The login limits are kept in memory**, so they work for one server. Running many servers would need Redis.

## Timeline

- **Nov 2026:** started, near the end of the main CampusPulse work. The first version is on GitHub from 15 to 16 Nov.
- **Late Nov to Dec 2026:** friend loans, overdue alerts, database migrations, simpler screens and bug fixes. I did this on my laptop and pushed it to GitHub on 28 Dec, split into commits by topic.

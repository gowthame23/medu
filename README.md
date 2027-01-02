# Mend

One place for a family's bills: it reminds you, opens the biller's official payment page, and keeps a shared record of who paid while keeping personal bills and loans private.

Built with Next.js and FastAPI.

## Try it

- App: https://mend-chi-sooty.vercel.app (the login page has Family, Person 1 and Person 2 buttons)

The free server sleeps when nobody uses it, so the first load can take about a minute. Online it runs in demo mode: the three demo logins can't change their passwords, leave the family, change roles, or upload receipt images.

[DEPLOY.md](DEPLOY.md) explains how it is hosted (Vercel, Render and Neon). To try it on your laptop, run it (see below), then run `scripts/seed_demo.py`. That creates three logins in one family:

| User | Email | Sees |
| --- | --- | --- |
| Family | demo.family@example.com | family bills only, and picks who paid |
| Person 1 | demo.parent@example.com | family bills, plus their own bills and loans |
| Person 2 | demo.partner@example.com | family bills, plus their own bills, never Person 1's |

On your laptop, the password is whatever you set in `DEMO_PASSWORD`.

| Bills | Family | Loans |
| :---: | :---: | :---: |
| ![Bills](docs/screenshots/bills-dashboard.png) | ![Family](docs/screenshots/family-dashboard.png) | ![Loans](docs/screenshots/loans-vault.png) |

## What it does

- Add recurring or one-time bills using a built-in service search or any valid `https://` payment link, marking bills whose amount changes each month.
- Track what is due this week, mark overdue bills using your household time zone, and tap **Pay** to open the official payment site in a new tab.
- Confirm payments with **Did you pay?**, enter what was paid and the period covered (`Just once`, `1 month`, `3 months`, or `1 year`), and record offline/external payments safely without ever recording a bill paid twice.
- Paste a UPI SMS or receipt right in the browser to extract the amount, date, and reference locally before saving, or attach a JPG/PNG receipt proof (up to 1 MB) stored in the database.
- Share family bills under a **Me / Family** switch while keeping personal bills and loans strictly private.
- Manage the household on the **Members** tab: create 7-day email-bound invite links, share via WhatsApp or copy link, cancel pending invites, adjust roles, remove members, or leave the family.
- History view totals what you paid by month with optional receipt references and attached proof previews; picking a member shows only their family payments.
- Bank loans (EMI, daily interest cost, extra-payment savings) and personal friend loans with an optional late-fee ledger you can charge or waive.

## How it's built

| Part | Tools |
| --- | --- |
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS |
| Backend | Python, FastAPI, SQLAlchemy, Alembic |
| Database | PostgreSQL online (Neon), SQLite on your laptop |
| Tests | pytest, Playwright, Node static & receipt checks |

```mermaid
flowchart LR
    Browser["Next.js app + local receipt reader"] --> API["FastAPI + Alembic"]
    API --> DB["PostgreSQL or SQLite (+ bill_proofs BYTEA/BLOB)"]
```

A few choices worth explaining:

- **Never handles real money.** Users pay directly on the official `https://` biller website or UPI app and confirm it back in Mend; receipt text is parsed locally in the browser.
- **Money is never a float.** Amounts are stored as exact decimals (`Decimal`) on the server and handled as whole paise in the browser, so ₹0.10 + ₹0.20 is always ₹0.30.
- **Never records a bill as paid twice:** enforced by a unique active-payment index, database row locks (`SELECT ... FOR UPDATE`), and idempotency keys.
- **Private means private.** Each bill belongs to either a person or a family, never both. Outsiders and non-owners receive `404` on bills and uploaded receipt images so existence is never leaked.
- **Safe receipt storage.** Uploaded proof images are verified against PNG/JPEG magic bytes (not file extensions), capped at 1 MB, and served with `X-Content-Type-Options: nosniff`.
- **Safer logins.** Short-lived access tokens stay in JS memory only; refresh tokens live in `httpOnly` cookies that rotate on every refresh with reuse detection.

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

On a laptop, verification emails are printed in the backend terminal (`EMAIL_PROVIDER="console"`). In production the app refuses to start if test settings or default secrets are enabled.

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

Last run: 157 backend tests passed on SQLite (1 PostgreSQL-only concurrency test skipped), frontend typecheck + ESLint + 18 static checks + anonymized receipt parser tests passed, and the Playwright end-to-end journey passed with zero unexpected errors and zero CSP violations.

## Good to know

- **No automatic bank/biller sync.** Mend cannot log into external Netflix or electricity accounts, and payments are self-reported after paying on the official site.
- **No external email provider wired yet.** Real email verification OTP delivery needs an external email API (SMTP is blocked on Render's free tier); invites are shared manually by WhatsApp or copied link.
- **In-memory rate limits**, suitable for a single API instance; multi-instance hosting would require Redis.

## Timeline

- **Nov 2026:** started, near the end of the main CampusPulse work. The first version is on GitHub from 15 to 16 Nov.
- **Late Nov to Dec 2026:** friend loans, overdue alerts, database migrations, simpler screens and bug fixes pushed on 28 Dec.
- **Jan 2027:** replaced the old demo `/pay` flow with direct `https://` biller links + "Did you pay?", added the Members invite/management screen, and added browser receipt parsing plus DB-backed image proof storage.

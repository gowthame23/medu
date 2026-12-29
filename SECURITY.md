# Mend security notes

How Mend protects accounts, private data and money, and what hasn't been tested yet.

## 1. Overall setup

- All the rules and all the money math live in one place: the FastAPI backend (`/api/v1`).
- The Next.js site forwards `/api/v1/*` to the backend, so the browser only ever talks to one website. That avoids most cookie and cross-site problems.
- In production the API docs pages (`/docs`, `/redoc`) are turned off.
- In production the app refuses to start if test settings are still on: test payments, printed emails, or default / short secret keys.

## 2. Logins

- **Passwords** are hashed with Argon2id.
- **The login token** (15 minutes) is kept only in memory, never in `localStorage` or a readable cookie.
- **The refresh token** is in an httpOnly cookie. It is swapped for a new one on every use. If an old one is used again (outside a 30-second grace window for double page loads), every session for that user is ended.
- **Logging out everywhere or changing your password** cancels old login tokens straight away, not after 15 minutes. Each user has a `token_version`, and tokens with an old version are refused.
- **No hints about which emails exist.** Login takes the same time whether the email exists or not, and sign-up gives the same answer either way.
- **Rate limits:** login and sign-up 5 per minute per address, refresh 30 per minute, invite accept 10 per minute. On top of that, 5 wrong passwords for one account means a 15-minute wait, wherever the tries come from (proxies can hide the real address). The shared demo login is exempt: its password is public, and counting would let one visitor lock the demo for everyone. Too many tries gets `429` with `Retry-After`.
- **Requests that change data** (POST, PUT, PATCH, DELETE) must come from an allowed website (`Origin` check).
- **Content Security Policy:** each page gets a fresh nonce, and only scripts carrying it may run. The page can't be put inside a frame.
- **Error messages never repeat what you typed**, so a rejected password is not sent back.
- **Size limits** on text and query inputs, so huge input gets a clean `422`, not a crash.

## 3. Private data

- **Loans are only ever yours.** They never show up in family views, family totals, notifications or audit logs.
- **A bill belongs to a person or to a family, never both.** A database rule enforces this.
- **Invites are tied to an email.** Only the invited person can accept.
- **Removing a family member** takes away their access to family bills straight away.
- Someone outside the family gets "not found", so they can't tell a bill exists.

## 4. Money math

- Amounts are stored as exact decimals (`Numeric(14, 2)`), calculated with Python `Decimal` (rounding half up), and sent as strings like `"2450.00"`.
- The browser works in whole paise and never uses `parseFloat` on money. A check script makes sure of that.

## 5. Payments

- **No double payments.** Every payment needs a one-time `Idempotency-Key`, the bill row is locked while paying (`SELECT ... FOR UPDATE`), and a database rule allows only one pending or successful payment per bill.
- **A pending payment can be cancelled**, which frees the bill for a new try.
- **"Mark paid"** (paid outside the app) sets `PAID_UNVERIFIED`. It is the user's own claim and isn't checked with a bank.
- **Payment webhooks** only move a payment from pending to success or failed, check the amount, and ignore repeats of the same event.
- **Notifications** are sent by a background worker that retries up to 5 times.

## 6. Loans and lists

- Payments and prepayments must be positive and can't be more than what is still owed.
- Every list endpoint is paged: 50 items by default, at most 200.

## 7. Audit log

- Logins, family changes, bills, payments, loans and email checks are recorded.
- Emails in the log are stored as a keyed hash (HMAC), not as plain text. Codes and tokens are never logged.
- Loan entries hold IDs only: no names, amounts or rates.

## 8. Email check before paying

- Six-digit codes, valid for 10 minutes. Five wrong tries locks the code.
- A new code can be sent after 60 seconds, and at most 5 times an hour.
- "Send code" always gives the same answer, so it can't be used to find accounts.
- Codes are stored only as a hash. The outgoing email is encrypted until it is sent, then wiped.
- With `REQUIRE_EMAIL_VERIFICATION_FOR_PAYMENTS=true`, paying needs a verified email.

## 9. Dependencies and migrations

- `backend/requirements.txt` holds only what production needs. Test tools are in `requirements-dev.txt`.
- Old migration files are never edited. Changes always go in a new migration. A test checks that the models and the migrations match on SQLite and PostgreSQL.

## 10. What has and hasn't been tested

- **Tested:** 134 backend tests pass on SQLite and 135 on PostgreSQL 16, including two people paying the same bill at the same moment. Migrations run cleanly from scratch.
- **Docker:** both images were built and started locally. The full `docker compose` stack with Postgres wasn't run.
- **Not tested with real services:** sending real email (`scripts/smtp_smoke.py` exists for a manual check), SMS, a real payment gateway, real bill fetching (BBPS is simulated), and the online deploy.
- **Rate limits live in memory**, so they work for one server process. Several servers would need Redis.

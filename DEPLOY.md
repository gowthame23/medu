# Deploying the Mend public demo

The demo runs on three free services:

| Part | Service | What it runs |
|---|---|---|
| Website | Vercel | the Next.js app; it forwards `/api/v1/*` to the API, so the browser only talks to one site |
| API | Render | the FastAPI backend from `backend/Dockerfile`, in `APP_ENV=demo` |
| Database | Neon | PostgreSQL |

## What demo mode is

`APP_ENV=demo` keeps every production security check:
- strong `SECRET_KEY` and `WEBHOOK_SECRET` are required;
- refresh cookies are `Secure`;
- mutating requests must carry an allowed `Origin`;
- the test-only verification endpoints are off;
- tables come from Alembic migrations.

What it allows that `production` refuses:
- **sandbox payments**: no real money moves;
- **console email**: codes go to the server log only.

The shared demo logins cannot have their password changed (`DEMO_LOCKED_EMAILS`), so a visitor cannot lock everyone else out.

## Steps

1. **Neon**:
   - Create a project.
   - Copy the connection string (`postgresql://...?sslmode=require&channel_binding=require`). The backend converts it to the asyncpg form itself.
2. **Render**:
   - New, then Blueprint.
   - Pick this repository. It reads `render.yaml` and creates the `mend-api` web service.
   - Fill in the two values it asks for:
     - `DATABASE_URL`: the Neon connection string.
     - `CORS_ORIGINS`: `["https://<your-vercel-domain>"]`. You can set it after step 3 and redeploy.
   - The first start runs the migrations. Check `https://<render-service>.onrender.com/health`, which should say `"env": "demo"`.
3. **Vercel**:
   - Import this repository. Vercel detects Next.js.
   - Set these environment variables before the first build:
     - `BACKEND_INTERNAL_URL` = `https://<render-service>.onrender.com`
     - `NEXT_PUBLIC_DEMO_EMAIL` = `demo.parent@example.com`
     - `NEXT_PUBLIC_DEMO_PASSWORD` = the demo password you choose (at least 10 characters)
   - All three are read at build time, so redeploy after changing any of them.
4. **Allow the site**: make sure `CORS_ORIGINS` on Render holds the exact Vercel domain, then redeploy the API.
5. **Add the sample data**, once, from your computer:
   ```
   DEMO_PASSWORD='<the same demo password>' python scripts/seed_demo.py --base-url https://<your-vercel-domain>
   ```
   It creates three demo logins in one family (a family login and two personal ones), shared bills, private bills and loans for the parent (one friend loan is past its return date) and one private bill for the partner. The family login has no private space (`DEMO_FAMILY_ONLY_EMAILS`). Running it again adds only a missing login or partner bill unless you pass `--force`.

## Things to know

- **Slow first visit**: Render's free plan sleeps after about 15 minutes idle, so the first visit takes up to a minute. Open the site shortly before showing it.
- **Shared demo data**: visitors share the demo account and can edit or delete its sample data. To reset, delete the Neon database branch's data (or create a new branch), redeploy the API so migrations run, and run the seed script again.
- **Accounts**: visitors can also register their own accounts. Email verification is not required for sandbox payments in the demo (`REQUIRE_EMAIL_VERIFICATION_FOR_PAYMENTS=false`), and the demo build hides the verification banner.
- **No real money**: all payments use the sandbox UPI provider and mock BBPS adapters.
- **Client IP behind the proxies**: requests reach the API through Vercel's rewrite and then Render's edge proxy, so `render.yaml` sets `FORWARDED_TRUSTED_HOPS=2` and the rate limiter reads the client address two entries from the right of `X-Forwarded-For`. Without this, every visitor would share one rate-limit bucket and five wrong passwords from anyone would lock everyone out of login for a minute. If you change the hosting chain, change the hop count with it. Someone who calls the Render URL directly can still pick the address the limiter sees; for a sandbox demo that is acceptable, but put the API behind a single trusted entry point before using real data.
- **Upgrading an existing database**: the security update adds a `token_version` column (migration `b7c1d2e3f4a5`). Render runs `alembic upgrade head` on deploy, so nothing extra is needed, and existing sessions keep working. Migration `c4d5e6f7a8b9` adds friend loans: existing loans become `BORROWED` with no late fee. Migration `d5e6f7a8b9c0` removes the daily check-in tables, the reminder settings and the phone number columns; their data is deleted (a downgrade brings the empty tables and columns back).

# Phase 0 — Foundations Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A new `vehicle-platform` web app where a user signs in with Google or a phone number + SMS code (and a Google user can verify a phone, as required before posting), in English/Sinhala/Tamil, on a database already seeded with districts, cities and vehicle makes/models, with CI green.

**Architecture:** Next.js App Router app in a new sibling repo `e:/Projects/New/vehicle-platform`. Postgres via Prisma; Auth.js (v5) with a custom OTP credentials provider; SMS behind an interface (console stub in dev/test, Notify.lk in prod). The make/model catalogue is exported from this Python repo's scraped SQLite and merged with a curated base list.

**Tech Stack:** Node 22, pnpm, Next.js 15, TypeScript (strict), Tailwind CSS 4 + shadcn/ui, next-intl, Prisma 6 + PostgreSQL 16 (Docker for dev), Auth.js v5, Zod, Vitest, Playwright, GitHub Actions. Python 3.12 + pytest for the export script.

**Spec:** `docs/superpowers/specs/2026-12-12-phase0-1-marketplace-design.md`

## Global Constraints
- Brand is a placeholder: `APP_NAME` env var, default `"VehiclePlace"`; never hard-code a brand string elsewhere. Never use riyasewana's name, logo, look or wording.
- Locales: `en` (default), `si`, `ta`; every route lives under `app/[locale]/`.
- OTP: 6 digits, 5-minute TTL, max 3 verify attempts per code, max 5 SMS per hour per phone and per IP. Codes stored hashed (SHA-256 with `AUTH_SECRET` as pepper), never logged in production.
- Phone numbers are stored normalised as E.164 Sri Lankan mobiles: `+947XXXXXXXX`.
- Scraped data is used only to build the catalogue (make/model names); no scraped ad content enters the web app.
- Mobile-first; Lighthouse mobile ≥ 85 is enforced from Phase 1, not here.
- All inputs validated with Zod at the boundary.

## Review Focus
1. Phone input in local formats (`0771234567`, `771234567`, `+94 77 123 4567`, `0094771234567`) → all normalise to `+94771234567`; landlines (`0112…`) and junk are rejected with a clear message. → Task 5 tests.
2. A user who requests a code twice → only the newest code works; the older one is rejected. → Task 6 tests.
3. Brute force: 4th wrong attempt on one code fails even if the 4th guess is right. → Task 6 tests.
4. Make names that differ only in case/spacing in scraped data (`toyota`, `Toyota `, `TOYOTA`) → one Make with one slug. → Task 3 tests.
5. Visiting `/` or an unknown locale (`/fr/...`) → redirect to `/en/...`, not a 500. → Task 2 tests.

---

## File Structure
```
vehicle-platform/
  .github/workflows/ci.yml
  docker-compose.yml               # postgres:16 for dev/test
  .env.example
  src/config.ts                    # APP_NAME, env parsing (Zod)
  src/i18n/{routing.ts,request.ts} # next-intl
  messages/{en,si,ta}.json
  src/middleware.ts
  prisma/schema.prisma
  prisma/seed.ts
  prisma/data/{locations.json,catalogue.json}
  src/lib/db.ts
  src/lib/phone.ts
  src/lib/rate-limit.ts
  src/lib/sms/{index.ts,console.ts,notifylk.ts}
  src/lib/auth/{otp.ts,auth.ts}
  src/lib/listing/vehicle.ts       # Zod VehicleAttributes
  src/app/[locale]/{layout.tsx,page.tsx,sign-in/page.tsx,admin/page.tsx}
  src/app/api/auth/[...nextauth]/route.ts
  src/app/api/otp/request/route.ts
  src/components/{site-header.tsx,locale-switcher.tsx}
  tests/unit/*.test.ts   e2e/*.spec.ts
Used car prediciton System/ (this repo)
  scripts/export_catalogue.py
  tests/test_export_catalogue.py
```

### Task 1: Scaffold the app with config, tooling and CI

**Files:** Create everything at repo root above except `src/lib/**`, `prisma/**`, i18n; `src/config.ts`; `tests/unit/config.test.ts`; `.github/workflows/ci.yml`; `docker-compose.yml`.

**Interfaces:**
- Produces: `config` object from `src/config.ts`: `{ appName: string; databaseUrl: string; authSecret: string; smsProvider: "console" | "notifylk"; notifyLk?: { userId: string; apiKey: string; senderId: string } }`, parsed once with Zod from `process.env`; `appName` defaults to `"VehiclePlace"`.
- Scripts in package.json: `dev`, `build`, `lint`, `typecheck`, `test` (vitest run), `e2e` (playwright test), `db:migrate`, `db:seed`.

- [ ] **Step 1:** `pnpm create next-app vehicle-platform --ts --tailwind --eslint --app --src-dir --import-alias "@/*"` in `e:/Projects/New`; `git init`; add Vitest, Playwright, Zod; `npx shadcn init`.
- [ ] **Step 2: Failing test** `tests/unit/config.test.ts`:
```ts
test("appName defaults to placeholder", () => {
  expect(parseConfig({ DATABASE_URL: "postgres://x", AUTH_SECRET: "s".repeat(32) }).appName).toBe("VehiclePlace");
});
test("rejects short AUTH_SECRET", () => {
  expect(() => parseConfig({ DATABASE_URL: "postgres://x", AUTH_SECRET: "short" })).toThrow();
});
test("notifylk provider requires credentials", () => {
  expect(() => parseConfig({ DATABASE_URL: "postgres://x", AUTH_SECRET: "s".repeat(32), SMS_PROVIDER: "notifylk" })).toThrow();
});
```
- [ ] **Step 3:** `pnpm test` → FAIL (parseConfig missing).
- [ ] **Step 4:** Implement `parseConfig(env: Record<string,string|undefined>): Config` and `export const config = parseConfig(process.env)` in `src/config.ts` (AUTH_SECRET min 32 chars; SMS_PROVIDER default `console`).
- [ ] **Step 5:** `pnpm test` → PASS.
- [ ] **Step 6:** `docker-compose.yml` with `postgres:16` on 5432 (db `vp`, user/pass `vp`); `.env.example` with all vars.
- [ ] **Step 7:** `ci.yml`: on push/PR, service postgres:16, steps: pnpm install → `prisma migrate deploy` (guarded `if exists`) → lint → typecheck → test → `playwright install --with-deps chromium` → build → e2e.
- [ ] **Step 8:** Commit `chore: scaffold app, config, CI`.

### Task 2: Internationalised routing (en / si / ta)

**Files:** `src/i18n/routing.ts`, `src/i18n/request.ts`, `src/middleware.ts`, `messages/{en,si,ta}.json`, `src/app/[locale]/layout.tsx`, `src/app/[locale]/page.tsx`, `src/components/site-header.tsx`, `src/components/locale-switcher.tsx`; Test: `tests/unit/messages.test.ts`, `e2e/i18n.spec.ts`.

**Interfaces:**
- Produces: `routing` (`locales: ["en","si","ta"]`, `defaultLocale: "en"`), `Link`, `redirect`, `usePathname` from `src/i18n/routing.ts` (next-intl `createNavigation`). `SiteHeader` shows `config.appName`, a sign-in link and `LocaleSwitcher`.

- [ ] **Step 1: Failing test** `messages.test.ts`: every key in `en.json` exists in `si.json` and `ta.json` (recursive key-set equality).
- [ ] **Step 2: Failing e2e** `i18n.spec.ts`: `GET /` → URL ends `/en`; `/si` renders `<html lang="si">`; `/fr/anything` → 404 page or redirect to `/en`, status < 500.
- [ ] **Step 3:** Run both → FAIL.
- [ ] **Step 4:** Implement next-intl setup, the layout (`<html lang={locale}>`, Noto Sans + Noto Sans Sinhala + Noto Sans Tamil via next/font), home page placeholder with a translated hero line, header, locale switcher. Sinhala/Tamil strings may be machine-drafted but must be marked `"_review": true` at the top of each file for human review.
- [ ] **Step 5:** Run → PASS. Commit `feat: en/si/ta routing`.

### Task 3: Catalogue export from scraped data (Python, this repo)

**Files:** Create `scripts/export_catalogue.py`, `tests/test_export_catalogue.py` in `Used car prediciton System`.

**Interfaces:**
- Produces: `build_catalogue(rows: Iterable[tuple[str, str|None, str|None]], base: dict) -> dict` and CLI `python scripts/export_catalogue.py --db data/listings.sqlite --base <base.json> --out <path>/catalogue.json`. Output shape:
```json
{"makes":[{"name":"Toyota","slug":"toyota","vehicleTypes":["car","suv"],"models":[{"name":"Aqua","slug":"aqua"}]}]}
```
- Category → vehicleType map: `cars→car, suvs→suv, vans→van, motorcycles→motorcycle, three-wheelers→three-wheeler, lorries→lorry, pickups→pickup, heavy-duties→heavy-duty`.

- [ ] **Step 1: Failing tests**:
```python
def test_merges_case_and_space_variants():
    cat = build_catalogue([("cars","toyota","Aqua"),("cars","Toyota ","aqua"),("suvs","TOYOTA","Prado")], base={"makes":[]})
    [m] = cat["makes"]
    assert (m["name"], m["slug"]) == ("Toyota", "toyota")
    assert sorted(x["slug"] for x in m["models"]) == ["aqua","prado"]
    assert sorted(m["vehicleTypes"]) == ["car","suv"]

def test_skips_missing_make_and_keeps_base_entries():
    base = {"makes":[{"name":"Tata","slug":"tata","vehicleTypes":["lorry"],"models":[]}]}
    cat = build_catalogue([("cars", None, "X")], base)
    assert [m["slug"] for m in cat["makes"]] == ["tata"]

def test_slug_strips_symbols():
    cat = build_catalogue([("cars","Mercedes-Benz","C 200")], {"makes":[]})
    assert cat["makes"][0]["slug"] == "mercedes-benz" and cat["makes"][0]["models"][0]["slug"] == "c-200"
```
- [ ] **Step 2:** `pytest tests/test_export_catalogue.py -v` → FAIL.
- [ ] **Step 3:** Implement. Display name = most frequent spelling among variants, title-cased only if all variants are lower/upper case. Output sorted by make slug then model slug.
- [ ] **Step 4:** Run → PASS. Commit (this repo) `feat: export make/model catalogue for the web app`.
- [ ] **Step 5:** Write `vehicle-platform/prisma/data/catalogue-base.json` by hand: the ~40 makes common in Sri Lanka (Toyota, Suzuki, Honda, Nissan, Mitsubishi, Mazda, Hyundai, Kia, Perodua, Micro, Tata, Mahindra, Bajaj, TVS, Hero, Yamaha, BMW, Mercedes-Benz, Audi, Isuzu, Ashok Leyland, Lanka Ashok Leyland, DFSK, BYD, MG, Renault, Peugeot, Volkswagen, Land Rover, Subaru, Daihatsu, Lexus, Ford, Chevrolet, Proton, Zotye, JCB, Massey Ferguson, Kubota, Yanmar) with vehicleTypes and their top models. Then run the export with `--out vehicle-platform/prisma/data/catalogue.json`, and commit in vehicle-platform.

### Task 4: Database schema and seed

**Files:** `prisma/schema.prisma`, `prisma/seed.ts`, `prisma/data/locations.json`, `src/lib/db.ts`, `src/lib/listing/vehicle.ts`; Test: `tests/unit/vehicle.test.ts`, `tests/integration/seed.test.ts`.

**Interfaces:**
- Produces Prisma models (names are final; later phases add fields):
  - `User { id cuid, phone String? @unique, phoneVerifiedAt DateTime?, name String?, email String? @unique, emailVerified DateTime?, image String?, role Role @default(USER), locale String @default("en"), createdAt, deletedAt DateTime? }`, `enum Role { USER MODERATOR ADMIN }`
  - `OtpCode { id, phone, codeHash, attempts Int @default(0), expiresAt, consumedAt DateTime?, createdAt }` index `(phone, createdAt)`
  - `RateLimitHit { id, key String, createdAt }` index `(key, createdAt)`
  - `District { id, slug @unique, nameEn, nameSi, nameTa, province }`, `City { id, districtId, slug, nameEn, nameSi, nameTa }` unique `(districtId, slug)`
  - `Make { id, slug @unique, name, vehicleTypes String[] }`, `Model { id, makeId, slug, name }` unique `(makeId, slug)`, `Variant { id, modelId, name }`
  - `Listing { id, userId, listingType ListingType, status ListingStatus @default(DRAFT), title, description, priceLkr Int?, negotiable Boolean @default(false), districtId, cityId?, attributes Json, swapAccepted Boolean @default(false), viewCount Int @default(0), contactCount Int @default(0), expiresAt DateTime?, publishedAt DateTime?, createdAt, updatedAt }`, `enum ListingType { VEHICLE WANTED }`, `enum ListingStatus { DRAFT PENDING LIVE REJECTED SOLD EXPIRED }`
  - `Media { id, listingId, r2Key, width, height, order Int, blurred Boolean @default(false), phash String? }`
  - `AuditLog { id, actorId?, action, targetType, targetId, data Json?, createdAt }`
  - Auth.js adapter tables: `Account`, `Session`, `VerificationToken` (standard shape).
- `db` singleton (`PrismaClient`) from `src/lib/db.ts`.
- `VehicleAttributes` Zod schema + `type VehicleAttributes` from `src/lib/listing/vehicle.ts` with fields and enums exactly as in the spec's data model (vehicleType has 11 values incl. tractor, bus, boat; condition: `new | recondition | used`; yearOfManufacture 1950..currentYear+1; mileageKm 0..2_000_000; engineCc optional for boats/EVs).

- [ ] **Step 1: Failing unit tests** `vehicle.test.ts`: a valid Toyota Aqua 2015 hybrid auto 85,000 km parses; `yearOfManufacture: currentYear + 2` fails; `vehicleType: "spaceship"` fails; `mileageKm: -1` fails; electric car without engineCc parses.
- [ ] **Step 2: Failing integration test** `seed.test.ts` (runs against docker Postgres, `DATABASE_URL` test db): after `seed()`, `district.count() === 25`, district `colombo` exists with `nameSi` non-empty, make `toyota` has model `aqua`; running `seed()` twice does not duplicate (upserts).
- [ ] **Step 3:** Run → FAIL.
- [ ] **Step 4:** Write schema, `pnpm prisma migrate dev --name init`, `vehicle.ts`, `locations.json` (25 districts with Sinhala/Tamil names, province, and their main towns), and `seed.ts` exporting `seed(db)` that upserts locations and `catalogue.json`.
- [ ] **Step 5:** Run → PASS. Commit `feat: core schema, vehicle attributes, seed`.

### Task 5: Phone normalisation and rate limiter

**Files:** `src/lib/phone.ts`, `src/lib/rate-limit.ts`; Test: `tests/unit/phone.test.ts`, `tests/integration/rate-limit.test.ts`.

**Interfaces:**
- Produces: `normalizeLkMobile(input: string): string | null` (returns `+947XXXXXXXX` or null). `rateLimit(key: string, limit: number, windowMs: number, now?: Date): Promise<{ ok: boolean; retryAfterMs: number }>`, backed by `RateLimitHit` (count hits for key in window; if under limit insert a hit and ok; delete hits older than 24 h opportunistically).

- [ ] **Step 1: Failing tests**: each of `0771234567`, `771234567`, `+94 77 123 4567`, `0094771234567`, `077-123-4567` → `+94771234567`; `0112345678` (landline), `07712345` (short), `abc` → null. Rate limit: 5 calls for `otp:phone:+94771234567` with limit 5 / 1 h are ok, 6th not ok with `retryAfterMs > 0`; at `now + 61 min` ok again; different key independent.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat: phone normalisation and rate limiting`.

### Task 6: OTP service and SMS providers

**Files:** `src/lib/sms/index.ts`, `src/lib/sms/console.ts`, `src/lib/sms/notifylk.ts`, `src/lib/auth/otp.ts`; Test: `tests/integration/otp.test.ts`, `tests/unit/notifylk.test.ts`.

**Interfaces:**
- Consumes: `normalizeLkMobile`, `rateLimit`, `db`, `config`.
- Produces:
  - `interface SmsSender { send(toE164: string, text: string): Promise<void> }`; `getSmsSender(): SmsSender` picks by `config.smsProvider`. Console sender also pushes to an exported in-memory `sentMessages` array (dev/test only) so tests can read codes.
  - `requestOtp(rawPhone: string, ip: string): Promise<{ ok: true } | { ok: false; error: "invalid_phone" | "rate_limited"; retryAfterMs?: number }>`: normalise, rate-limit `otp:phone:<e164>` and `otp:ip:<ip>` (5/h each), invalidate previous unconsumed codes for that phone, store new hashed code with 5 min TTL, send `"<appName> code: 123456. Valid 5 minutes. Never share it."`.
  - `verifyOtp(rawPhone: string, code: string): Promise<{ ok: true; phone: string } | { ok: false; error: "invalid" | "expired" | "too_many_attempts" }>`: newest unconsumed code; increment attempts before comparing (timing-safe); fail with `too_many_attempts` once attempts > 3; mark consumed on success.

- [ ] **Step 1: Failing tests** (`otp.test.ts`, console provider, fake clock via `vi.useFakeTimers`): correct code → ok and phone `+94771234567`; same code reused → invalid; second `requestOtp` → first code invalid, second ok; three wrong then right → `too_many_attempts`; after 5 min 1 s → expired; 6th request in an hour → `rate_limited`; DB never contains the plaintext code. `notifylk.test.ts`: with mocked `fetch`, `send` calls `https://app.notify.lk/api/v1/send` with `user_id`, `api_key`, `sender_id`, `to=94771234567` (no plus), `message`; non-200 throws.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat: OTP issue/verify with SMS providers`.

### Task 7: Sign-in flow with Auth.js

**Files:** `src/lib/auth/auth.ts`, `src/app/api/auth/[...nextauth]/route.ts`, `src/app/api/otp/request/route.ts`, `src/app/[locale]/sign-in/page.tsx`; update `site-header.tsx`; Test: `e2e/sign-in.spec.ts`, `tests/unit/otp-route.test.ts`.

**Interfaces:**
- Consumes: `requestOtp`, `verifyOtp`, `db`.
- Produces: `auth()`, `signIn`, `signOut`, `handlers` from `src/lib/auth/auth.ts`; providers: **Google** (only enabled when `AUTH_GOOGLE_ID`/`AUTH_GOOGLE_SECRET` are set; Prisma adapter links the account) and Credentials id `"otp"` with fields `phone`, `code`; OTP success upserts `User` by phone with `phoneVerifiedAt = now` and writes `AuditLog { action: "auth.sign_in" }`. `POST /api/phone/verify` body `{ phone, code }` (signed-in user only) → `verifyOtp`, then sets `phone` + `phoneVerifiedAt` on the current user; 409 `{ error: "phone_taken" }` if another user owns it. `hasVerifiedPhone(user): boolean` exported from `src/lib/auth/guards.ts` for Phase 1's post-ad gate. `/en/account/verify-phone` page reuses the sign-in phone/code UI. Session strategy `jwt` carrying `user.id` and `user.role`. `POST /api/otp/request` body `{ phone }` → 200 `{ ok: true }` / 400 `{ error: "invalid_phone" }` / 429 `{ error: "rate_limited", retryAfterMs }`; client IP from `x-forwarded-for` first entry. In e2e/dev only (`NODE_ENV !== "production"`), `GET /api/test/last-otp?phone=` returns the last console SMS.

- [ ] **Step 1: Failing tests**: route returns 400 for `"abc"`, 429 on 6th call. E2E: go to `/en/sign-in`, enter `0771234567`, submit, read code from test endpoint, enter it → redirected to `/en`, header shows "My account"; sign out → header shows "Sign in"; wrong code shows the translated "Incorrect code" message. Unit: `/api/phone/verify` returns 401 signed out, 409 when the phone belongs to another user, and sets `phoneVerifiedAt` on success. Sign-in page shows "Continue with Google" only when Google env vars are set.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement page (two steps: phone, then 6-digit code input with `inputMode="numeric"` and `autocomplete="one-time-code"`, resend button disabled for 60 s). **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat: phone OTP sign-in`.

### Task 8: Role-guarded admin shell

**Files:** `src/app/[locale]/admin/layout.tsx`, `src/app/[locale]/admin/page.tsx`, `src/lib/auth/guards.ts`, `prisma/make-admin.ts` (CLI: `pnpm tsx prisma/make-admin.ts +94771234567`); Test: `tests/unit/guards.test.ts`, `e2e/admin.spec.ts`.

**Interfaces:**
- Produces: `requireRole(session: Session | null, role: "MODERATOR" | "ADMIN"): void` throwing `notFound()` (do not reveal admin exists) — ADMIN satisfies MODERATOR. Admin page shows counts of users, makes, districts (placeholder for the Phase 1 moderation queue).

- [ ] **Step 1: Failing tests**: guard — null session → throws; USER → throws; MODERATOR passes MODERATOR, fails ADMIN; ADMIN passes both. E2E: signed-out and USER get 404 at `/en/admin`; after `make-admin`, the same user sees the dashboard with `Districts: 25`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat: admin shell with role guard`.

### Task 9: Staging deploy (needs the user's accounts)

- [ ] **Step 1:** User creates: GitHub private repo, Vercel project, Neon Postgres (staging DB), Notify.lk account (sender ID approval takes days — start early). Implementer adds env vars in Vercel from `.env.example`.
- [ ] **Step 2:** `prisma migrate deploy` + `db:seed` against staging.
- [ ] **Step 3:** Verify on a phone: open staging URL → switch to සිංහල → sign in with a real number via Notify.lk SMS → land signed in. Expected: works end to end; CI green on `main`.
- [ ] **Step 4:** Tag `v0.0-foundations`.

## Phase 0 exit check
`pnpm lint && pnpm typecheck && pnpm test && pnpm e2e` all pass locally and in CI; staging sign-in works with a real SMS.

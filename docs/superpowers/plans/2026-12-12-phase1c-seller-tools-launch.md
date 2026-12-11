# Phase 1C — Seller dashboard, SEO, legal, housekeeping and launch polish Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A seller manages their ads (edit, mark sold, renew, delete, see stats); Google can find every live ad and landing page; the site has terms, privacy and account deletion for PDPA; nightly housekeeping runs; the review minors from 1A/1B are closed — ready for public launch.

**Architecture:** Builds on Phase 1B (`vehicle-platform`, branch `phase-1c` cut from `phase-1b`). Edit reuses the post wizard in "edit" mode against `PATCH /api/listings/[id]` → `updateVehicleListing`. Housekeeping is one cron route (`/api/cron/daily`, Vercel Cron, `Authorization: Bearer CRON_SECRET`). Sitemaps use the App Router `sitemap.ts` convention with `generateSitemaps` shards. Legal pages are static MDX-free React pages with copy in messages files.

**Tech Stack:** Phase 1B stack. No new runtime dependencies.

**Spec:** `docs/superpowers/specs/2026-12-12-phase0-1-marketplace-design.md` (flow 6 seller dashboard; SEO & performance; Security & privacy; Phase 1 exit: terms/privacy).

## Global Constraints
- Only the owner edits/renews/marks sold/deletes an ad (staff use moderation). Every action audited.
- Edit re-review rules are those of `needsReview` (1A fixes); REJECTED/DRAFT edits go to PENDING.
- Renew: an ad that is EXPIRED, or LIVE within 7 days of `expiresAt`, gets `expiresAt = now + 60 days` and stays/returns LIVE without review **only if it was approved before** (`publishedAt` set) and has not been edited since; max one renew per 7 days.
- Mark sold: LIVE → SOLD (stays public, marked Sold); not reversible by the seller.
- Delete own ad: hard-delete the listing (cascades favourites, chats, reports) and its photos from storage.
- Account deletion (PDPA): sets `deletedAt`, clears phone/email/name/image, deletes sessions/accounts, hard-deletes the user's listings and photos, keeps audit rows (actor id only). Signs the user out. Irreversible; typed confirmation.
- Cron route refuses requests without `Authorization: Bearer ${CRON_SECRET}` (401) and is idempotent.
- All strings en/si/ta; mobile-first; tap targets ≥ 44 px on new controls.

## Review Focus
1. Seller edits an ad while a buyer has it favourited/in chat/compare → those keep working; edited LIVE ad that needs review disappears from search until approved. → Task 1.
2. Renew pressed twice / on a never-approved ad / by someone else → one renewal, refused, 404. → Task 2.
3. Account deletion while ads are LIVE and chats exist → nothing of the user's personal data remains visible; other users' chats show "deleted user", no 500. → Task 4.
4. Sitemap with 0 ads and with > 1 shard; hidden/expired ads never listed. → Task 3.
5. Cron called twice concurrently or without the secret → no double work / 401. → Task 5.

---

### Task 1: Edit an ad (wizard in edit mode)
**Files:** `src/app/api/listings/[id]/route.ts` (PATCH, GET for owner), `src/app/[locale]/ad/[id]/edit/page.tsx`, `src/components/post/wizard.tsx` (edit mode: `initial` draft, no localStorage), tests `tests/integration/listings-api.test.ts`, `e2e/edit-ad.spec.ts`.
**Interfaces:** `PATCH /api/listings/[id]` body = `VehicleListingInput` → 200 `{ id, status }` / 401 / 404 (not owner) / 400 / 409 `sold` (SOLD ads are read-only). `toDraft(listing, media)` maps a listing to the wizard draft.
- [ ] Failing tests: owner PATCH small text → LIVE; price −20 % → PENDING; stranger → 404; SOLD → 409. e2e: seller opens My ads → Edit → changes description → saved, still live. Reorder-only no longer forces review (compare photo **sets**, not order — closes 1A minor). Commit `feat: edit an ad`.

### Task 2: Seller dashboard — mark sold, renew, delete, stats
**Files:** `src/lib/listing/owner.ts`, `src/app/[locale]/account/page.tsx` (My ads → cards with actions + stats), server actions; tests `tests/integration/owner-actions.test.ts`, `e2e/dashboard.spec.ts`.
**Interfaces:** `markSold(userId, id)`, `renewListing(userId, id)` (errors `not_found | not_renewable | too_soon`), `deleteListing(userId, id)` (removes storage objects), `listingStats(ids)` → `{ views, reveals, chats, favourites }` per id (one grouped query each, no N+1).
- [ ] Failing tests per Global Constraints (renew twice → too_soon; never-approved → not_renewable; stranger → not_found; delete removes media rows and files; stats counts). e2e: mark sold shows "Sold" on the ad page. Commit `feat: seller dashboard actions and stats`.

### Task 3: SEO — sitemaps, robots, hreflang, metadataBase, district pages
**Files:** `src/app/sitemap.ts` (+ `generateSitemaps`), `src/app/robots.ts`, `src/app/[locale]/layout.tsx` (metadataBase from SITE_URL), alternates on home/search/ad/wanted pages, `src/lib/seo.ts`; tests `tests/integration/sitemap.test.ts`, `tests/unit/seo.test.ts`.
**Interfaces:** `alternates(path)` → `{ canonical, languages: { en, si, ta, "x-default" } }`; sitemap shard 0 = static + type/make/model landing pages that have ≥ 1 live ad; shards 1..n = live ads, 5,000 per shard (`/en/ad/<id>/<slug>` with `alternates.languages`). Search URLs with **only** a `district` filter become indexable (canonical keeps `?district=`); every other filtered URL stays noindex.
- [ ] Failing tests: hidden/expired ads absent; landing page for a make with no live ads absent; shard count = ceil(ads/5000)+1; robots disallows /admin, /api, /account, /messages, /post. Commit `feat: sitemaps, robots and hreflang`.

### Task 4: Terms, privacy, posting rules, consent and account deletion (PDPA)
**Files:** `src/app/[locale]/{terms,privacy,rules}/page.tsx`, footer component, sign-in consent line, `src/lib/account/delete.ts`, `src/app/[locale]/account/delete/page.tsx` + action; tests `tests/integration/account-delete.test.ts`, `e2e/account-delete.spec.ts`.
**Interfaces:** `deleteAccount(userId)`; chat inbox/thread show "Deleted user" when the other party is deleted; Google sign-in of a deleted user stays refused (Phase 0 rule).
- [ ] Failing tests per Global Constraints and Review Focus 3. Commit `feat: legal pages and account deletion`.

### Task 5: Daily housekeeping cron
**Files:** `src/app/api/cron/daily/route.ts`, `src/lib/housekeeping.ts`, `vercel.json` (cron 02:30 Asia/Colombo = 21:00 UTC), `src/config.ts` (`CRON_SECRET`, required in production); tests `tests/integration/housekeeping.test.ts`.
**Interfaces:** `runHousekeeping(now)` → `{ expired, orphanPhotos, rateLimitRows, otpRows }`: LIVE past `expiresAt` → EXPIRED (seller SMS "expired, renew in My ads", max 1 per ad); unattached media older than 24 h deleted (rows + files); RateLimitHit older than 2 days and OtpCode older than 1 day deleted. Advisory lock so concurrent runs don't double-send SMS.
- [ ] Failing tests: each counter; second run returns zeros; no secret → 401. Commit `feat: daily housekeeping`.

### Task 6: Launch polish (1A/1B deferred minors) and PWA
**Files:** as listed per item; tests alongside.
- Moderation page: flags computed in batch (no per-ad N+1), comparables query uses `(makeId, modelId)`, pagination; `not_pending` → "already handled" notice instead of an error page.
- New-account daily limit made atomic (advisory lock per user around count+create).
- Upload: reject by `content-length` before reading the body; `limitInputPixels` 50 MP; picker maps non-JSON 413 to "too large".
- Wizard: specific messages for `invalid_input` / `invalid_media` / out-of-range year, mileage, price; client price cap = 5,000,000,000.
- Search filters: changing make clears model (no-JS: server drops a model that doesn't belong to the make).
- Contact box: distinct messages for 404 (ad no longer available) vs 429.
- JSON-LD `@type` by vehicle type (Car / Motorcycle / Vehicle / BusOrCoach / Boat).
- Photo picker controls ≥ 44 px.
- PWA: `app/manifest.ts`, icons, theme colour; installable on Android.
- From the 1B review: header unread badge refreshes after reading a thread (client badge polling `/api/chat/unread`, or `router.refresh()`); wanted-ad chats use "seller replied" wording and localized wanted titles in inbox/thread/submitted page; saved-search delete/save idempotent (deleteMany, P2002 handled); leasing term select clamps to admin max and `leaseSummary` guards NaN months; report rate-limit key uses the IP hash and is spent after the duplicate check; saved-searches counts run with limited concurrency; `matchingWanted` skips null make/model filters correctly and excludes the seller's own wanted ads; price-outlier comparables use VEHICLE ads only; leasing rates cached (revalidate on save); poll writes the read mark only when new messages arrived.
- [ ] A failing test for each behaviour change (unit/integration or e2e), then fix. Commit per item group.

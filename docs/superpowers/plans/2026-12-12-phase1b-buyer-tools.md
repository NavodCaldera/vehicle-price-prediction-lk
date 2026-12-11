# Phase 1B — Buyer tools (favourites, compare, reports, leasing, saved searches, chat, wanted) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A buyer can shortlist, compare, save a search, work out the monthly payment, chat with a seller and report a bad ad; a buyer can post a "Wanted" ad that sellers see.

**Architecture:** Builds on Phase 1A (`vehicle-platform`, branch `phase-1b` cut from `phase-1a`). Each feature is a small Prisma model + a `src/lib/<feature>/` service (pure rules + DB calls, unit/integration tested) + route handlers or server actions + a page/component. No websockets: chat polls every 10 s (Vercel-friendly). Text only in chat.

**Tech Stack:** Phase 1A stack. No new runtime dependencies.

**Spec:** `docs/superpowers/specs/2026-12-12-phase0-1-marketplace-design.md` (data model: Favourite, SavedSearch, ChatThread/ChatMessage, Report; flows 4, 5, 7, 8).

## Global Constraints
- Browsing, compare and the leasing calculator need no account. Favourites, saved searches, chat, reports from signed-in users and wanted ads need sign-in; posting a wanted ad needs a verified phone (same rule as vehicle ads).
- Only public ads (`canView(l, null)`) can be favourited, compared, chatted about or reported.
- Rate limits (Postgres `rateLimit`): chat messages 30/h per user; new chat threads 10/day for accounts < 7 days old, 30/day otherwise; reports 5/h per IP; wanted ads count toward the same 3/day new-account limit.
- Chat message 1–1000 chars, text only, escaped by React. A user cannot chat with themselves.
- Compare: at most **3** ads.
- Leasing: rate table is admin-editable; calculator shows "estimate only — ask the lender".
- All strings en/si/ta (si/ta keep `_review: true`). Every page mobile-first; no sideways scroll at 412 px.
- Wanted ads go through the same moderation queue (PENDING → LIVE), expire after 60 days.

## Review Focus
1. Seller deletes/sells/expires an ad that buyers favourited or are chatting about → favourites list and chat still load; the dead ad shows as unavailable, no 500. → Tasks 1, 5.
2. Two users race to open the same chat thread (double-tap "Chat") → exactly one thread. → Task 5.
3. A user opens another user's chat thread by URL → 404, never the messages. → Task 5.
4. Compare with stale/foreign/unknown ids or more than 3 → shows the valid public ones (max 3), no 500. → Task 1.
5. Leasing inputs at the edges (0 % rate, down payment ≥ price, term 12 and 84, empty price) → sane numbers, never NaN/Infinity. → Task 3.

---

### Task 1: Favourites and compare
**Files:** `prisma/schema.prisma` (+ migration `favourites`), `src/lib/favourites.ts`, `src/app/api/favourites/route.ts`, `src/components/search/favourite-button.tsx`, `src/components/compare/*`, `src/app/[locale]/favourites/page.tsx`, `src/app/[locale]/compare/page.tsx`; tests `tests/integration/favourites.test.ts`, `tests/unit/compare.test.ts`, `e2e/favourites.spec.ts`.
**Interfaces (produces):**
- `model Favourite { userId, listingId, createdAt; @@id([userId, listingId]) }`, both relations `onDelete: Cascade`.
- `toggleFavourite(userId, listingId): Promise<{ favourited: boolean }>` — throws `FavouriteError("not_found")` unless `canView(listing, null)`.
- `listFavourites(userId)` → cards incl. non-public ones flagged `unavailable: true` (sold/expired/removed shown greyed).
- `favouriteIds(userId, listingIds: string[]): Promise<Set<string>>` for hearts on cards.
- `POST /api/favourites {listingId}` → 200 `{favourited}` / 401 / 404.
- `parseCompareIds(raw: string | string[] | undefined): string[]` — split on comma, dedupe, keep first 3, `^[\w-]{1,40}$` only.
- Compare tray: `localStorage["compare"]` (max 3), "Compare (n)" bar links to `/compare?ids=a,b,c`; page shows a spec table (price, year, mileage, fuel, gearbox, engine, condition, location) for public ads only.
- [ ] Failing tests: toggle on/off; non-public ad → not_found; favourite of a since-sold ad lists as unavailable; `parseCompareIds("a,b,a,c,d")` → `["a","b","c"]`, junk ids dropped; e2e: heart an ad from search, see it at `/en/favourites`; add 2 ads to compare, open compare, both columns visible. Implement, pass, commit `feat: favourites and compare`.

### Task 2: Reports
**Files:** schema (+ migration `reports`), `src/lib/reports.ts`, `src/app/api/listings/[id]/report/route.ts`, `src/components/ad/report-dialog.tsx`, `src/app/[locale]/admin/reports/{page,actions}.ts(x)`; tests `tests/integration/reports.test.ts`, `e2e/reports.spec.ts`.
**Interfaces (produces):**
- `enum ReportReason { SCAM, SOLD, WRONG_INFO, DUPLICATE, OFFENSIVE, OTHER }`, `enum ReportStatus { OPEN, ACTIONED, DISMISSED }`, `model Report { id, listingId, reporterId?, ipHash, reason, note (≤ 500), status, createdAt, resolvedById?, resolvedAt? }`.
- `fileReport({ listingId, reporterId?, ip, reason, note }): Promise<Report>` — public ads only; one OPEN report per (listing, reporter or ipHash); 5/h per IP. **3 open reports from distinct reporters/IPs → the ad goes back to PENDING** (audit `listing.auto_hidden`).
- `resolveReport(staffId, reportId, action: "dismiss" | "take_down")` — take_down rejects the ad with reason `prohibited` (all its OPEN reports → ACTIONED, seller SMS as in rejection); dismiss → DISMISSED.
- `ipHash = sha256(AUTH_SECRET + ip)` (no raw IPs stored).
- [ ] Failing tests: report → OPEN; duplicate from same reporter → one row; 3 distinct → listing PENDING; take_down → REJECTED + reports ACTIONED; non-staff resolve → forbidden; e2e: visitor reports an ad, moderator sees it at `/en/admin/reports` and dismisses it. Commit `feat: report an ad and reports queue`.

### Task 3: Leasing calculator
**Files:** schema (+ migration `settings`), `src/lib/leasing.ts`, `src/lib/settings.ts`, `src/components/ad/leasing-calculator.tsx`, `src/app/[locale]/admin/leasing/{page,actions}.ts(x)`; tests `tests/unit/leasing.test.ts`, `tests/integration/settings.test.ts`.
**Interfaces (produces):**
- `model Setting { key String @id, value Json, updatedAt, updatedById? }`.
- `LeasingRates = { bands: { maxVehicleAgeYears: number; annualRatePct: number }[]; maxTermMonths: number }`; default `{ bands: [{3, 14}, {7, 16}, {12, 18}, {99, 21}], maxTermMonths: 84 }` (Zod-validated; `getLeasingRates()` falls back to default).
- `rateForAge(rates, ageYears): number` — first band with `ageYears <= maxVehicleAgeYears`.
- `monthlyPayment(principal: number, annualRatePct: number, months: number): number` — standard amortisation, `principal/months` at 0 %, 0 when principal ≤ 0; never NaN/Infinity; rounded to whole rupees.
- Calculator (client, on ad page for VEHICLE ads with a price): down payment (default 30 %, slider/number), term 12–84 step 12 (default 60), shows rate, monthly payment, total interest; "Estimate only…" note. Rate passed from server by vehicle age.
- Admin `/admin/leasing` (ADMIN only): edit bands as JSON-free form rows; saves via `setSetting` with audit.
- [ ] Failing tests: 5,000,000 at 14 % for 60 months → 116,341; 0 % → principal/months; principal ≤ 0 → 0; age 2 → 14, age 10 → 18, age 30 → 21; invalid saved JSON → defaults. Commit `feat: leasing calculator with admin-editable rates`.

### Task 4: Saved searches
**Files:** schema (+ migration `saved_searches`), `src/lib/search/saved.ts`, `src/app/[locale]/vehicles/[[...segments]]/save-search.tsx` + server action, `src/app/[locale]/account/saved-searches/page.tsx`; tests `tests/integration/saved-searches.test.ts`, `e2e/saved-search.spec.ts`.
**Interfaces (produces):**
- `model SavedSearch { id, userId, path String, label String, lastSeenAt DateTime, createdAt; @@unique([userId, path]) }` — `path` is the canonical `searchPath(params)` (segments + sorted query, without `page`).
- `saveSearch(userId, params: SearchParams, label)` (max 20 per user → `SavedSearchError("limit")`), `deleteSavedSearch(userId, id)`, `listSavedSearches(userId)` → each with `newCount` = LIVE ads matching published after `lastSeenAt`; `markSeen(userId, id)` when opened via `/account/saved-searches/<id>/open` (redirects to the path).
- Notifications (SMS/email alerts) are **Phase 2** (alerts); `notify` is not stored now.
- [ ] Failing tests: save twice → one row; 21st → limit; newCount counts only newer matching LIVE ads; another user's id → not found. e2e: save a search, see it listed, open it. Commit `feat: saved searches with new-ad counts`.

### Task 5: Chat
**Files:** schema (+ migration `chat`), `src/lib/chat.ts`, `src/app/api/chat/threads/route.ts` (POST start), `src/app/api/chat/threads/[id]/messages/route.ts` (GET poll ?after=, POST send), `src/app/[locale]/messages/page.tsx`, `src/app/[locale]/messages/[id]/page.tsx`, `src/components/chat/*`, header unread badge; tests `tests/integration/chat.test.ts`, `e2e/chat.spec.ts`.
**Interfaces (produces):**
- `model ChatThread { id, listingId, buyerId, sellerId, createdAt, lastMessageAt, buyerReadAt?, sellerReadAt?; @@unique([listingId, buyerId]) }`, `model ChatMessage { id, threadId, senderId, body, createdAt; @@index([threadId, createdAt]) }`; listing relation `onDelete: Cascade`.
- `startThread(buyerId, listingId)` → existing or new (upsert on unique, race-safe); errors `ChatError("not_found" | "own_listing" | "rate_limited")`; first message SMS to the seller ("New message about {title}: open {app}"), at most 10 chat SMS per seller per day.
- `sendMessage(userId, threadId, body)` — participant only (`not_found` otherwise), 1–1000 chars trimmed, 30/h per user; updates `lastMessageAt`, sender's read mark.
- `getThread(userId, threadId, after?: Date)` → messages (participant only), marks read. `inbox(userId)` → threads newest first with other party's first name or "Buyer"/"Seller", listing title/photo/availability, unread flag. `unreadCount(userId)`.
- Thread page polls every 10 s while visible. Seller phone not shown in chat.
- [ ] Failing tests: start twice (parallel) → one thread; own listing → own_listing; non-public listing → not_found; stranger read/send → not_found; empty/1001 chars → invalid; unread count flips after reading; thread on a since-sold listing still loads. e2e: buyer sends a message from the ad page, seller sees it under Messages and replies, buyer sees the reply. Commit `feat: in-app chat between buyer and seller`.

### Task 6: Wanted ads
**Files:** `src/lib/listing/wanted.ts`, `src/app/api/wanted/route.ts`, `src/app/[locale]/wanted/{page,new/page,[id]/page}.tsx`, moderation page shows WANTED, submitted page "buyers looking for this"; tests `tests/integration/wanted.test.ts`, `e2e/wanted.spec.ts`.
**Interfaces (produces):**
- `WantedAttributes` Zod: `{ vehicleType, makeId?, modelId?, yearMin?, yearMax?, budgetMaxLkr (int 1..5e9) }` (model requires make; year range swapped if reversed). Stored as `Listing{ listingType: WANTED, priceLkr: budgetMaxLkr, vehicleType, makeId, modelId, year: yearMin }`.
- `createWantedListing(userId, input)` → PENDING; same verified-phone + daily-limit rules (shared helper with vehicle ads).
- `matchingWanted(listing: { vehicleType, makeId, modelId, year, priceLkr }, take = 5)` → public WANTED ads where type matches, make/model null or equal, year in range, budget ≥ 80 % of price.
- `/wanted` lists public wanted ads (type filter), `/wanted/[id]` shows one with "Show number" and "Chat".
- [ ] Failing tests: create → PENDING with columns; matching rules (make-only wanted matches any model; budget too low excluded; other type excluded); e2e: post wanted ad, moderator approves, it shows on `/en/wanted`. Commit `feat: wanted ads`.

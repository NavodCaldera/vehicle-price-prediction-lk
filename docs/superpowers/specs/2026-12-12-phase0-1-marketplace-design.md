# Design: Phase 0 + Phase 1 — core vehicle marketplace (MVP)

Roadmap: all 13 phases are in the approved plan. This doc covers only the first launch.

## Intent
A real Sri Lankan vehicle marketplace business. Private sellers come first: posting must be faster and easier than on
any local site, and buyers must find cars quickly on a phone over 4G. Its main differentiator (price intelligence,
Phase 2) and trust features (Phase 3) plug into this foundation later, so the data model has to anticipate them now.

## Goals
- A private seller posts a vehicle ad from a phone in under 2 minutes.
- A buyer filters to a shortlist and contacts a seller in under 1 minute.
- Pages are indexable by Google (make / model / district landing pages).
- Ads are moderated before going public; spam and duplicates are caught.
- English, Sinhala and Tamil UI.

## Non-goals (later phases)
Price estimates and deal badges (P2), verification, inspections and ratings (P3), payments, boosts and dealer plans (P4),
My Garage (P5), parts, services, rentals, imports, auctions, community and jobs (P6–P11).

## Anti-goals
- Republishing scraped riyasewana ads, or copying its name, logo, look or wording.
- A desktop-first UI, or pages heavier than ~300 KB of JS on mobile.
- Exposing seller phone numbers to bots (they're revealed on tap, rate-limited).

## Constraints
- Sri Lanka PDPA 2022: privacy policy, consent for contact, delete-my-account.
- Low-end Android over 4G: Lighthouse mobile ≥ 85.
- Solo/small team budget: one VPS or Vercel + managed Postgres, under about USD 50/month at launch.

## Approaches (decided)
1. **Next.js + Postgres web app, Python pricing service later (chosen).** SEO, modern mobile UX, reuses this repo for ML.
2. Django monolith: simpler deploy, weaker UX for the upload wizard and live filters.
3. Native app first: no Google traffic, app store friction.
Chosen by the assistant, as the user handed over the how ("go with your pick").

## System
```
vehicle-platform/ (new private repo, sibling folder e:/Projects/New/vehicle-platform)
  app/[locale]/            Next.js App Router pages (en, si, ta)
  app/api/                 route handlers (upload signing, OTP, chat, reports)
  components/              UI (Tailwind + shadcn/ui)
  lib/                     db (Prisma), auth, search, sms, storage, rate-limit
  prisma/schema.prisma     + seed (makes/models from scraped data, locations)
  e2e/                     Playwright
```
Services: Postgres 16, Cloudflare R2 for photos, SMS gateway (Notify.lk) for OTP, Auth.js with a custom OTP provider,
Upstash Redis or Postgres table for rate limits. Deploy: Vercel (web) + Neon/Supabase Postgres; staging and production.

## Data model (core)
- **User**: id, phone? (unique), phoneVerifiedAt?, email? (from Google), name, email?, role (user, moderator, admin), locale, createdAt, deletedAt.
- **Listing**: id, userId, `listingType` (enum: VEHICLE, WANTED; later PART, PLATE, RENTAL, SERVICE, JOB…), status
  (DRAFT, PENDING, LIVE, REJECTED, SOLD, EXPIRED), title, description, price (LKR, int), negotiable, districtId,
  cityId, `attributes` JSONB (typed per listingType with Zod), swapAccepted, viewCount, contactCount, expiresAt
  (60 days, renewable), publishedAt, search vector (tsvector), timestamps.
- **VehicleAttributes** (Zod, stored in `attributes`): vehicleType (car, suv, van, motorcycle, three-wheeler, lorry,
  pickup, heavy-duty, tractor, bus, boat), makeId, modelId, variant?, yearOfManufacture, yearRegistered?, mileageKm,
  fuel, transmission, engineCc, bodyType?, colour?, condition (new, recondition/unregistered, used), ownersCount?.
- **Make / Model / Variant**: seeded from the scraped `listings.sqlite` distinct values, cleaned; admin-editable.
- **District / City**: all 25 districts and their main cities (seed file).
- **Media**: listingId, r2Key, width, height, order, blurred flag (for P3).
- **Favourite**, **SavedSearch** (query JSON, notify flag), **ChatThread** / **ChatMessage**, **Report** (reason,
  status), **ModerationAction**, **AuditLog**.
- Added later without migration pain: price estimate fields (P2), verification (P3), payment/boost (P4).

## Key flows
1. **Sign in:** browsing needs no account. Sign in with **Google** or **phone + 6-digit SMS OTP** (5 min TTL,
   3 attempts, 5 SMS/hour per phone and IP) → session cookie. **Posting requires a verified phone**: a Google user
   verifies their phone by OTP once, before their first ad (`User.phoneVerifiedAt`). This keeps SMS volume low and
   still proves that the number on each ad belongs to the poster.
2. **Post ad:** choose type → photos (up to 15, client-side resize to 1600px, direct-to-R2 signed upload, EXIF
   stripped) → make/model/year autocomplete → specs (type-specific fields) → price + district → preview → submit →
   PENDING. Draft autosaves.
3. **Moderation:** queue for PENDING ads; auto-checks (banned words, price outliers vs simple per-model median,
   duplicate photo hash, phone numbers in text) → approve / reject with reason → seller notified by SMS.
4. **Search:** `/[locale]/vehicles/[type]/[make]/[model]?district=&price=&year=&…` with server-side filtering on
   Postgres (indexes on type, make, model, price, year, district, publishedAt; GIN on tsvector). Sort: newest, price
   asc/desc, lowest mileage. Infinite scroll with SSR'd first page. Saved searches.
5. **Ad page:** gallery (swipe), specs, description, leasing calculator (price, down payment, term 12–84 months, static
   rate table admin-editable), contact: "Show number" (logged + rate-limited), WhatsApp deep link, in-app chat, share,
   report. JSON-LD `Vehicle` + `Offer` for SEO.
6. **Seller dashboard:** my ads by status, edit (re-moderated if price/photos change a lot), mark sold, renew, stats
   (views, number reveals, chats).
7. **Wanted ads:** buyer posts what they're looking for (make/model/budget/district); shown in a Wanted section and to
   sellers posting a matching ad.
8. **Compare:** up to 3 vehicles side by side.

## SEO & performance
SSR landing pages per type/make/model/district, `sitemap.xml` sharded, canonical URLs, hreflang for en/si/ta,
next/image via a Cloudflare image loader, no client-side JS for listing cards.

## Security & privacy
Zod validation on all inputs, CSRF via Auth.js, rate limits on OTP, reveal, chat and posting (3 ads/day for new
accounts), photo MIME/size checks, admin routes role-guarded, account deletion removes personal data within 30 days.

## Testing
- Vitest: Zod schemas, search query builder, leasing calculator, moderation rules, rate limiter.
- Playwright: sign in (OTP stubbed) → post ad → moderate → find in search with filters → reveal number → chat.
- Lighthouse CI on home, search and ad pages (mobile ≥ 85).

## Phase 0 exit
OTP sign-in on staging; CI (lint, typecheck, Vitest, Playwright) green; seeds loaded.

## Phase 1 exit
Public launch with terms/privacy; 1,000 live ads from real sellers (outreach, Facebook groups, dealers' private
stock); moderation turnaround under 2 hours in daytime.

## Calls made by the assistant (check these)
- Brand name and domain: **open**, placeholder `APP_NAME` in config until the user picks one.
- New repo as a sibling folder, private on GitHub.
- Vercel + Neon Postgres + Cloudflare R2 + Notify.lk for launch (swappable).
- Ads expire after 60 days; new accounts limited to 3 ads/day; up to 15 photos.
- Chat is in-app text only (no images) in Phase 1.

## Left to the builder
Component structure, exact index choices, styling details, copy (to be reviewed), seed-cleaning rules for makes/models.

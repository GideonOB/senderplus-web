# Deployment after the workspace move

## Customer app on Netlify

Root `netlify.toml` explicitly describes the existing customer deployment:

| Setting | Value |
| --- | --- |
| Base/install directory | Repository root (`.`) |
| Build command | `npm run build` |
| Publish directory | `dist` at repository root |
| Source | `apps/customer-web/` |
| Build environment | Existing `VITE_API_BASE_URL` |

Vite writes the customer bundle to root `dist/` for compatibility with the existing
site. No site URL or API URL changes are required by this move. Node 22 is selected
by root `.nvmrc`; ensure a dashboard `NODE_VERSION` override does not select an older
unsupported version. JavaScript installation uses the root workspace lockfile.

The customer app's `public/_redirects` is copied into `dist/` as before, retaining
SPA routing. Verify `/login`, `/submit`, and `/track` direct navigation in the
deployment preview before merging. No hosting settings were changed by this PR.

Future operations hosting must use its own configuration and output directory;
it must not publish or overwrite the customer `dist/`. Native Expo releases have
a separate build/release process. The root default build will remain customer-only.

## Django on Render

Keep the existing `senderplus-django-api` service rooted at `backend/`. Existing
service paths and database connection remain applicable. The authentication phase
adds dependencies, an additive Django migration and opt-in environment variables;
follow [authentication.md](authentication.md) before deployment. No live configuration
or production data has been changed during implementation. Do not create a second
API for each client.

## Booking-account and tracking release

Follow the [delivery rollout order](deliveries.md#compatibility-and-rollout) for the additive
migrations and API-first release. Verify the signed-out tracking
flow, private delivery routes and behavior with a cached older client bundle.

## Environment file locations

| Consumer | Example | Local file |
| --- | --- | --- |
| Customer Vite app | `apps/customer-web/.env.example` | `apps/customer-web/.env` |
| Django API | `backend/.env.example` | `backend/.env` |
| Future driver/operations apps | Add alongside each implementation | App-specific |

Move any existing local frontend `.env*` files from root to `apps/customer-web/`.
Hosted environment variables are still inherited by the workspace build command.
Backend secrets must never appear in client environment files or public bundles.
The example files include Supabase variables for the staged authentication rollout.
Keep the frontend on `legacy` until the API and project are verified; the backend
Supabase authentication switch also defaults to disabled.

## Verification

Run `npm ci`, activate a Python environment with `backend/requirements.txt`, and
run `npm run quality-gate` with a customer `VITE_API_BASE_URL` configured.
`scripts/test_backend.py` uses SQLite and in-memory email instead of any configured
hosted database or mail service. GitHub Actions runs frontend and backend checks
separately without deployment credentials.

The April evaluation in `docs/archive/` is historical and is not the source of truth
for current file locations or feature status.

## Prompt 1 hosted smoke test

1. Apply the additive account and package migrations on Render, then deploy
   Django before the Netlify customer bundle. Keep existing authentication
   and database configuration. Optionally set `BOOKING_SUPPORTED_AREAS` to
   `<confirmed area>,<another confirmed area>`. Keep existing credentials
   in their current settings. Add the approved `/auth/recovery**` URL to
   Supabase and retain the existing confirmation callback and email provider.
2. With disposable test accounts, sign up without gender or address, confirm
   through a real inbox, recover via the same browser and verify the new
   password. Repeat with an expired or used link and another browser. Request
   a fresh link there. Verify the ordinary legacy linking flow with separate
   disposable credentials. Use administrator assistance for privileged accounts.
3. Test earlier campus and doorstep receipts alongside new general bookings. Check actual
   pickup/drop-off and contact snapshots, optional instructions, unknown versus
   known weight, deliberate GHS value, and staff clarification. Do not use
   real customer records or schedule actual pickups for this check.
4. Interrupt a submission after sending and retry. Confirm one tracking ID,
   reopening after refresh, and a useful response to a direct success URL
   without a receipt. Check that a second account cannot access the booking
   detail or photo and public tracking exposes only status fields.
5. Use an authorized dispatcher test account for the two service-specific status sequences.
   Verify customers cannot change status. Record mobile device, browser and
   network evidence before marking hosted acceptance complete.

## Prompt 2 rollout and hosted smoke test

1. Apply `packages.0004_customer_experience` and `packages.0005_booking_regions`
   on Render before shipping the API. Deploy the frontend after API health
   checks. The migrations add private address/support tables, constraints,
   indexes and optional region fields. Keep the expanded schema on rollback
   to retain saved addresses and support conversations. An older frontend can
   continue using Prompt 1 endpoints. A Prompt 2 frontend needs the new API.
2. Optional Render environment variables are `CUSTOMER_SUPPORT_PHONE`
   (`<confirmed international phone>`), `CUSTOMER_SUPPORT_EMAIL`
   (`<confirmed mailbox>`) and `CUSTOMER_SUPPORT_HOURS`
   (`<confirmed hours and timezone>`). Leave unknown channels empty.
   Assign the Django support permissions documented in [Deliveries](deliveries.md#support)
   only to authorized staff. Actual coverage, response hours and commercial
   cancellation/refund rules remain operator decisions.
3. Carry forward the [Prompt 1 hosted smoke test](#prompt-1-hosted-smoke-test),
   including actual Supabase recovery email, account linking, legacy workflows,
   new general bookings, all booker roles, unknown weight, retries and private photo access.
4. Confirm a test customer sees only their dashboard counts and filtered
   deliveries. Save the pickup and delivery addresses separately, retry a save,
   set/delete a default and reuse an address on both sides of a general booking. Check that
   existing booking snapshots and the profile retain their original values.
5. Open a copied tracking link signed out. Check both stage sets, the recorded
   update timestamp, an interrupted refresh, the print layout and private data
   denial using a second account. Exercise the clipboard/share fallback.
6. Create and retry a support request, add a follow-up and have authorized
   staff reply and record a separate internal note. Verify only the reply
   reaches the customer. Check cancellation/address-change requests leave the
   booking unchanged. Record actual device, browser and network evidence.

## Prompt 3 release

Follow the [customer release configuration and smoke checklist](customer-release.md)
for the private bucket, backend-only credentials, additive migrations, coordinated
release, cleanup and manual Gmail test. Hosted acceptance and physical-device
verification for all three prompts remain open.

## General booking and dashboard rollout

1. Back up the business database and rehearse the upgrade on an isolated
   PostgreSQL copy. Include a pre-change booking with an existing key, a private
   photo reference and a non-initial legacy status. From `backend/`, run
   `python manage.py migrate --plan`, then `python manage.py migrate`. Confirm
   `packages.0007_general_bookings_and_business_profiles` is applied after
   the private-media migrations. Historical classification should be null.
2. Deploy the Django API first. Using a controlled account, check
   `GET /business-profiles`, `GET /dashboard`, an old receipt lookup/replay and
   a general booking with an explicitly unknown weight. The existing Render
   database, Supabase Auth project and private bucket serve this release.
3. Release the customer bundle after the API checks. Review `/home`, `/submit`,
   an owner-only receipt and a signed-out tracking link. The hero image
   variants and fonts ship with the bundle. Reopen an earlier pending draft
   before starting a new booking on the same device. Check a cached legacy
   client against the upgraded API and refresh it to view general tracking.
4. Test a personal booking and a business booking for each party choice.
   Change the collection contact, switch the booking role, interrupt a request,
   and verify one receipt and one explicit business save. Test two accounts,
   edit and remove a saved business, and compare the original receipt. Use
   staff access to verify the general stages, both legacy stage sets, and
   clarification for unknown weight or bulky parcels.
5. Retain the expanded schema and the general-aware API if the frontend needs
   to roll back. A previous API cannot interpret general bookings. Restore
   service with a forward fix once customers have used the new workflow.

The hosted Render/Netlify/Supabase account and private-media checks, controlled
Gmail booking-email receipt, and physical Android Chrome and iPhone Safari
acceptance require separate evidence. The booking-email processor is still
manual. [Customer release checklist](customer-release.md)

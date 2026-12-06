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
3. Book campus and doorstep deliveries as sender and recipient. Check actual
   pickup/drop-off and contact snapshots, campus-only fields, unknown versus
   known weight, deliberate GHS value, and staff clarification. Do not use
   real customer records or schedule actual pickups for this check.
4. Interrupt a submission after sending and retry. Confirm one tracking ID,
   reopening after refresh, and a useful response to a direct success URL
   without a receipt. Check that a second account cannot access the booking
   detail or photo and public tracking exposes only status fields.
5. Use a staff test account for the two service-specific status sequences.
   Verify customers cannot change status. Record mobile device, browser and
   network evidence before marking hosted acceptance complete.

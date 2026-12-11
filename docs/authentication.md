# Authentication rollout

Supabase provides customer email/password identity and Django enforces business
roles. Legacy sign-in remains available with `VITE_AUTH_PROVIDER=legacy`. Prompt 1
adds self-service recovery and customer account linking without changing live
configuration or production records.

Senderplus project: `https://qssrvrhizirzcsygqpfg.supabase.co`. Existing hosted signup email and sign-in were reported working. Recovery email
and the new hosted flows still need a controlled smoke test.

## Responsibilities and permissions

- Supabase manages passwords, email confirmation and refreshable sessions.
- Django validates ES256/RS256 signatures against project JWKS, issuer,
  `authenticated` audience, expiry and subject. HS256/anonymous users are rejected.
- `/auth/session` also queries Supabase Auth to confirm the verified email before
  creating the Django identity mapping and customer profile.
- Render PostgreSQL stores the unique Supabase subject mapping and business roles.
  JWT `user_metadata`, `app_metadata` and submitted profile fields cannot grant roles.
- API permissions use current Django roles and `User.is_active`. Disabling that
  user immediately blocks application API access, including existing JWTs.
- Only Django superusers may edit business roles through Django admin. Its standard
  change log records those edits. A business `admin` role does not grant admin-site
  login or `is_superuser`.

| Role | Permission supplied in this phase |
| --- | --- |
| Customer | Own profile; default for new and existing users |
| Driver | Vehicle access when the driver, vehicle and pairing all have current approvals |
| Dispatcher | Existing package status-advance endpoint |
| Manager | Existing package status-advance endpoint |
| Admin | Existing package status-advance endpoint; no role-management API |

Multiple roles are allowed. For a legacy delivery operator who previously relied on
`is_staff`, a superuser should open **Users** in Django admin, select that
operator and grant **Packages → Package → Can advance delivery status**
(`packages.advance_package_status`) under **User permissions**. Grant it only
to confirmed operators. Vetting reviewers need only their driver admin permissions.

The dashboard, deliveries, saved addresses and support history
are scoped to the signed-in Django account. Staff support access uses explicit
Django admin permissions. Guest tracking and the compatibility booking path are
described in [Deliveries](deliveries.md). Assignments, branch scope and
operational audit events remain separate work.

## Configure Supabase before activation

1. Reuse the existing Senderplus project and its working Auth email configuration.
2. Enable email/password sign-in with email confirmation. Use an asymmetric signing
   key (ES256 preferred, RS256 supported). Set minimum password length to at least
   eight, require the current password for changes, and enable secure password
   change/reauthentication. Review the JWT lifetime; 15 minutes is a reasonable
   starting point for this application.
3. Configure custom SMTP before inviting testers outside the Supabase organization.
   Default mail has recipient/send limits. Keep confirmation enabled and test
   signup, resend and password-change emails with real inboxes.
4. Keep Site URL on the approved customer origin. Allow confirmation callback URLs
   including the `next` query string, plus separate recovery callback URLs. Example patterns:
   `https://senderplus.netlify.app/auth/callback**` and
   `http://localhost:5173/auth/callback**`. Add the recovery equivalents
   `https://senderplus.netlify.app/auth/recovery**` and
   `http://localhost:5173/auth/recovery**` for approved origins. The Supabase SDK
   may append a flow ID. Match the actual browser origin;
   `localhost` and `127.0.0.1` differ. Add only approved preview origins.
   The app builds callback URLs itself and allowlists internal `next` destinations.
5. Use the standard confirmation-link template. PKCE confirmation must open in
   the signup browser. If confirmation happens elsewhere, return to the original
   browser or sign in with the confirmed email/password.
6. Retrieve the project's **publishable** key (`sb_publishable_…`). This phase
   needs no secret or service-role key. Never put privileged keys in frontend
   variables, source control, screenshots or chat.

The Data API may stay disabled. Delivery tables stay in Render; there are no
Supabase business-table migrations. Private Storage buckets/policies come later.

## Environment variables

| Environment | Variable | Value |
| --- | --- | --- |
| Render `senderplus-django-api` | `SUPABASE_URL` | `https://qssrvrhizirzcsygqpfg.supabase.co` |
| Render | `SUPABASE_PUBLISHABLE_KEY` | Senderplus publishable key |
| Render | `SUPABASE_AUTH_ENABLED` | `True` after migrations and project verification |
| Customer development / Netlify | `VITE_SUPABASE_URL` | Same project URL |
| Customer development / Netlify | `VITE_SUPABASE_PUBLISHABLE_KEY` | Same publishable key |
| Customer development / Netlify | `VITE_AUTH_PROVIDER` | `supabase` for pilot; otherwise `legacy` |

Keep `DATABASE_URL` on Render PostgreSQL 18 and `VITE_API_BASE_URL` on Django.
Existing CORS/CSRF configuration still applies. Frontend environment changes need
a rebuild. Future clients use the same identity/API contract with separate builds.

## Deployment and existing accounts

1. Review and merge the PR, install dependencies, and run `python manage.py migrate`
   against the intended Render database **before** the updated API starts.
   Migration `accounts.0005` creates identity/role tables and gives existing users
   a customer role while retaining existing staff privileges.
2. Configure and verify Supabase, then enable backend Supabase auth while leaving
   the live frontend on legacy authentication.
3. Test a dedicated Supabase-enabled customer preview with new test accounts.
   Existing Django credentials are not automatically copied.
4. To migrate an ordinary customer, obtain a legacy `Token` through the normal
   verified login and a Supabase access token through confirmed email/password
   sign-in. POST `/auth/link-supabase` with the legacy token in the Authorization
   header and JSON `{ "access_token": "<Supabase access token>" }`.
   Both accounts need the same verified email. This preserves the Django user,
   profile and roles and retires legacy passwords, tokens, codes and trusted devices.
   The web linking form obtains legacy proof by checking the previous password
   and the legacy email device-verification code. Test with a disposable account
   first. Staff, superusers and Django dispatcher, manager and admin roles require
   a separately reviewed administrator-assisted migration. This endpoint rejects
   them without modifying roles or sign-in credentials.
5. Complete the migration plan before switching the live customer frontend.
   Email matches alone return `409 account_link_required` and never link accounts.

Rolling the frontend back to `legacy` only helps users who have not migrated.
Linked users still need a Supabase-enabled client/backend; a flag does not restore
retired credentials. Keep a Supabase entry point available during a mixed pilot.
Do not reverse the identity migration or disable Supabase after linking accounts
without a separate recovery plan.

## Session behaviour and remaining work

- The web SDK owns browser session persistence/refresh. Django receives access
  JWTs; this flow sends neither passwords nor refresh tokens to Django.
- Protected pages await restoration and the API profile. Failed requests offer
  retry; stale responses cannot undo sign-out or replace a newer session. Profile
  refresh keeps authenticated pages mounted.
- Sign-out targets the current session. Issued access JWTs may remain usable until
  expiry: local verification is not per-request revocation checking. Use Django
  account disablement for immediate application access removal. JWKS are cached
  for five minutes; account for Supabase's caches during key rotation.
- Staff MFA and email-change/account-deletion synchronization remain pre-launch work.
- Signup metadata seeds validated profile fields once; later edits stay in Django.
- Private-photo grants are issued by Django and scoped to the current booking or profile account.

Run `npm run test:customer`, `python scripts/test_backend.py`, `npm run lint`, and
build each provider mode. For browser checks, install Chromium with
`npx playwright install chromium` and run `npm run test:auth-browser`.
GitHub Actions also runs this browser suite; local browser launch may be restricted
in managed workspaces. Tests use local JWT keys, mocked Auth responses, SQLite
and in-memory email. Before activation, verify real signup/confirmation, login,
reload, expiry/refresh, password email, logout, disabled-user rejection and role
revocation against the Senderplus project.

## Password recovery and profile changes

Supabase mode includes **Forgot password** on sign-in. The app calls
`resetPasswordForEmail` with a fixed same-origin recovery callback. Keep the
current SMTP setup and confirm that the reset template uses Supabase's generated
confirmation URL. The response uses the same success wording whether or not the
email can receive a reset link. The callback exchanges the one-time PKCE code
with the original browser's verifier. It uses an isolated in-memory recovery
session for `updateUser` and ends that session on success.

Open the email in the browser where the request started. If a link is opened
elsewhere, expires, has been used, or the browser data is cleared, request a
fresh link in the browser you want to use. Close and reopen the recovery flow
with a fresh link if the callback page is reloaded before the password is updated.
Recovery does not consume a redirect destination from the link. The existing
email-confirmation callback continues to allow only safe internal destinations.

Name, email, password and phone are sufficient for signup. Gender and address
are optional. The browser accepts international numbers with an explicit `+`
country code, and Ghana numbers may also be entered in local form. First sign-in
normalizes supplied phone metadata while allowing missing metadata for older
identities. Existing Django profile values are preserved. Changing a phone
normalizes it, while unrelated edits can leave older formats untouched.

## Upstream references

- [JWT verification](https://supabase.com/docs/guides/auth/jwts)
- [Signing keys](https://supabase.com/docs/guides/auth/signing-keys)
- [Password security](https://supabase.com/docs/guides/auth/password-security)
- [Custom SMTP](https://supabase.com/docs/guides/auth/auth-smtp)
- [Redirect URLs](https://supabase.com/docs/guides/auth/redirect-urls)
- [Password reset API](https://supabase.com/docs/reference/javascript/auth-resetpasswordforemail)
- [PKCE flow](https://supabase.com/docs/guides/auth/sessions/pkce-flow)

## Private profile photos

`POST /auth/profile/photo` replaces the signed-in account’s photo with one
multipart `profile_picture`. `GET /auth/profile/photo` issues a short-lived
read grant and `DELETE /auth/profile/photo` detaches the image. The profile
returns `profile_photo_state`, and the historical URL field returns null.
Regular profile edits use `PATCH /auth/profile`. Booking SMTP is independent
of both legacy Django verification mail and Supabase recovery mail. See
[Customer release](customer-release.md) for operations and rollout.

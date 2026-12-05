# Customer app completion plan: three implementation prompts

Created: 5 December 2026  
Repository: GideonOB/senderplus-web  
Baseline: main commit `0afaa1b6620e934d6e794ceaa970baf6a642370d` (merged PR #52)  
Current priority: complete and verify the customer web app before starting the driver app.

## Purpose and scope

Use this document to finish the existing customer app in three substantial, sequential implementation batches. Each batch should produce a reviewable pull request, working frontend and backend changes, appropriate tests, and deployment notes. Three prompts define the scope; they do not guarantee that no follow-up fixes will be necessary.

The immediate target is a reliable customer app for a controlled pilot. Passing the customer acceptance checks is the gate for beginning driver-app development. Public launch additionally requires confirmed commercial rules, production email, and the wider launch checks in the [product roadmap](build-roadmap.md).

Customer-facing backend work is included. Driver screens, a separate operations dashboard, driver assignments, live driver location, two-way driver voice/text conversations, native app-store releases, and full driver offline synchronization remain in the wider roadmap. They need later integration tests. Customer draft recovery is included here. Staff-controlled test updates can exercise customer tracking before a driver app exists.

This sequence takes precedence over the earlier proposal to build driver assignments immediately after booking ownership.

## Starting position

| Item | Evidence and current status |
| --- | --- |
| Customer web app and Django API | Implemented in the monorepo. Customer web is in `apps/customer-web/`; API is in `backend/`. |
| Authentication and email | Supabase Auth and Django business roles are implemented. Gideon reported receiving a signup email and signing in with a new account. Password recovery and the older-account linking problem still need attention. |
| Booking and tracking | Gideon reported successful package submission and tracking. Booking-account ownership and private My deliveries are implemented. |
| Tracking photo and demo button | [PR #52](https://github.com/GideonOB/senderplus-web/pull/52) is merged. It adds an account-checked photo request and removes Advance Status from customer tracking. Its 98 automated tests passed; hosted verification of the existing customer's photo is still to be recorded. |
| Media | Cloudinary code remains. Private Supabase Storage replacement is planned in Prompt 3; the photo-display fix did not perform that replacement. |
| Current gaps from source review | Booking phone input truncates at ten digits and uses US formatting; there is no Forgot password flow; support contains placeholder contacts; Home is mainly promotional; booking confirmation contains demo wording. |
| Driver and operations clients | Planning folders only. Keep these builds on hold during the customer completion work. |

Render PostgreSQL 18 remains the business database. Supabase is the chosen identity and private-media provider; Django remains responsible for business permissions. No new paid service is authorized.

## How to use the prompts

1. Start with the latest main branch and read this document, applicable repository instructions, and the linked technical documentation.
2. Use the common instructions below together with one numbered prompt. Start with Prompt 1.
3. Implement the batch, run meaningful checks, and open a PR with the result and any remaining setup requirements.
4. Merge after review, deploy, and record hosted acceptance evidence. Start the next batch when the preceding gate passes. Record any explicitly accepted deferral.
5. Update this document in every implementation PR. A code merge, a successful build, and a successful hosted check are separate facts.
6. Keep blocked items unchecked. State exactly what input or access is missing and continue independent work.

## Progress tracker

| Batch | Implementation | PR | Automated checks | Hosted acceptance |
| --- | --- | --- | --- | --- |
| Baseline tracking/photo fix | Merged | #52 | Passed: 98 tests | Pending confirmation |
| 1. Reliable accounts and bookings | Not started | — | Pending | Pending |
| 2. Complete customer experience | Not started | — | Pending | Pending |
| 3. Secure media and release readiness | Not started | — | Pending | Pending |

For each batch, add the final commit, PR link, deployment identifier or URL, test results, remaining issues, and the date/person confirming hosted checks.

## Decisions and setup still needed

| Input | Owner | Safe approach until confirmed |
| --- | --- | --- |
| Support phone, WhatsApp number, mailbox and hours | Gideon | Remove invented contact details. Build working in-app requests and show only configured contact channels. |
| Service areas, pickup/delivery windows and permitted goods | Gideon | Keep rules configurable; do not promise coverage or timings that have not been approved. |
| Delivery prices, quotation process and payment method | Gideon | Distinguish parcel value from delivery charge. Use an honest quotation/request state where appropriate; do not imply payment succeeded or a service is free. |
| Cancellation, changes and refund rules | Gideon | Offer a support request for changes until rules are confirmed. Do not delete deliveries or automatically promise refunds. |
| Storage configuration and upload limits | Developer documents; Gideon supplies missing settings | Continue local/mocked development. Record proposed limits and backend-only configuration; do not expose secrets in the frontend. |
| Booking-email sender and retry processing | Developer documents; Gideon confirms the sender | Supabase authentication SMTP does not automatically send Django booking emails. Configure and verify that separate path explicitly. |
| Legacy privileged-account migration | Gideon with an authorized administrator | Preserve access and roles. Never link staff/superuser accounts merely because an email matches. |
| Real-device and Ghana network testing | Gideon coordinates testers | Record actual device/browser/network results separately from automated browser tests. |

Missing business decisions do not block unrelated engineering. Public launch remains gated on resolving them.

## Common instructions for all three prompts

Use this block before the selected numbered prompt.

```text
Work in GideonOB/senderplus-web, the application repository. Read
docs/customer-app-completion-plan.md, docs/build-roadmap.md,
docs/architecture.md, docs/authentication.md, docs/deliveries.md,
docs/deployment.md and any applicable AGENTS.md instructions.

Customer readiness is the current priority. Implement only the selected batch
and its necessary shared-backend work. Preserve the current monorepo layout,
working Supabase sign-in, Django role enforcement and Render PostgreSQL data.
Keep driver-mobile and operations-web builds on hold.

Inspect the current implementation first. Prefer existing components and API
contracts. Use additive migrations and preserve customer accounts, deliveries
and ownership links. Keep old/guest deliveries unclaimed unless a separately
authorized verification process establishes access.

Enforce all permissions on the server. Tracking codes are not proof of account
ownership. Public tracking must not reveal contacts, addresses, photo URLs or
other private fields. Customers must not acquire driver/staff privileges or
update operational delivery status.

Use no new paid services. Keep secrets in the backend/configuration appropriate
to their purpose. Document required Render, Netlify or Supabase settings with
placeholders, never real secret values. Apply only setup changes authorized in
the current session; do not weaken authentication to make testing easier.

Check the current official documentation when implementing provider-specific
Auth or Storage APIs. Do not invent support details, prices, delivery guarantees,
payment confirmations or business rules. Ask for missing decisions only when
needed; continue work that does not depend on the answer.

Deliver working flows and meaningful regression tests. Test failure, retry,
expired-session and cross-account cases, not just the happy path. Use isolated
test data; distinguish mocked tests, hosted checks and real-device tests.

Open a focused PR. Include the concrete behavior change, migration and deployment
order, verification results, and any rollback/compatibility notes. Do not merge
automatically. Update the progress tracker and relevant technical docs.
If something is blocked or unverified, leave it pending and explain why.
```

## Prompt 1 — Reliable accounts and bookings

**Outcome:** a customer can recover access, enter accurate details, review a booking, submit it once, and retrieve the resulting delivery even after a network problem.

```text
Implement Batch 1 of docs/customer-app-completion-plan.md, following its common
instructions. Complete the account-recovery and booking-reliability foundation.

1. Ghana phone numbers and validation
   - Replace the booking form's ten-digit US formatter. Accept supported local
     0-prefixed and +233 forms without silently truncating or changing a number.
     Normalize consistently across signup, profile and bookings; validate in
     Django as well as the browser.
   - Reject invalid/empty required fields, non-positive weights and negative
     declared values. Document any maximums rather than inventing business limits.
   - Label parcel value in GHS and distinguish it from delivery charges.
     Display server field errors beside their inputs with accessible labels.

2. Account recovery
   - Implement Forgot password and a complete Supabase recovery callback/reset
     flow. Test expired, reused and invalid links and recovery across browsers.
     Provide a clear way to request a fresh link where a flow cannot continue.
   - Preserve email confirmation and safe redirect handling. Make errors
     actionable and avoid disclosing whether an arbitrary email has an account.
   - Improve existing-customer account linking using proof of both identities.
     Do not auto-link by email alone, change roles or bypass verification.
     Keep privileged accounts on an explicit administrator-assisted path,
     document that path, and do not link a real privileged account automatically.

3. Booking form and confirmation
   - Offer editable sender details from the signed-in profile; allow booking
     on another person's behalf without changing the booking-account owner.
   - Add a review step, photo preview, remove/replace controls and clear progress.
   - Preserve unfinished form data in account-scoped drafts with documented
     expiry and logout/account-switch cleanup. Never include passwords or tokens
     in drafts. Clearly require photo reselection if files are not persisted.
   - Provide a durable, authenticated booking confirmation/detail URL that works
     when reopened, without relying only on React navigation state.
     Direct visits without a completed booking must not claim success.

4. Submission reliability
   - Implement server-enforced idempotent booking creation scoped to the account.
     Retries of the same logical request return the original booking; reusing a
     key for different content fails clearly. Include photo identity/content in
     the consistency rules. Test concurrent duplicate requests using PostgreSQL.
   - Reuse the same request key after an uncertain timeout. Clear it only when
     appropriate for a new booking. Disable duplicate clicks and handle offline,
     timeout, validation and expired-session failures without losing the form.
   - Preserve or explicitly document compatibility for existing guest/API callers.
     Keep the customer UI authenticated and ownership server-assigned.

Run the applicable unit, Django, browser, lint, build and migration checks.
Provide deployment notes and a hosted smoke-test checklist. Update this plan
and open the Batch 1 PR.
```

### Batch 1 acceptance

- [ ] Local and +233 phone formats survive entry, review, submission and retrieval correctly.
- [ ] Invalid values receive useful frontend and backend errors.
- [ ] Password recovery succeeds; expired/reused links offer safe recovery.
- [ ] Customer account linking requires verified identity proof; privileged roles remain protected.
- [ ] Sender autofill is editable, and booking ownership cannot be spoofed.
- [ ] Drafts recover correctly and do not appear after another account signs in.
- [ ] Double clicks, concurrent requests and timeout retries create one booking.
- [ ] Permanent booking links reopen correctly; invalid direct success-page visits do not imply a booking.
- [ ] Existing authentication, public tracking and private delivery-access tests remain green.
- [ ] Hosted verification is recorded before Batch 2 starts.

## Prompt 2 — Complete customer experience

**Outcome:** customers can find their deliveries, reuse addresses, share public status, and obtain help through a consistent mobile-friendly interface.

```text
Implement Batch 2 of docs/customer-app-completion-plan.md after the Batch 1 gate.
Follow the common instructions and reuse the completed booking/recovery flows.

1. Customer Home and My deliveries
   - Turn the signed-in Home page into a useful dashboard showing actual active
     deliveries, recent bookings, next actions and meaningful empty states.
   - Add account-scoped, server-side search and status filters with pagination.
     Derive counts from authorized data; avoid downloading all records.

2. Saved addresses
   - Add owned saved addresses with sensible labels and optional defaults.
     Support GhanaPostGPS text, town/region, campus/hall, landmarks and instructions.
   - Use the selected address as an editable booking snapshot. Editing or deleting
     a saved address must not rewrite past deliveries.
   - Keep manual entry usable; do not require a paid maps integration or an
     unvalidated GhanaPostGPS wrapper for this batch.

3. Confirmation and tracking
   - Add copyable tracking codes and shareable public tracking links.
     Shared links must not contain tokens or disclose private booking data.
   - Refresh current status while the page is visible, with bounded polling,
     backoff and manual retry. Show the actual last-updated time and stale/error
     state. Cancel requests appropriately on navigation, logout or account change.
   - Keep the owner's photo/private details accessible through authorized paths.
     Explain statuses clearly. Display only real event history; do not invent
     milestone timestamps, driver locations or arrival estimates.
   - Remove demo copy. Provide a useful booking confirmation/print view without
     representing it as a paid receipt when payment has not been confirmed.

4. Support
   - Replace placeholder phone/email/hours with confirmed configuration.
     Provide public help and account-recovery guidance for signed-out visitors.
   - Implement persistent customer support requests, optionally linked to an
     owned delivery, with a reference, customer-visible status and reply history.
     Allow authorized staff to handle them through a minimal internal Django
     workflow. Separate internal notes from customer-visible replies.
   - Enforce ownership, staff permissions, pagination and abuse controls.
     A tracking code alone must not grant private support access.
   - Represent cancellation/address-change requests honestly until service rules
     authorize automatic changes. Preserve booking history.

5. Consistent customer design
   - Standardize navigation, labels, forms, buttons, loading/error states and
     Sender+ colours (#77C4E0 teal and #B22222 red).
   - Add helpful not-found handling. Check keyboard navigation, input labels,
     contrast, touch targets, small screens and phone keyboard behavior.
   - Ensure the new dashboard, addresses, support and tracking work together
     without introducing customer access to operational status controls.

Run meaningful automated and responsive-browser checks. Record real-device
checks separately, update this plan, and open the Batch 2 PR with deployment
instructions and any business configuration still needed.
```

### Batch 2 acceptance

- [ ] Home displays the signed-in customer's real deliveries and useful empty states.
- [ ] Search, filters, counts and pagination cannot expose another account's data.
- [ ] Saved addresses are private; changing them does not alter existing bookings.
- [ ] Shared tracking links work signed out and reveal public status only.
- [ ] Refresh/retry behavior handles slow connections without excessive requests or stale private content.
- [ ] Confirmations contain useful real information and no demo promises or false payment receipt.
- [ ] Support requests are saved, actionable by authorized staff and visible only to permitted people.
- [ ] Signed-out customers can reach genuine help; contact details are confirmed or omitted.
- [ ] Navigation, visual styling and accessibility are consistent across customer pages.
- [ ] Hosted verification is recorded before Batch 3 starts.

## Prompt 3 — Secure media and release readiness

**Outcome:** media and notifications work reliably, customer data stays private, and the complete customer journey is ready for a controlled pilot.

```text
Implement Batch 3 of docs/customer-app-completion-plan.md after the Batch 2 gate.
Follow the common instructions and finish customer media and release verification.

1. Private Supabase media
   - Replace package/profile Cloudinary usage with private Supabase Storage.
     Retain ownership, metadata and delivery associations in Render PostgreSQL.
   - Django must check the requesting account before granting short-lived upload
     or download access. Bind uploads to the authorized purpose and account.
     Reject arbitrary object paths, foreign uploads and unvalidated attachments.
     Supabase RLS cannot directly query the separate Render delivery tables.
   - Store durable object references, not expiring signed URLs, in the database.
     Refresh expired display URLs through authorized API requests.
   - Validate actual file type, byte size and image dimensions on the server;
     implement photo compression, orientation handling, useful progress, retry
     and clear oversized/unsupported-file errors.
   - Track incomplete uploads and provide a documented cleanup process.
     Keep profile replacement/removal consistent with stored metadata.
   - Preserve accounts and delivery records. Old Cloudinary assets do not need
     migration, but handle unavailable historical photos clearly.
   - Document coordinated frontend/backend/storage rollout and rollback.
     Verify the replacement before removing Cloudinary dependencies and obsolete
     environment variables. Do not expose privileged keys in VITE_* variables.

2. Booking notifications
   - Implement a durable booking confirmation in the app and the agreed
     transactional booking-email path, with deduplication and visible failures.
   - Preserve the booking if an email fails. Make sending and retries verifiable;
     document exactly how retry processing runs during free testing and launch.
     Do not claim a queue is processing merely because a worker command exists.
   - Supabase SMTP currently serves authentication emails; explicitly configure
     and verify Django's booking-email path. Never silently enable paid email,
     SMS, push or worker services.
   - Use real configured senders and safe links. Honor notification preferences
     where appropriate and keep private details out of public notifications.
   - Retain the roadmap requirement to replace Gmail SMTP with an approved
     transactional sender and verified domain before public launch.

3. Customer quality and security checks
   - Test account recovery, booking, media, history, public/private tracking,
     support, retries, expired sessions and logout/account switching end to end.
   - Test cross-account API and media access directly, not just hidden controls.
     Retest customer denial of operational status and staff-only actions.
   - Review upload/booking/tracking/support abuse controls and public identifiers.
     Strengthen new tracking identifiers if needed while preserving existing links.
   - Check private-data caching, sensitive logging, secret placement and relevant
     dependencies. Fix material issues in scope and record remaining launch risks.
   - Measure initial load, large-photo behavior and API queries on realistic data.
     Keep growing lists paginated and indexes appropriate to actual queries.
   - Provide a real-device checklist for Android Chrome and iPhone Safari,
     including slow/interrupted connectivity, keyboard use and image upload.

4. Release evidence
   - Document migrations, required configuration names, deployment order,
     restoration/rollback and any manual processing needed in the test setup.
   - Run the repository checks and record what was actually tested.
     Mark unavailable live credentials/devices as pending, not passed.
   - Update this plan and the broader roadmap with implemented, deployed and
     verified states. List unresolved commercial configuration separately.
   - Open the Batch 3 PR. Do not enable public launch or claim that live driver
     location, messaging, payments or app-store delivery have been completed.
```

### Batch 3 acceptance

- [ ] New parcel and profile photos use private Supabase Storage with verified access controls.
- [ ] Another customer cannot retrieve or attach private media, including through direct API requests.
- [ ] Expired URLs, oversized files, interrupted uploads and orphan cleanup have verified behavior.
- [ ] Cloudinary removal follows a verified cutover; historical delivery records remain intact.
- [ ] Booking notifications do not duplicate or lose bookings when sending fails.
- [ ] The booking-email sender and retry mechanism are configured and tested, or explicitly remain blocked.
- [ ] Security, dependency, performance and relevant PostgreSQL checks are recorded.
- [ ] Android Chrome and iPhone Safari results are recorded by a tester; automated tests alone do not satisfy this item.
- [ ] Deployment, rollback/recovery and pending launch configuration are documented.
- [ ] The customer pilot gate below passes before driver-app development begins.

## Final customer pilot gate

- [ ] A customer can sign up, confirm email, sign in, recover a password and manage their profile.
- [ ] A customer can review and submit a correct booking once, recover from a timeout, and reopen it later.
- [ ] Photos, saved addresses, delivery lists and support requests remain private to authorized accounts.
- [ ] Shared tracking works without exposing customer information; operational updates remain staff-controlled.
- [ ] Customers understand what was booked, its current status, how charges are determined and how to obtain help.
- [ ] All required automated checks pass, and unresolved failures are documented rather than waived silently.
- [ ] Hosted acceptance and real-device testing have evidence, including slow-connection cases.
- [ ] Gideon reviews the pilot result and records remaining issues before the next product phase.

Public launch also requires approved service/pricing/cancellation rules, an active production email provider replacing Gmail, appropriate policies, and the launch-readiness checks in the main roadmap. External configuration and public launch approval must not be inferred from completing these three PRs.

## Acceptance log

Append evidence as work proceeds. Do not enter real passwords, access tokens, private customer details or signed media URLs.

| Date | Batch / check | Commit / PR / deployment | Result and evidence | Remaining action | Verified by |
| --- | --- | --- | --- | --- | --- |
| 2026-12-05 | Baseline photo/status-button implementation | PR #52; main 0afaa1b | Merged; 45 Django + 46 frontend + 7 browser tests passed | Record hosted photo verification | Repository checks; hosted tester pending |

## Related documentation

- [Product delivery roadmap](build-roadmap.md)
- [Architecture and application boundaries](architecture.md)
- [Authentication](authentication.md)
- [Delivery API and release notes](deliveries.md)
- [Deployment and environment locations](deployment.md)

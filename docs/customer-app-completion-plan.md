# Customer app completion plan

Created: 5 December 2026  
Product decisions updated: 9 December 2026<br>
Repository: GideonOB/senderplus-web  
Baseline: main commit `0afaa1b6620e934d6e794ceaa970baf6a642370d` (merged PR #52)  
Current priority: complete and verify the customer web app before starting the driver app.

## Purpose and scope

Batches 1–3 record the original customer implementation. The current dashboard and general booking revision builds on their authentication, delivery and private-media contracts. Use the progress tracker and pilot gate to distinguish local verification from hosted acceptance.

The immediate target is a reliable customer app for a controlled pilot. Passing the customer acceptance checks is the gate for beginning driver-app development. Public launch additionally requires confirmed commercial rules, production email, and the wider launch checks in the [product roadmap](build-roadmap.md).

Customer-facing backend work is included. Driver screens, a separate operations dashboard, driver assignments, live driver location, two-way driver voice/text conversations, native app-store releases, and full driver offline synchronization remain in the wider roadmap. They need later integration tests. Customer draft recovery is included here. Staff-controlled test updates can exercise customer tracking before a driver app exists.

This sequence takes precedence over the earlier proposal to build driver assignments immediately after booking ownership.

## Starting position before Prompt 1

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

## Original batch instructions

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
| 1. Reliable accounts and bookings | Merged (`1e60e80`) | [#53](https://github.com/GideonOB/senderplus-web/pull/53) | Local checks recorded below | Pending |
| 2. Complete customer experience | Merged (`335b744`) | [#54](https://github.com/GideonOB/senderplus-web/pull/54) | Local checks recorded below | Pending |
| 3. Secure media and release readiness | Merged (`116e3bc`) | [#55](https://github.com/GideonOB/senderplus-web/pull/55) | Local checks recorded below | Pending |
| General booking, business details and dashboard | Implemented for review (`8bccb1c`) | [#56](https://github.com/GideonOB/senderplus-web/pull/56) | Local evidence below | Pending |

For each batch, add the final commit, PR link, deployment identifier or URL, test results, remaining issues, and the date/person confirming hosted checks.

## Current customer product direction

The general booking direction supersedes the earlier service picker. Batches 1–3 below record the original work and its acceptance evidence.

| Area | Confirmed direction |
| --- | --- |
| Workflow | Offer one general booking form across supported Ghanaian locations. Preserve the earlier campus and doorstep records, clients and tracking sequences. |
| Purpose and business party | Ask for personal or business on every new booking. A business sender, recipient or both can be named independently of the booker’s role. |
| Business details | Customers can explicitly save, reuse, edit and remove businesses they own or represent. Keep booking snapshots and Django permissions independent of these changes. |
| Audience | A general delivery platform for customers in supported Ghanaian areas, with particular attention to students, small businesses, shops and online/social-media sellers. Do not make university attendance or business ownership a condition of booking. |
| Who can book | The sender, the recipient or someone arranging for others may book with accurate pickup and delivery details. The signed-in account owns the booking. |
| Phone contacts | Allow international account contact numbers. Require a reachable Ghana contact for each physical pickup and delivery; that contact need not be the account holder. |
| Signup | Require name, email, password and phone. Gender is optional. Collect delivery addresses during booking rather than requiring an address to create an account. |
| Weight | Accept either a positive weight in kilograms or an explicit “I don't know the weight” choice. Unknown weight is not zero and must not become a guessed measured weight. |
| Parcel value | Require an estimated total contents value in GHS for new bookings. Label it separately from the delivery charge. Preserve older records with missing values. |
| Reusable addresses | Let customers choose to save addresses after their first or later bookings and reuse them. Do not silently make a booking address the account's home or default address. |

### Dashboard, booking and tracking

The dashboard uses the existing Sender+ photograph, the account greeting, real
active deliveries, recent bookings, history and saved-address/support shortcuts.
A first-time customer sees how to start. The general form asks for the actual
collection and delivery contacts and accepts named locations on either side.
Customers can add transport references, halls and landmarks in optional
instructions. Staff move new bookings through booking received, awaiting pickup,
collected and in transit, out for delivery and delivered.

The public website's current source positions Sender+ around students, businesses and everyday senders, with delivery within supported Ghanaian regions. Its student examples include terminal-to-campus collection and bags/foodstuffs; its business examples include shops, WhatsApp/Instagram sellers and repeat orders. Use those examples and a general platform voice without treating marketing wording as verified coverage, prices or delivery guarantees.

Source reviewed: [website homepage](https://github.com/GideonOB/SenderPlus-Website/blob/9532c38dff6b6270f0f080ba5db43d469e4cb407/src/app/page.tsx), [students](https://github.com/GideonOB/SenderPlus-Website/blob/9532c38dff6b6270f0f080ba5db43d469e4cb407/src/app/students/page.tsx), [business](https://github.com/GideonOB/SenderPlus-Website/blob/9532c38dff6b6270f0f080ba5db43d469e4cb407/src/app/business/page.tsx). The live website could not be retrieved during this review, so these are source-content findings, not a hosted-page verification. Geography and available routes remain configurable; do not infer nationwide or inter-regional service from the general platform scope.

### Recommended unknown-weight flow

For unknown weight, collect the same package details used for known weight.

- Ask once for a clear description of the contents, such as textbooks, foodstuffs or clothing.
- **Approximate packed size:** envelope, small box (shoebox), medium parcel (backpack), large parcel (suitcase), bulky/oversized, or Not sure.
- **Number of parcels:** a positive whole number; let customers explain mixed sizes.
- **Helpful extras:** optional photo, dimensions if known, handling notes and whether lifting/loading help may be needed.

Keep contents and size separate: a box of books can be much heavier than a similarly sized box of clothes. Store the customer's description, count and size estimate for staff review while leaving unknown weight unset. Staff can contact the customer when information is insufficient, particularly for bulky or uncertain loads, before confirming an appropriate vehicle. Do not automatically assign a car/truck, invent kilograms or calculate a final weight-based charge from an item example.

Make clarification needs visible to authorized staff through the existing internal Django workflow; a separate operations dashboard is not needed for this batch. Manual clarification should be actionable, not merely a database flag with no staff view.

### Recommended booking-role and address flow

Ask **“What is your role in this delivery?”** Sender and recipient selections can
suggest available profile contacts. A third-party booker supplies both contacts.
Preserve manual entries and keep the person physically available for collection
editable. Ask delivery purpose separately. For a business delivery, identify
the business side or sides and require each trading name. Save a business
location to the booker’s profile only on explicit opt-in.

After a successful booking, offer separate unchecked choices to save the pickup address and/or delivery address in **My addresses**. Let the customer edit the saved contact, label it Home, Shop, Work, Campus or another name, and optionally select a default. Addresses can include places or contacts used on someone else's behalf; do not assume the first saved address belongs to the account holder. Repeating a confirmation or retrying a save must not create duplicate address entries.

Saved addresses belong to the signed-in account. A booking retains its own address/contact snapshot; changing an address-book entry later must not rewrite an existing delivery. Prompt 1 establishes the role-aware booking fields. Prompt 2 implements address-book storage, the post-booking save action and reuse from the profile/My addresses area.

## Decisions and setup still needed

| Input | Owner | Safe approach until confirmed |
| --- | --- | --- |
| Support phone, WhatsApp number, mailbox and hours | Gideon | Remove invented contact details. Build working in-app requests and show only configured contact channels. |
| Exact service areas/routes, pickup/delivery windows and permitted goods | Gideon | Both service types above are in scope. Keep actual coverage and restrictions configurable; do not promise unapproved regions, routes, timings or item acceptance. |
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
Use the current product direction above for customer work. The service picker described in the original prompts below is historical. General bookings serve students, businesses and everyday customers in supported areas.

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

1. Signup, phone contacts and parcel validation
   - Simplify signup to name, email, password and phone. Gender stays optional;
     an address is not required until booking. Update frontend, backend and
     first-sign-in/profile bootstrap consistently; preserve existing profile data.
   - Replace the booking form's ten-digit US formatter. Support international
     account contacts and correctly normalize supported phone numbers without
     truncation. Accept Ghana 0-prefixed and +233 forms for operational contacts.
     Require a reachable Ghana contact at each physical pickup and delivery,
     allowing a contact different from the account holder. Validate in Django
     as well as the browser; format validation does not prove reachability.
   - Accept positive known weight in kg or an explicit unknown-weight choice.
     Persist unknown weight as null with a clear indication; never coerce it
     to zero or invent kilograms from size/category examples.
   - For unknown weight, collect contents/category, approximate packed size
     and parcel count using the recommended flow above. Offer Other/Not sure,
     optional dimensions/photo/handling notes, and a visible staff clarification
     path for insufficient or bulky-load information.
   - Require a finite, non-negative estimated total contents value in GHS on new
     bookings. Zero must mean a declared zero value, never an unknown estimate.
     Label this separately from the delivery charge. Do not invent vehicle
     capacities, weight limits, price rules or permitted-goods policies.
   - Preserve older records with missing values or legacy weight placeholders;
     do not manufacture measurements or require a destructive backfill.
     Show useful server field errors beside accessible inputs.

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

3. Booking form, services and confirmation
   - Offer bus-to-campus and general doorstep delivery. Collect service-specific
     physical pickup/delivery locations and contacts as described above.
     Keep supported areas configurable; do not invent active route coverage.
   - Ask whether the customer is sender, recipient or booking for someone else.
     Prefill the corresponding contact details from the profile and keep them
     editable. Preserve the signed-in account as the server-assigned booking
     owner. Selecting a role or matching an email/phone must not grant access
     to another person's account or deliveries.
   - Add service-appropriate initial status, tracking labels and any necessary
     authorized staff transition support. Doorstep deliveries must not appear
     to await a bus or campus hub. Preserve existing records/status contracts
     through a documented compatibility mapping and additive migration.
     Keep customers unable to change operational status; broader driver
     assignments, multi-leg custody and event-history work remains deferred.
   - Add a review step showing service, booking role, actual pickup/drop-off,
     contacts, parcel count/size, known or unknown weight and estimated value.
     Include photo preview, remove/replace controls and clear progress.
   - Preserve unfinished form data in account-scoped drafts with documented
     expiry and logout/account-switch cleanup. Never include passwords or tokens
     in drafts. Clearly require photo reselection if files are not persisted.
   - Provide a durable, authenticated booking confirmation/detail URL that works
     when reopened, without relying only on React navigation state.
     Direct visits without a completed booking must not claim success.
   - Keep address/contact snapshots independent from the profile. Prompt 2 adds
     explicit post-booking address saving; do not silently overwrite the
     account's home/default address as a shortcut in this batch.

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

Checked items below refer to local automated verification. Supabase email,
deployed services, and physical-device checks still need hosted acceptance.

Local verification on 6 December 2026 covered 48 customer unit tests, 11 Chromium
scenarios with mocked Auth and API responses, and 52 Django tests on PostgreSQL
18. The concurrent case used independent database connections and checked for
one stored booking and one uploaded file. A PostgreSQL migration rehearsal kept
an older booking's ownership, status, photo pointer and legacy weight, as well
as its account's existing profile. Lint and both authentication-mode builds
passed. The [hosted smoke test](deployment.md#prompt-1-hosted-smoke-test) remains pending.

- [x] Signup requires name, email, password and phone; gender is optional and an address is not required.
- [x] International account numbers and Ghana operational contacts survive entry, review, submission and retrieval correctly.
- [x] New bookings require estimated contents value in GHS; unknown weight remains unset rather than zero or a guessed measurement.
- [x] Unknown-weight bookings capture useful item/size/count information and authorized staff can find and handle clarification needs.
- [x] Invalid values receive useful frontend and backend errors; existing records retain their data.
- [x] Password recovery succeeds; expired/reused links offer safe recovery.
- [x] Customer account linking requires verified identity proof; privileged roles remain protected.
- [x] Sender and recipient can each book either service; booking-for-someone-else and editable contact autofill work without changing account ownership.
- [x] Both service types collect the right pickup/drop-off details and show appropriate statuses; doorstep tracking has no forced bus/campus milestones.
- [x] Role choices cannot spoof ownership or modify operational status, and booking addresses do not silently overwrite the profile.
- [x] Drafts recover correctly and do not appear after another account signs in.
- [x] Double clicks, concurrent requests and timeout retries create one booking.
- [x] Permanent booking links reopen correctly; invalid direct success-page visits do not imply a booking.
- [x] Existing authentication, public tracking and private delivery-access tests remain green.
- [ ] Hosted verification is recorded before Batch 2 starts.

## Prompt 2 — Complete customer experience

**Outcome:** customers can find their deliveries, reuse addresses, share public status, and obtain help through a consistent mobile-friendly interface.

```text
Implement Batch 2 of docs/customer-app-completion-plan.md after the Batch 1 gate.
Follow the common instructions and reuse the completed booking/recovery flows.

1. Customer Home and My deliveries
   - Turn the signed-in Home page into a useful dashboard showing actual active
     deliveries, recent bookings, next actions and meaningful empty states.
     Represent both service types and use language welcoming students, small
     businesses and everyday customers; avoid campus-only home/dashboard copy.
   - Add account-scoped, server-side search and status filters with pagination.
     Derive counts from authorized data; avoid downloading all records.

2. Saved addresses
   - Add account-owned My addresses, reachable from the profile and booking flow.
     Support labels such as Home, Shop, Work and Campus, optional default choices,
     contact details, GhanaPostGPS text, town/region, applicable campus/hall,
     landmarks and instructions. A digital address alone does not prove ownership
     or make an incomplete physical pickup/drop-off actionable.
   - After a successful first or later booking, offer separate, unchecked
     save-pickup and save-delivery choices. Allow editing before saving and
     optionally setting a default. Make the save action retry-safe so reopening
     a confirmation or retrying a request does not create duplicate entries.
   - Use booking role to suggest the relevant side; never assume an address
     belongs to the account holder or silently overwrite their home/default.
     A third-party contact/location may be saved with a clear label.
   - Use the selected address as an editable booking snapshot. Editing or deleting
     a saved address must not rewrite past deliveries. Verify account ownership
     on every address-list/read/create/update/delete/default action.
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

Prompt 2 proceeds at Gideon’s request while Prompt 1 hosted checks remain
pending. Complete both hosted checklists before marking either batch accepted.

On 6 December 2026, 50 frontend unit tests, 16 Chromium scenarios, and
58 Django tests on PostgreSQL 18 passed. Chromium covered a 375-pixel viewport,
keyboard submission, print rendering, mocked HTTP errors and account changes.
The PostgreSQL suite exercised concurrent defaults and support replay, and
an upgrade rehearsal preserved an existing booking and its original receipt.
Lint, both authentication-mode builds and migration checks passed. The checks
below record local verification. Hosted and physical-device checks remain
pending in the [deployment checklist](deployment.md#prompt-2-rollout-and-hosted-smoke-test).

- [x] Home displays the signed-in customer's real deliveries and useful empty states.
- [x] Search, filters, counts and pagination cannot expose another account's data.
- [x] Customers can explicitly save either/both addresses after booking, set labels/defaults and reuse them from My addresses.
- [x] Saved-address actions are private and retry-safe; no implicit profile overwrite occurs, and edits do not alter existing bookings.
- [x] Shared tracking links work signed out and reveal public status only.
- [x] Refresh/retry behavior handles slow connections without excessive requests or stale private content.
- [x] Confirmations contain useful real information and no demo promises or false payment receipt.
- [x] Support requests are saved, actionable by authorized staff and visible only to permitted people.
- [x] Signed-out customers can reach genuine help; contact details are confirmed or omitted.
- [x] Navigation, visual styling and accessibility are consistent across customer pages.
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
   - Test account recovery, both service types, sender/recipient/third-party
     booking, known/unknown weight, required value, opt-in address saving,
     media, history, public/private tracking, support, retries, expired sessions
     and logout/account switching end to end.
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

See the [customer release checklist](customer-release.md) for configuration,
migration order and evidence required for pilot acceptance. Hosted cutover,
mail delivery and physical-device evidence are pending.

On 6 December 2026, 50 frontend unit tests, 19 Chromium scenarios with mocked
services, and 72 Django tests on PostgreSQL 18 passed. Lint, builds in both
Auth modes and migration checks passed. The PostgreSQL upgrade kept legacy
photo references, address and support records, ownership and receipt replay.
With 151 bookings, the dashboard used three queries (2.8 KB) and a paginated
search used two queries (5.6 KB). The sampled support message page used three
queries. npm audit and pip-audit reported no known vulnerabilities after the
dependency updates. Marked checks below refer to local verification.

- [ ] New parcel and profile photos use private Supabase Storage with verified access controls.
- [x] Django denies a foreign account’s media grant and rejects client-supplied attachment references. Direct hosted Storage permission checks remain pending.
- [x] Mocked grant expiry, oversized files, interrupted uploads and orphan cleanup have verified local behavior.
- [ ] Cloudinary removal follows a verified cutover; historical delivery records remain intact.
- [x] Failure and concurrency tests preserve bookings and avoid duplicate notification intents and normal concurrent sends.
- [ ] The booking-email sender and retry mechanism are configured and tested, or explicitly remain blocked.
- [x] Security, dependency, performance and relevant PostgreSQL checks are recorded.
- [ ] Android Chrome and iPhone Safari results are recorded by a tester; automated tests alone do not satisfy this item.
- [x] Deployment, rollback/recovery and pending launch configuration are documented.
- [ ] The customer pilot gate below passes before driver-app development begins.

## General booking verification

Local Chromium exercised the customer app against Django and PostgreSQL 18
with synthetic accounts. The walkthrough covered an empty and populated
dashboard, a long greeting, both business contacts, validation focus, a real
booking, explicit profile save, profile edit, historical confirmation and public
tracking. Layout checks ranged from 320 to 1440 CSS pixels. The repeatable
Playwright suite uses mocked Supabase Auth and API responses to exercise
failure, replay and account-switch cases. The API suite uses real database
transactions and mocked external storage and email.

All 81 Django tests passed on PostgreSQL 18, including the four concurrency
checks skipped by SQLite. All 54 customer unit tests and 25 mocked Chromium
tests passed. Lint, both authentication-mode builds and the Django migration
drift check passed. [Review screenshots](review/general-booking/)

The upgrade rehearsal preserved all 45 existing column values on the sample
booking, including its owner, code, private photo reference, historical
filename and current legacy status. Its original request replayed successfully.
Hosted services and physical devices still need the checks below.

## Final customer pilot gate

- [ ] A customer can sign up, confirm email, sign in, recover a password and manage their profile.
- [ ] Senders, recipients and third-party bookers can each arrange a general delivery, submit once, recover from a timeout and reopen the receipt. Earlier campus and doorstep receipts and tracking links still work.
- [ ] Personal and business bookings show the appropriate parties. Saving a represented business is explicit, and its historical booking details survive profile edits and removal.
- [ ] Unknown weight is supported with useful pickup information; estimated value is required on new bookings, and staff can handle clarification.
- [ ] Addresses can be saved by explicit choice after booking and reused without changing prior deliveries.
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
| 2026-12-06 | Product direction and prompt revision | Documentation only | Recorded Gideon's service, booking, phone, weight/value and signup decisions; added proposed item guidance and opt-in address flow | Implement and verify Batches 1–3; no new application behavior claimed | Gideon's clarification; website source review |

## Related documentation

- [Product delivery roadmap](build-roadmap.md)
- [Architecture and application boundaries](architecture.md)
- [Authentication](authentication.md)
- [Delivery API and release notes](deliveries.md)
- [Deployment and environment locations](deployment.md)

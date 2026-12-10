# Sender+ product delivery roadmap

Planning baseline: 23 November 2026. Reviewed against the source included in merged PR #50 (main commit 587e599). Milestone 1 records the implementation status of the booking-account and tracking work. Later work remains planned.

## Current priority — 10 December 2026

The redesigned customer dashboard and general booking flow are merged in PR #56.
Follow the [driver app and dispatch plan](driver-app-plan.md) for the next
implementation sequence. Start with approved driver access and manual assignment,
then build the shared delivery workflow for fleet and independent drivers.

Continue customer verification in parallel using the
[customer completion plan](customer-app-completion-plan.md) and
[customer release checklist](customer-release.md). Record hosted and physical
device results before opening the pilot. The milestones below retain the broader
platform scope.

Booking-account access and PR #52's customer tracking/photo changes are merged.
Gideon has reported receiving signup email and successfully signing in, booking
and tracking. Hosted verification of the new photo display remains to be recorded.
Prompt 3 replaces runtime Cloudinary storage. Hosted cutover remains pending.
The baseline section below describes the historical pre-milestone-1 state.

## Current customer scope

Customers arrange one general delivery across supported Ghanaian locations.
Students, businesses, online sellers and everyday customers describe the
package and actual pickup and delivery contacts. The earlier campus and
doorstep workflows continue to support historical bookings and cached clients.

Ask separately who is booking, the personal or business purpose, and which
party is a business. An optional account-owned business profile can be reused
by explicit choice. Booking snapshots retain the recorded trading names.
Django owns delivery permissions and staff status transitions.

Signup requires name, email, password and phone, with gender optional and addresses collected at booking. International account contacts are allowed; physical pickup and delivery each need a reachable Ghana contact.

Weight may be unknown. Collect item examples, approximate packed size and parcel count, with optional photo/dimensions/handling notes and an actionable staff clarification path. Do not infer measured weight or guarantee a vehicle from an item category. Require estimated total contents value in GHS for new bookings.

Customers can explicitly save pickup and/or delivery addresses after a booking into their private address book, label them and choose defaults. Do not automatically overwrite a profile/home address. Existing bookings keep address/contact snapshots.

The [customer completion plan](customer-app-completion-plan.md#current-customer-product-direction) contains the detailed decisions and implementation guidance. Batch 1 includes the necessary service-aware booking/status foundation; Batch 2 adds address saving and reuse. The [driver plan](driver-app-plan.md) covers the dispatch, custody and tracking additions that build on these flows.

### Prompt 1 implementation

The customer batch adds recovery and verified account linking, service-aware
booking and staff status paths, seven-day drafts, and idempotent creation.
The private booking detail serves as the durable receipt. Hosted verification
is tracked in the [customer completion plan](customer-app-completion-plan.md).
Prompt 1 merged through PR #53. Hosted verification remains pending.

### Prompt 2 implementation

The customer dashboard, delivery search, address book, tracking refresh and
sharing, print confirmation and private support workflow are implemented for
review. Storage migration and booking email remain in Prompt 3. Driver and
operations clients remain deferred.

### Prompt 3 implementation

Private package/profile photo handling and the Django booking email outbox are
merged in PR #55. Hosted storage and Gmail verification remain pending,
and test processing is manual. Gmail replacement and an automatic, verified
production processing path are required before public launch. See the
[customer release checklist](customer-release.md).

### General booking and customer dashboard

The general workflow adds neutral staff stages, private purpose and business
party fields, business-name snapshots and opt-in saved businesses. The
dashboard uses the existing brand photograph, real activity and a first-booking
state. General booking recovery and legacy compatibility are covered locally.
Pilot approval still requires hosted and physical-device evidence.
[Release order and acceptance](deployment.md#general-booking-and-dashboard-rollout)

## Outcome and release boundaries

Deliver three independently released clients using one Django API:

- Customer web: book, manage and track deliveries, communicate, obtain delivery confirmation.
- Driver Android/iOS app: receive assignments, navigate, record custody/status/proof, communicate and recover from connectivity loss.
- Operations web: dispatch, hub handovers, exceptions, support, driver oversight and reporting. Django admin remains an internal maintenance tool.

Customer app-store releases are an explicit later milestone, not an automatic conversion of the existing React website. Share API contracts and business utilities; implement native screens separately where needed. Driver and customer mobile applications get separate app identifiers and releases in the same repository.

## Verified planning baseline (before milestone 1)

- Customer React/Vite app exists under apps/customer-web, including submission, tracking, profile and authentication pages.
- Driver and operations directories contain planning READMEs only.
- Supabase identity and Django role integration are merged; hosted activation and real email/session testing remain pending.
- Render PostgreSQL remains the business database. Do not move delivery tables to Supabase as part of this roadmap.
- Package has sender/recipient details, photo and four statuses: waiting_bus, en_route_campus, at_campus_hub, delivered.
- Package has no owner or driver assignment relationship yet.
- Submission and tracking APIs allow anonymous access. Tracking currently serializes contact details, addresses and photo information. Restrict this before broad testing.
- Status advancement has an operations-wide permission; it has no assignment-specific driver workflow or event ledger.
- Cloudinary remains in application code. Private Supabase Storage replacement is not implemented.

## Delivery principles

Build one usable end-to-end workflow before expanding features. Each milestone should have a reviewable PR, migration/compatibility notes where relevant, automated checks, and a short demonstration. No production authentication switch is implied by this document.

Use additive schema changes first. Existing deliveries with unknown ownership remain unclaimed; never infer ownership from unverified phone/email matches. Preserve existing statuses until an explicit migration and frontend compatibility mapping are implemented.

Use Django as the authority for account roles, service-area scope, assignments and file permissions. A hidden button is not permission enforcement. Never expose server-side storage secrets in any client.

## Milestones

### 1. Booking accounts and private delivery access

Implemented in the first delivery PR:

- Record the authenticated booking account in a nullable relationship. Keep pre-existing and guest deliveries unclaimed.
- Add an account-scoped, paginated My deliveries list and private detail in the API and customer app.
- Keep anonymous tracking available with only the tracking ID, status, display status and timestamps.
- Preserve existing operations access. The driver role gives no additional access to the customer endpoints.
- Cover booking, access isolation, pagination, public response fields and migration compatibility with local tests.

Gideon has reported successful hosted booking and tracking. PR #52 adds the
booking account's photo to customer tracking and removes its demo Advance Status
control; record hosted verification of those changes in the
[customer completion plan](customer-app-completion-plan.md). Follow the
[delivery API and release notes](deliveries.md) for rollout compatibility and
guest booking behavior. Follow the [driver plan](driver-app-plan.md) for
the remaining assignment work below.

Remaining assignment work:

- Add assignment records, assignment history and paginated driver-assigned delivery endpoints.
- Allow authorized dispatchers/managers to assign eligible active drivers. Scope list, detail and mutation requests consistently. Remove the former driver's access immediately upon reassignment.
- Define explicit hub/service-area membership for operational access. A global admin is a deliberate exception.
- Add throttling and stronger identifiers for new public tracking links. Revisit guest booking abuse controls and any future verified claim policy.

Assignment acceptance: drivers cannot access another driver's assignment or assign
themselves a delivery. Reassignment and role/account revocation affect subsequent
API access.

### 2. Delivery lifecycle, custody and audit trail

Work:
- Define booking, pickup, transport, hub receipt, out-for-delivery, completion, cancellation and return transitions; keep issue status distinct where it does not replace physical custody.
- Separate the overall shipment from its delivery legs/tasks so bus-station pickup, campus-hub handover and last-mile delivery can have different drivers.
- Record actor, server time, device-reported time, previous/new status, assignment and reason in an append-only business event history.
- Add optimistic versions and transactional updates. Require idempotency keys for repeatable status/assignment requests; same key with different content must fail.
- Require reasons for failed attempts, reassignment and administrative corrections. Corrections add events instead of rewriting history.
- Define completion evidence: recipient acknowledgement/code and/or proof photo according to service rules. Do not assume SMS is free.
- Add a minimum internal dispatch workflow in Django admin while the dedicated dashboard is being built.

Acceptance: duplicated requests create one event; competing updates cannot silently overwrite each other; invalid transitions are rejected; handover history identifies custody.

### 3. First complete workflow across all three clients

Customer:
- Replace the largely promotional home screen with active deliveries, recent history and clear next actions.
- Add an event timeline to the existing private delivery detail.
- Carry the existing loading, empty, error and retry states into the expanded workflow.

Operations:
- Initialize apps/operations-web with staff-only routing and independently scoped API access.
- Build delivery queue, filters, detail, driver availability and assignment/reassignment controls.
- Add hub intake and handover views; use Django admin for rare maintenance tasks initially.

Driver:
- Initialize apps/driver-mobile as Expo/React Native with separate Android/iOS identity.
- Build sign-in, assigned jobs, job detail, availability and permitted status/issue actions.
- Establish local persistence and mutation identifiers now, even before the full offline experience.
- Pilot foreground use first; do not promise background execution without device testing.

Acceptance: a customer books, a dispatcher assigns, a driver progresses an assigned task, and the customer sees the updated timeline. Run locally with controlled accounts first, then verify hosted auth once configuration is ready.

### 4. Private media and delivery proof

Work:
- Add private Supabase buckets for parcel/proof images and voice attachments, with distinct purpose/retention rules.
- Store media metadata and delivery association in Render PostgreSQL.
- Django checks ownership/assignment/scope before issuing short-lived upload or download access. Do not assume Supabase RLS can directly query Render's delivery tables.
- Validate byte size, actual file type and voice duration; compress photos and support interruption/retry.
- Track pending, uploaded, validated and attached states; clean up abandoned uploads.
- Implement proof capture/display in driver, customer and operations views with appropriate visibility.
- Replace profile/package Cloudinary usage, test the replacement, then remove Cloudinary dependencies and Render variables. Old assets need no preservation.

Acceptance: cross-delivery file access is denied; expired links fail; invalid uploads cannot become trusted proof; uploads recover from network interruption.

### 5. Ghana addressing and navigation

Work:
- Store GhanaPostGPS code, confirmed coordinates, landmark, entrance instructions, contact and coordinate source/accuracy.
- Let customers confirm or move their entrance pin instead of treating address lookup as unquestionable.
- Integrate Google Maps for appropriate map/routing features and navigation handoff.
- Validate the GhanaPostGPS wrapper's reliability, terms, maintenance and failure behavior before choosing it. Isolate it behind a server adapter; allow manual pin/landmark fallback.
- Preserve original digital addresses alongside corrections and distinguish estimated from customer-confirmed locations.
- Show navigation failure or stale data clearly. Cache only data permitted by provider terms; do not promise offline Google Maps tiles or guaranteed village road coverage.
- Field-test urban compounds, campus halls, rural approaches and misleading geocodes with Ghana-based testers.

Acceptance: a failed address lookup does not prevent booking or completing a delivery using a confirmed pin and instructions. Map-provider errors do not crash the workflow.

### 6. Two-way delivery conversations and notifications

Work:
- Add delivery-scoped threads with text and short voice recordings in both directions.
- Target 10–20 seconds for voice updates, with a 20-second maximum; allow shorter messages.
- Add recording preview/cancel, playback, text fallback, timestamps and queued/sent/failed states.
- Restrict conversation access to eligible customer participants, current assigned drivers and authorized support staff. Define recipient access separately from sender account ownership.
- Record support intervention; define retention and post-delivery access windows.
- Begin with paginated incremental polling. Add push notifications and background processing with retry/deduplication when implementing notifications.
- Never describe a queued offline message as delivered. Keep private message contents out of lock-screen notifications by default.

Acceptance: customer and driver exchange text/audio; unauthorized users cannot access a thread; duplicate sends do not duplicate messages; failed uploads can be retried.

### 7. Offline reliability and controlled location sharing

Work:
- Persist assigned jobs, necessary addresses and a device outbox; store sensitive tokens securely and limit cached personal data.
- Support pending/sending/synced/failed/conflict states, bounded backoff and visible manual retry.
- Persist local media before queueing; upload attachments before sending their message/proof reference.
- Recheck authorization on every replay. Assignment changes while offline must produce a recoverable conflict, not overwrite the dispatcher.
- Clear account-specific cached data on logout/account switch. Define expiry and recovery when an offline session can no longer authenticate.
- Gate location collection to an active shift/task with explicit device permissions; stop after duty/completion and label last-update time/accuracy.
- Adapt location frequency to battery/connectivity. Customer access must be scoped to their delivery and relevant leg, not a driver's whole route.
- Verify offline capability separately from navigation: cached instructions/status work does not guarantee offline routing.

Acceptance: airplane-mode status, text and voice survive process restart and synchronize once without duplication; revoked assignments fail safely; low-end Android and iPhone background behavior are tested on real devices.

### 8. Operations dashboard and customer experience completion

Operations:
- Views for unassigned, overdue, in-progress, completed and problematic deliveries.
- Driver workload, shift availability, last-seen location freshness and hub queues.
- Exception resolution, rescheduling, support history and audited corrections.
- Search and paginated exports with operational scope enforced.
- Reporting with explicit definitions: on-time rate, failed attempts, dwell time, deliveries per driver and unresolved issues.
- Restricted account/role management, staff MFA and administrative audit access.

Customer:
- Saved addresses and delivery instructions, history, issue reporting, proof/receipt access and notification preferences.
- Password reset, existing-account migration experience and account lifecycle handling.
- Clear pending/offline states, accessible forms and consistent Sender+ branding (#77C4E0 and #B22222).

Acceptance: staff can operate a shift without database edits; customers can understand and resolve routine delivery issues through the product.

### 9. Commercial workflow and launch hardening

Work:
- Confirm launch pricing, service areas, pickup windows, cancellation/refund rules and permitted goods.
- If online payment is required, select a Ghana-capable provider after current fee/settlement research; implement server-verified webhooks, idempotency and reconciliation. Until then label manual payment honestly.
- High-school delivery is deferred beyond the current build and pilot. If commissioned later, define inspection and institutional handover requirements in a separate scope; do not add high-school fields or launch gates now.
- Configure hosted auth/email, restricted API origins, production secrets and separate testing data.
- Complete the email-provider launch checklist below before public web or mobile release; Gmail SMTP is a temporary testing setup.
- Add error monitoring, structured logs, request IDs, health checks and alert ownership.
- Exercise database backup restore, media retention/deletion, deployment rollback and credential recovery.
- Load-test the agreed pilot workload and a growth scenario; measure query counts, latency and media/notification costs.
- Complete end-to-end tests, keyboard/accessibility checks and Ghana field pilot, including failed delivery, return and support scenarios.

Acceptance: no known cross-account data access, no silent lost/duplicated status or message events, tested restoration procedure, named incident owner and successful pilot with real devices.

### Email-provider launch checklist — required before public release

Decision recorded 2 December 2026: use a free Gmail account through SMTP for Supabase authentication emails during development and small-scale testing. Gideon subsequently reported receiving a signup email and successfully signing in with a new account. Password recovery and other customer acceptance checks remain in the customer completion plan. This replaces the earlier plan to rely on Supabase's restricted built-in sender for testing. Django booking emails require their own explicitly configured and verified sending path.

Before publishing Sender+ for public use:

- [ ] Select a dedicated transactional email provider, such as Resend or an equivalent, and verify the Sender+ sending domain and provider-required DNS authentication records (SPF, DKIM and DMARC).
- [ ] Review the provider's current free allowance, sending limits and expected launch usage. Select a suitable plan explicitly; this roadmap does not authorize a paid subscription now.
- [ ] Replace the Gmail SMTP host, username, app password and sender address in Supabase with the production provider's settings. Keep credentials out of source control and client environment variables. Supabase identity and Django business-role authorization remain in place.
- [ ] Verify signup confirmation, confirmation resend, password reset and other enabled authentication emails with real external inboxes and the final web/mobile redirect destinations. Check delivery and spam placement.
- [ ] Configure sending limits, failure monitoring and a recovery procedure appropriate for launch.
- [ ] After successful cutover verification and confirming that no other integration needs it, revoke the temporary Gmail app password. Do not delete the Gmail mailbox simply because the sender provider changes.

Launch acceptance: the dedicated provider is active and the authentication email tests pass before public release. Completing this checklist is separate from building the apps and does not block development.

### 10. Mobile releases and expansion

- Driver: internal Android/iOS distribution, permission/privacy review, crash/battery checks, then store submissions. Store accounts, review and possible fees are external prerequisites.
- Customer: add apps/customer-mobile using shared contracts/utilities; implement native authentication redirects, booking, tracking, messages, proof and notifications. Reusing the API does not eliminate native screen work.
- Operations remains web-first unless a concrete staff mobile workflow justifies another client.
- Keep web and mobile API compatibility during staggered app updates; document support windows before removing endpoints.
- Expand service areas gradually using pilot evidence. Automated route optimization, forecasting and advanced fleet tools follow proven operational need.

## Scaling approach

- Keep a modular Django application, one authoritative business database and separate client releases initially.
- Index delivery owner/status/time, assignment driver/activity, events and thread cursors; paginate all growing lists.
- Keep file bytes in object storage; use controlled direct uploads instead of passing every large upload through the API process.
- Introduce a background worker/queue for actual notification, processing and cleanup work; make jobs retryable and idempotent. Do not provision infrastructure solely for hypothetical scale.
- Add database pooling, caching and additional API capacity based on measured connections, latency and contention.
- Keep telemetry retention bounded and distinct from the durable business event history.
- Supabase Auth/Storage do not automatically turn the separate Render database into a realtime feed. Choose polling, API-managed events or a reviewed integration explicitly.
- Document recurring costs before enabling paid map usage, notifications, workers, store distribution or paid tiers. No new paid service is authorized by this plan.

## Parallel setup track: Gideon

The initial Netlify/Render authentication setup and temporary Gmail signup-email flow have progressed to successful customer-reported sign-in, booking and tracking. Keep email confirmation enabled. Record the remaining hosted and real-device checks in the customer completion plan; do not treat the earlier setup-pending notes as a reason to repeat configuration changes. Provide missing business rules, support contacts and any new media/booking-email configuration when the relevant batch requires them. Before public release, replace Gmail using the email-provider launch checklist in milestone 9.

Later: provide Google Maps configuration/budget, verify the GhanaPostGPS integration route, select the launch payment approach, and arrange Ghana-based driver testers. Customer work can proceed before those later integrations.

## Delivery implementation sequence

Booking accounts, private customer list/detail and minimal public tracking are
implemented, followed by the merged PR #52 photo/status-control fix.

Use the [driver app and dispatch plan](driver-app-plan.md) for implementation
batches and acceptance demonstrations. The first batch covers approved driver
access, vehicles and permission-scoped assignment. Later batches add custody,
scheduled pickups and offers, fleet routes, messaging and field validation.
Track the remaining customer acceptance evidence in the
[customer completion plan](customer-app-completion-plan.md). Record automated,
hosted and field results separately.

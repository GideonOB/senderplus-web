# Sender+ driver app implementation prompts

Use this guide to implement the [driver app and dispatch plan](driver-app-plan.md)
in ten reviewable changes. The plan records the product and operating rules.
Each prompt below defines what to build and how to demonstrate it.

| Plan batch | Implementation prompts |
| --- | --- |
| 1. Approved driver access and manual assignment | 1–2 |
| 2. Pickup through proof | 3 |
| 3. Scheduling and nearby offers | 4–6 |
| 4. Fleet routes and dispatch screens | 7 |
| 5. Messages and offline recovery | 8–9 for messages and sync. Prompt 10 covers gated food collection. |
| 6. Controlled field pilot | 10 |

## How to run each prompt

1. Read the driver plan and the numbered section requested. Inspect the current
   branch, relevant existing code and the previous prompt's PR or acceptance
   evidence before editing. Use the current repository state to resolve file
   names and interfaces.
2. Implement the requested slice through its normal app and API entry points.
   Leave subsequent prompts for their own changes. If a dependency is missing,
   identify the specific gap and implement only the prerequisite needed for the
   current slice. Record any proposed change to an agreed operating rule before
   depending on it.
3. Preserve customer booking ownership, existing tracking references and
   legacy status history. Reuse the shared Django API, Render PostgreSQL and
   Supabase Auth and private Storage. Django enforces roles and ownership on
   every protected action. Use additive migrations where needed and protect
   credentials and private customer data.
4. Verify the listed acceptance checks. In the PR record the prompt number,
   links to earlier work, actual test commands and results, migration and
   configuration changes, and any remaining hosted or device checks. Record
   automated, hosted and field results separately.

`Implement Sender+ driver Prompt N. Read AGENTS.md, docs/driver-app-plan.md and docs/driver-app-prompts.md before editing. Use the numbered section and its acceptance checks as the scope.`

## Prompt 1 — Driver access and vetting

**Build.** Initialize the Expo/React Native Android and iOS app in
`apps/driver-mobile/` with its own app identifiers. Reuse Supabase sign-in and
Django's existing role and identity checks. Give authorized staff a scoped
Django admin workflow to record vetting outcomes for fleet drivers and
independent partners, approve vehicles and driver–vehicle pairings, and
suspend or expire access. Record the actor and decision history. Show the
driver's access and approval state in the app. Start with staff-managed review
and test fixtures while real document requirements and retention are decided.

**Configuration.** Document `EXPO_PUBLIC_API_BASE_URL`,
`EXPO_PUBLIC_SUPABASE_URL` and `EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY` in the
driver app's `.env.example`. Use the shared Django URL and the existing
Supabase project. These are public client values. Render and customer Netlify
can use their current configuration for this slice. Validate locally with
test accounts.

**Verify.** A fleet driver and a partner with valid approval can reach the
driver area. Customer-only, pending, expired and suspended accounts cannot
perform driver actions. Customer signup cannot grant driver access. Authorized
staff can record the review and an unauthorized account cannot change it.

## Prompt 2 — Manual assignment

**Build on Prompt 1.** Allow a scoped dispatcher to assign a real customer
booking as one direct task to an eligible driver and vehicle. Retain
assignment history, support reassignment before pickup and enforce one active
assignment per task. Use retry-safe writes. In the app, build **Today** and
**Job details** with pickup and delivery information and a Google Maps
handoff from the available address or confirmed pin. Start local persistence
for the minimum assigned-job data within the authorized account's scope.

**Verify.** Create a booking through the customer app, assign it in Django
admin and open it on the driver's phone or emulator. Verify the navigation
handoff. A second driver cannot open the job. Reassignment removes the
former driver's access and the next driver sees it. Repeating an assignment
request does not create an extra active assignment.

## Prompt 3 — Pickup through delivery

**Build on Prompt 2.** Add direct-job events for arrival, collection and
delivery, plus structured failed-attempt reasons for dispatch. Keep the
last confirmed parcel custody visible after an exception. Validate transitions
against current assignment and version, and commit each state change with its
audit event. Attach validated proof using private Storage and surface confirmed
milestones to the booking owner. Preserve the minimal public tracking view
and existing tracking history. Use the pilot proof policy or explicitly
identified test fixtures where policy is pending.

**Verify.** Book, assign, collect and deliver one parcel on a phone and see
the customer's tracking update. Verify photo access as the booking owner,
deny access to unrelated accounts and confirm retries produce one event.
Reject out-of-order and unauthorized actions. Verify a failed collection or
delivery leaves custody accurate and gives dispatch a next step.

## Prompt 4 — Ghana addressing and vehicle eligibility

**Build on Prompts 2–3.** Capture and display GhanaPostGPS codes, landmarks,
entrances and confirmed pins. Keep estimated coordinates separate from
confirmed pins. Use Google Maps navigation links and keep manual directions
available. Evaluate the community GhanaPostGPS wrapper against the plan before
using it. If validated and approved, isolate lookup behind Django and handle
timeouts. Use fixtures and manual confirmation where it is unavailable.

Add editable, auditable service and vehicle zones for Greater Accra and
Ashanti. Implement the e-rickshaw restrictions for Trasacco Valley, East Legon,
Hilltop and Ahenema Kokoben using verified boundaries. Use test polygons until
the intended boundaries are confirmed. Apply endpoint and applicable road
rules together with vehicle capacity and load checks. Send uncertain cases
to dispatch.

**Verify.** A confirmed pin opens directions and a failed lookup leaves usable
manual instructions. A restricted e-rickshaw cannot be assigned inside an
active exclusion and an eligible vehicle can. An uncertain location goes to
staff review. The customer booking's original address stays in its history.

## Prompt 5 — Nearby offers

**Build on Prompt 4.** Add driver availability, approved vehicle selection and
fresh consented location. Rank eligible candidates, persist offer rounds and
use server deadlines. Advance immediately on Ignore and after 2–3 minutes
without a response, using 150 seconds as the proposed pilot default. Add a
dispatcher-controlled high-demand mode for up to five eligible nearby drivers.
Show each offer's expiry, approximate areas, package requirements and exact
proposed GHS earnings from test policy. Show the actual number of competing
drivers in a shared offer and reveal precise details after confirmed assignment.

Use the same assignment claim for offers and staff actions. Recheck
eligibility and capacity in the transaction. Apply a conservative single-job
limit for independent dispatch until Prompt 6 establishes multi-job feasibility.
Implement a durable server processor for expired rounds, with bounded retries
and a staff fallback. Start with foreground refresh and validate device
notifications before depending on closed-app alerts.

**Verify.** Ignore advances immediately. Server expiry advances even with the
driver app closed when the processor is running. Two simultaneous accepts
against PostgreSQL produce one winner and the other driver sees the result.
Test smaller shared batches, expired offers, stale location, unauthorized
precise-address access and no-match escalation.

## Prompt 6 — Scheduled pickups and collaborator capacity

**Build on Prompt 5.** Add customer pickup windows and the driver action
**View scheduled pickups near you**. Let eligible drivers reserve a pickup
against their planned availability and show the confirmed window and agreed
earnings in their schedule. Use the shared claim transaction for reserves,
offers and manual assignments. Keep a future reservation free of active job
slots until its work period while protecting the reserved window and travel
buffer from conflicting assignments.

Enable up to three concurrent ordinary parcel bookings for independent
partners when the remaining route fits vehicle limits, pickup windows and
each job's deadline. Count loading, waiting, travel and unloading. Start the
proposed two-hour clock at each immediate job's confirmed acceptance.
Evaluate scheduled jobs against their committed pickup and delivery times.
Use conservative estimates and send uncertain extra work to dispatch.
Snapshot delivery-fee basis, exact amount in GHS and policy version when
the partner claims a job. The proposed 60–70% share is for financial modelling
until the actual policy is approved.

**Verify.** A reservation appears once in the driver's schedule and two
drivers cannot reserve the same task. A conflicting immediate job is blocked.
A feasible third job passes, an infeasible third or fourth job is rejected,
and adding a job does not restart existing deadlines. Show earnings before
claiming and keep the agreed amount if the test rate later changes.

## Prompt 7 — Fleet routes and dispatch

**Build on the direct-job custody and assignment flows.** Add routes with
ordered stops, time windows, vehicle capacity and parcel manifests. Give
authorized operations staff a queue to assign, publish routes, view exceptions
and resolve custody. At each stop, drivers confirm the expected pieces.
Record who transferred and received each parcel at a hub or other handover.
Use manual parcel lookup and confirmation, with scanning before scaling
route volume as described in the plan. Treat fleet capacity as a route and
vehicle constraint, independent of the collaborator booking limit.

**Verify.** Dispatch and run a multi-stop truck route with tens of parcels.
Confirm a partial load, hand over selected parcels at a hub and raise a
missing-item exception. Only the parcels actually handed over change custody.
Dispatch can see what remains and customers see milestones for their own
bookings. Staff permissions are checked on the operations API.

## Prompt 8 — Customer–driver communication

**Build on the assignment and private media flows.** Add a delivery thread
for the booking account, current eligible driver and authorized support.
Both customer and driver can start or reply with text or voice. Target
10–20 seconds for audio, cap it at 20 seconds, and allow shorter messages.
Provide preview, cancel, playback, retry and text fallback. Use private
Storage with server validation of content type, size and actual duration.
Associate files with the confirmed message and handle abandoned uploads.
Keep pagination, access checks and message IDs consistent across clients.

**Verify.** Send and reply with both media types from both clients. A
nonparticipant and reassigned driver cannot open the thread or obtain fresh
media access. An oversized or overlong upload is rejected. Repeated submit
after a timeout creates one message.

## Prompt 9 — Low-connectivity recovery

**Build on the assigned-job cache, custody actions and messaging.** Complete
the app-private persistent queue for permitted status updates, proof photos,
text and voice. Persist action IDs, sequence dependencies, assignment versions
and local attachment paths before confirming local save. Retry with backoff
on reconnect or foreground and reconcile lost acknowledgements. Show
**Saved on this device**, **Awaiting sync**, **Confirmed** and **Needs review**
as appropriate. Protect and expire account-specific data and clear it on
account change or sign-out under the plan's recovery rules. Offer acceptance,
reservation and assignment confirmation require a server response.

**Verify.** Open a previously synced job in airplane mode, queue a custody
action and evidence or a message, restart the app and confirm that the data
survives and uploads once after reconnect. Exercise expired sessions, partial
uploads, changed assignments and stale actions. Check that an offline offer
or reservation never appears confirmed. Record physical-device results for
storage and app restart when available.

## Prompt 10 — Pilot readiness and customer-arranged food collection

**Build on Prompts 1–9.** Exercise the complete driver, customer and operations
flows with controlled fleet and partner accounts in approved Greater Accra
and Ashanti zones. Verify map quality, weak-network use, proof, support
escalation and separate mobile distribution on physical Android and iPhone.
Reconcile partner earnings manually against completed jobs with approved
rates for any real payouts. Record readiness and unresolved field checks.

Behind a pilot feature flag, allow customers to request collection of a meal
they already arranged. Record the restaurant contact, location, order
reference, ready time and customer confirmation that the restaurant expects
Sender+. Route one prepared-food job at a time with a qualified partner and
vehicle, suitable equipment and a direct trip. Route collection delays to
dispatch. GhanaBowl owns restaurant-initiated delivery, ordering, menus and
restaurant billing.

**Verify.** Run representative direct, scheduled, shared-offer and fleet jobs,
including a poor-connectivity route and an exception that dispatch resolves.
Check settlement against the earnings recorded at assignment. With the
flag enabled for test users, a restaurant-ready food collection completes
and a late order reaches dispatch. Review the field evidence and unresolved
operating decisions in the driver plan before opening the pilot to real jobs.

# Sender+ driver app and dispatch plan

10 December 2026 · Implementation proposal

Sender+ will use its own fleet and professionally vetted independent drivers to
collect and deliver parcels. Independent drivers can accept suitable local jobs
or reserve scheduled pickups. Dispatchers can assign work directly and plan
larger fleet routes. Both paths use the same parcel tracking and custody history.

The first working demonstration is a customer booking that staff assign to an
approved driver. The driver opens the job on a phone, collects the parcel and
records delivery. The customer sees the confirmed progress. Build and test that
path before enabling automatic offers or larger routes.

## Product scope and pilot decisions

| Area | Direction |
| --- | --- |
| Customers | Keep general pickup and delivery booking for students, households and businesses. Customers choose locations and timing. Sender+ chooses an eligible fulfilment path. |
| Regions | Start in approved service zones in Greater Accra and Ashanti. Enable local routes as coverage is verified, with interregional routes managed separately. |
| Driver network | Use one driver app for Sender+ fleet drivers and vetted independent delivery partners. Approved partners can take regular parcels and eligible customer-arranged food collections. |
| Vehicle types | Motorbikes and e-rickshaws can serve approved localities. Cars, vans and trucks serve jobs that fit their verified capacity and routes. |
| Immediate offers | Sequential by default. Move on after 2–3 minutes without acceptance or immediately when the driver selects Ignore. In high demand, share the offer with up to five closest eligible drivers. |
| Scheduled work | Customers can choose a pickup window. Drivers can browse nearby scheduled pickups and reserve a compatible job ahead of time. |
| Independent workload | Up to three concurrent ordinary parcel bookings when the combined route can meet the two-hour planning rule, booked windows and vehicle limits. |
| Fleet workload | Assign routes with ordered stops and parcel manifests. Capacity, timing and custody determine the load. Trucks may carry tens of parcels when those checks pass. |
| Partner earnings | Use 60–70% of the delivery fee as a provisional assumption for modelling. The financial model will set the actual policy. Show the exact proposed GHS amount before accepting or reserving a job. |
| Product boundary | Sender+ handles collection of food that the customer has already arranged with the restaurant. Restaurant-initiated dispatch, menus, food ordering and restaurant billing belong to GhanaBowl. |

**Proposed pilot defaults.** Start sequential expiry at 150 seconds, with a
dispatcher-controlled shared-offer switch by zone. For immediate parcel jobs,
measure the two-hour target from each job's own confirmed acceptance. For
scheduled jobs, test against the pickup window and recorded delivery commitment.
Treat these as dispatch planning targets. Set public delivery promises after
field testing.

High-school delivery remains a later product phase. Add customer-app features
where they complete an operational workflow, such as scheduling, delivery
events, proof and messaging. Continue the customer hosted and phone checks in
parallel with fixture-based driver development. Record their results in the
[customer release checklist](customer-release.md).

## Repository and operating responsibilities

As of main commit `37f8d7b`, the customer web app supports general bookings and
private tracking. The driver and operations directories contain planning notes.
Booking ownership, Supabase identity, Django roles, private media and the
customer booking records give the driver phase a starting point. See
[architecture](architecture.md), [authentication](authentication.md) and the
[delivery API](deliveries.md).

| Surface | Responsibility |
| --- | --- |
| `apps/driver-mobile/` | Expo/React Native Android and iOS app with its own app identifiers and release lifecycle. Native sign-in, offers, jobs, schedule, route stops, evidence and a persistent local queue. |
| `apps/customer-web/` | Existing booking and account flow, followed by time selection, progress, proof and delivery conversations. |
| `apps/operations-web/` | Dispatch and manager screens. Start with scoped Django admin actions for the first controlled workflow. Add queue, route and exception views as the pilot grows. |
| `backend/` and Render PostgreSQL | Django verifies identity and enforces current roles, approvals, assignments, custody, scheduling and earnings. PostgreSQL holds authoritative business records and event history. |
| Supabase | Reuse Auth for identity and private Storage for evidence and voice. Django determines file access from PostgreSQL relationships. Keep Storage and other provider secrets on the server. |

Share typed API contracts and platform-independent utilities where reuse is
clear. Keep web components and mobile device services inside their apps.
Preserve existing booking accounts, tracking references, status history,
idempotent receipts and private photo records through additive migrations.
General and legacy workflows should both remain readable. Add new API fields
and endpoints in a way that supports older web and mobile clients during rollout.

## Driver onboarding and availability

- **Sender+ fleet:** authorized staff attach the driver to the fleet, record
  approved vehicles and assign shifts or routes.
- **Independent partners:** applicants sign in, submit driver and vehicle
  details, select operating areas and provide the required vetting evidence.
  Show the application status and requests for corrections. An authorized
  reviewer records the professional vetting outcome and reason. A submitted
  application grants access to its own progress screen. Driver role grants
  continue through the existing authorized Django workflow.
- **Approval and suspension:** model driver approval separately from vehicle
  and driver–vehicle authorization. Record approver, effective dates, document
  expiry where applicable and review history. Keep driver intake data private
  and restrict vetting material to authorized reviewers. Decide the required
  documents and retention with the pilot team before collecting real documents.
- **Availability:** let an approved partner select an approved vehicle and turn
  immediate offers on or off. Capture future availability separately. Use a
  fresh, consented location for immediate proximity. For future work, use the
  driver's selected area and planned schedule.
- **Revocation:** Django checks active account, driver role, approval, vehicle and
  current assignment at each action. Suspension, expiration or reassignment
  removes new offer and private job access as applicable. Dispatch reconciles
  any parcel already in that driver's custody and records the recovery or
  handover.

## Ghana addressing and vehicle zones

Store the pickup and delivery address snapshots with entrances, landmarks,
GhanaPostGPS codes and notes. Keep customer-confirmed pins separate from
estimated geocodes, with source and freshness where useful. A driver can flag
a wrong entrance for review. Confirm corrected directions for the active job
while preserving the original booking details.

Start with a **Navigate** action that hands a confirmed pin or address to Google
Maps. Maps URLs are suitable for this initial navigation handoff without a Maps
API key. Route estimation for automated matching is a separate integration with
its own budget and quality checks. [Google Maps URLs](https://developers.google.com/maps/documentation/urls/get-started)

Review the community GhanaPostGPS wrapper for permission to use the underlying
service, coverage, maintenance and failure handling. If validated, isolate it
behind a Django adapter with timeouts. Keep the original code and allow a
confirmed pin, landmark and instructions to carry the job when lookup fails.
Field-test urban compounds, campus entrances and rural approaches.
[Wrapper repository](https://github.com/jayluxferro/GhanaPostGPS-REST-API)

### Vehicle eligibility

Maintain editable geographic boundaries for service coverage and vehicle
restrictions. Use the verified pickup and delivery points and any applicable
route restrictions. Apply the rules when generating offers, reserving and
assigning. Recheck when a job, vehicle or zone changes.

| Region | Owner-specified e-rickshaw exclusions | Additional candidate exclusions |
| --- | --- | --- |
| Greater Accra | Trasacco Valley, including the intended estate boundary, and East Legon | Cantonments, Airport Residential, Labone, Ridge and Roman Ridge. [Accra residential study](https://researchonline.ljmu.ac.uk/id/eprint/7675/1/Final%20submission%20version_1.pdf) |
| Ashanti | Hilltop and Ahenema Kokoben | Ahodwo, Nhyiaeso, Danyame/Ridge and selected residential parts of Asokwa. [Ghana Housing Profile](https://unhabitat.org/sites/default/files/2025/02/ghana_housing_profile_final_version.pdf) · [Kumasi housing study](https://ir.knust.edu.gh/server/api/core/bitstreams/c0f3657c-7579-4f9c-91a5-785a9b7a3243/content) |

The list records Sender+ policy choices and candidates for a field review.
Confirm the intended Hilltop and estate boundaries before activating their
rules, and confirm allowable vehicle types and road access with local operators.
Use geography, access and vehicle rules for dispatch. Avoid inferring an
individual address's eligibility from its name or property prices.

An e-rickshaw is ineligible when an endpoint is within an active excluded zone
or the route requires a restricted road. Staff can confirm ambiguous locations
and select an eligible vehicle. Vehicle checks also cover capacity, permitted
loads and usable range. Send unknown or bulky loads for clarification when the
app cannot establish safe handling and fit.

## Scheduling, dispatch and reservations

### Job release

1. The customer selects **As soon as available** or **Choose a pickup window**.
   Display times in Ghana local time and store them consistently on the server.
2. Dispatch confirms the service area, contact instructions, package needs,
   payment or quote state when applicable, and the eligible service window.
   An unresolved location, capacity or quote goes to staff review.
3. Each ready job enters an offer queue, a scheduled list or a staff-assigned
   fleet route. Staff can inspect why a job is waiting and take over dispatch.
   Reassignment, outage and cancellations use the same assignment records.

### Nearby offers

Filter for approved drivers with suitable vehicles, time and room for the work.
Use a location freshness cutoff and rank nearby candidates by estimated time
to pickup where available. A short distance alone is insufficient to establish
eligibility. Check all current commitments before including a driver.

- **Sequential offers.** Offer to the highest-ranked eligible driver for the
  configured 2–3-minute response window. On Ignore or server expiry, advance to
  the next eligible driver. A driver who has ignored an offer leaves that round.
- **Shared offers.** During high demand, send to the closest five eligible
  drivers, or fewer when supply is limited. Before acceptance, show the actual
  number of other drivers offered the job. For a five-driver group display
  **“We shared this delivery with 4 other drivers. Kindly accept promptly if you
  can complete it.”** When Django confirms the winner, close competing offers
  and show **“This delivery has been accepted by another driver.”**
- **Offer card.** Show approximate pickup and destination areas, scheduled
  window, parcel count/size and handling needs, expected journey where
  reliable, expiry and exact proposed earnings in GHS. Reveal exact addresses
  and contact details to the confirmed assignee for their task.
- **No match.** Stop stale or repeated offers with bounded retries. Send the
  job to dispatch after the configured rounds or when its remaining window is
  too short. Dispatch can arrange an eligible fleet vehicle, reschedule with
  the customer or resolve the exception.

Persist offer rounds and deadlines in PostgreSQL. A server task advances due
rounds even if the app is closed, and Ignore can advance a round immediately.
Begin by exercising the processor with test accounts. Operate and monitor its
execution cadence before enabling automatic rollover on hosted jobs. The
server enforces expiry even if a processor runs late. Refresh offers in the
foreground while the driver is available. Add push alerts and validate their
behaviour on devices before relying on delivery of offers to closed apps.

Accept, reserve and manual assignment must compete for the **same task**.
Use a transaction, a unique active assignment constraint and a lock or version
check on affected driver commitments. Verify the expected offer/version,
eligibility, expiry and capacity within the claim. Commit the assignment and
close competing offers together. Repeated requests return the original outcome
when the payload matches. A request using the same identifier with changed
content returns a conflict. The driver app obtains server confirmation before
showing a job as assigned. If the response is lost, recover the outcome by
checking the original request or current assignments.

### Scheduled pickups and capacity

The driver home screen includes **“View scheduled pickups near you.”** The
list shows available pickup windows, approximate areas, package requirements
and earnings. Eligible drivers can **Reserve pickup**. Save the reservation to
their schedule using the same claim checks and remove it from availability to
others. Record the confirmed pickup window and send reminders or readiness
checks. A driver withdrawing after acceptance or a material timing change
goes to dispatch with a reason and a reassignment path.

Future reservations occupy calendar capacity during their expected work and
travel windows. They need not consume an active slot for the current shift.
When a reserved job becomes active, include it in the driver's active workload.
An immediate job may be offered only if it fits around those reservations.

Test adding each second or third independent parcel job against the complete
remaining route. Each pickup must precede its delivery. Estimate travel,
loading, waiting and unloading with a buffer. Check each pickup window,
each delivery deadline, and vehicle load at every step. Preserve each existing
immediate job's two-hour deadline when a new job is added. A booking containing
multiple parcels uses one booking slot and still contributes its entire load.
If the estimate is stale, missing or close to the limit, keep the extra job for
staff review or offer it to another driver. Validate this calculation with
field travel times before enabling automatic grouping.

## Fleet routes and parcel custody

| Record | Purpose |
| --- | --- |
| Booking | The existing customer delivery request, owner and tracking reference. Keep the existing Django `Package` record as the booking during the rollout. |
| Parcel | An identifiable physical item for manifests and handovers. A booking can contain multiple parcels. Confirm the actual pieces at collection when needed. |
| Task | A direct delivery or one leg, such as collection to hub, transfer or final delivery. Scope dispatch offers, access and actions to the assigned task. |
| Assignment | Driver, vehicle, task, time window and how it was assigned or reserved. Retain a record of previous assignments. |
| Route and stop | A fleet plan with ordered stops, time windows, vehicle capacity and the parcels expected on or off at each stop. |
| Event | An append-only record of an action, actor, scope, time, reason and changed state. |
| Evidence and earnings | Private proof references and the agreed partner pay record, linked to their task or parcel as appropriate. |

A dispatcher can plan a truck route that collects 30 parcels from six locations
and unloads them at a hub. The driver sees a stop list and manifest, confirms
which parcels were loaded, and records exceptions for missing or damaged items.
Hub staff acknowledge receipt. A subsequent delivery driver gets the parcels
allocated to their task. Direct routes use the same records with fewer legs.

Enforce vehicle limits and deadlines across the route, with a review screen
before publishing. Start with staff ordering stops and confirming items against
the manifest. Add QR/barcode scanning before expanding the volume of multi-stop
routes. A scan identifies the expected parcel for a particular stop and permitted
action. Support a manual lookup if a label is unreadable. A completed stop or
loaded truck leaves any unfinished parcel visible on the manifest.

### Status, proof and exceptions

- Give drivers explicit actions such as **Arrived at pickup**, **Confirm
  collection**, **Confirm handover**, **Confirm delivery** and **Report a
  problem**. Validate the action against current assignment, parcel custody
  and the job's permitted next steps. Staff changes use audited transitions.
- Track who has each parcel. For a handover, record the sender, receiver and
  confirmed pieces. Keep disputed or missing pieces open for dispatch.
  Reassignment before pickup differs from an in-custody transfer.
- Require the applicable proof at final delivery. Use a private photo and/or
  staff-approved acknowledgement or code rules. Display confirmation to the
  booking owner after the server validates and attaches the evidence.
  Decide proof requirements and retention with pilot operations.
- Capture structured reasons for no answer, wrong address, a missing parcel,
  refusal, damage or delay. Let dispatch set the next step, including retry,
  reschedule, return or recovery. Keep the exception separate from the last
  confirmed physical custody.
- Publish useful customer milestones from confirmed events. For a
  multi-parcel booking, distinguish partially completed work from completion
  of all parcels. Keep public tracking limited to its status projection.
  Protect contact details, notes, images, driver locations and proofs.

Commit task, parcel and customer-visible state together with the relevant
audit event. Record server and device timestamps, actor, previous/new state,
assignment version and reason as relevant. Use idempotent actions and surface
conflicts for staff rather than rewriting previous events. Preserve legacy
tracking interpretation and prevent older status actions from bypassing new
custody rules on jobs enrolled in driver dispatch.

## Driver experience, communication and weak connectivity

### Screens

| Screen | Main actions |
| --- | --- |
| Home | Go available or offline, see the active task and the next stop, view new offers, open scheduled pickups, check pending updates. |
| Offers | Read the pickup window, approximate route, load and earnings. Accept or Ignore. Show a clear expired or already-assigned state. |
| Today and schedule | View assigned jobs, route stops and upcoming reservations. Open exceptions and see acknowledged timing changes. |
| Job detail | Navigate, call, send a message, read collection notes, confirm custody actions and collect proof for the current task. |
| Account and earnings | Check approval, selected vehicle, operating zones and per-job payout history. |

Use high contrast, large touch targets and persistent sync/connection
feedback. Give the current task a clear primary action. Keep addresses,
tracking codes and notes readable in bright conditions and on small phones.
Ask for location, camera and microphone access when the corresponding
feature is used. Live location is a later pilot capability with freshness
labels, duty controls and delivery-specific visibility. Stop collecting it
when the relevant availability or assignment ends.

### Private messages and proof

Add a delivery conversation for the booking account, eligible assigned driver
and authorized support. Both customer and driver can initiate and reply with
text or audio. Target 10–20 seconds for voice updates and cap recordings at
20 seconds while allowing shorter clips. Provide preview, cancel, playback,
retry and text fallback. Paginate and refresh incrementally. Show draft, queued,
sent and failed states. Keep push notification contents minimal when enabled.

Treat receipt contact fields as operational details. Any later recipient
conversation access needs explicit verification and permissions. After
reassignment, revoke the former driver's thread access under the assignment
rules. A dispatcher can view the relevant audit history within their scope.

Reuse the private-media pattern for proof and voice, with separate purpose and
retention rules. Validate file type, size and actual audio duration on the
server. Compress photos and upload media before committing its proof or
message reference. Record pending uploads and clean up abandoned files.
Authorize short-lived access for the intended participants, and keep the
Storage credential server-side.

### Offline work

- Cache the minimum assigned stops, parcel details, needed contacts and
  actions in app-private storage. Use SQLite for the persistent work queue
  and cache, and protect secrets with a platform-backed secure storage
  adapter. Verify encryption for sensitive cached data in the chosen build.
  Evaluate SQLCipher for the SQLite cache with a native development build.
  [Expo SQLite](https://docs.expo.dev/versions/latest/sdk/sqlite/) ·
  [Expo SecureStore](https://docs.expo.dev/versions/latest/sdk/securestore/)
- Persist a unique action ID, assignment/version, dependencies and local
  attachment paths before displaying **Saved on this device**. Retain queued
  work across app restarts for the same account. Reconcile on reconnect and
  app foreground with bounded retries, and expose a manual retry.
- Keep **Awaiting sync**, **Confirmed** and **Needs review** distinct. Django
  rechecks permission, state and idempotency before each replay. After a
  timeout, recover the last known outcome before repeating the action.
  Resolve a changed assignment without overwriting newer dispatch work.
- Accepting offers, reserving pickups and confirming an assignment require
  an online server response. An offline custody or message attempt stays
  pending until acknowledged. Show the last sync time and leave cached
  directions available within the authorized offline window. Cached details
  provide a fallback when map routing is unavailable.
- Expire cached access, clear account-specific data on logout or account
  switch, and remove records on sync when assignments are revoked. Warn the
  driver about pending work before voluntary sign-out and route unresolved
  custody to dispatch. Test delayed revocation while offline and the
  reauthentication and recovery path on reconnect.

## Customer-arranged food collection

Keep this as a narrowly scoped pickup option in Sender+. The customer orders
from the restaurant separately and confirms that the restaurant expects a
Sender+ driver. Collect the restaurant location, pickup contact, order name or
reference, expected ready time and delivery destination. Use the confirmation
**“I’ve arranged the order and informed the restaurant that Sender+ will collect
it.”** The driver collects an already-arranged order and the booking covers
delivery.

Use a separate prepared-food handling requirement. Check equipment, packaging,
ready time and feasible travel time before offering the job to an eligible
partner. Start with one prepared-food order at a time and no parcel stop that
delays it. Apply food-specific delivery targets and route directly to the
recipient. Handle readiness delays and collection failures as dispatch
exceptions. Packaged foodstuffs can use the ordinary parcel workflow subject
to the approved goods policy. Use a feature flag to pilot this after core
parcel dispatch works.

## Earnings, operations and scale

Show the proposed partner earnings before acceptance or reservation and store
that amount, currency, fee basis and policy version on the accepted offer.
When multiple partners handle a delivery, allocate one aggregate driver share
across the relevant legs. For a test fee of GH₵100 at 65%, the total partner
allocation would be GH₵65. Two legs could receive GH₵25 and GH₵40 under an
agreed split. Use configurable test rates while the financial model is pending.
Keep payout states such as pending, approved, paid and disputed with a
reconciliation record. Start with controlled manual reconciliation. Real
paid operations require approved rates, settlement, cancellations and waiting
or return rules.

Staff need a scoped queue of unassigned, offered, reserved, active and
exception jobs. Give them driver vetting, vehicle and zone management,
staff assignment/reassignment, schedule conflicts, manifest edits, custody
resolution and payout review as those stages ship. Show why a match failed,
who last had the parcel and what action is due. Record changes with staff
identity, time and reason.

Start with indexed queries for active drivers by zone, tasks by assignment and
window, pending offers by due time, and events by booking or cursor. Bound
offer batches and list sizes. Keep location freshness records separate from
durable custody events. Add server capacity, routing calls and workers against
measured demand. Use navigation handoff and test fixtures while testing with
the existing stack. Confirm map, notification, storage and distribution costs
before committing to paid use.

Track offer-to-acceptance time, match rate, on-time pickups and deliveries,
missed reservations, route utilization, lost or damaged parcels, pending sync
age and payout exceptions. Compare by locality, vehicle class and fulfilment
path. Use these measures to tune coverage and workload rules before expanding.

## Implementation order and acceptance

Use the [ten implementation prompts](driver-app-prompts.md) to work through
these six batches and verify each change before starting the next one.

| Batch | Deliverable | Acceptance demonstration |
| --- | --- | --- |
| **1. Approved driver access and manual assignment** | Initialize the native app. Add driver/vehicle approvals, a direct task and assignment history, scoped staff actions, driver sign-in, Today and job detail. Start device persistence and retry identifiers. | A customer books. Staff assign an approved fleet or partner driver. The correct driver sees the job. A second driver is denied, and reassignment removes the former driver's access. |
| **2. Pickup through proof** | Add explicit custody actions, audit events, failed attempts, proof and the customer event timeline. Test a direct job with a real phone. | One collection and delivery appear once after retries. An invalid or unauthorized status change is rejected. Customer proof stays private. |
| **3. Scheduling and nearby offers** | Add customer pickup windows, driver availability, verified zones and navigation handoff. Implement sequential and shared offers, reservations, earnings and the three-job feasibility check. | Ignore and expiry advance the queue. Two drivers accepting at once yield one winner. A scheduled commitment blocks a conflicting trip. A restricted e-rickshaw and infeasible third job are excluded. |
| **4. Fleet routes and dispatch screens** | Add stop manifests, per-parcel confirmations, hub handover and operations queue views. | A fleet driver collects a multi-stop load, transfers selected parcels and reports an exception without marking other parcels delivered. |
| **5. Messages and offline recovery** | Complete private text/audio, media retry, sync states and recovery. Add the gated customer-arranged food collection option once the equipment and timing rules are ready. | Driver and customer exchange text and voice with correct permissions. Airplane-mode actions and uploads survive restart and sync once. A delayed food pickup is visible to dispatch. |
| **6. Controlled field pilot** | Validate configured zones, pricing and payouts, staff recovery, support, monitoring and independent app distribution. | Run a controlled pilot in enabled Greater Accra and Ashanti zones on physical Android and iPhone, with fleet and partner jobs, poor connectivity and real address handovers. |

Build each batch in a reviewable PR with migration and rollback notes where
applicable. Test concurrency against PostgreSQL. Use isolated driver/customer
accounts, then verify hosted identity, storage and messaging with controlled
fixtures. Check denied access, interrupted requests, stale GPS, clock skew,
vehicle changes, reserve races, reassignment after custody, partial manifests
and failed proof uploads. Measure battery and data use on phones. Record
automated, hosted and field results separately.

**First two PRs.** Prompt 1 establishes driver and vehicle access. Prompt 2
adds one manually assigned direct job. Use fleet and partner fixtures and a
scoped dispatcher to demonstrate assigned-job reads and reassignment in the
native app. This work can proceed while business owners map the zones and
complete vetting, proof and commercial decisions.

**Before opening the pilot to real work.** Confirm service polygons and
vehicle/route rules, especially the intended Hilltop boundary. Set vetting and
document expiry rules, proof and returns policy, scheduled pickup lead times,
food handling criteria, actual GHS rates and partner settlement. Verify the
support path, customer hosted checks and the provider configuration needed
by the pilot. Record the launch decisions and evidence in the repository.

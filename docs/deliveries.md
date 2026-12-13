# Booking accounts and delivery access

`Package.booked_by` records the Django account that submitted the booking. It
identifies the booking account and carries no legal ownership rights over the
parcel. Django sets it from the authenticated request, using the existing
Supabase or legacy authentication path. Request payloads cannot set or change
the booking account. Deleting an account clears the link and preserves the
delivery and its tracking code.

Guest submissions still work and have no booking account. Deliveries created
before the migration also remain unclaimed. My deliveries shows bookings
created while signed in to that account after rollout. Matching contact
information and tracking codes do not link existing deliveries to an account.
A tracking code identifies a delivery and gives access only to its public
tracking information.

## API contracts

Routes have no trailing slash. Keep using the configured authentication scheme:
`Authorization: Bearer <access token>` for Supabase or
`Authorization: Token <token>` for legacy Django token authentication.

| Request | Access | Successful response |
| --- | --- | --- |
| `POST /submit-package` | Authenticated for service-aware requests; legacy guest and authenticated requests still supported | Booking receipt and tracking code. |
| `GET /submit-package` with `Idempotency-Key` | Authenticated booking account | Receipt for a previously committed request by that account, otherwise 404. |
| `GET /track/{tracking_id}` | Public | Exactly `tracking_id`, `status`, `status_display`, `created_at` and `updated_at`. This response is the same for signed-in callers. Unknown codes return 404. |
| `GET /deliveries?page=1` | Authenticated booking account | `count`, `next`, `previous` and `results`. Each page contains up to 20 deliveries, ordered by descending creation time and then descending primary key. Results include the tracking code, parcel name, workflow, purpose, pickup and delivery towns, current status and timestamps. |
| `GET /deliveries/{tracking_id}` | Authenticated booking account | Private delivery detail with the tracking and status fields, booked parcel information, sender and recipient contact/address fields and the existing photo fields. |

Private detail includes the summary fields plus `package_type`, `weight`,
`value`, `description`, `photo`, `photo_url`, and `name`, `phone`, `email` and
`address` fields prefixed with `sender_` or `recipient_`. It omits account IDs.

The private endpoints return 401 without authentication and disable response
caching. Private detail returns 404 for unknown codes, another account's
deliveries and unclaimed deliveries. Driver or staff role alone grants no access
through the customer endpoints. Authorized operations staff can continue using
the existing status advancement and admin flows.

The customer tracking page has no status advancement control. It shows the
public journey status and, when signed in, separately requests private delivery
detail. Only a successful booking-account check reveals the package photo and
a link to the full delivery details. Guests and other accounts still see only
public tracking information. Photo failures can be retried without interrupting
tracking; switching deliveries or accounts clears the previous private result.

## General customer bookings

The signed-in web form creates **general** deliveries. A named shop, hostel,
office, home or station is a valid pickup or delivery location. Customers enter
one address or location name on each side. An account may arrange a booking for
someone else and may use a different person as the collection contact.

Use an authenticated multipart `POST /submit-package` with a UUID
`Idempotency-Key`. The web app sends `service=general`. A request with `purpose`
and no `service` also uses this workflow. Combining business fields with a
legacy service returns a field error. Django assigns ownership and initial status.

| Detail | Contract |
| --- | --- |
| Booker | `booking_role` is `sender`, `recipient` or `third_party`. |
| Purpose | `purpose` is required and is either `personal` or `business`. For `business`, send `business_party` as `sender`, `recipient` or `both`. |
| Businesses | Send `sender_business_name` and/or `recipient_business_name` for the selected sides. Each selected side requires a nonblank name plus its usual contact person and Ghana phone. Omit business fields on other sides and on personal bookings. |
| Locations | Each side requires its `sender_` or `recipient_` address, name and phone plus `pickup_area` or `delivery_area`. Region, GhanaPostGPS, email and instructions are optional. The instructions can include a landmark, hall, operator or arrival reference. |
| Package | `package_name` describes the contents in one field. `package_type` is optional on this workflow. Send `packed_size`, a positive integer `parcel_count` and a required nonnegative total contents `value` in GHS. `weight_known=true` requires a positive total `weight` in kg. `weight_known=false` stores null weight. |
| Extras | `photo`, `dimensions`, `handling` and `description` are optional. Unknown weight and bulky or uncertain size enter the staff clarification queue. Existing photo validation and private grants apply. |

Staff advance general bookings one step at a time through the existing
permission-checked action. Each machine value identifies its public stages
even when a customer opens a shared link while signed out.

| Status | Customer sees | Staff action leading to this stage |
| --- | --- | --- |
| `booking_received` | Booking received | Account submits the booking |
| `general_awaiting_pickup` | Awaiting pickup | Staff accepts it for collection |
| `in_transit` | Collected and in transit | Staff records collection |
| `general_out_for_delivery` | Out for delivery | Staff records the final delivery leg |
| `general_delivered` | Delivered | Staff records handover |

`GET /dashboard` counts all three workflows. Its active and recent rows include
owned pickup and delivery towns. `GET /deliveries?purpose=business` can be
combined with `q`, `service`, exact `status` and `page`. Earlier unclassified
rows appear in unfiltered history. Django admin supports purpose, business
party, role, service, status and clarification filters, plus trading-name search.
Owner-only detail returns the purpose, party, business-name snapshots and
associated profile UUIDs. Public tracking still returns exactly the five fields
in the API table.

### Saved business details

A customer may maintain multiple businesses they own or represent. Each has a
server-generated UUID, a required `name`, and optional `address` and `town`.
Django scopes listing, retrieval, editing, deletion and booking association to
the authenticated account. These records carry no authorization roles.

| Request | Result |
| --- | --- |
| `GET /business-profiles?page=1` | Owned active businesses, 20 per page. |
| `POST /business-profiles` | Create after an explicit save. A UUID `Idempotency-Key` deduplicates an identical retry. A different request with the same name can create a separate business. |
| `GET`, `PATCH`, `DELETE /business-profiles/{uuid}` | Read, edit or remove an owned business. A foreign or removed UUID returns 404. Removal erases reusable details and retains the identifier and request receipt. |

For an active business side, select an owned `sender_business_profile` or
`recipient_business_profile` UUID to associate a saved entry and send the name
snapshot with the booking. Alternatively, an explicit `save_sender_business=true`
or `save_recipient_business=true` creates an owned profile from that side’s name,
address and town. The form starts each save unchecked. A side can select an
existing profile or create one per submission. The booking, new profiles, photo
attachment and eligible email intent commit together. Changing or removing a
saved entry leaves the recorded booking details intact. Saving a booking
address on the receipt is a separate opt-in and region is optional.

### Earlier clients, drafts and receipts

Business classification is nullable for historical deliveries. Migration
`packages.0007_general_bookings_and_business_profiles` adds the profile table
and nullable booking columns without updating historical rows. Campus and
doorstep clients retain their contracts below. All fields added to the request
fingerprint participate when supplied. Replaying an older request uses its
original fingerprint, including the original photo identity. Booking keys and
receipt lookup are scoped to the owner.

The browser keeps new drafts in an account-specific `v2` storage key. It checks
the older `v1` key for seven-day drafts as well. A pending legacy submission
takes priority and checks its receipt first. On a 404 it may replay the exact
old payload with the old key and original photo. An unsent old draft offers an
explicit conversion that copies the contacts and package, carries transport and
campus details into instructions and asks for purpose before review. Conversion
gets a fresh key. New pending attempts freeze the submitted fields. Completing
one attempt clears its matching draft.

## Service-aware bookings

This contract serves earlier campus and doorstep clients.

Send a multipart POST to `/submit-package` with a UUID in the
`Idempotency-Key` header. The required fields are:

| Area | Fields |
| --- | --- |
| Service and role | `service` is `bus_to_campus` or `doorstep`. `booking_role` is `sender`, `recipient` or `third_party`. Django always assigns the booking account from authentication. |
| Actual locations and contacts | `sender_name`, `sender_phone`, `sender_address`, `pickup_area`, `recipient_name`, `recipient_phone`, `recipient_address`, `delivery_area`. Here the sender fields represent the physical **pickup contact and location**. For campus service `campus` is also required. |
| Parcel | `package_name`, `package_type` (contents), `packed_size`, positive whole `parcel_count`, and `weight_known` (`true` or `false`). When true, send positive total packed `weight` in kg, with up to two decimal places. When false, omit `weight`; Django stores null. |
| Value | `value` is the estimated total contents value in GHS with up to two decimal places. Zero is accepted when explicitly supplied. This is separate from the delivery charge. |

Optional fields include `sender_email`, `recipient_email`, `pickup_gps`,
`delivery_gps`, `pickup_instructions`, `delivery_instructions`, `description`,
`dimensions`, `handling` and `photo` (image up to 10 MB). Include a description
when `package_type=other`. For campus requests only, clients may send `hall`,
`transport_operator`, `parcel_reference` and `expected_arrival`. Physical
contacts accept Ghana local or +233 format and are stored in +233 form. Format
checks do not confirm that a contact answers. The profile helps prefill the
selected contact side and is unaffected by booking edits.

`BOOKING_SUPPORTED_AREAS` optionally limits both entered towns/areas to a
case-insensitive, comma-separated list of confirmed names. Leave it empty for
local testing and manual review. This list establishes neither route coverage
nor a pickup time.

On a network error, preserve the reviewed payload and photo identity. Check the
receipt with the same key. A 404 can mean the first request is still in flight.
Retry the same fields and same photo name and bytes with that key. PostgreSQL
serializes first use per booking account, with a unique account/key constraint.
Matching requests return the original receipt. Different fields or photo contents
on a committed key return 409. A definitive validation response creates no
booking; the UI permits correction and assigns a fresh key. After an uncertain
response the UI holds edits and checks the existing attempt first. If the receipt
exists it can be reopened without reselecting the photo.

Each browser draft expires seven days after the last edit or
submission attempt, then removes it when the booking page next opens. Successful
submission removes the local draft. Logout hides the draft; signing in as the same
account can reopen it on that device. Browser storage holds contact and parcel
information, a request key, and the name and hash of a submitted photo, but no
credentials or image bytes. Reselect the same photo after reopening to replay an
unconfirmed upload. Check My deliveries if an expired draft had been submitted.

The permanent receipt is the private `/deliveries/{tracking_id}` page. Its
owner check remains in Django. Old `/submit-success` links lead to My deliveries
without making a success claim. Private responses add service and parcel fields,
including `weight_known`; public tracking retains the same five-field projection.

## Status and internal review

Campus bookings retain `waiting_bus → en_route_campus → at_campus_hub → delivered`.
Doorstep bookings use `awaiting_pickup → out_for_delivery → doorstep_delivered`.
Authorized staff can advance one step through the existing endpoint or Django
admin action. The terminal status returns 409 through the API. Django admin
displays and filters `clarification_required` for unknown weight and bulky or
uncertain size. Staff can record clarification notes and clear the flag once
resolved. The workflow makes no vehicle or price decision.

## Compatibility and rollout

Apply `accounts.0006_optional_address_and_phone_validation` and
`packages.0003_reliable_bookings` before deploying the API, then release the
customer bundle. The API continues accepting the older payload without a key or
service-aware fields, including guest bookings. That compatibility path retains
the old validation and does not deduplicate submissions. New web bookings require
authentication and a key. Deploy the API first so the new frontend always
reaches the new contract.

Existing rows keep their tracking codes, ownership, address/contact snapshots,
photos, weight and value. Old records default to the campus lifecycle;
`weight_known=null` distinguishes legacy records with no explicit weight choice
and historical zero remains unchanged. No old or guest delivery is claimed by
matching contact information. Keep the expanded schema on rollback. A pre-change
API can misinterpret new doorstep states or nullable weights, and dropping new
columns would lose booking data. Prefer a forward fix or verify a rollback
against a staging copy with new-format data.

## Dashboard, search and public refresh

- `GET /dashboard` is private. Counts aggregate all owned records, with
  `delivered`, `doorstep_delivered` and `general_delivered` counted as completed. Active and recent
  lists each contain up to five records, ordered by creation time and ID newest first.
- `GET /deliveries` supports optional `q` (up to 100 characters, exact tracking
  code or case-insensitive substring of parcel name/description), `service`,
  `status`, `purpose` and `page`. Unknown filter values return 400. Pages contain
  20 records. Search, totals and ordering all use booking-account scope.
  Responses add `service` to each summary and use an owner/creation index.
- Public sharing uses `/track?code=<tracking-code>`. The public API continues
  exposing the same five fields. Owner-only details and photo requests still
  use the authenticated endpoints. A tracking page shows the current stage and
  possible service stages. It has no event log.
- Tracking status and open booking details check every 30 seconds while visible
  and online. Checks are sequential, have a 15-second deadline and back off to
  60 then 120 seconds after transient failures. Manual refresh is available.
  Hidden/offline pages stop scheduling checks and resume on visibility or
  reconnection. A transient failure can retain a marked stale result. Account,
  route changes or access denial clear private results. The timestamp is the
  recorded delivery update, independent of when the browser checked.

## My addresses

`GET /addresses` lists owned addresses, default first and then by label and ID,
in pages of 20. `GET/PATCH/DELETE /addresses/<id>` are account-scoped. Create
via `POST /addresses` with `Idempotency-Key: <uuid>` and JSON fields
`label`, `contact_name`, `phone`, `address`, `town`, optional `region`,
`ghana_post_gps`, `campus`, `hall`, `instructions` and `is_default`.
The Ghana physical-contact validator is shared with bookings.

Set a default explicitly. Updating it clears the former default atomically
under an account row lock and a PostgreSQL unique constraint. Clearing or
deleting a default leaves no default. The booking picker lists it first without
preselecting it. Deleted rows are hidden and their address fields erased. Only
receipt metadata is retained to prevent old requests recreating the address.

With an owned `booking_code` and `booking_side` (`pickup` or `delivery`),
the same account can save each side once; a retry of the original payload
returns that row. Changed content for an already-saved side returns 409 and
can be edited in My addresses. Deleted receipts return 410. Separate manual
addresses with similar details are supported. Saved address selection copies
editable values, including optional `pickup_region` or `delivery_region`.
Editing a saved address or a booking form updates neither the other record
nor the account profile.

## Support

`GET /help` is public and includes only configured channels.
`GET/POST /support-requests` lists or creates private tickets.
`GET /support-requests/<reference>` exposes the original request.
`GET/POST /support-requests/<reference>/messages` lists or adds customer
follow-ups. Lists are bounded to 20 per page. A ticket has a UUID reference,
subject/category, message, customer-visible status and timestamps. An optional
`tracking_id` must belong to the caller; it is required for cancellation
or address-change requests. These requests have no side effect on the delivery.

POST requires an account-scoped UUID in `Idempotency-Key`. Replays return the
original ticket or message; changed content returns 409. Limits are five new
tickets and twenty follow-ups per account per rolling hour. Successful retries
do not count again. The web form retains failed text and the same key while
open. After an interrupted session, check My support requests before starting
a new ticket.

Django admin requires staff-site access and the relevant Django model
permissions. Assign `view_supportrequest`/`change_supportrequest` for
triage, `view_supportmessage`/`add_supportmessage` for customer replies,
and `view_supportinternalnote`/`add_supportinternalnote` for staff notes as
appropriate. Requests can be searched by reference, subject or booking code.
Customer replies and internal notes have separate tables, forms and access
paths. Customer APIs serialize only public-to-the-customer fields and replies.

## Private photo grants and booking confirmation emails

Private booking details add `photo_state` and `booking_email_state`. The old
photo fields return null. The booking account can request a temporary grant
using `GET /deliveries/{tracking_id}/photo`. Public tracking continues to
expose the original five fields. New bookings receive 32-character random
tracking codes. Existing codes and direct links remain valid.

Guests can still submit older-format bookings without photos. Attaching an
image requires authentication. Multipart validation uses the limits exposed
at `GET /media-policy`. Receipts contain stable tracking data only. See
[Customer release](customer-release.md) for storage, email and cleanup operations.

## Direct driver custody and private delivery proof

Apply `packages.0009_alter_privatemedia_purpose` and `drivers.0003_custodyevent`
with `python manage.py migrate`. These add the proof purpose and event history.
For rollback preserve those records and pause dispatch writes. Reverting to
older code can reopen legacy status controls and make proof eligible for
old media cleanup logic.

Use the existing private Supabase bucket and backend settings
`SUPABASE_URL`, `SUPABASE_MEDIA_BUCKET` and `SUPABASE_STORAGE_SECRET_KEY`.
Allow the server to upload, sign and clean up objects under `proof/`.
Keep the bucket private. Test policy requires one validated handover image
selected on the phone. Pilot evidence requirements and retention remain open.
Django processes it through the booking image pipeline. A failed upload
leaves custody intact and a pending record for normal media cleanup.

| Direct action | General | Doorstep | Campus |
| --- | --- | --- | --- |
| Arrival | general_awaiting_pickup | awaiting_pickup | waiting_bus |
| Collection | in_transit | out_for_delivery | en_route_campus |
| Handover with proof | general_delivered | doorstep_delivered | delivered |

Direct deliveries skip intermediate hub and routing steps. An existing
assigned job already past pickup starts with driver custody. Earlier tracking
codes stay readable. The legacy status endpoint and admin bulk action apply
only to bookings outside driver dispatch.

The driver sends the assignment version, last event revision, device time
and a request UUID to `POST /driver/jobs/{assignment}/actions`. Retry with the
same fields and photo bytes. The current eligible driver can recover a result
through `GET /driver/jobs/{assignment}/actions/{version}/{uuid}` even after
delivery. Dispatchers open **Drivers → Dispatch bookings** to see custody,
failure reasons and the actor on each event. Retry reopens the last stage.
Reschedule and recovery keep the job paused until dispatch selects retry.
These decisions preserve the last confirmed physical custodian.

The booking owner's delivery page lists confirmed arrival, collection and
handover times. Only that account can request `GET /deliveries/{tracking_id}/proof`.
Grants use `MEDIA_SIGNED_TTL` (120 seconds by default). Booking photos keep
their separate grant endpoint. Public tracking retains its five fields.

## Directions and vehicle eligibility

Install the backend requirements (including Shapely) and run
`python manage.py migrate`. Migration `drivers.0004_route_reviews` adds
vehicle limits, zone revisions and booking-specific route reviews. It leaves
existing data unclassified. Older pickup pins are readable and prefill the
first review. For rollback, keep the new tables for audit and pause new
assignments until the eligibility checks are available again.

### Staff workflow

- Grant designated zone editors Django **view**, **add** and **change** on
  Zone. Use the corresponding Vehicle limits permissions for fleet editors.
  The dispatcher role allows booking review. It grants no zone editing rights.
- In **Drivers → Zones**, enter a unique name, region, source and a simple
  polygon as an array of `[latitude, longitude]` pairs. A blank restriction
  marks service coverage. A selected vehicle type excludes that vehicle from
  the polygon, including its edges and any road through it. Use separate
  polygons for restricted road corridors. Each edit creates a revision
  recording the editor and time. Only the latest revision by name applies.
  Deactivate a rule by clearing Active on the latest version.
- Live activation requires staff verification and source evidence. For
  e-rickshaws, use the exact names **Trasacco Valley** and **East Legon**
  in Greater Accra, **Hilltop** and **Ahenema Kokoben** in Ashanti. Missing
  exclusion evidence for either endpoint's region requires review. All four
  boundaries still need confirmation, especially the intended Hilltop area
  and the extent of the Trasacco estate. Verify service areas and road
  restrictions before pilot use.
- In **Vehicle limits**, record type, weight capacity in kg, usable range in
  km and permitted load classes as a JSON list such as `["ordinary","fragile"]`.
  Supported classes are ordinary, fragile and special.
- In **Dispatch bookings → Review directions and load**, enter confirmed
  pins for both stops, entrance and landmark details, route length and
  intermediate road points in travel order. Check road access only after
  confirming the actual route, including both entrances. Each new review
  starts with road access unchecked. Saving it unchecked pauses navigation
  and collection until a dispatcher verifies the route again. The route check
  connects the supplied points with straight segments. Supply bends and
  detours explicitly. Leave uncertain roads unchecked. Enter the load
  class and a reason for the review. Record measured total weight if
  unknown. For dimensions, handling, large or uncertain packages and
  clarification cases, confirm physical fit for the specific vehicle.
- Dispatch sees **Eligible**, **Review** or **Blocked** with the reason.
  Only eligible choices can be assigned. Django checks again on reassignment
  and collection. The dispatch list recomputes current vehicle warnings on
  refresh, including after pickup. A new restriction preserves custody.
  After a wrong-address report, save a corrected review and select Retry.
  Review history records the actor, time, road check, waypoints and pins separately from the
  customer's original addresses, GhanaPostGPS codes and instructions.

### Driver navigation

The current driver's `GET /driver/jobs/{id}` returns `reviewed_route` with
the review ID and ordered waypoints when the vehicle remains eligible.
The pickup and delivery pins in the same response are the endpoints.
Otherwise the route is null and `route_review_required` is true. A new
restriction after collection preserves the driver's custody and manual
instructions. The app checks the latest assignment and review before
opening each link. Deploy the API first and update the driver app before
field use. Older builds still open destination-only links.

While assigned and before arrival, authorized job detail includes
`approach_status`, `approach_review_required` and `reviewed_approach`.
An approved handoff carries its assignment approval ID, verified current
position and remaining ordered waypoints. The app sends a consented
foreground fix using `POST /driver/jobs/{id}/location` and checks the
updated job before opening the first remaining section. Reassignment,
withdrawal, suspected deviation or stale GPS can withhold the link.
Manual instructions, reporting and custody remain independent. See
[active pickup navigation](nearby-offers.md#prompt-5b--active-pickup-navigation)
for expiry, corridor checks, deployment and rollback. For both legs
the driver sees verified points in order. Each [Maps link](https://developers.google.com/maps/documentation/urls/get-started#directions-action)
includes the start, destination and up to three intermediate points for
mobile browsers. Longer trips use consecutive sections with a shared
endpoint. Maps can skip points or change roads between them. Compare the
route before departure and stop safely to contact dispatch if it differs.

### Local demonstration

On an isolated development database use `DEBUG=true` and
`DRIVER_TEST_ZONES=true` and run `python manage.py loaddata test_zones`
once. This mode evaluates only synthetic polygons. Live mode ignores
fixtures. The coordinates below are arbitrary test data.

1. Book one small 3 kg parcel. Configure approved van and e-rickshaw
   pairings with ordinary loads, 100 kg capacity and 90 km usable range.
   Confirm a fresh origin inside the test area for each assignment.
2. Review pickup `[5.51,-0.19]`, delivery `[5.535,-0.165]`, 12 km,
   ordinary load and checked roads. Enter an entrance and landmark. The
   e-rickshaw is blocked by the Trasacco Valley test square. The van can
   be assigned. Swap the pins to check the reverse direction.
3. Move delivery to `[5.51,-0.12]`. Both endpoints now clear the test
   exclusion. For a road crossing use waypoints `[[5.51,-0.14],[5.565,-0.135]]`
   and 25 km. This crosses the East Legon test polygon. Clear a confirmed
   pin or leave access unchecked to see Review.
4. Open Job details, check both Maps destinations, report Wrong address,
   correct the entrance in dispatch and retry. Confirm the original booking
   address is still visible beside the corrected entrance.
5. With the job open, change the waypoints in dispatch and save with road
   access unchecked. Tapping the old navigation button should refresh the
   job without opening Maps. Confirm the roads for the revised route, save
   and refresh. On Android and iOS check a route with four intermediate
   points and confirm that the second section starts at the fourth point.

### GhanaPostGPS lookup evaluation

The [community wrapper](https://github.com/jayluxferro/GhanaPostGPS-REST-API)
documents address and reverse lookups, a Kumasi example, missing results
and sample clients with unbounded timeouts. Its published examples establish
neither service availability nor reliable regional and entrance coverage.
GitHub reported no repository license. Permission to use the underlying
service for Sender+ and to transmit customer location data is pending.
The app uses manual confirmation. Staff can enter estimates separately.
Only confirmed pins drive navigation and polygon checks. Any future approved
lookup needs a server-side adapter, bounded timeout and field validation
in both regions.

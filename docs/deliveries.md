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
| `GET /deliveries?page=1` | Authenticated booking account | `count`, `next`, `previous` and `results`. Each page contains up to 20 deliveries, ordered by descending creation time and then descending primary key. Results contain `tracking_id`, `package_name`, `status`, `status_display`, `created_at` and `updated_at`. |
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

## Service-aware bookings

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

The browser keeps one draft per account for seven days from the last edit or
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
  `delivered` and `doorstep_delivered` counted as completed. Active and recent
  lists each contain up to five records, ordered by creation time and ID newest first.
- `GET /deliveries` supports optional `q` (up to 100 characters, exact tracking
  code or case-insensitive substring of parcel name/description), `service`,
  `status`, and `page`. Unknown service/status values return 400. Pages contain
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
`label`, `contact_name`, `phone`, `address`, `town`, `region`, optional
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

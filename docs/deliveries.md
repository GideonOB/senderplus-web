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

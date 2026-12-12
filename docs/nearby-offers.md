# Driver Prompt 5 of 10 · Nearby offers

This pilot covers immediate direct deliveries. Dispatchers explicitly release
a reviewed booking. Partners receive offers while Sender+ is open. A dispatcher
can still assign manually, including to fleet drivers.

## Local pilot

Use a **disposable local database** and the existing backend dependencies.
Use PostgreSQL 18 with TLS for concurrency tests. The project requires TLS
for DATABASE_URL. For a local non-TLS container, use a local-only settings
module importing senderplus_core.test_settings and setting
`DATABASES["default"]["OPTIONS"]["sslmode"] = "disable"` only after asserting
that the connection host is 127.0.0.1. Keep production TLS enabled. With
DATABASE_URL empty, SQLite is enough to walk through the screens, but skips
the locking tests. Supply the normal local SECRET_KEY. In backend run

```sh
export DEBUG=true DRIVER_TEST_ZONES=true
python manage.py migrate
python manage.py loaddata test_zones
python manage.py offer_demo
python manage.py changepassword demo-dispatch
python manage.py runserver
```

Use the same settings in a second terminal. The processor is independent
of HTTP and the driver app. Pick one command.

```sh
python manage.py process_offers --limit 50
python manage.py process_offers --watch
```

The fixture command requires local DEBUG and test polygons. It creates six
approved partners per region, named demo-accra-0 through demo-accra-5 and
demo-ashanti-0 through demo-ashanti-5. Number 0 drives an e-rickshaw.
There are four ordinary bookings and one restricted route per region.
Save the printed tracking references. All boundaries, identities, loads
and GPS readings are fictional. **Run `python manage.py offer_demo --refresh`
before each exercise and every minute during a long exercise** to simulate
fresh foreground readings. A fresh session keeps its existing offers.
An expired session starts again. No demo users have preset passwords.

### Walkthrough

Sign into /admin/ as demo-dispatch. Open Drivers → Partner availability to
see vehicles, accuracy, workload and freshness. Use Dispatch bookings to
find the first ordinary Accra reference. Release for immediate pickup with
a test fee of GHS 40. The first offer goes to partner 0 for GHS 26.00.

For a repeatable device-free exercise run `python manage.py shell` in a
third terminal. The Django test client authenticates local fixture users
in that process only. This does not create Supabase identities or a test
login endpoint.

```python
from uuid import uuid4
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

def phone(i, city="accra"):
    c = APIClient(HTTP_HOST="localhost")
    c.force_authenticate(get_user_model().objects.get(username=f"demo-{city}-{i}"))
    return c

def inbox(c):
    return c.get("/driver/offers").data["offers"]

def send(c, item, action):
    key = str(uuid4())
    path = f"/driver/offers/{item['id']}"
    response = c.post(path + "/respond", dict(action=action, request_id=key), format="json")
    return response.data, path + "/responses/" + key

a, b = phone(0), phone(1)
print(inbox(a))
print(send(a, inbox(a)[0], "ignore"))
print(inbox(b))
```

1. Check immediate rollover to B and the ignored row in admin. Refresh the
   fictional fixes while waiting. Leave both clients idle for 150 seconds.
   With the processor running, the next partner receives a new offer. Check
   deadlines and outcomes in admin. Cancel outstanding offers.
2. Add a Dispatch mode for Greater Accra TEST service and tick Shared.
   Release a second ordinary job. Capture both previews first with
   `x, y = inbox(a)[0], inbox(b)[0]`. Each has four others. Call
   `_, receipt = send(a, x, "accept")` and discard the POST result to simulate
   a dropped response. Check `send(b, y, "accept")` for lost. Recover with
   `a.get(receipt).data` and inspect `a.get("/driver/jobs").data`.
   Only the winner can open the job. The PostgreSQL tests below race the
   requests on separate connections.
3. Release a third ordinary booking and save an existing manual assignment
   for an idle eligible van. Check that pending offers close. Try the same
   partner on another job to see the one-job limit.
4. Release the restricted Ashanti booking. Inspect the exclusion for Hilltop
   on the reviewed route and the allowed vans. Use Ashanti partner 0 before
   assignment for this check. Accra's restricted job crosses Trasacco Valley.
   Stop refreshing fixtures for over three minutes and release an unused job
   to see REVIEW. Refresh fixes and intervene manually or start a new round.
5. For phone testing follow the [driver setup](../apps/driver-mobile/README.md)
   with confirmed Supabase test users, staff-approved independent pairings
   and vehicle limits. Use a simulator location near [5.51, -0.19] or
   [6.61, -1.69] in the test polygons. Keep other synthetic fixes expired.
   Select a vehicle, go online and release an ordinary booking. Disable
   connectivity during acceptance and reconnect. Verify the receipt and Today
   before travelling. No payment occurs.

## Authority and lifecycle

Only active staff dispatchers and superusers can release, cancel, inspect
availability or edit zone modes. A mode applies to new rounds by pickup
service-zone name. Django admin logs changes. The default is sequential.
Use the existing reviewed pins, road and load checks for both endpoints and
waypoints. Ambiguous zones require review. Unsupported routes, missing load
evidence, e-rickshaw exclusions and uncertain fit remain subject to Prompt 4.

Matching checks the current account, driver role, independent status, three
approvals, exact selected pairing, consent session, GPS age and accuracy,
pickup service area, radius, active assignments and vehicle assessment.
Range must also cover the straight-line lower bound to pickup. This is not
a driving estimate. The pickup_minutes adapter currently returns no estimate.
When an approved provider supplies reliable estimates for the whole pool,
rank by minutes, then geographic distance, then driver ID. Otherwise rank by
distance and ID. The driver sees approximate distance and reviewed journey
length. No provider credentials or paid APIs are needed.

Migration drivers.0005_nearby_offers adds four tables and indexes.

- Availability holds one latest fix per partner. Going offline deletes it.
  The worker removes stale fixes. Without the worker they remain stored but
  fail freshness checks. No offer stores the driver's coordinates.
- DispatchMode stores the zone preference and last editor.
- OfferRound freezes the releasing dispatcher, mode, reviewed route, booking
  fingerprint, test fee, percentage, GHS quote and pilot policy version.
  Decimal rounding is half-up to pesewas. The percentage is provisional
  within the proposed 60–70% range. Declared parcel value plays no part.
- Offer records each recipient, vehicle pairing, session, batch, original
  group size, deadline and outcome. An accepted row links to the assignment.
  One open round per task, one recipient per driver per round, one winner per
  round and unique driver response IDs supplement the assignment constraints.

Ignore removes one recipient. When a batch empties, rerank untried partners.
Expiry, approval loss, offline sessions and invalid vehicles close offers.
Changed booking or review evidence, exhausted attempts and no match flag
REVIEW. Admin shows reasons, actors and timestamps. A round only starts on an
unassigned pre-pickup booking. Acceptance and manual dispatch lock the same
booking and then the driver, recheck commitments and use the same versioned
claim. A successful acceptance closes peers in the same transaction. A
manual takeover cancels the round. Offline, cancellation and expiry leave
existing assignments and custody untouched.

## Partner API

Use the existing Supabase bearer session with JSON. All responses are private
and uncached. The account determines the driver. Only currently eligible
partners may read or respond. A partner can still stop sharing after suspension.

| Method and path | Contract |
| --- | --- |
| POST /driver/availability | Send vehicle ID as vehicle, latitude, longitude, accuracy in metres and ISO captured_at. A new consent returns a session UUID. Include it on refresh. A replaced or expired session returns 409. Send only {"offline":true} to leave. |
| GET /driver/offers | Returns server now, online state, selected vehicle, session, freshness, workload, refresh intervals, up to 20 earliest pending previews and 20 recent outcome IDs. |
| POST /driver/offers/{id}/respond | Send action accept or ignore and a UUID request_id. Inspect outcome, including lost, expired or revoked. An exact replay recovers the decision. Reusing a committed ID for another action or offer returns 409. |
| GET /driver/offers/{id}/responses/{request_id} | Returns the caller's committed outcome or null for no confirmation. No action is submitted on reconnect. |

Previews use service-zone labels, allowlisted category and size, count,
weight, reviewed load class and a handling flag. Customer text, addresses,
pins, tracking, contacts, instructions and photos stay private. After
acceptance use the existing /driver/jobs list and authorized details. The
app stores receipt IDs and visible offer IDs per account. It requires a
server response for confirmation. A disconnected sign-out cannot notify the
server immediately. Location collection stops and freshness expires even if
the offline request fails.

## Configuration and rollout

Django settings in senderplus_core/settings.py control the pilot. No new
environment variables. Use the same values on web and worker processes.

| Setting | Default |
| --- | --- |
| DRIVER_OFFER_SECONDS | 150 |
| DRIVER_SHARED_LIMIT | 5 maximum |
| DRIVER_LOCATION_SECONDS | 180, device and server age, 10 seconds future tolerance |
| DRIVER_ACCURACY_METRES | 75 |
| DRIVER_RADIUS_KM | 15 |
| DRIVER_MAX_BATCHES | 8 per round |
| DRIVER_ACTIVE_LIMIT | 1 hard ceiling, 0 pauses partner intake |
| DRIVER_SHARE_PERCENT | 65 |
| DRIVER_REFRESH_SECONDS | 20 in foreground, GPS renewed after one third of freshness |

The worker checks up to 50 indexed due rounds per pass (limit 1–500),
rechecks due time under a skip-locked booking lock and sleeps five seconds
between continuous passes. Stop and restart safely. Django always enforces
deadlines, even during an outage. Unattended hosted rollover **requires**
a separately supervised recurring process against the same PostgreSQL database.
Monitor overdue rounds, stale GPS cleanup and REVIEW volume. Verify restart,
latency and worker health before enabling hosted releases. There is no
hosted worker provisioned here. Keep test zones disabled in production.
Verify live boundaries, service labels, route evidence and pilot terms first.

Back up PostgreSQL, apply `python manage.py migrate`, deploy the compatible
web and worker code and rebuild the Expo client with expo-location.
To roll back, disable releases, cancel open rounds, stop the worker and
restore the previous application. Prefer leaving the additive tables intact.
Only after preserving audit and quote data, use the new code's
`python manage.py migrate drivers 0004` to drop these four tables. Existing
assignments, custody, tracking, route reviews and approvals remain.

Run `python manage.py test` on PostgreSQL with local test settings. From
the repository root run `npm run quality-gate`, `npm run test:auth-browser`,
`npm test -w @senderplus/driver-mobile` and
`npm run bundle -w @senderplus/driver-mobile`. Verify foreground permission
prompts, denial, services disabled, poor accuracy, GPS battery use, stale
sessions, foreground restoration, concurrent phones and connection loss on
physical Android and iOS devices. Validate real pilot routes separately.

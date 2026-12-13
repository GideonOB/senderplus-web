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
a test fee of GHS 40. The first offer goes to van partner 1 for GHS 26.00.
Partner 0 drives a restricted e-rickshaw and needs approach verification.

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

a, b = phone(1), phone(2)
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

## Prompt 5A · Driver to pickup

Apply `python manage.py migrate` before deploying the API and update the
driver build before field use. Migration `drivers.0006_approach_reviews`
adds ApproachReview and a route/pairing index. Earlier approvals, bookings,
assignments and custody remain intact. Review pending restricted assignments
before departure. A pending offer without sufficient evidence will be hidden
and withdrawn on recheck. No new environment variables or paid services.

### Dispatch procedure

1. In **Dispatch bookings**, verify the pickup-to-delivery route as before.
   Check the pairing selector for the current decision and the round history
   for exclusions. Only dispatchers and superusers can record an approach.
2. For a partner, have the driver go online with the intended vehicle and
   refresh GPS. This applies to manual assignment too. An ordinary unrestricted
   vehicle with clear coverage and ample range needs no staff road review.
   Fleet vehicles stay staff-managed. Under **Verify driver approach to pickup**,
   enter the fleet driver's freshly confirmed position and accuracy. For an
   unrestricted fleet vehicle, leave distance and waypoints empty to check
   range automatically from the origin alone.
3. For a restricted vehicle or uncertain range, verify the actual roads.
   Select the pairing, use the fresh origin shown for that partner or the
   confirmed fleet position, and enter intermediate points in travel order
   as JSON, omitting the endpoints. Include enough points to describe every
   relevant turn. Supply the verified road distance, source and reason.
   Confirm and save. The entire line, including the connection to the
   current position, must stay in the service area and clear all exclusion
   polygons and restricted road corridors. There is no staff bypass.
4. Check the recorded decision and release a new round after escalation,
   or save the manual assignment. The history retains the dispatcher's
   identity, timestamp, source, reason and scoped geometry. Limit access to
   this sensitive audit data. Normal GPS updates replace the latest reading
   and do not append points to this history.

The candidate check runs during ranking, inbox reads, pending offer processing,
locked acceptance and manual claims. After assignment use the separate
[active navigation policy](#prompt-5b--active-pickup-navigation). Both GPS
capture and receipt must be fresh. The pickup and origin must share an
unambiguous active service area. An origin on or inside a vehicle exclusion
is blocked. If its accuracy radius touches an exclusion or service boundary,
request review. The local Ghana approximation scales latitude by 110,000
metres per degree and longitude by that scale times the cosine of the
largest absolute latitude, with an additional 1% uncertainty buffer.
Use a suitable projection before expanding to other geographies.

When a vehicle has active restrictions in the pickup service area, even a
clear straight line requires road evidence. An intersecting straight line
requires verification of a detour. Only verified road geometry can establish
a restricted road crossing. Staff evidence binds to the pairing, vehicle
class, availability session, origin, pickup, delivery review revision and
the active service and applicable exclusion revisions. Recheck after movement,
a new session, a vehicle change, a corrected route or changed zones. A fresh
review supersedes earlier evidence. The fleet origin expires with the GPS
freshness window. Confirm it immediately before assignment and departure.

### Range and future road estimates

The reviewed delivery distance and approach must fit usable range. Exceeding
range on the lower bound or verified road length blocks the trip. The pilot
adds origin uncertainty and a reserve. If the margin is exhausted, dispatch
must review range or select another vehicle. With no road evidence an
unrestricted vehicle uses a padded geographic lower bound for screening.
The padding is a development assumption and cannot guarantee road mileage.

| Django setting | Pilot default |
| --- | --- |
| DRIVER_APPROACH_TTL_SECONDS | 900 seconds for verified geometry |
| DRIVER_ORIGIN_TOLERANCE_M | 50 metres from the verified origin |
| DRIVER_RANGE_RESERVE_KM | 2 km extra range required |
| DRIVER_APPROACH_FACTOR | 1.5 times geographic distance without road evidence |

`drivers.route_provider.estimate` is local and disabled by default. An
approved adapter can return a RoadRoute for the exact vehicle class and
endpoints, including ordered geometry, road kilometres, optional minutes,
provider ID, timezone-aware calculation time and verification state. Stale,
incomplete or unverified evidence requires review. No driver or customer
coordinates are sent to a routing provider. Google Maps links pass stops to
the app selected by the driver. They supply no verified geometry and cannot
enforce vehicle restrictions.

### Fictional detour

Use an unused ordinary Accra booking from the local pilot. Pause demo fix
refreshes. In the same local shell as above run

```python
from drivers.management.commands.offer_demo import locate
from drivers.models import Pairing
pair = Pairing.objects.get(driver__user__username="demo-accra-0")
locate(pair, 0, 5.535, -0.165)  # inside synthetic Trasacco Valley
```

Reload dispatch and check the blocked pairing. Try longitude -0.17005 at the
same latitude to see the 12 m accuracy circle overlap the boundary. Now run
`locate(pair, 0, 5.55, -0.15)`. The straight line to [5.51, -0.19] crosses
the square. A submitted direct road with no waypoints is blocked. Verify
the fictional detour via `[[5.55,-0.18],[5.55,-0.19]]`, 10 km, using
“Fixture survey” as source and “Western detour” as reason. Check eligibility
and assign manually. Verify separate pickup and delivery sections as the
assignee. Move the fix back into the exclusion and refresh before arrival.
Pickup navigation is withheld while manual directions remain available.

For a rollback stop releases and the processor, back up the evidence and
restore compatible application code. Prefer retaining the additive table.
Running `python manage.py migrate drivers 0005` with this code removes
approach history. Only do this if that data can be discarded.

## Prompt 5B · Active pickup navigation

**Before assignment**, the preceding 50 m origin check, 15-minute evidence
limit and 180-second GPS window remain strict. This includes reassignment,
inbox refresh, processing and locked acceptance. See
[matching performance](matching-performance.md) for the SQL shortlist,
bounded ranking, audited samples, PostgreSQL plans and benchmark.

**After assignment**, the transaction binds a NavigationApproval to the
specific assignment, pickup, delivery review, vehicle kind, applicable zone
configuration and verified geometry where available. The assignment pins
the driver and vehicle through its pairing. Candidate evidence ageing past
15 minutes or leaving the original 50 m circle does not end that approval.
A new assignment gets its own approval. Old job access is revoked.

The new approval lasts up to two hours, subject to continued authorization
and fresh fixes. It only guides travel before arrival. The server checks
current coverage, remaining roads, vehicle range including the delivery
and reserve, and the current delivery assessment. A changed route revision,
pickup, verified geometry or applicable zone configuration requires review.
In **Dispatch bookings** use **Withdraw pickup navigation** with a reason
to stop navigation without changing custody. A dispatcher can save a fresh
verified approach for the current pairing to issue a new clearance. The
history retains the reviews and withdrawals. Use Find pairings if the
driver is outside the first 50 choices. Unrestricted trips without road
geometry retain conservative fallback checks and have no inferred corridor.

### Foreground location and progress

Either driver kind can send a single authorized fix using
`POST /driver/jobs/{id}/location` with latitude, longitude, accuracy in
metres and ISO captured_at. The server checks current assignment under the
booking lock. This endpoint never makes the driver available. The app
requests permission and reads GPS only in the foreground on **Refresh pickup
location** or **Navigate to pickup**. A fleet driver can refresh without
another call to dispatch. Going offline stops offers and retains the job.
When available, a newer same-pairing live fix takes precedence over an
older job reading. NavigationFix holds one replaceable position per job.
Arrival and reassignment clear it. The existing processor removes stale
fixes in bounded passes. Without processing, stale readings remain stored
but cannot clear travel. The approval retains a progress distance and
confirmation time, with no sequence of sampled driver positions.

Django projects a fix onto ordered segments in a local metre plane at the
fix latitude. It measures cumulative distance along the route using
great-circle segment lengths. The active corridor uses separate settings.

| Django setting | Development default |
|---|---|
| DRIVER_CORRIDOR_METRES | 45 m from the verified path, including uncertainty |
| DRIVER_NAV_ACCURACY_METRES | 30 m maximum GPS uncertainty |
| DRIVER_NAV_MAX_SPEED_MPS | 40 m/s upper plausibility bound |
| DRIVER_NAV_MAX_SEGMENT_M | 8,000 m maximum gap for progress inference |
| DRIVER_NAV_TTL_SECONDS | 7,200 seconds from assignment or renewed review |
| DRIVER_MATCH_BATCH | 64 rows per candidate batch |

Stops and slight backtracking retain prior progress. The last confirmed
distance and elapsed time constrain possible segments. Competing projections
on loops, crossings or parallel roads that remain ambiguous require review.
To infer passage of intermediate points between fixes, the points must lie
in order near the line from the last confirmed position to the new fix.
Missing a substantial bend or having very sparse evidence can therefore
require dispatch help even on a real road. Refresh at turns and section
boundaries when safely stopped. No GPS-only calculation proves the exact
road taken. The current point and the entire reconstructed remaining path
must clear exclusions. An uncertain boundary requires a new reading.
Corridor tolerance never enlarges permitted service areas.

### Local verification and rollout

Use the fictional detour above. Stop demo fix refreshes and choose Go
Offline after assignment. With a simulator on the first horizontal segment,
allow plausible travel time, then refresh near [5.55,-0.155] and farther
along near [5.55,-0.175]. The first point is about 550 m from the origin.
Confirm each waypoint while stopped. Reopen Maps and verify that passed
points disappear and the first section begins at the new location. Test
traffic stops, poor signal, an out-of-corridor fix, a zone change, explicit
withdrawal and reassignment. Repeat on fleet with a staff-confirmed initial
origin. Check physical phones before relying on permission prompts, app
resumption or Maps behaviour in the field.

Run `python manage.py migrate` for drivers.0007_geographic_shortlist and
drivers.0008_active_navigation. The first adds a coordinate index, the
second adds NavigationApproval and NavigationFix. Plan for index build
locking on large tables. Deploy web and processor code together and update
the mobile build. Have dispatch reverify earlier in-progress pickups that
lack assignment approvals. Existing assignments, offer receipts, tracking
and custody remain. No new environment variables or extensions are required.
For rollback, pause releases, stop the worker, retain audit backups and
prefer keeping the additive schema. If its data may be discarded, use
`python manage.py migrate drivers 0006` with the new code before reverting.
This removes both navigation tables and the index. Older clients cannot
resume remaining sections safely.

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
Apply the combined range policy above. The road adapter currently returns no estimate.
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
`python manage.py migrate drivers 0004` to drop the offer, approach and navigation tables. Existing
assignments, custody, tracking, route reviews and approvals remain.

Run `python manage.py test` on PostgreSQL with local test settings. From
the repository root run `npm run quality-gate`, `npm run test:auth-browser`,
`npm test -w @senderplus/driver-mobile` and
`npm run bundle -w @senderplus/driver-mobile`. Verify foreground permission
prompts, denial, services disabled, poor accuracy, GPS battery use, stale
sessions, foreground restoration, concurrent phones and connection loss on
physical Android and iOS devices. Validate real pilot routes separately.

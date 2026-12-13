# Sender+ Driver

Fleet drivers and independent partners use the same Android and iOS app.
Supabase handles sign-in. Django resolves the existing account and checks
driver, vehicle and pairing decisions on every status or vehicle-access request.

## Run locally

From the repository root, use Node 22.12 or newer and run `npm ci`. Copy
`apps/driver-mobile/.env.example` to `apps/driver-mobile/.env` and fill in the
shared Django API origin, Supabase project URL and public publishable key.
Enable the existing Django Supabase integration following the
[authentication guide](../../docs/authentication.md). Use an API origin reachable
from the phone or simulator. Staff and server credentials belong on the server.

Run `npm run start -w @senderplus/driver-mobile` and open the project with a
compatible Expo SDK 54 client or a local Android/iOS development build.
Android and iOS use `com.senderplus.driver`. The SDK persists the session in
native SecureStore. Reopening the app, returning to the foreground or tapping
**Refresh access** checks Django again. An interrupted check offers a retry.

## Fictional approval and suspension demo

1. Apply Django migrations. Sign in once as each of two confirmed Supabase test
   users to establish their Django accounts. For an existing legacy account, use
   the verified linking flow first. Preserve its existing customer role and bookings.
2. In Django admin, a superuser adds the **driver** UserRole to each account.
   Give a staff reviewer view/add permissions on Driver, Vehicle, Pairing and
   Decision. Reviewers can add decisions independently of role administration.
3. In Drivers, create one fleet record and one independent partner record.
   Create fictional vehicles **Demo Fleet Van** and **Demo Partner Bike**, then
   add one pairing between each driver and their own vehicle.
4. Add three Approved decisions per driver. Select exactly one subject on each
   decision (driver, vehicle or pairing), enter a fictional reason and choose
   an effective time at or before now. Expiry is optional. Refresh both apps.
   Each driver sees only the vehicle approved for their pairing.
5. Add a Suspended decision for the fleet driver, effective now. Refresh both
   existing sessions. The fleet driver sees suspension and the partner keeps
   access. The admin decision list retains the reviewer, time and reason for
   both fleet decisions. To demonstrate expiry, give a vehicle an approval
   whose effective time and expiry have both passed.

The newest effective decision for each subject wins. Equal effective times use
the latest inserted decision. Expired decisions block access until another
current approval takes effect. Intake and decision records are read-only after
creation in admin. A new decision records each change of outcome.

`GET /driver/status` returns the caller’s review, driver kind, access state and
eligible vehicles. `GET /driver/vehicles/{id}/access` checks current authorization
for one vehicle and returns 403 for an unavailable or foreign vehicle.
Sign-in and cold session restoration establish the account through `POST /auth/session`.
Manual refresh, foreground refresh and token rotation for that account fetch
`GET /driver/status` directly with the current Supabase bearer token.

## Manual dispatch

1. Book a fictional parcel in the customer app and copy the tracking reference.
2. Sign into Django admin as an active staff account with the **dispatcher**
   business role (or a superuser). Open **Drivers → Dispatch bookings**, search
   for the reference, and open the booking. Complete the [route and load
   review](../../docs/deliveries.md#directions-and-vehicle-eligibility) and
   [confirm the fleet origin and any required approach](../../docs/nearby-offers.md#dispatch-procedure).
   Select an eligible fleet driver and vehicle.
3. Open **Today** as that driver and refresh. Tap the tracking reference to see
   the job details. **Navigate to pickup** opens the confirmed pickup pin.
   Use **Refresh pickup location** when safely stopped. **Navigate to pickup**
   also obtains one foreground fix, then opens the first remaining section
   from the verified position. Reopen Sender+ at section boundaries.
   If GPS is uncertain, retry outdoors. Contact dispatch for a deviation,
   restriction or ambiguous route. Manual directions and problem reporting
   remain available. Google Maps can reroute and cannot enforce exclusions.
   If the approach needs review, refresh GPS and job details or contact
   dispatch. Check the points under **Reviewed delivery route** before
   using **Navigate to delivery**. Longer trips have numbered sections.
   Open them in order while stopped. Each section starts where the last
   one ended. If Maps skips a point or suggests different roads, stop
   safely and contact dispatch before continuing.
   The GhanaPostGPS code, entrance, landmark and instructions remain
   available on screen. Use **Report a problem → Wrong address**
   for a correction. Dispatch can save a new review and record **Retry**.
   Refresh the phone to see the corrected directions.
4. Have the partner go online with fresh GPS. Before collection, reopen
   the same booking in admin, verify any restricted approach, select the approved
   partner and vehicle, and give a reason. Refresh both apps. The fleet driver
   loses the job and the partner can now open it. Both assignments remain in
   the admin history. Driver custody events update customer tracking.

Today includes unfinished assignments from earlier days. After an offline
refresh the app labels the last successful sync. Its app-private SQLite cache
stores assignment IDs and tracking references for the signed-in account. Offline
summaries are visible for up to 12 hours after sync. Sign-out and account changes clear it. Contacts, addresses,
instructions and directions require a fresh authorized detail response.
Before opening Maps, the app rechecks the assignment and route. A changed
review triggers a refresh. A failed check leaves the current manual directions
on screen. Retry or contact dispatch. When a review is pending, dispatch must
check road access and resolve eligibility before navigation resumes.

## Local checks

Run `npm test -w @senderplus/driver-mobile` for API client tests and
`npm run bundle -w @senderplus/driver-mobile` for local Android and iOS exports.
The Django driver tests exercise fictional accounts, vehicle access and the
admin review workflow. Hosted authentication and real-device SecureStore,
foreground refresh and sign-out require separate verification.

## Pickup and delivery demo

After assignment, open the job and tap **Arrived at pickup**, then **Confirm
collection**. To simulate a failed delivery choose **Report a problem → No
answer**. In Django admin open the dispatch booking and record **Retry**.
Refresh the phone, tap **Confirm delivery** and choose a fictional JPEG from
the photo library. After confirmation, open **My deliveries** in the customer
app, refresh the booking and expand **Delivery proof**. See the
[custody and storage setup](../../docs/deliveries.md#direct-driver-custody-and-private-delivery-proof).

## Nearby offers for independent partners

Choose an approved vehicle and tap **Go Online** to grant foreground location
access. Keep Sender+ open for offers. Check GPS freshness and sync time before
responding. **Go Offline** stops matching and allows vehicle changes. Current
assignments remain in Today. A lost connection requires a server confirmation
before travelling. Reopen the same account or retry sync to check the receipt.
Fleet users continue to receive staff assignments.

See [Nearby offers](../../docs/nearby-offers.md) for the test accounts,
processor, policy settings, admin walkthrough and release checks.

### Active location is separate from offers

Both fleet and partner drivers can refresh an assigned pickup while offline
from offers. A data connection is required for the server check. No background
location service runs. The initial origin tolerance applies before assignment.
Once underway, the job uses its own time-limited approval and reviewed corridor.
See [active navigation](../../docs/nearby-offers.md#prompt-5b--active-pickup-navigation)
for consent, retained data, operational limits and the simulator walkthrough.

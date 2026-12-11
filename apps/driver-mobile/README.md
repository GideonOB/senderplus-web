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
Manual assignment begins in Prompt 2.

## Local checks

Run `npm test -w @senderplus/driver-mobile` for API client tests and
`npm run bundle -w @senderplus/driver-mobile` for local Android and iOS exports.
The Django driver tests exercise fictional accounts, vehicle access and the
admin review workflow. Hosted authentication and real-device SecureStore,
foreground refresh and sign-out require separate verification.

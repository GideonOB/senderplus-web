# Customer release configuration and operations

Prompt 3 uses the existing Sender+ Supabase project and Render PostgreSQL.
The current status is implemented and tested with isolated data. The hosted
cutover, Gmail delivery, Android Chrome and iPhone Safari checks remain pending.

## Configuration

| Name | Location | Exposure | Purpose and requirement | Example or removal |
| --- | --- | --- | --- | --- |
| `DATABASE_URL` | Render API and authorized operator environment | Secret | Required business PostgreSQL connection | `postgresql://<user>:<password>@<host>/<database>` |
| `SECRET_KEY` | Render API and authorized operator environment | Secret | Required Django signing secret | `<existing secret>` |
| `SUPABASE_URL` | Render API and authorized operator environment for cleanup | Public | Existing Sender+ project origin for Auth and Storage | `https://qssrvrhizirzcsygqpfg.supabase.co` |
| `SUPABASE_AUTH_ENABLED` | Render API | Public flag | Keep the existing pilot setting | `True` |
| `SUPABASE_PUBLISHABLE_KEY` | Render API | Public key | Existing Auth setup | `sb_publishable_<key>` |
| `SUPABASE_STORAGE_SECRET_KEY` | Render API and authorized operator environment for cleanup | Secret | Required for private photo uploads, signing and cleanup. Dedicated backend project secret | `sb_secret_<backend-key>` |
| `SUPABASE_MEDIA_BUCKET` | Render API and authorized operator environment for cleanup | Public identifier | Required existing-project private bucket | `senderplus-private-media` |
| `MEDIA_MAX_INPUT_BYTES` | Render API | Public limit | Optional raw file cap | `10485760` (10 MiB) |
| `MEDIA_MAX_PIXELS` | Render API | Public limit | Optional decoded pixel cap | `32000000` |
| `MEDIA_MAX_EDGE` | Render API | Public limit | Optional input width/height cap | `10000` |
| `MEDIA_INPUT_FORMATS` | Render API | Public limit | Optional allowed still image formats | `JPEG,PNG,WEBP,GIF` or a subset |
| `MEDIA_OUTPUT_EDGE` | Render API | Public limit | Optional processed maximum edge | `2048` |
| `MEDIA_MAX_OUTPUT_BYTES` | Render API | Public limit | Optional processed JPEG size cap | `2097152` (2 MiB) |
| `MEDIA_SIGNED_TTL` | Render API | Public limit | Optional read grant lifetime, 30–300 seconds | `120` |
| `TRUSTED_PROXY_COUNT` | Render API | Public setting | Optional proxy count for per-IP rate limits. Set only after verifying the trusted ingress chain | `0` uses the immediate peer |
| `CUSTOMER_WEB_ORIGIN` | Authorized mail processor | Public | Required approved HTTPS customer origin for links | `https://senderplus.netlify.app` |
| `BOOKING_EMAIL_HOST` | Authorized mail processor | Operational | Required testing SMTP host | `smtp.gmail.com` |
| `BOOKING_EMAIL_PORT` | Authorized mail processor | Operational | Optional STARTTLS port | `587` |
| `BOOKING_EMAIL_USER` | Authorized mail processor | Private | Required authenticated testing mailbox | `<testing mailbox>` |
| `BOOKING_EMAIL_PASSWORD` | Authorized mail processor | Secret | Required Gmail app password for Django's testing path | `<app password>` |
| `BOOKING_EMAIL_FROM` | Authorized mail processor | Public | Required approved sender or verified Gmail alias | `<testing sender address>` |
| `EMAIL_BACKEND`, `DEFAULT_FROM_EMAIL` | Render API | Operational | Existing Django legacy-auth settings | Keep current values |
| `VITE_API_BASE_URL` | Netlify | Public | Required Django API origin | `https://<render-service>` |
| `VITE_AUTH_PROVIDER` | Netlify | Public | Existing selected authentication configuration | `supabase` |
| `VITE_SUPABASE_URL`, `VITE_SUPABASE_PUBLISHABLE_KEY` | Netlify | Public | Existing Supabase Auth settings | Same origin and publishable key |
| Existing Auth SMTP settings and redirect allowlist | Supabase Auth settings | Mixed | Preserve existing signup, confirmation and recovery settings | Keep Gmail for limited testing. See [Auth settings](authentication.md) |
| `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET` | Render API | Mixed | Obsolete after private storage cutover | Remove only after hosted replacement verification |

Keep existing host, CORS, CSRF, support and service-area settings. Never put a
Storage secret, database URL, SMTP password or Django secret in a client
variable. Support contacts and service availability remain confirmed business
inputs.

## Private photos

Create a **private** bucket in the existing project. Restrict its supported
output MIME type to `image/jpeg` and set a bucket file cap of at least
`MEDIA_MAX_OUTPUT_BYTES`. Review all existing `storage.objects` policies
that could apply to the bucket, including broad policies. The web client
never uploads directly or lists objects. Authenticated and anonymous clients
need no bucket policies for this flow. Django checks Render ownership and
purpose and uses a server-only project secret for Storage operations. Render
tables do not participate in Storage RLS.

Django validates actual still-image contents, checks input bytes, dimensions
and pixel count, corrects EXIF orientation, resizes, strips source metadata
and writes a processed JPEG. Convert HEIC/HEIF or animated images to a still
supported format before selecting them. The booking key uses the original
filename and SHA-256 of its original bytes, independent of the encoder.
The client checks for a committed receipt before resubmitting a timed-out
booking. A different photo on a committed key returns 409.

Private detail and profile responses expose state only. The photo access
endpoints issue short-lived bearer URLs with `no-store` on the grant
response. Anyone with such a URL can use it until it expires, including
after logout. The client retries an image load once with a new grant and
offers a manual retry. Do not log query strings from signed Storage URLs or
paste them in support, analytics, booking emails or public tracking links.

The database records a pending managed upload before the Storage write.
Keep Django’s request-wide transaction wrapping disabled so that record commits
before the attachment transaction begins.
Attachment finalization locks that row and commits the reference with the
booking or profile change. Storage and PostgreSQL remain separate systems.
A failed attachment can leave a managed orphan. Profile replacement keeps
the current image until the new attachment commits. Deleting a profile photo
detaches it and starts the same cleanup grace period.

Run this manually from the configured API or authorized operator environment:

```sh
python manage.py cleanup_private_media --grace-hours 24 --limit 100
python manage.py cleanup_private_media --grace-hours 24 --limit 100 --apply
```

Run the dry run first. The command is scoped to the configured bucket and
server-owned ledger paths. It checks both attachment tables, skips locked
objects and retains records when Storage deletion fails. To review objects
outside the ledger, compare a privileged bucket inventory with database
references and confirm provenance before removing any object. This command
never bulk-deletes untracked bucket contents. No cleanup scheduler is installed.

## Customer request limits

Django throttles bookings and photo writes, private grants, and public tracking.
Anonymous tracking uses the immediate peer unless the deployed trusted proxy
count is verified and configured. The default cache makes these limits
per process and approximate. They reduce routine abuse without providing a
distributed or edge rate limit. The multipart parser caps file bytes during
upload and the image decoder independently checks pixel and output limits.
Support keeps its separate PostgreSQL-backed submission limits.

## Booking emails

A verified booking-account email gets one database intent in the same
transaction as the booking. The original recipient is checked again before
sending. No booking contacts or photo URLs enter the email. A GET or a
booking replay cannot create another intent. The receipt remains available
regardless of mail outcome.

The processor leases a row in PostgreSQL before sending and makes SMTP calls
outside the transaction. Definitive temporary failures use bounded delays
of 5, 10 and 20 minutes, with at most four attempts. Definitive permanent
failures and uncertain outcomes are inspectable in Django admin with
`view_bookingemail`. An interrupted processor or ambiguous send remains
uncertain and is not automatically replayed. Review the testing mailbox's
sent history and provider evidence before deciding whether a follow-up is
appropriate. SMTP acceptance does not prove inbox delivery.

There is no deployed automatic processor. For limited testing, use an
operator-approved environment with verified access to the intended testing
database and Gmail STARTTLS, and provide the server-only settings above
through its secret mechanism. Confirm the actual execution host can reach
Gmail before enabling the path. If the Render plan blocks SMTP egress, run
the manual command from an approved operator host that can reach the same
testing database using its authorized TLS connection. Use dedicated test
accounts and a controlled mailbox. Review queued records first, then run:

```sh
python manage.py process_booking_emails --limit 1 --tracking-code <controlled-booking-code>
```

Inspect the state and the test inbox, then run further bounded batches
manually when due. Do not run this against uncontrolled customer data. Treat
missing Gmail or database access as a hosted blocker. Supabase Auth SMTP
continues separately. Before public launch, replace Gmail in both applicable
paths with an approved transactional sender and verified domain, and verify
automatic processing and delivery evidence.

## Deploy and verify

1. Back up Render PostgreSQL and test the upgrade on a staging copy with
   customer data suitably isolated. Create the private bucket and configure
   backend access first. Verify role and bucket boundaries with controlled
   fixtures. Apply `packages.0006_private_media_and_notifications` and
   `accounts.0007_private_media_and_notifications`.
2. Deploy Django, verify its startup and migrations, then deploy the matching
   Netlify bundle. Check a public status lookup and an authenticated profile
   and receipt before photo tests. Verify private grants, photo upload and
   replacement before removing only the three obsolete Cloudinary variables.
   Historical references remain in the database and show as unavailable.
3. Carry forward the [Prompt 1](deployment.md#prompt-1-hosted-smoke-test) and
   [Prompt 2](deployment.md#prompt-2-rollout-and-hosted-smoke-test) checklists.
   In particular, verify account signup, confirmation, recovery and linking,
   legacy campus and doorstep receipts, general bookings in all roles, unknown weight, retries, search,
   address reuse, public/private tracking and private support on hosted services.
4. Verify on two controlled accounts that the public and authenticated Storage
   endpoints cannot retrieve or list private uploads directly, and another
   account cannot get a Django grant. Check short-lived links expire, logout
   clears displayed images, old links remain usable only until expiry, and
   address/support data remains private. Test invalid image, oversize and
   unsupported uploads. Exercise dry run and scoped cleanup using isolated
   rejected and superseded fixtures.
5. Run one controlled Gmail test from the selected approved execution host.
   Confirm exactly one queued intent across booking retries, SMTP acceptance,
   receipt after sign-in and actual arrival in the controlled inbox. Record
   observations separately for Supabase Auth, Django booking mail and retries.
6. On physical Android Chrome and iPhone Safari, test a large camera photo,
   HEIC guidance, rotate/preview/replace/remove, keyboard entry, interrupted
   upload and retry, session expiry, print and public tracking/share. Record
   device, OS/browser, connection, tester and date.

Keep additive migrations and Storage objects on rollback. An older client
cannot display private grants or update profile photos through the old API.
An older backend cannot serve the new private references. If needed, roll
back paired builds for a controlled hold and reconcile queued notifications
before resuming. Do not reverse schema migrations or restore public photo
serving as a workaround. Keep pilot acceptance pending until hosted and
physical-device evidence is recorded. Public launch additionally requires
confirmed coverage, price, contacts, service and refund policies, and Gmail replacement.

Provider references: [Storage access control](https://supabase.com/docs/guides/storage/security/access-control),
[Storage changelog](https://github.com/supabase/storage/releases/tag/v1.104.3),
[Signed URLs](https://supabase.com/docs/reference/javascript/storage-from-createsignedurl).

For the general dashboard and business-profile schema, apply the subsequent
API-first rollout and exercise the hosted business ownership and legacy
receipt cases. [General booking rollout](deployment.md#general-booking-and-dashboard-rollout)

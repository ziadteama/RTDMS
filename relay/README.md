# Sahi cloud SOS service v2

The app sends native SMS first. This service handles the secondary path, sending provider SMS to emergency contacts and an alert-only push to linked Android devices. It reports cloud delivery and human acknowledgement separately. Both providers are fakes. **No emergency message leaves this process.**

## Local run

From `relay/`, set a local `OPS_TOKEN` in `.env` if you want to call retention, then run

```sh
docker compose up --build
curl -fsS http://localhost:8080/v2/ready
curl -sS -X POST http://localhost:8080/v2/installs \
  -H 'Content-Type: application/json' -d '{"app_version":"2","platform":"android"}'
```

Compose waits for Postgres 17 and persists it in the `db` volume. Startup applies sorted SQL migrations once under an advisory lock. Use `docker compose down` to stop. With dependencies present and Node 22.13+, use `npm start` for a standalone process. Export variables in the shell for standalone runs.

| Variable | Default and meaning |
|---|---|
| PORT | 8080. Compose publishes 8080 on loopback. |
| DATABASE_URL | Unset selects volatile MemoryStore and emits a warning. Compose supplies the local Postgres URL. |
| OPS_TOKEN | Unset disables the retention endpoint. Use a dedicated secret. |
| SMS_PROVIDER | Only `fake` is supported and is the default. |
| PUSH_SENDER | Only `fake` is supported and is the default. |

## API

Save the 32-byte base64url secret on registration. The store retains only its SHA-256 digest. Send `Authorization: Bearer <install_id>.<secret>`. OTP verification also issues a scoped bearer in the same format. A verified install can use its original credential for contact actions. Contact access requires both a matching recipient snapshot and a current accepted relationship. Errors use `application/problem+json`. A 429 includes `Retry-After` in seconds.

All paths below use the `/v2` prefix. All have handlers.

| Method | Path | Success and access |
|---|---|---|
| POST | /installs | 201 public |
| DELETE | /installs/me | 204 installation and owned data deleted |
| PUT | /contacts | 200 driver replaces up to five unique E.164 contacts |
| POST | /identity/otp | 202 install requests a fake SMS |
| POST | /identity/verify | 200 install verifies a six-digit code |
| POST | /contacts/invites/{code}/accept | 200 verified contact |
| PUT | /device-tokens | 204 install or contact, one Android token per install |
| POST | /emergencies | 201 queued, 200 existing driver record |
| GET | /emergencies/{client_id} | 200 owner or linked contact |
| POST | /emergencies/{client_id}/cancel | 200 owner stops pending sends, status resolved |
| POST | /emergencies/{client_id}/retract | 200 owner stops pending sends and queues corrections for sent or uncertain channels |
| POST | /emergencies/{client_id}/acknowledgements | 201 linked contact |
| GET | /inbox | 200 verified contact, active emergencies under 24 hours old |
| GET | /health | 200 public liveness |
| GET | /ready | 200 public storage check, 503 on failure |
| POST | /internal/retention | 204 with `Authorization: Bearer <OPS_TOKEN>` |

Set contacts with `driver_name` and a `contacts` array of `{name, phone}`. Send a UUID `client_id`, `kind` (crash, manual or unresponsive), and epoch milliseconds `t_event`. Optional fields are `location` with lat/lon and `channels` (defaults to sms and push). Reuse the same UUID on retries. An empty channel list or no eligible contacts returns 422. A different owner cannot retrieve a matching UUID. Idempotency lasts for the retained record's lifetime.

## Storage and delivery

Postgres stores bounded relationships in installation profiles. Emergency JSONB snapshots contain recipients, independent channel states and acknowledgements. The location has its own nullable column. Each creation transaction inserts the snapshot and unique outbox jobs together. Workers claim one job with SKIP LOCKED and a 60-second lease. The same job ID is the provider idempotency key across up to five attempts with 1/2/4/8 second delays. In-flight delivery is unknown. A successful fake send is sent. Push carries only client_id and a generic title. Contact GET shows only that contact's delivery.

Reads and SMS construction exclude coordinates at 24 hours from server creation. Purges run on startup, emergency submission and the ops endpoint. A background sweep runs every 30 seconds with a one-minute lead for coordinates to avoid overshooting the deadline between polls. Metadata and jobs expire at 30 days. Schedule frequent authenticated retention calls and keep CPU available for the polling worker. Process suspension, outages, database history and backups require infrastructure controls to guarantee physical deletion.

Limits are per process. Signup allows 10/minute per socket IP. Other API calls allow 120/minute per IP and 60/minute per install. Contact updates allow 30/minute per IP and 10/minute per install. New emergencies allow 30/hour per IP and 5/hour per install. OTP requests allow 3/minute per install. Public probes and ops are separate. Confirm trusted proxy handling and shared counters before scaling out.

## Scaffold boundaries and checks

Fakes discard sends in the running server. Tests capture them in memory, including invite and verification codes. Invitations expire after seven days. Codes expire after five minutes or five attempts. Verification binds one phone per install for contact access with a 30-day session. Invite and OTP SMS are synchronous. Real provider integration, callbacks, STOP handling, attestation enforcement, durable invite retries and deployment are pending. Real adapters must deduplicate by job ID across worker restarts.

```sh
npm run typecheck && npm run lint && npm test
```

Vitest drives the HTTP listener in process using MemoryStore and fakes. The migration test checks table coverage statically. Run against live Postgres before deployment.

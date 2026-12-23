# Sahi cloud SOS service v2

The app sends phone SMS first. The relay provides fallback SMS and alert-only Android push. See the [v2 contract](../contracts/sos-relay/CONTRACT.md) for endpoints, field shapes, access, and limits. Contact decline, opt-out and driver revocation end app access. The service sends no invitation text: the driver's phone sends the code (see the trust model in the contract). Active contacts remain eligible for SMS under FR-CON-6.

## Local run

From `relay/`, run `docker compose up --build` for a local Postgres 17 and both fake channels. Compose publishes port 8080 on loopback and persists the database in the `db` volume. Startup applies sorted migrations once under an advisory lock. For a standalone process with dependencies already installed, export the environment variables and run `npm start` on Node 22.13+.

```sh
curl -fsS http://localhost:8080/v2/ready
curl -sS -X POST http://localhost:8080/v2/installs \
  -H 'Content-Type: application/json' -d '{"app_version":"2","platform":"android"}'
```

| Variable | Default and meaning |
|---|---|
| PORT | `8080` |
| DATABASE_URL | Unset uses volatile MemoryStore. Compose supplies the local Postgres URL. |
| OPS_TOKEN | Unset disables authenticated `POST /v2/internal/retention`. Use a dedicated secret. |
| SMS_PROVIDER | `fake`. Real vendors implement `SmsProvider.send(key, phone, text)`. |
| PUSH_SENDER | `fake`. Set `fcm` to use Firebase Cloud Messaging HTTP v1. |
| FCM_SERVICE_ACCOUNT_JSON | Service-account JSON, injected from a secret. Takes precedence over the file. |
| GOOGLE_APPLICATION_CREDENTIALS | Path of a mounted service-account JSON file. |
| SOS_TIME_ZONE | `Africa/Cairo`. IANA display zone for SMS, which uses the phone wording and GSM-7 rules. |

## Calling the API

- Save the install secret and use `Authorization: Bearer <install_id>.<secret>`. Accepting an invitation returns a scoped contact token.
- `PUT /contacts` replaces the current list and returns each new invite code once. `POST /contacts/{id}/invite` makes a fresh one. Use the `active` or `sms_only` flag to suspend app access without dropping prior consent, `POST /contacts/{id}/revoke` to end it, and `driver_phone: null` to remove a shared callback number.
- Any install holding a code can accept or decline at `POST /contacts/invites/{code}/accept` or `/decline`; accepting verifies it for the invited number. `POST /contacts/opt-out` takes a specific `driver_id` or an empty JSON object for all relationships this install accepted. App access to an emergency requires both the snapshot and current consent.
- The inbox is `GET /inbox`. Emergency operations use `/emergencies`: create with POST, read by client ID with GET, or POST to a particular emergency's `/facts`, `/acknowledgements`, `/cancel` or `/retract`. Use `/cancel` to stop pending sends without correction. Use `/retract` for all clear after dispatch, including when the original alert used just phone SMS. Supply the `phone_sms` facts on the same request and include any phone all clear that already reached or may have reached the contact.
- `PUT /device-tokens` stores one Android token per install. `DELETE /installs/me` deletes that install. `GET /health` and `GET /ready` are public.
- The invite alphabet gives 32^10 = 2^50 possibilities. An invite lives seven days. Over that life each install can try at most 70 codes, and each socket IP 140. A single IP's chance of guessing one particular invite is at most 140 / 2^50, about 1.25 × 10^-13, and a correct guess would give app access to that one contact's view of one driver. Both invitation actions share the same rolling budgets in Postgres. The remaining rate limits are per process. The service uses the socket address and ignores forwarding headers. A shared proxy socket shares one quota.

## Set up Firebase push

1. Enable the Firebase Cloud Messaging API in the Firebase project used by the Android build.
2. Create a service account with permission to send FCM messages in that project, such as the Firebase Cloud Messaging API Admin role. Put its JSON into a secret and inject it through `FCM_SERVICE_ACCOUNT_JSON`, or mount it and set `GOOGLE_APPLICATION_CREDENTIALS`.
3. Run with `PUSH_SENDER=fcm`. Startup exits with `fcm_credentials_invalid` if credentials are missing or malformed. The relay uses RS256 to sign the OAuth assertion and caches the resulting token until expiry. FCM 401 clears the cached token and permits retry.
4. Register an Android token from a build configured for that Firebase project. The device must create the `sahi-emergency` notification channel. Verify initial alert and retraction on the device. The 120-second TTL controls how long FCM may hold a push. The same notification tag lets the retraction replace the original title. The payload carries only generic notification text, the emergency ID and delivery settings.

An unregistered response removes the matching saved token. Network failures, 408, 429 and 5xx retry using the outbox schedule. Other FCM 4xx finish the attempt. A send already handed off can still arrive after revocation.

## Storage, retention and provider behavior

Emergency creation and its jobs commit together. The worker claims jobs with a 60-second lease and retries at 1/2/4/8 seconds, using the same key. Any real SMS adapter must deduplicate by that key after restarts and uncertain results. There is no SMS vendor or inbound STOP handler. The running service's default fake channels discard sends, and tests can capture simulated sends. OTP sends are synchronous and the app does not use them.

Only the emergency row stores coordinates. API reads and SMS composition hide the field by 24 hours; the worker process runs a sweep every 30 seconds with a one-minute lead. Startup, new emergencies and the ops endpoint also run retention. At 30 days the relay purges the emergency and jobs. Keep the process scheduled, run authenticated retention frequently, and configure Postgres history, backups and any provider-side copies for the deployment's retention requirements. SMS already delivered to recipients is outside relay storage.

## Checks

```sh
npm run typecheck
npm run lint
npm test
```

Set `TEST_DATABASE_URL` to run the same API suite with Postgres using disposable schemas. If unset, that suite is skipped and the MemoryStore suite still runs. FCM tests bind a local fake HTTP server and use generated credentials.

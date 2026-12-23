# Sahi SOS relay contract v3

The phone sends SMS first. The relay handles fallback SMS and alerts enrolled contacts through Android push. This contract covers FR-SOS-5/6/8/9, FR-CON-1–6, FR-ACC-1–4, AC-SOS-6, AC-CON-1–3 and ADR-019.

## Requests and authentication

Use HTTPS and JSON objects. The maximum body size is 8,192 bytes. The paths below start with `/v2`. Phone numbers use E.164, with a plus sign and 7–15 digits beginning with a nonzero digit. IDs are UUIDs, and timestamps in responses are ISO 8601 UTC strings. In requests, `t_event` and `fix_at` are integer epoch milliseconds.

Driver and install operations use `Authorization: Bearer <install_id>.<secret>`. Verified contact operations accept the same install bearer or the scoped contact token returned by accepting an invitation (or by OTP verification). The scoped token grants invitation, opt-out, token registration, inbox, emergency read and acknowledgement access. Contact reads and acknowledgements also need a current accepted relationship and a matching emergency recipient snapshot.

## Install and contact endpoints

| Method and path | Request | Success |
|---|---|---|
| `POST /installs` | `{"app_version":"2","platform":"android","attestation":"..."}`. The two fields after `app_version` are optional. Attestation is accepted as a string. | `201 {"install_id":"<uuid>","secret":"<32 bytes, base64url>"}`. Save the secret securely. |
| `DELETE /installs/me` | Install bearer, empty body. | `204` empty. Deletes the install, its profile, token, owned emergencies and jobs. Ends links to this install as a contact. |
| `PUT /contacts` | `{"driver_name":"Ahmed","driver_phone":"+201001234567","contacts":[{"name":"Friend","phone":"+201101234567","active":true,"sms_only":false}]}`. Sends no text. | `200 {"contacts":[Contact]}`. A row whose invitation was created by this call also has `invite_code` and `invite_expires_at`, once. |
| `POST /contacts/{contact_id}/revoke` | Driver bearer, empty body. | `200 Contact`. Ends current and future app access for this relationship. `404` for a contact outside the current list. |
| `POST /contacts/{contact_id}/invite` | Driver bearer, empty body. The driver's explicit "invite again". | `200 Contact` with a new `invite_code` and `invite_expires_at`; the old code stops working. A declined, opted-out or revoked contact becomes `invited`. `404` outside the current list, `409` if accepted, switched off or SMS-only. |
| `POST /identity/otp` | Kept for later; the app does not call it. Install bearer, `{"phone":"+201101234567"}`. | `202` empty. Starts a five-minute, five-attempt challenge. A new request replaces the challenge. `503 sms_unavailable` when the service has no working SMS provider. |
| `POST /identity/verify` | Kept for later; the app does not call it. Install bearer, `{"phone":"+201101234567","code":"123456"}`. | `200 {"token":"<install_id>.<secret>","expires_at":"<ISO>"}`. Verifies one phone per install and starts a 30-day session. |
| `POST /contacts/invites/{code}/accept` | Plain install bearer (or a contact token), empty body. | `200 {"token":"<install_id>.<secret>","expires_at":"<ISO>","driver_id":"<uuid>","driver_name":"Ahmed","status":"accepted"}`. Marks the install verified for the invited number. A caller that signed with a contact token gets that token back. `409` if the install is verified for another number. |
| `POST /contacts/invites/{code}/decline` | Plain install bearer (or a contact token), empty body. | `200 {"status":"declined"}`. Uses up the invitation; verifies nothing. `409` as above. |
| `POST /contacts/opt-out` | Verified contact. `{"driver_id":"<uuid>"}` ends one driver's relationship, including an archived one. `{}` ends all of them. Only relationships accepted by **this install** are touched. | `204` empty. A targeted request with no match returns `404`. |
| `PUT /device-tokens` | Install or scoped bearer, `{"platform":"android","fcm_token":"<nonempty string>"}`. | `204` empty. Replaces the installation's Android token. |

`Contact` has this shape:

```json
{"id":"<uuid>","name":"Friend","phone_last4":"4567","status":"accepted","has_app":true,"active":true,"sms_only":false,"revoked":false}
```

- Names are trimmed and must be nonempty, with at most 60 characters before trimming. The list accepts at most five entries. The first entry wins for duplicate numbers.
- `active` defaults to true. Turning it off stops eligibility for new emergencies and suspends app access. `sms_only` defaults to false. When true, it suspends app access and keeps SMS eligibility if active. Omitted flags keep their stored values for returning numbers. Omission from the list suspends app access and eligibility for new emergencies. Re-adding a number restores its retained consent state, including acceptance, decline, opt-out or revocation.
- Status is `invited`, `accepted`, `declined`, `opted_out` or `invalid`. `revoked:true` records driver revocation. A revoked pending or accepted contact uses the existing `invalid` status. `has_app` indicates a currently eligible accepted contact with a verified install and saved token.
- FR-CON-6 keeps active contacts eligible for fallback SMS through decline, opt-out and app revocation. Preferences apply to the app role. Opt-out for all covers the relationships this install accepted, including archived entries. A future invitation from a different driver requires separate acceptance.
- `driver_phone` is optional. Omission preserves the current setting, and explicit `null` deletes it. It is stored on the driver profile, which is deleted with the install.
- Invitations use ten case-insensitive characters from `23456789ABCDEFGHJKLMNPQRSTUVWXYZ`, work once and expire after seven days. If the accept reply is lost, the same install may accept again with its plain install bearer before the code expires. It gets a new token, and the lost one stops working. Unknown or replaced codes return `404`, expired or used codes `410`.

## Invitation trust model

There is no SMS provider for the pilot. The service returns the code to the driver, and the **driver's phone** texts it to the contact from its own SIM. Whoever enters the code is treated as holding the contact's number. The invite verification does not expire, so a contact who does not open the app for months still gets alerts; revoking, opting out or deleting the install ends it.

- **The driver sees the code.** So the driver can accept it on a phone of their own and be recorded as that contact. What that gets them: app alerts for **their own** emergencies, and a false "accepted" and false acknowledgements shown to themselves. Fallback SMS still goes to the contact's real number.
- **What it does not get them:** anything about another driver's emergencies, another driver's invitation to the same number (that needs that driver's code), or the power to opt the number out of other drivers (opt-out only touches what the calling install accepted).
- A code is proof of the number only as far as the driver sent it to that number. The service cannot check this. A later design that needs real proof can require `/identity/verify`, which is kept.

## Emergency endpoints

| Method and path | Request | Success |
|---|---|---|
| `POST /emergencies` | Driver bearer and the create object below. | `201 Emergency` for a new event or `200 Emergency` for a retry with the same owner and ID. A conflicting owner receives `404`. No active recipients or an empty channel list returns `422`. |
| `GET /emergencies/{client_id}` | Driver or linked contact, empty body. | `200 Emergency`. |
| `GET /inbox` | Verified contact, empty body. | `200 {"emergencies":[Emergency]}` with active, accessible emergencies created less than 24 hours ago. |
| `POST /emergencies/{client_id}/facts` | Driver bearer. `{"location":Location,"phone_sms":[PhoneSMS]}`. Both fields are optional. | `200 Emergency`. |
| `POST /emergencies/{client_id}/cancel` | Driver bearer, empty body or `{"reason":"driver_ok"}`. | `200 Emergency`. Stops queued sends and resolves the event. |
| `POST /emergencies/{client_id}/retract` | Driver bearer, empty body or `{"reason":"driver_ok","location":Location,"phone_sms":[PhoneSMS]}`. Every field is optional. | `200 Emergency`. Marks it retracted and queues eligible corrections once, including after cancel. |
| `POST /emergencies/{client_id}/acknowledgements` | Linked, verified contact, `{"kind":"seen"}`. | `201 {"kind":"seen","at":"<ISO>"}`. Also accepts `on_my_way` and `called_driver`. |

Create object:

```json
{"client_id":"<uuid>","kind":"crash","t_event":1797953640000,"location":{"lat":30.4659,"lon":31.1848,"accuracy_m":12,"fix_at":1797953640000},"channels":["sms","push"]}
```

- `kind` is `crash`, `manual` or `unresponsive`. `channels` defaults to both channels and accepts unique values from `sms` and `push`. Omit `location` or send `null` if unavailable. A `Location` has numeric `lat` (-90 to 90), numeric `lon` (-180 to 180), optional nonnegative `accuracy_m` and optional `fix_at`. Timestamps must fit JavaScript's Date range.
- Supply a missing fix while the emergency is active and before the final minute of the location window. The same fix can be retried. A different second fix or a new fix on a closed emergency returns `409`. `410` means the location window has closed. Posting late facts queues no new alerts.
- Each `PhoneSMS` entry is `{"contact_id":"<uuid>","state":"sent","all_clear":"sent"}`. Report up to five distinct snapshot contact IDs. The optional `all_clear` uses the same states as `state`: `not_applicable`, `sent`, `delivered`, `failed` or `unknown`. Use `unknown` for a handoff that may have reached the recipient. Phone `sent` or `delivered` suppresses a cloud SMS still pending. After retraction, a replay of the same phone facts succeeds and changing them returns `409`.
- Use `/cancel` to stop sends with no corrections. Use `/retract` for all clear after dispatch. Send phone facts on that request to apply them atomically. Include phone all-clear outcomes to avoid a duplicate text, and let the relay handle corrections for rows without a phone all clear. Cloud SMS corrections target rows where a phone or cloud SOS reached or may have reached the number, including phone-only rows. Corrections suppress a second text if a phone all clear reached or may have reached the number. App corrections require the current accepted relationship at send time.
- Cancel and retract accept `driver_ok`, `false_alarm` or `test` as the optional `reason`. A repeat does not queue more corrections.

`Emergency` shape for a linked contact with a shared driver phone:

```json
{
  "client_id":"<uuid>","kind":"crash","status":"active","driver_name":"Ahmed",
  "created_at":"<ISO>","coordinates_expire_at":"<ISO>","location":null,
  "driver_id":"<uuid>","driver_phone":"+201001234567",
  "contacts":[{
    "contact_id":"<uuid>","phone_last4":"4567","sms":{"state":"sent"},"push":{"state":"sent"},
    "acknowledged":true,"acknowledgements":[{"kind":"seen","at":"<ISO>"}]
  }]
}
```

- Status is `active`, `resolved` or `retracted`. The driver sees all snapshot rows, plus `phone_sms` and `phone_all_clear` on each row when reported. A linked contact sees their own row and the driver's ID. The phone field is present only for a linked contact when the driver is currently sharing it.
- Channel states are `not_applicable`, `queued`, `sent`, `delivered`, `failed`, `unknown` and `undeliverable`. `sent` is a provider handoff. Acknowledgements are actions by people and are recorded separately.
- SMS and app delivery use independent jobs. Each event/contact/channel/alert-or-correction has one job, with the same key across retries. Up to five attempts use delays of 1, 2, 4 and 8 seconds. A send in flight can have an unknown outcome. FCM receives an alert-only title and `client_id`, high Android priority, channel `sahi-emergency`, a 120-second TTL and a notification tag for replacing the alert on the device. No names, numbers, coordinates or verification data go in push.

## Operations, errors and privacy

| Method and path | Access | Success |
|---|---|---|
| `GET /health` | Public | `200 {"status":"ok","version":"2","sms_provider":"ok","push":"ok"}`. Liveness. |
| `GET /ready` | Public | `200 {"status":"ok"}`. Storage failure returns `503`. |
| `POST /internal/retention` | `Authorization: Bearer <OPS_TOKEN>` | `204` empty. Runs deletion. |

Errors use `application/problem+json` with `{"type":"invalid_phone","title":"invalid phone","status":400}` shape. `400` covers invalid JSON, fields, or request size. Other errors use `401` for missing or invalid credentials or verification, `404` for missing or inaccessible resources, `409` for conflicting facts, `410` for a closed location window or an expired or used invitation, `422` for empty SOS targets/channels, `429` for limits, `500` for an internal failure and `503` for unavailable storage on readiness. `429` carries `Retry-After` in seconds.

| Scope | Limit |
|---|---|
| Signup | 10/minute per socket IP |
| Other authenticated API traffic | 120/minute per socket IP, 60/minute per install |
| PUT contacts | 30/minute per socket IP, 10/minute per install |
| New emergency | 30/hour per socket IP, 5/hour per install |
| OTP request | 3/minute per install |
| New invite code (`/contacts/{id}/invite`) | 10/hour per install, 20/hour per socket IP |
| Accept and decline combined | 20/rolling day per socket IP and 10/rolling day per install, shared by all workers using the same Postgres database |

Secrets, OTPs and invite codes are stored as digests. The relay logs fixed event names and never logs personal fields, codes, credentials or coordinates. The relay keeps coordinates only in the emergency record, strips them from reads and outgoing text by 24 hours from server creation, and sweeps that field during retention. Jobs store IDs and dispatch facts without coordinates. Emergency metadata and jobs expire after 30 days. No trips, footage or biometrics are stored. Production database backups, history, proxies and SMS providers must honor applicable retention limits. The relay cannot remove copies of SMS delivered to recipients.

| Version | Change |
|---|---|
| 1 | Retired WhatsApp relay. |
| 2 | Install-authenticated phone SMS fallback, Postgres outbox and alerts through FCM. Adds role consent controls, shared driver phone and emergency facts. |
| 3 | No invitation SMS from the service: the code goes to the driver, who texts it. Accepting a code verifies the install and returns the contact token. Adds `/contacts/{id}/invite`; opt-out is limited to the calling install's relationships. |

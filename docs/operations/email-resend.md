# Email setup (Resend)

Transactional email uses Resend when the API key and verified sender are
configured. Templates are branded TRACEWARDEN; confirmed events are stored in
the database outbox and a background worker retries transient failures with
bounded backoff and provider idempotency keys.

## What is already wired

| Event | To user | Owner notice |
|---|---|---|
| `invoice_paid` | owner/admin recipients | redacted `owner_notify_email` notice |
| `payment_failed` | owner/admin recipients | redacted `owner_notify_email` notice |
| `credential_created` | workspace recipients | redacted `owner_notify_email` notice |
| `credential_revoked` | workspace recipients | redacted `owner_notify_email` notice |
| `member_invited` | invitee | redacted `owner_notify_email` notice |
| `access_request_confirmation` | requester | none |
| `access_request_received` | — | `owner_notify_email` |
| `welcome_provisioned` | new workspace owner | separate `owner_notify_email` notice |
| `provisioned_notice` | — | `owner_notify_email` |
| `subscription_canceled` | owner/admin recipients | redacted `owner_notify_email` notice |

The owner does not receive blind copies of customer messages. Owner notices
contain redacted operational details; user mail goes only to its intended
account recipient. Per-user optional-category preferences are stored by the
API; security and billing alerts remain enabled.

## Setup steps (about 10 minutes)

1. Create a Resend account at <https://resend.com> and check the provider's
   current pricing and send limits; free-tier availability can change.
2. Add your sending domain under **Domains** and add the DNS records Resend
   shows (SPF, DKIM, and DMARC if you have none). Wait for "Verified".
3. Create an API key under **API keys** with **Sending access** only.
4. Set these variables on the API host through its secret/configuration UI;
   do not commit a real key, sender address, or owner inbox:

   ```text
   TRACEWARDEN_RESEND_API_KEY=<Resend sending key>
   TRACEWARDEN_EMAIL_FROM="TRACEWARDEN <notifications@your-verified-domain.example>"
   TRACEWARDEN_EMAIL_REPLY_TO=<optional support inbox>
   TRACEWARDEN_PUBLIC_APP_URL=https://your-tracewarden-domain.example
   TRACEWARDEN_OWNER_NOTIFY_EMAIL=<your owner notification inbox>
   ```

   `TRACEWARDEN_EMAIL_FROM` must use the verified domain. Put the owner's
   preferred inbox (including the address supplied for this deployment) in
   `TRACEWARDEN_OWNER_NOTIFY_EMAIL`; it is intentionally not hardcoded here.
5. Restart the API. Trigger a test event and verify the customer message
   reaches only its intended user and a separate, redacted operational notice
   reaches the owner inbox.

## Notes

- The key is server-side only. It is never sent to the browser or stored in
  the database. `TRACEWARDEN_EMAIL_FROM` is required when the key is configured.
- A bootstrap API credential is returned once in the token-protected HTTPS
  provisioning response, never in email; the response is marked `no-store`.
- Without a key, events are still queued but the delivery worker does not send
  until the key and verified `TRACEWARDEN_EMAIL_FROM` are configured. The
  outbox records pending, delivering, delivered, suppressed, or dead-lettered
  status; a queued or accepted request is not proof of mailbox delivery.

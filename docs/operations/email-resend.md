# Email setup (Resend)

All transactional email goes through Resend. The API renders branded SAMURAI /
TRACEWARDEN templates and sends them from a worker thread, so an email outage
never fails an API request.

## What is already wired

| Event | To user | To owner (client copy) |
|---|---|---|
| `invoice_paid` | owner/admin recipients | `email_always_copy` |
| `payment_failed` | owner/admin recipients | `email_always_copy` |
| `credential_created` | workspace recipients | `email_always_copy` |
| `credential_revoked` | workspace recipients | `email_always_copy` |
| `member_invited` | invitee | `owner_notify_email` + copy |
| `access_request_confirmation` | requester | `email_always_copy` |
| `access_request_received` | — | `owner_notify_email` |
| `welcome_provisioned` | new workspace owner | `owner_notify_email` + copy |
| `provisioned_notice` | — | `owner_notify_email` |
| `subscription_canceled` | owner/admin recipients | `owner_notify_email` + copy |

Every message sets `Reply-To: TRACEWARDEN_EMAIL_REPLY_TO` and a `Bcc` to
`TRACEWARDEN_EMAIL_ALWAYS_COPY`, so the owner inbox receives a copy of every
customer email. Set both variables to an empty string to turn that off.

## Setup steps (about 10 minutes)

1. Create a free Resend account at <https://resend.com>. The free plan sends
   3,000 emails per month, 100 per day. That is enough for access requests,
   billing notices and credentials.
2. Add your sending domain under **Domains** and add the DNS records Resend
   shows (SPF, DKIM, and DMARC if you have none). Wait for "Verified".
3. Create an API key under **API keys** with **Sending access** only.
4. Set the environment variables on the API host:

   ```sh
   TRACEWARDEN_RESEND_API_KEY=re_...
   TRACEWARDEN_EMAIL_FROM="SAMURAI - TRACEWARDEN <noreply@aiazimara.com>"
   TRACEWARDEN_EMAIL_REPLY_TO=otemaach@gmail.com
   TRACEWARDEN_EMAIL_ALWAYS_COPY=otemaach@gmail.com
   TRACEWARDEN_OWNER_NOTIFY_EMAIL=otemaach@gmail.com
   ```

   `EMAIL_FROM` must be on the verified domain. A mismatch is rejected by
   Resend with HTTP 403 and the send is logged as a warning.
5. Restart the API. Submit one access request on the site and confirm two
   messages arrive: the confirmation to the requester and the owner notice.

## Notes

- The key is server-side only. It is never sent to the browser and never
  stored in the database.
- Credential secrets are sent once in `welcome_provisioned`. If that email is
  forwarded, the key must be rotated.
- Without a key the sender is a no-op: it logs at debug level and returns.
  The database and audit log stay the source of truth.

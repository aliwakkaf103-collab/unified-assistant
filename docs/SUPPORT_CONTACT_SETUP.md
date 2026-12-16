# Support contact setup (Help & Support screen)

B100 / P17. The in-app Help & Support screen («المساعدة والدعم») shows a support email
and a WhatsApp number. This repo is public, so the real values are NOT in the source:
they live in environment variables on the API service, and `GET /api/v1/support-contact`
serves them to any signed-in user (anonymous callers get 401). This file names no values.

## Environment variables

Set on the hosting provider's API service (Render dashboard -> the API service ->
Environment):

| Variable | Holds | Example shape (not a real value) |
|---|---|---|
| `SUPPORT_EMAIL` | The support email address | `support@YOUR_DOMAIN` |
| `SUPPORT_WHATSAPP` | The support WhatsApp number, international format | `<international-number>` |

- A variable that is not set comes back as `null` and the web app hides that row. Nothing
  falls back to a hardcoded or invented contact.
- Never commit the real values: not in Markdown, not in test fixtures, not in Git history.
  Owner rule, 2026-12-05.
- The public privacy page (`apps/web/public/privacy.html`) points every user to this
  in-app screen instead of listing a contact.

## Change the contact

1. Edit the variable(s) on the API service in the hosting dashboard and save.
2. Saving environment variables restarts/redeploys the service; wait for it to come back
   (free plan: the first request after idle can take up to a minute).
3. Verify: sign in and open «المساعدة والدعم», or call the endpoint with a session token:
   `curl -H "Authorization: Bearer <token>" https://<api-host>/api/v1/support-contact`
   and check the `data.email` / `data.whatsapp` fields show the new values.

## If the screen shows nothing

- Both variables unset: the screen shows no contact rows. Set them as above.
- Set but not visible: confirm the deploy that includes P17 is live — a signed-in call to
  `GET /api/v1/support-contact` returns 200, or `GET /api/v1/readyz` reports
  `"status": "ready"` — then re-check.

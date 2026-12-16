# M3 email sending: what is needed from the owner

Status: code exists (cascade `gmail -> smtp -> log`, see `docs/blueprint/04-sections/M03-transactional-email/HANDOFF.md`). Nothing below is live-probed yet. Prices and limits checked 2026-12-06 at resend.com/pricing (Free: 3,000 emails per month, 100 per day, 3 domains); re-check at setup.

## Option A: no domain (works now, free)

The Gmail channel sends through the owner's own Gmail token. No DNS records are needed. Limits: sender is the owner's Gmail address; the Google consent screen in Testing mode expires the refresh token after 7 days (see `gmail_token_maintenance.py`), so the channel needs a reconnect weekly unless the consent screen is published.

## Option B: Resend free plan with a domain the owner controls

Needs one domain or subdomain the owner owns. Buying one costs money and is not done without his word. If he owns a domain already, use a subdomain such as `mail.<his domain>`.

Records Resend asks for (exact names and values are shown in the Resend dashboard after the domain is added; they are generated per domain, so they cannot be listed in advance):

| Type | Host | Purpose |
|---|---|---|
| MX | `send.<subdomain>` | Return-path for bounces (needed to send) |
| TXT | `send.<subdomain>` | SPF, value `v=spf1 include:amazonses.com ~all` as shown by Resend |
| TXT | `resend._domainkey.<subdomain>` | DKIM public key (long value from the dashboard) |
| TXT | `_dmarc.<domain>` | DMARC, for example `v=DMARC1; p=none;` (add only if none exists) |

Then set on Railway (names only, values never in git): `SMTP_HOST=smtp.resend.com`, `SMTP_PORT=587`, `SMTP_USERNAME=resend`, `SMTP_PASSWORD=<API key>`, `SMTP_FROM_EMAIL=<address on the verified domain>`, `SMTP_STARTTLS=true`, `A30_MAIL_FROM`, `PUBLIC_APP_URL`.

## What I need from the owner

1. Which option: A (Gmail, no domain) or B (a domain he owns, name of it).
2. For B: access to the domain's DNS panel (I can sign in as his device if the registrar login is in the vault) and a free Resend account (sign-in with his Google or GitHub).

## Probe plan after setup

Password-reset request to his own address, confirm the `mail_deliveries` row (channel, `sent`), check the inbox and spam folder, force one failure and use the admin retry route. Report spam placement and SPF/DKIM state as live or untested.

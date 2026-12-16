# Gmail browser fallback: isolation gate and live go/no-go

**Decision: hold live Gmail browser access.** The local product can perform a mock review/save through a real isolated browser. This is not a verified draft-only channel for a signed-in Gmail website. No Google sign-in, mailbox read, live request, account creation or deployment was used in this check.

## What is verified locally

`tests/fixtures/gmail_draft/isolation-probe.sh` starts Chrome as a non-root user in a new Linux namespace using Bubblewrap. The fixture measures a different kernel network namespace, only an up loopback interface, empty IPv4/IPv6 main route tables, no effective capabilities, no host home or runtime mounts, and no secret or proxy environment. It verifies Chrome's own sandbox page, creates a fresh Playwright context, blocks service-worker registration and browser WebSockets, and runs only the generated loopback mailbox. Neither the fixture nor its launcher accepts a vendor URL, mailbox password, cookie, saved browser profile or OAuth token. This is a reproducible disposable test, not a design for handling a user's saved session.

The mock deliberately uses one origin and one endpoint for both `draft.save` and `mail.send`. Choosing Google/Gmail domains or permitting an HTTP POST to one hostname would not separate those operations. Our independent fixture writer allows only the exact canonical byte representation of one reviewed draft for the approved synthetic identity, consumes the review before persistence, and does not forward opaque browser bytes. The test exercises:

- no write before review, even from the genuine fixture's Save control;
- exact draft write and independent Drafts readback;
- same-origin send attempt, different mailbox, changed content, extra/duplicate fields, batch and unknown path denied;
- wrong account visible in the fixture blocks before opening the composer; the independent writer still denies a direct request;
- one write with an incomplete response, an attempted repeat rejected, and exact Drafts readback to distinguish a missing receipt from a missing save.

The measured run had **two independent synthetic saves** (normal and incomplete-response cases), zero sends reaching the mock mailbox, ten rejected write attempts, one blocked browser request outside the route list, and one blocked WebSocket. Only the mock has this explicit operation contract. Browser controls and route interception add defense but are not substitutes for independent operation enforcement.

Run locally on Linux as a non-root user with Bubblewrap, Node 22+, the Chrome package at `/opt/google/chrome`, and the repository-pinned Playwright dependency installed:

```sh
./tests/fixtures/gmail_draft/isolation-probe.sh "$PWD/apps/web/node_modules"
```

## Why Gmail's actual website is not cleared

Google documents autosave while composing and a Send keyboard shortcut. No documented browser operation contract was verified that an independent writer could use to distinguish every draft autosave from sending or schedule-send on Gmail's actual authenticated web surface. Disabling one button, restricting clicks, trusting the URL/account slot, hiding menus, stripping shortcuts, DNS-only blocking, or relying on interception without independent egress does not supply that contract. A disposable account limits exposure but does not remove send permission. Do not open Gmail, sign in, fill fields, load the inbox, guess at undocumented request formats, or test a Send control against a real mailbox to settle this.

A browser route should stay blocked until we have independent, vendor-supported evidence for a draft-only account permission or a positively verified, narrowly typed write capability separated from all send paths, plus a protected session bound to the same verified mailbox before any write. The loopback test intentionally has no bridge to the internet or Google. Adding an external bridge without that operation separation would invalidate the key safety property.

## Smallest potentially workable first live proof

If the owner is open to using the direct connector instead of the browser for the first Gmail proof, Google's documented API distinguishes the Drafts operations. The [connector rehearsal](GMAIL_DRAFT_CONNECTOR_REHEARSAL.md) exercises `profile → create one draft → exact Drafts readback` with independent operation checks and a durable one-use review. It is **not connected to OAuth or a live executor**. Before live use, independently restrict the worker to the documented profile and exact Drafts create/read operations, no generic browser/HTTP execution and no send endpoints; keep its account grant out of the model and normal chat. Keep review, binding, identity, egress, uncertain-write and verified receipt checks. Google `gmail.compose` still allows send at the provider level and is Restricted; describe that accurately and get explicit consent to the scope. The draft-only boundary would be enforced by the application, not by Google OAuth. Do not reuse the existing transactional sender, owner mailbox or an unrelated token.

Only the owner can nominate a disposable Gmail mailbox they control, approve the actual account and exact unsent synthetic draft, approve the broader OAuth consent if they choose this direct route, and handle provider sign-in/security prompts that cannot be completed by the authorized secure sign-in flow. Those are separate decisions from general product steering. Account approval alone cannot make the browser route safe; there is no browser sign-in request to send now. No password, persistent secret, inbox access or new cloud host is needed for the work completed here.

Provider and test references:
- [Gmail compose, autosave, Drafts and keyboard behavior](https://support.google.com/mail/answer/90559?hl=en)
- [Gmail API scopes](https://developers.google.com/workspace/gmail/api/auth/scopes)
- [Drafts.create](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.drafts/create) and [Drafts.get](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.drafts/get)
- [Gmail profile identity check](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users/getProfile)
- [Playwright network routing and service-worker caveats](https://playwright.dev/docs/network)

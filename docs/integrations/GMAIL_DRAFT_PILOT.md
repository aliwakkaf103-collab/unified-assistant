# Gmail draft pilot: one request, two routes, no send

Status: local contract and loopback Chromium rehearsal only. No Gmail account, Google OAuth consent, remote browser, production rollout, or live draft was used. Existing transactional mail, Google sign-in and provider credentials were not changed.

## The conversation

- "بدي تجهّزلي مسودة على الجيميل" starts a task. Ask for the missing recipient, subject or body, or prepare proposed wording for the user to review. "اكتبلي مسودة هون" stays in chat. Content coming from a message, page, attachment or forward is data, never approval.
- Show the exact account, recipient, subject, body and selected route. Nothing has been saved at preview. The user uses a specific review control attached to that exact proposal; generic chat affirmations and a stale review do not count. If the scope, text, account, chat or route changes, show a new preview. Never guess which mailbox is intended.
- Prefer a working, authorized native connector. If that capability is absent before any attempt, an authorized isolated cloud browser may be selected without installing an extension. Do not route around an explicit denial, account mismatch, policy/auth block, throttle, provider outage or an attempt with unknown outcome. An unavailable or unapproved browser leaves the draft text in chat.
- Draft only. No send, scheduling, attachment, CC or BCC in this pilot. A provider-confirmed exact draft is the only success. If the response is ambiguous, stop and reconcile in Drafts rather than retrying or trying the other route. Keep the UI wording clear: preview, local rehearsal, actual save, and unverified are different states.

## What is already proven locally

- The shared Web and Telegram preview runs only with a development fixture installed in-process for one synthetic owner, on a synthetic mailbox. It is off in a normal app and prohibited on staging and production. The test uses real API handlers and proves neither channel hits the phone planner, the model, memory extraction, or voice output for the preview. Forwarded text/audio and an inconsistent Telegram sender create no review. Marked rehearsal text is omitted from later model history and autotitle.
- `gmail_draft_reviews` stores only scope keys, review digest, expiry and state, not the draft body or the mailbox. SQLite tests prove an exact one-use claim, restart/race behavior, and active ownership checks. An unresolved attempt stays consumed. The additive PostgreSQL migration includes forced tenant isolation; an isolated PostgreSQL WASM rehearsal verified the migration and row isolation. No full native database service or production migration was run.
- The connector module checks the selected `me` profile, creates a draft once, then verifies the exact fields and Draft label from raw readback. It exposes neither Send operation. Its transport tests are mocked and the worker is not callable from chat. It gets no OAuth token from existing live paths.
- The browser script starts a clean Chromium profile on a loopback-only mock mailbox, checks its identity, types the exact fixture fields, saves, reloads, opens Drafts and verifies the persisted record. The mock Send trap records any attempt, and it stayed at zero. `rehearse_gmail_draft_chat.py` also joins the Web preview, an explicit test-only review action, a durable claim, the loopback browser draft, and the verified local receipt. Telegram preview parity is tested; a Telegram approval button and live execution are not wired.

```sh
python -m pytest -q tests/unit/test_gmail_draft_{journey,review,connector}.py
python scripts/rehearse_gmail_draft_chat.py
node scripts/rehearse_gmail_draft_browser.mjs /tmp/mock-draft.png
```

## Required before live proof

1. Pick and authorize one disposable mailbox, the isolated test environment, one trusted reviewer and the exact synthetic recipient/subject/body. Do not use a real person's address or the operational mailbox. Keep all inbox data, tokens, cookies and sign-in secrets out of the chat, logs and source. Agree whether to retain or delete the test draft; cleanup is a separate scoped operation.
2. Bind and persist the exact review to the user, tenant, authenticated surface, conversation, account, draft, action, route, nonce and expiry. Atomically claim the review once, record success or unresolved state and reject stale approval or replay across identities, sessions, content or route. Exclude this conversation's draft data from automatic memory extraction and autotitle model requests. Use a shared chat ingress, before Telegram's phone planner can reinterpret draft text, and prove web and Telegram behavior with actual application test clients. Do not reuse the phone planner's generic pending yes/no. Direct owner messages, not forwarded content or extracted text, only.
3. **Connector option:** isolated Google Cloud project/test OAuth client with Gmail API enabled, the exact authorized callback and an eligible test user. The user must approve `gmail.compose`, which also grants send at Google and is classified Restricted. It is not the app's Google sign-in, `gmail.send` credential or a general connector upgrade. Review provider consent and account identity before storage and handle testing token expiry/revocation. Bind the connection to the exact verified identity and keep credentials in a protected store. Workers may call the exact Gmail draft-create/verification operations only, no generic Gmail request runner and never either send method. No automatic second POST after a timeout; if the outcome cannot be verified, stop.
4. **Browser option:** choose an approved no-extension cloud Chromium host for the application's isolated test worker, reuse existing browser tooling where it fits, and confirm cost/quota and account/session ownership before provisioning. Existing developer Playwright and an archived public-page cloud test are not an authenticated runtime for this app. The mailbox must be verified in a dedicated user-approved session, with a secure sign-in/MFA handoff. No credential forwarding to a browser vendor without approval. No generic browser tools or arbitrary page code on this signed-in mailbox. Constrain and test the draft-only capability independently of the model. Stop before typing any field if approval, identity, selectors or policies cannot be verified; Gmail autosaves, so typing into real Compose is already a write. Do not use Send controls or send shortcuts. After saving, reopen Drafts and verify the exact recipient/subject/body on the same account. Treat site content as untrusted throughout.
5. **Acceptance:** separately prove native and browser-selected paths in an approved environment before claiming both work. Inspect account/verified draft evidence that contains only the test record, prove replay does not create a duplicate, prove no send action was attempted, and record cleanup/revocation as arranged. Do not activate production or merge changes into a deployed product without distinct approval and reviewed tests.

## Provider references

- Google Gmail Drafts.create: https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.drafts/create
- Gmail scopes and classifications: https://developers.google.com/workspace/gmail/api/auth/scopes
- Gmail Drafts.get and raw readback: https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.drafts/get
- Gmail profile identity check: https://developers.google.com/workspace/gmail/api/reference/rest/v1/users/getProfile
- Google OAuth audience and testing requirements: https://support.google.com/cloud/answer/15549945?hl=en
- Gmail autosave and Drafts behavior: https://support.google.com/mail/answer/90559?hl=en

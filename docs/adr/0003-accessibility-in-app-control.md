# ADR-0003: Accessibility service for in-app control (item 9)

Status: approved by the owner on 2026-12-07 (full authorization for the item list). Sideload build only.

## What it is

An optional Android AccessibilityService inside the A30 app. It lets A30 read the visible screen and press buttons or type text in other apps (for example open a WhatsApp chat, type a message, press Send), driven by the same device-command queue as today's seven kinds.

## Scope (first slice)

New command kinds, all behind approval (never run without the owner's confirm tap, in the app or in the Telegram chat):

| Kind | Does |
|---|---|
| `device.ui_read` | Returns the visible text of the foreground screen, capped at 2,000 characters. Private data, so it needs confirm. |
| `device.ui_tap` | Taps the node whose visible text or description equals the given text. |
| `device.ui_type` | Types text into the focused input field. |
| `device.ui_key` | Back, Home or Recents only. |
| `device.ui_scroll` | Scrolls the foreground list up or down. |

Out of scope: gestures by coordinates, reading password fields, any package on the block list (banking, wallets, installers, Settings security pages), background automation without a command, screenshots.

## Guardrails

- The service is off until the owner enables it in Android Settings, Accessibility. That step cannot be automated.
- The server marks every `device.ui_*` kind as approval-required (new prefix `device.ui_` in `APPROVAL_PREFIXES`), independent of the allowlist table.
- The phone refuses `ui_*` commands when the service is off, when the foreground app is on the block list, or when the payload is invalid. Password fields are never read or typed into.
- The ack returns the outcome only; typed text is never echoed back.
- Every command and ack goes through the existing audit log. Rate limits are unchanged.
- Tests: JVM unit tests for the executor and the block list, an emulator run in CI against a stub activity, and a final proof on the owner's phone.

## Risks and limits

- Per-app screens change, so flows that rely on button text break when an app updates. Taps match on text or description, not position.
- Google Play restricts accessibility use. This build is sideload only.
- A wrong plan could type into the wrong app. Mitigation: every step needs a confirm tap, and `ui_type` checks the foreground package matches the package named in the previous `open_app` or `ui_read`.

## Build order

1. Server: allowlist kinds, validators, `device.ui_` approval prefix, planner prompt, tests, docs, openapi.
2. Android: `A30AccessibilityService`, `UiActions`, executor wiring, manifest service entry and `accessibility_service_config.xml`, unit tests.
3. CI build and emulator proof.
4. Signed APK to the owner, who enables the service, then a live proof on the phone (open chat, read, type, confirm tap).

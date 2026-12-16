# `apps/web/src/featureAvailability.ts`

One constant, `FEATURE_SOON`: flags for features that stay visible in the UI but do not work end to end yet. A flagged feature shows the "قريبًا / Soon" marker and is disabled. The file comment gives the reason: honest labels instead of dead buttons (the owner's ask, 2026-12-05). Evidence for each flag is in `docs/release/V0_1_KNOWN_LIMITS.md`.

## Flags (all `true` at the current main)

| Flag | Feature | Why it is on (from the source comment) |
|---|---|---|
| `ttsListen` | TTS "استمع / Listen" | Google free TTS quota returned 429 on the last recorded attempt. |
| `printPage` | "Print this page" | `window.print()` does nothing inside the Android WebView. |
| `deviceCommands` | Device commands panel (admin) | Now `false`: live-probed on a real phone 2026-12-07 (notify, vibrate, clipboard, ring, torch). |
| `skillRun` | Skill Foundry template gallery | Skill execution is switched off in production on purpose. |

To turn a feature back on, set its flag to `false` when it really works.

## Who imports it

- `screens/ConversationsScreen.tsx` (TTS listen button).
- `screens/KnowledgeAndGovernanceScreens.tsx`: passes `FEATURE_SOON.deviceCommands` to `DeviceCommandsPanel` and `FEATURE_SOON.skillRun` to `SkillFoundryPanel` as the `soon` prop.
- `wave8/PrintButton.tsx`: `FEATURE_SOON.printPage`.
- `components/soonMarker.test.tsx`.

## Tests

`components/soonMarker.test.tsx`, suite "Soon marker": renders the Arabic badge copy; the wrapper is `aria-disabled` and dims the control; both locales carry the badge copy; the TTS listen button is disabled and badged while its flag is on.

Not verified: no test reads the other three flags (`printPage`, `deviceCommands`, `skillRun`) directly.

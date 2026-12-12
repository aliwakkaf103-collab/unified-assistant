# Changelog since 53d68ff8 (2026-12-05, newest first)

Source: `git log 53d68ff8..main`, main at 661cafbe. One line per user-visible change; CI-only commits are grouped at the end. Dates are commit times (+03).

## Web app
- 01:10 Soon badge sits inline beside the control, never over reply text (64cbccf2).
- 01:09 Chat rows nest under the "Chat history" drawer item with an inline "show more"; output actions are grouped under one "Share" entry in the thread menu (6df76303).
- 00:49 Forced, centered "new update" dialog; the app checks for a new build every time it is reopened (2f7507d6).
- 00:49 Chat header keeps only the title, the back control and one overflow menu; in-chat search moved into that menu (0d1b40e0).
- 00:46 Drawer and header titles align to the inline start in Arabic (0e8e1b6d).
- 00:41 Drawer has three rows, header merge, and chats get an automatic title after 5 messages (web and API, 40583978).
- 00:41 "قريبًا / Soon" markers on features that do not work end to end (listen to reply, print page, phone commands, skill gallery) (5d2a2f39).
- Earlier in this range: auto-update on new deploy, help and refresh buttons hidden on the phone top bar (53d68ff8); memory three-dots menu opens upward near the bottom bar (42a6fe6f); memory actions moved into an overflow menu and duplicate brand hidden on phone (dd5946f6).

## Tests and guards
- Arabic/English translation parity guard and a render test for the listen button label (d788cf34).
- Focus retry counter resets after exhaustion; malformed onboarding steps and skill-foundry items are tolerated (a39a1388).

## CI only (no app change)
- Android smoke now checks: nested chat-history drawer, thread overflow menu, simulated update dialog, scrolled drawer rows, RTL thread title, night-theme menu text contrast, memory menu selectors (c65eea56, 3afeb9c9, 8a2eccbc, 661cafbe and others). Smoke artifacts are kept 1 day because screenshots show qa account data.

Not in this list: anything not merged to main. The in-app "what's new" page (`apps/web/src/subscriber/changelog.ts`) still has only the 2026-12-03 entry.

# App guide screenshot index / فهرس لقطات شرح الاستخدام

One row per app-guide section. Screenshots come from the Android emulator smoke run
(Pixel 5, WebView Chrome 83) against production, then are checked by eye before the
guide references them. Statuses: pending / captured / verified.

All rows are **pending** the first emulator run on the build that includes the new
drawer, the thread-header overflow menu and the update dialog (post-598ec2bf).

| Section id | Screen | File to capture | Status |
|---|---|---|---|
| start | (chrome) | docs/images/app-guide/start.png | pending |
| top_bar | (chrome) | docs/images/app-guide/top_bar.png | pending |
| bottom_bar | (chrome) | docs/images/app-guide/bottom_bar.png | pending |
| drawer | (chrome) | docs/images/app-guide/drawer.png | pending |
| dashboard | dashboard | docs/images/app-guide/dashboard.png | pending |
| chat | conversations | docs/images/app-guide/chat.png | pending |
| history | history | docs/images/app-guide/history.png | pending |
| tasks | tasks | docs/images/app-guide/tasks.png | pending |
| agents | agents | docs/images/app-guide/agents.png | pending |
| projects | projects | docs/images/app-guide/projects.png | pending |
| memory | memory | docs/images/app-guide/memory.png | pending |
| knowledge | knowledge | docs/images/app-guide/knowledge.png | pending |
| tools_approvals | toolsApprovals | docs/images/app-guide/tools_approvals.png | pending |
| budgets | budgets | docs/images/app-guide/budgets.png | pending |
| soc | soc | docs/images/app-guide/soc.png | pending |
| audit | audit | docs/images/app-guide/audit.png | pending |
| notifications | notifications | docs/images/app-guide/notifications.png | pending |
| my_space | mySpace | docs/images/app-guide/my_space.png | pending |
| admin | admin | docs/images/app-guide/admin.png | pending |
| account | account | docs/images/app-guide/account.png | pending |
| preferences | preferences | docs/images/app-guide/preferences.png | pending |
| quick_tools | (chrome) | docs/images/app-guide/quick_tools.png | pending |

Checks before marking a row verified:
- Arabic reads RTL with nothing cut off, on the emulator screen.
- The «قريبًا» badge shows where the guide says soon.
- New-UI rows: drawer expanded «المحادثات», «⋯» overflow menu open, «تحديث جديد» dialog (simulated build).

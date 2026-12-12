"""Regression: chat is the home face. Fresh launch = new empty chat; the conversations tab RESUMES the last chat;
a fresh chat only comes from launch or the explicit new-chat action; choosing a specific conversation opens that one."""
from __future__ import annotations

import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"
APP = (WEB / "App.tsx").read_text(encoding="utf-8")
CHROME = (WEB / "components" / "chrome.tsx").read_text(encoding="utf-8")
SCREEN = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")


def _body(src: str, header: str) -> str:
    start = src.index(header)
    return src[start : src.index("\n  };", start)]


class TestFreshLaunchIsNewChat(unittest.TestCase):
    def test_app_starts_on_the_conversations_screen_with_a_draft(self) -> None:
        self.assertRegex(APP, r'useState<ScreenId>\("conversations"\)')
        self.assertNotRegex(APP, r'useState<ScreenId>\("dashboard"\)')
        self.assertRegex(APP, r'const \[lastChatId, setLastChatId\] = useState<string>\(""\)')  # nothing to resume yet
        self.assertRegex(APP, r"const \[openRequest, setOpenRequest\] = useState<[^>]+>\(null\)")  # no conversation pre-opened

    def test_screen_starts_in_chat_view_with_empty_draft(self) -> None:
        self.assertIn('startView={screen === "history" ? "list" : "chat"}', APP)
        self.assertRegex(SCREEN, r'const \[selectedId, setSelectedId\] = useState\(""\)')


class TestTabResumesLastChat(unittest.TestCase):
    def test_tab_does_not_bump_the_new_chat_key(self) -> None:
        select = _body(APP, "const selectScreen")
        self.assertNotIn("setChatResetKey", select)
        self.assertIn("lastChatId", select)

    def test_tab_reopens_the_last_conversation(self) -> None:
        select = _body(APP, "const selectScreen")
        self.assertRegex(select, r"lastChatId \? \{ id: lastChatId")

    def test_tab_is_a_noop_when_already_in_the_chat(self) -> None:
        select = _body(APP, "const selectScreen")
        self.assertIn('screen === "conversations" && convView === "chat"', select)

    def test_screen_reports_the_active_conversation_to_the_app(self) -> None:
        self.assertIn("onActiveChat={setLastChatId}", APP)
        self.assertRegex(SCREEN, r"onActiveChat\?\.\(selectedId\)")

    def test_leaving_to_other_screens_clears_stale_requests(self) -> None:
        self.assertIn("setOpenRequest(null)", _body(APP, "const selectScreen"))


class TestExplicitNewChat(unittest.TestCase):
    def test_only_the_new_chat_action_bumps_the_reset_key(self) -> None:
        self.assertEqual(APP.count("setChatResetKey("), 1)
        self.assertIn("setChatResetKey", _body(APP, "const startNewChat"))
        self.assertIn('setLastChatId("")', _body(APP, "const startNewChat"))

    def test_new_chat_entry_points_exist(self) -> None:
        self.assertIn("onNewChat={startNewChat}", APP)
        self.assertIn("onNewChatRequest={startNewChat}", APP)
        self.assertIn("onClick={onNewChat}", CHROME)  # sidebar
        # Ali (2026-12-05): no "+" in the chat header; the list view keeps its own new-chat button.
        self.assertNotIn("onClick={onNewChatRequest}", SCREEN)
        self.assertIn("if (onNewChatRequest) onNewChatRequest()", SCREEN)  # list view + empty state


class TestSpecificConversationOpensThatConversation(unittest.TestCase):
    def test_opening_a_specific_chat_never_resets_to_a_fresh_chat(self) -> None:
        open_chat = _body(APP, "const openChat")
        self.assertNotIn("setChatResetKey", open_chat)
        self.assertNotIn("selectScreen", open_chat)
        self.assertIn("setOpenRequest", open_chat)
        self.assertIn('setScreen("conversations")', open_chat)

    def test_sidebar_recent_chats_call_open_chat_with_the_chat_id(self) -> None:
        self.assertIn("recentChats={recentChats}", APP)
        self.assertIn("allChats={allChats}", APP)
        self.assertIn("onOpenChat={openChat}", APP)
        # Ali (2026-12-05): one "last open chat" row, nested under the history item.
        self.assertIn("onClick={() => onOpenChat(recentChats[0].id)}", CHROME)
        # ... and "show more" unfolds the full list inline (no navigation away).
        self.assertIn("onClick={() => onOpenChat(chat.id)}", CHROME)
        self.assertIn("aria-expanded={showAll}", CHROME)
        self.assertNotIn('onSelect("history")', CHROME)

    def test_screen_opens_requested_conversation_and_rows_open_their_own_id(self) -> None:
        self.assertRegex(SCREEN, r"if \(openRequest\) void openConversation\(openRequest\.id\)")
        self.assertRegex(SCREEN, r"openConversation\(id\)")

    def test_history_item_opens_the_list_not_a_new_chat(self) -> None:
        self.assertIsNone(re.search(r'id === "history"[^\n]*setChatResetKey', APP))


if __name__ == "__main__":
    unittest.main()

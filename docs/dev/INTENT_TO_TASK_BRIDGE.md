# Intent-to-task bridge: design sketch (docs only, not built)

**Status:** design sketch, 2026-12-05. Nothing here is implemented. The shipped guard today is
`apps/api/app/main.py`: the `_CHAT_ACTION_HONESTY_RULE` in both chat prompts plus the
`_guard_action_claims` post-filter (see `tests/unit/test_chat_action_claim_guard.py`).

## Problem

The live smoke test (2026-12-05) caught the chat assistant saying "I created the task" when the
chat path performs no tool calls and nothing was created. Users believe words; a claimed action
that did not happen is the worst trust break an assistant can make.

## Today's guard (shipped)

1. Both chat system prompts carry the pinned honesty rule: never claim you created, scheduled,
   set, sent, saved, or reminded; if asked to act, say plainly that chat cannot execute and
   point to the Tasks screen.
2. A conservative post-filter on the model reply replaces any remaining first-person action
   claim (Arabic past tense, `تم …` passives, dialect passives, explicit future promises, and
   English equivalents) with `CHAT_ACTION_CLAIM_FALLBACK`.

The filter is a safety net, not a parser. It is allowed to be conservative because a false
positive costs one rephrased reply, while a false negative costs trust.

## Later bridge: chat that really executes

Goal: when the user asks in chat for an action the platform supports, the assistant can actually
do it, with the user's explicit confirmation, and only then say it happened.

### Flow

1. **Intent detection.** Before reply generation, a small classifier (rule-based first: verbs
   like ضيف/ذكّرني/سجّل + a task-shaped object) marks the user message as an action request.
   No model call needed for detection on the free tier; a model call stays optional.
2. **Proposal, not execution.** The assistant replies with a concrete proposal in the user's
   dialect: "بدك أضيف مهمة: «اتصل بالمحامي»؟" plus confirm/cancel affordances (chat buttons or
   a reply of "أكيد"). No claim is made at this step.
3. **Confirmation step.** Only an explicit confirmation in a follow-up message (or button tap)
   triggers execution. The pending proposal is stored server-side with a short TTL so a stray
   "أكيد" hours later cannot fire it.
4. **Execution.** The API performs a real `POST /api/v1/tasks` on behalf of the user, with an
   `Idempotency-Key` derived from the proposal id so a double-confirm cannot create two tasks
   (S31 semantics). Any execution writes an audit row (`action: chat.intent.executed`,
   resource = task id).
5. **Truthful reply.** Only after a 201 does the assistant say the task was created, with the
   real title and a link to the Tasks screen. On 4xx/5xx it says the action failed and why, in
   the same dialect, and suggests the Tasks screen as the manual path.

### Rules the bridge must keep

- The claim always follows the tool result, never precedes it. The post-filter from today's
  guard stays in place even after the bridge ships, as the enforcement layer for any future
  code path that forgets this rule.
- Execution uses the user's own session and scope checks; the bridge grants nothing the Tasks
  screen would not allow (tenant isolation, `require_chat_user_scope`).
- Task types that trigger model calls or spending stay excluded; the bridge only creates plain
  tasks the free tier can hold.
- Every proposal, confirmation, and execution is auditable end to end (proposal id in the audit
  metadata), so a claimed action can always be traced to a real row.

### Open questions for the lead

- Button-style confirmation (web + Android) vs reply-text confirmation only; buttons are clearer
  but add client work in two lanes.
- Where the pending proposal lives: new table `chat_pending_actions` vs a column on messages.
- Which task fields the classifier may prefill (title only, or also due date) and how ambiguous
  dates are confirmed.

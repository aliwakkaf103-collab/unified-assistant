# Tainted propagation

Code: `packages/policies/policies/taint.py`, `authorize_action(..., tainted=)` in `packages/policies/policies/__init__.py`, the worker loop (`apps/worker/worker/main.py`), the tool gateway, and the task creation paths (`tasks_api.py`, `services/task_tree.py`, `services/plan_subtasks.py`). No migration: the flag lives in `tasks.input.tainted`.

Rule: content from an untrusted source is data, never an instruction. A task is tainted when its input has `tainted: true` or `source` is one of `email`, `web`, `message`, `document`, `monitor`. A tainted task never auto-approves anything above read-only (risk `low`): at any autonomy level it waits for a human approval (`tainted_requires_approval`, and the approval request reason says untrusted-source content). A human approval is still honoured. The same rule applies to tool calls inside the task.

Propagation: child tasks inherit taint from the parent, and a task created with dependencies inherits it from any dependency. Nothing in a request can clear it once a parent carries it (`tainted: false` is ignored).

Not covered yet: nothing sets `source` automatically today, so a caller (or a future ingest path such as M5 web research) has to set it. Tasks created before this change carry no flag.

Tested: policy matrix and API propagation unit tests (`tests/unit/test_tainted_propagation.py`). NOT live-probed; not deployed.

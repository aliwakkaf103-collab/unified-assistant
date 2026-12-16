"""Per-tool risk classes (0-3) driving approval previews.

Extension of the existing approvals flow, not a parallel system: the class is computed
at read time from the stored action_type, so every approval_requests row (old or new)
gets a preview with no migration, and soc propose-response derives its stored
risk_level from the class instead of a hardcoded value. Classes inform the human
preview and the stored risk_level only - nothing here auto-approves anything.

Classes:
  0 read-only: no side effects
  1 internal reversible write: creates or edits state inside A30, undoable
  2 externally visible or money: another person or a wallet sees it; cannot be unsent
  3 destructive or access-changing: delete, revoke, disable, isolate; cannot be undone
"""
from __future__ import annotations

from dataclasses import dataclass

RISK_LEVEL_FOR_CLASS = {0: "low", 1: "medium", 2: "high", 3: "critical"}

_CLASS_META = {
    0: ("read-only", True, False,
        "Read-only lookup; nothing changes.",
        "قراءة فقط؛ ما بيتغير شي."),
    1: ("internal write", True, False,
        "Creates or changes data inside A30; can be undone.",
        "بينشئ أو بيعدّل بيانات جوّا A30 وبالإمكان التراجع عنه."),
    2: ("external or money", False, True,
        "Visible outside A30 or spends money/credits; cannot be taken back once sent.",
        "بيطلع برّا A30 أو بيصرف مصاري/رصيد؛ ما بينرجع بعد ما ينبعت."),
    3: ("destructive or access", False, True,
        "Destructive or access-changing; cannot be undone.",
        "حذف أو تغيير صلاحيات؛ ما بينرجع."),
}


@dataclass(frozen=True)
class ToolRisk:
    cls: int
    label: str
    reversible: bool
    externally_visible: bool
    consequence: str
    consequence_ar: str
    unclassified: bool = False


# Exact classifications. Read-only calculator/lookup tools are listed explicitly so the
# safe default (class 2) never has to be guessed away for them.
_EXACT: dict[str, int] = {
    # SOC response actions (closed set in IncidentResponseProposeRequest)
    "soc.preserve_evidence": 1,
    "soc.rotate_secret": 2,
    "soc.revoke_sessions": 3,
    "soc.disable_account": 3,
    "soc.isolate_device": 3,
    # SOC reads
    "soc.assets": 0, "soc.events": 0, "soc.incidents": 0, "soc.playbooks": 0, "soc.rules": 0,
    # tasks
    "task.get": 0, "task.list": 0, "tasks.comments": 0, "tasks.timeline": 0, "tasks.tree": 0, "task_templates.list": 0,
    "task.create": 1, "task.update": 1, "task.complete": 1, "task.cancel": 1, "task.retry": 1, "tasks.comment": 1,
    "task.delete": 3,
    # memory
    "memory.search": 0, "memory.history": 0,
    "memory.add": 1,
    "memory.delete": 3,
    # contacts
    "contacts.list": 0, "contacts.search": 0,
    "contacts.create": 1, "contacts.update": 1, "contacts.tags": 1,
    "contacts.delete": 3,
    # monitors
    "monitors.list": 0,
    "monitors.create": 1, "monitors.update": 1,
    "monitors.delete": 3,
    # conversations / documents / knowledge (reads)
    "conversations.list": 0, "conversations.messages": 0, "conversations.search": 0,
    "documents.list": 0, "documents.get": 0, "documents.search": 0,
    "documents.tags": 1,
    "knowledge.search": 0, "knowledge.citations": 0,
    # preferences and notifications
    "preferences.get": 0, "quiet_hours.get": 0, "notification_prefs.get": 0, "onboarding.get": 0,
    "preferences.set": 1, "quiet_hours.set": 1, "notification_prefs.set": 1,
    "notifications.list": 0, "notifications.relevance": 0,
    "notifications.read": 1, "notifications.read_all": 1,
    # agents / projects / skills
    "agents.catalog": 0, "agents.definitions": 0, "agents.definition_resolved": 0, "agents.presets": 0,
    "agents.evaluations": 0, "agents.findings": 0, "agents.messages": 0,
    "agents.instances": 1,
    "projects.get": 0, "projects.list": 0,
    "projects.create": 1,
    "skills.get": 0, "skills.history": 0, "skills.list": 0, "skills.runs": 0, "skills.versions": 0,
    "skill_runs.list": 0, "skill_templates.list": 0, "skill_quota.get": 0,
    "skill_templates.run": 2,  # a template can chain externally visible tools
    # reads: usage, audit, approvals list, integrations, devices, misc
    "usage.forecast": 0, "usage.get": 0, "usage.outlook": 0, "usage.series": 0,
    "audit.list": 0, "audit.verify": 0,
    "approvals.list": 0,
    "approvals.decide": 3,
    "integrations.list": 0, "integrations.providers": 0,
    "devices.list": 0,
    "me.get": 0, "health.ready": 0, "public.status": 0,
    "budgets.get": 0, "automation.get": 0, "opportunities.list": 0,
    "dead_letter.tasks": 0, "tools.list": 0, "plan.preview": 0,
    # pure read-only tools (chat_actions TOOLS)
    "age.calc": 0, "base.convert": 0, "base64.codec": 0, "bmi.calc": 0, "bytes.convert": 0,
    "calendar.month": 0, "color.convert": 0, "combinatorics.calc": 0, "compound.interest": 0,
    "crypto.price": 0, "date.add": 0, "date.diff": 0, "date.next_weekday": 0, "date.weekday": 0,
    "date.workdays": 0, "discount.calc": 0, "duration.format": 0, "fib.nth": 0, "fx.rate": 0,
    "gcd.lcm": 0, "geometry.calc": 0, "hash.digest": 0, "hijri.convert": 0, "holiday.list": 0,
    "holiday.next": 0, "ip.cidr": 0, "json.format": 0, "list.sort": 0, "list.unique": 0,
    "loan.payment": 0, "luhn.check": 0, "margin.calc": 0, "math.calc": 0, "number.factors": 0,
    "number.words": 0, "percent.calc": 0, "prayer.times": 0, "prime.next": 0,
    "quadratic.solve": 0, "random.number": 0, "random.pick": 0, "regex.test": 0, "roman.convert": 0,
    "speed.calc": 0, "split.bill": 0, "stats.summary": 0, "sun.times": 0, "text.case": 0,
    "text.count": 0, "text.dedupe": 0, "text.extract": 0, "text.slug": 0, "time.add": 0,
    "time.diff": 0, "time.now": 0, "time.until": 0, "time.world": 0, "tz.convert": 0,
    "unit.convert": 0, "uuid.new": 0, "weather.forecast": 0, "weather.now": 0, "web.search": 0,
    "week.number": 0, "wiki.summary": 0, "news.headlines": 0,
}

# Prefix fallback, longest match wins. SOC containment defaults to class 3: an unlisted
# SOC action is a security response and previews as access-changing.
_PREFIX: dict[str, int] = {
    "soc.": 3,
}

_UNCLASSIFIED_CLASS = 2  # conservative: unknown actions preview as externally visible


def risk_for(action_type: object) -> ToolRisk:
    """The risk class and preview metadata for an action_type. Never raises."""
    key = str(action_type or "").strip()
    cls = _EXACT.get(key)
    unclassified = False
    if cls is None:
        for prefix in sorted(_PREFIX, key=len, reverse=True):
            if key.startswith(prefix):
                cls = _PREFIX[prefix]
                break
    if cls is None:
        cls = _UNCLASSIFIED_CLASS
        unclassified = True
    label, reversible, external, consequence, consequence_ar = _CLASS_META[cls]
    return ToolRisk(
        cls=cls,
        label=label + (" (unclassified)" if unclassified else ""),
        reversible=reversible,
        externally_visible=external,
        consequence=consequence,
        consequence_ar=consequence_ar,
        unclassified=unclassified,
    )


def preview_for(action_type: object) -> dict[str, object]:
    """JSON-ready risk preview for one approval row."""
    r = risk_for(action_type)
    return {
        "class": r.cls,
        "label": r.label,
        "risk_level": RISK_LEVEL_FOR_CLASS[r.cls],
        "reversible": r.reversible,
        "externally_visible": r.externally_visible,
        "consequence": r.consequence,
        "consequence_ar": r.consequence_ar,
    }

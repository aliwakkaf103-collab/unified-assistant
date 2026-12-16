// Backend audit action / resource keys -> display text. Unknown keys fall back to the raw value.
type Pair = { ar: string; en: string };

const ACTIONS: Record<string, Pair> = {
  "admin.invite_created": { ar: "إنشاء دعوة", en: "Invite created" },
  "invite.revoked": { ar: "إلغاء دعوة", en: "Invite revoked" },
  "agent_definition.approved": { ar: "اعتماد تعريف وكيل", en: "Agent definition approved" },
  "agent_definition.created": { ar: "إنشاء تعريف وكيل", en: "Agent definition created" },
  "auth.logout": { ar: "تسجيل خروج", en: "Signed out" },
  "auth.password_reset": { ar: "إعادة تعيين كلمة المرور", en: "Password reset" },
  "auth.refresh_reuse_detected": { ar: "رصد إعادة استخدام رمز التجديد", en: "Refresh token reuse detected" },
  "auth.registered": { ar: "تسجيل حساب جديد", en: "Account registered" },
  "auth.session.created": { ar: "تسجيل دخول", en: "Signed in" },
  "auth.session.refreshed": { ar: "تجديد الجلسة", en: "Session refreshed" },
  "memory.auto_reject": { ar: "رفض ذاكرة تلقائياً", en: "Memory auto-rejected" },
  "memory.auto_promote": { ar: "اعتماد ذاكرة تلقائياً", en: "Memory auto-approved" },
  "memory.auto_review": { ar: "ذاكرة بانتظار المراجعة", en: "Memory sent to review" },
  "budget.daily_exceeded": { ar: "تجاوز الميزانية اليومية", en: "Daily budget exceeded" },
  "budget.monthly_exceeded": { ar: "تجاوز الميزانية الشهرية", en: "Monthly budget exceeded" },
  "budget.threshold_alert": { ar: "تنبيه حد الميزانية", en: "Budget threshold alert" },
  "conversation.autotitled": { ar: "عنوان تلقائي لمحادثة", en: "Conversation auto-titled" },
  "integrations.google_callback.exchange_failed": { ar: "فشل ربط حساب Google", en: "Google connection failed" },
  "task.chat_delivery_failed": { ar: "فشل تسليم نتيجة المهمة للمحادثة", en: "Task result delivery to chat failed" },
  "task.lock_reclaimed": { ar: "استعادة قفل مهمة", en: "Task lock reclaimed" },
  "task.notification_failed": { ar: "فشل إشعار مهمة", en: "Task notification failed" },
  "task.result_delivered_to_chat": { ar: "تسليم نتيجة المهمة للمحادثة", en: "Task result delivered to chat" },
  "budget.updated": { ar: "تحديث الميزانية", en: "Budget updated" },
  "conversation.deleted": { ar: "حذف محادثة", en: "Conversation deleted" },
  "device.enrolled": { ar: "تسجيل جهاز", en: "Device enrolled" },
  "document.deleted": { ar: "حذف مستند", en: "Document deleted" },
  "document.uploaded": { ar: "رفع مستند", en: "Document uploaded" },
  "integration.created": { ar: "إضافة ربط", en: "Integration added" },
  "integration.oauth_connected": { ar: "تم ربط الحساب", en: "Account connected" },
  "integration.revoked": { ar: "إلغاء ربط", en: "Integration revoked" },
  "memory.deleted": { ar: "حذف ذاكرة", en: "Memory deleted" },
  "memory.updated": { ar: "تحديث ذاكرة", en: "Memory updated" },
  "project.created": { ar: "إنشاء مشروع", en: "Project created" },
  "project.deleted": { ar: "حذف مشروع", en: "Project deleted" },
  "project.updated": { ar: "تحديث مشروع", en: "Project updated" },
  "skill.activated": { ar: "تفعيل مهارة", en: "Skill activated" },
  "skill.disabled": { ar: "تعطيل مهارة", en: "Skill disabled" },
  "skill.executed": { ar: "تشغيل مهارة", en: "Skill executed" },
  "skill.published": { ar: "نشر مهارة", en: "Skill published" },
  "skill.updated": { ar: "تحديث مهارة", en: "Skill updated" },
  "soc.asset_registered": { ar: "تسجيل أصل أمني", en: "Security asset registered" },
  "soc.incident_correlated": { ar: "ربط حادثة أمنية", en: "Incident correlated" },
  "task.cancelled": { ar: "إلغاء مهمة", en: "Task cancelled" },
  "task.completed": { ar: "اكتمال مهمة", en: "Task completed" },
  "task.created": { ar: "إنشاء مهمة", en: "Task created" },
  "task.planned": { ar: "تخطيط مهمة", en: "Task planned" },
  "task.retried": { ar: "إعادة محاولة مهمة", en: "Task retried" },
  "task.step_failed": { ar: "فشلت خطوة في مهمة", en: "Task step failed" },
  "tasks.budget_blocked": { ar: "مهمة موقوفة بسبب الميزانية", en: "Task blocked by budget" },
  "tasks.cancelled": { ar: "إلغاء مهمة", en: "Task cancelled" },
  "tasks.completed": { ar: "اكتمال مهمة", en: "Task completed" },
  "tasks.denied": { ar: "رفض مهمة", en: "Task denied" },
  "tasks.failed": { ar: "فشلت مهمة", en: "Task failed" },
  "tasks.planned": { ar: "تخطيط مهمة", en: "Task planned" },
  "tasks.retried": { ar: "إعادة محاولة مهمة", en: "Task retried" },
  "admin.email_log.retry_failed": { ar: "إعادة إرسال بريد فاشل", en: "Failed email retried" },
  "agent_definition.cloned": { ar: "نسخ تعريف وكيل", en: "Agent definition cloned" },
  "agent_definition.disabled": { ar: "تعطيل تعريف وكيل", en: "Agent definition disabled" },
  "agent_definition.enabled": { ar: "تفعيل تعريف وكيل", en: "Agent definition enabled" },
  "agent_evaluation.recorded": { ar: "تسجيل تقييم وكيل", en: "Agent evaluation recorded" },
  "auth.logout_all": { ar: "تسجيل الخروج من كل الأجهزة", en: "Signed out everywhere" },
  "auth.password_changed": { ar: "تغيير كلمة المرور", en: "Password changed" },
  "auth.session.revoked": { ar: "إلغاء جلسة", en: "Session revoked" },
  "automation.emergency_resume": { ar: "استئناف التشغيل الآلي بعد الإيقاف الطارئ", en: "Automation resumed after emergency stop" },
  "automation.emergency_stop": { ar: "إيقاف طارئ للتشغيل الآلي", en: "Automation emergency stop" },
  "chat.action": { ar: "إجراء في المحادثة", en: "Chat action" },
  "conversation.pinned": { ar: "تثبيت محادثة", en: "Conversation pinned" },
  "conversation.summary_shared": { ar: "مشاركة ملخص محادثة", en: "Conversation summary shared" },
  "device.command_queued": { ar: "إضافة أمر جهاز إلى القائمة", en: "Device command queued" },
  "device.nl_plan": { ar: "خطة أوامر من نص", en: "Device plan from text" },
  "device.paired": { ar: "إقران جهاز", en: "Device paired" },
  "device.pairing_code_created": { ar: "إنشاء رمز إقران", en: "Pairing code created" },
  "device.revoked": { ar: "إلغاء جهاز", en: "Device revoked" },
  "document.reindexed": { ar: "إعادة فهرسة مستند", en: "Document reindexed" },
  "document.tags.update": { ar: "تحديث وسوم مستند", en: "Document tags updated" },
  "member.role_changed": { ar: "تغيير دور عضو", en: "Member role changed" },
  "member.role_changed.demotion_revoke": { ar: "التراجع عن تخفيض الدور", en: "Role demotion revoked" },
  "memory.imported": { ar: "استيراد ذكريات", en: "Memories imported" },
  "memory.revised": { ar: "مراجعة ذاكرة", en: "Memory revised" },
  "monitor.created": { ar: "إنشاء مراقب", en: "Monitor created" },
  "monitor.deleted": { ar: "حذف مراقب", en: "Monitor deleted" },
  "monitor.updated": { ar: "تحديث مراقب", en: "Monitor updated" },
  "notification.prefs.update": { ar: "تحديث تفضيلات الإشعارات", en: "Notification preferences updated" },
  "notification.quiet_hours.update": { ar: "تحديث ساعات الهدوء", en: "Quiet hours updated" },
  "skill.draft_from_conversation": { ar: "مسودة مهارة من محادثة", en: "Skill drafted from conversation" },
  "skill.rolled_back": { ar: "استرجاع إصدار مهارة", en: "Skill rolled back" },
  "skill.template_run": { ar: "تشغيل قالب مهارة", en: "Skill template run" },
  "task.child_created": { ar: "إنشاء مهمة فرعية", en: "Subtask created" },
  "task.child_rejected": { ar: "رفض مهمة فرعية", en: "Subtask rejected" },
  "task.completed_by_owner": { ar: "إكمال مهمة من المالك", en: "Task completed by owner" },
  "task.deleted": { ar: "حذف مهمة", en: "Task deleted" },
  "task.handoff": { ar: "تسليم مهمة", en: "Task handed off" },
  "task.reviewed": { ar: "مراجعة مهمة", en: "Task reviewed" },
  "task.updated": { ar: "تحديث مهمة", en: "Task updated" },
  "task_comment.created": { ar: "تعليق على مهمة", en: "Task comment added" },
  "task_comment.deleted": { ar: "حذف تعليق مهمة", en: "Task comment deleted" },
  "task_template.created": { ar: "إنشاء قالب مهمة", en: "Task template created" },
  "task_template.deleted": { ar: "حذف قالب مهمة", en: "Task template deleted" },
  "telegram.link_code_created": { ar: "إنشاء رمز ربط تيليجرام", en: "Telegram link code created" },
  "telegram.linked": { ar: "ربط تيليجرام", en: "Telegram linked" },
  "telegram.unlinked": { ar: "فك ربط تيليجرام", en: "Telegram unlinked" },
  "usage.recorded": { ar: "تسجيل استخدام", en: "Usage recorded" },
  "user_setting.updated": { ar: "تحديث إعداد مستخدم", en: "User setting updated" },
};

const RESOURCES: Record<string, Pair> = {
  session: { ar: "جلسة", en: "Session" },
  user: { ar: "مستخدم", en: "User" },
  task: { ar: "مهمة", en: "Task" },
  tasks: { ar: "مهام", en: "Tasks" },
  project: { ar: "مشروع", en: "Project" },
  skill: { ar: "مهارة", en: "Skill" },
  document: { ar: "مستند", en: "Document" },
  memory: { ar: "ذاكرة", en: "Memory" },
  memory_item: { ar: "ذاكرة", en: "Memory" },
  integration: { ar: "ربط", en: "Integration" },
  device: { ar: "جهاز", en: "Device" },
  budget: { ar: "ميزانية", en: "Budget" },
  conversation: { ar: "محادثة", en: "Conversation" },
  agent_definition: { ar: "تعريف وكيل", en: "Agent definition" },
  invite: { ar: "دعوة", en: "Invite" },
  soc_asset: { ar: "أصل أمني", en: "Security asset" },
  soc_incident: { ar: "حادثة أمنية", en: "Incident" },
};

export function auditActionLabel(lang: string, raw: unknown): string {
  const v = String(raw ?? "");
  const p = ACTIONS[v];
  return p ? (lang === "ar" ? p.ar : p.en) : v;
}

export function auditResourceLabel(lang: string, raw: unknown): string {
  const v = String(raw ?? "");
  const p = RESOURCES[v.toLowerCase()];
  return p ? (lang === "ar" ? p.ar : p.en) : v;
}

/** Shortens a raw uuid for display; the full id stays available via title. */
export function shortId(raw: unknown): string {
  const v = String(raw ?? "");
  return /^[0-9a-f]{8}-[0-9a-f]{4}-/i.test(v) ? v.slice(0, 8) : v;
}

const TOOLS: Record<string, { name: Pair; desc: Pair }> = {
  knowledge_search: {
    name: { ar: "البحث في المعرفة", en: "knowledge_search" },
    desc: { ar: "بحث للقراءة فقط في قاعدة المعرفة والذاكرة", en: "Read-only search over tenant knowledge base and memory" },
  },
  calculator: {
    name: { ar: "الحاسبة", en: "calculator" },
    desc: { ar: "حساب عمليات رياضية بشكل آمن للقراءة فقط", en: "Read-only safe arithmetic evaluator (no exec/eval)" },
  },
  document_reader: {
    name: { ar: "قارئ المستندات", en: "document_reader" },
    desc: { ar: "قراءة بيانات ومقتطفات من مستند مسموح به، للقراءة فقط", en: "Read-only metadata/excerpt lookup for an authorized document" },
  },
  external_notify: {
    name: { ar: "إشعار خارجي", en: "external_notify" },
    desc: { ar: "إرسال إشعار خارجي له أثر جانبي، ويحتاج موافقة", en: "Side-effecting external notification (requires approval)" },
  },
};

export function toolNameLabel(lang: string, raw: unknown): string {
  const v = String(raw ?? "");
  const p = TOOLS[v];
  return p ? (lang === "ar" ? p.name.ar : p.name.en) : v;
}

export function toolDescLabel(lang: string, name: unknown, raw: unknown): string {
  const p = TOOLS[String(name ?? "")];
  return p ? (lang === "ar" ? p.desc.ar : p.desc.en) : String(raw ?? "");
}

const OUTCOMES: Record<string, Pair> = {
  success: { ar: "نجاح", en: "Success" },
  failure: { ar: "فشل", en: "Failure" },
  failed: { ar: "فشل", en: "Failure" },
  denied: { ar: "مرفوض", en: "Denied" },
};

export function auditOutcomeLabel(lang: string, raw: unknown): string {
  const v = String(raw ?? "");
  const p = OUTCOMES[v.toLowerCase()];
  return p ? (lang === "ar" ? p.ar : p.en) : v;
}

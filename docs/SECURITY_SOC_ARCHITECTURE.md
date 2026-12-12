# معمارية الأمن الدفاعي وعزل المهارات (P7.1 & P8)

## 1. بوابة عزل المهارات (P7.1 — Skill Sandbox Hardening)
- تعمل خدمة `skill_runner` (`apps/skill_runner/main.py`) كحاوية مستقلة (`infra/containers/Dockerfile.skill_runner`) بمستخدم غير مميز `65534:65534`، ونظام ملفات للقراءة فقط (`read_only: true`)، ودون أي أسرار لقاعدة البيانات أو Redis أو LLM.
- في بيئات `staging` و`production`، يفرض `SkillSandboxRunner` توفر **gVisor (`runsc`)** أو **Firecracker** فعليًا؛ وعند غيابهما يرفض تنفيذ أي مهارة غير موثوقة (`HTTP 503` / `SkillSandboxUnavailableError`).

## 2. منظومة الأمن الدفاعي ووكيل SOC (P8)
- **نطاق الأصول المصرح بها (`authorized_assets`):** لا يقبل النظام مراقبة أي أصل دون إثبات ملكية/تفويض (`authorization_proof`) وتاريخ انتهاء (`authorized_until`)، وتُوقف المراقبة تلقائيًا عند الانتهاء.
- **التصنيف والتحقيق:** تُطبع الأحداث وتُصنّف وفق **MITRE ATT&CK** وترتبط في حوادث (`security_incidents`) بدليل حتمي (`evidence_event_ids`) وخط زمني (`timeline_json`) وخطة استجابة تبدأ بحفظ الأدلة.
- **بوابة الموافقات البشرية:** كل إجراء استجابة مؤثر (`revoke_sessions`, `disable_account`, `isolate_device`, `rotate_secret`) يتطلب موافقة بشرية صريحة في `approval_requests` قبل التنفيذ.
- **عزل البيانات:** جميع جداول SOC الخمسة محمية بـ `FORCE ROW LEVEL SECURITY` ومقيدة بدور `ai_app_user`.

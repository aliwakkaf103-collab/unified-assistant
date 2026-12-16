// W14: API error code -> localized copy. One row per code the API can return.
// Unknown codes fall back to the HTTP status line, then to GENERIC_ERROR; the
// raw server message is never shown in English.
export interface ErrorCopy {
  ar: string;
  en: string;
}

export const GENERIC_ERROR: ErrorCopy = {
  ar: "فشل الطلب، أعد المحاولة.",
  en: "The request failed, please retry.",
};

export const ERROR_COPY_BY_CODE: Record<string, ErrorCopy> = {
  UNAUTHENTICATED: { ar: "انتهت الجلسة أو بيانات الدخول غير صحيحة.", en: "Your session expired or the sign-in details are wrong." },
  RATE_LIMITED: { ar: "محاولات كثيرة، انتظر قليلاً ثم أعد المحاولة.", en: "Too many attempts. Wait a moment and retry." },
  INTERNAL_ERROR: { ar: "حدث خطأ في الخادم، أعد المحاولة بعد قليل.", en: "A server error occurred. Retry in a moment." },
  NOT_FOUND: { ar: "العنصر المطلوب غير موجود.", en: "The requested item was not found." },
  CONFLICT: { ar: "يوجد تعارض مع بيانات موجودة، حدّث الصفحة وأعد المحاولة.", en: "This conflicts with existing data. Refresh and retry." },
  CONFIRMATION_REQUIRED: { ar: "أدخل عبارة التأكيد تمامًا كما هي.", en: "Type the confirmation phrase exactly as shown." },
  EMERGENCY_STOP_ACTIVE: { ar: "الإيقاف الطارئ مفعّل، لا يمكن الموافقة على إجراءات جديدة الآن.", en: "Emergency stop is active; new actions cannot be approved right now." },
  NOT_STOPPED: { ar: "الإيقاف الطارئ غير مفعّل.", en: "Emergency stop is not active." },
  POLICY_DENIED: { ar: "هذا الإجراء غير مسموح لحسابك.", en: "This action is not allowed for your account." },
  UPSTREAM_ERROR: { ar: "تعذّر الاتصال بخدمة خارجية، أعد المحاولة.", en: "An external service is unavailable right now. Please retry." },
  VALIDATION_ERROR: { ar: "في قيمة غير صحيحة بالمدخلات، راجعها وأعد المحاولة.", en: "Some input is invalid. Check it and retry." },
  SERVICE_UNAVAILABLE: { ar: "الخدمة مو متاحة هلق، جرّب بعد شوي.", en: "The service is unavailable right now. Try again shortly." },
  MAINTENANCE_MODE: { ar: "المنصة بالصيانة هلق، جرّب بعد شوي.", en: "The platform is under maintenance. Try again shortly." },
  ACCESS_LOCKED: { ar: "الوصول مقفل مؤقتاً.", en: "Access is temporarily locked." },
  REGISTRATION_CLOSED: { ar: "التسجيل مغلق مؤقتاً.", en: "Registration is temporarily closed." },
  INVALID_RESET_TOKEN: { ar: "رابط إعادة التعيين غير صالح أو منتهي، اطلب رابط جديد.", en: "The reset link is invalid or expired. Request a new one." },
  EMAIL_VERIFICATION_REQUIRED: { ar: "لازم تأكّد بريدك الإلكتروني أولاً.", en: "Verify your email address first." },
  WEAK_PASSWORD: { ar: "كلمة المرور ضعيفة، اختر كلمة مرور أقوى.", en: "That password is too weak. Choose a stronger one." },
  PAYLOAD_TOO_LARGE: { ar: "الملف أو الطلب كبير كتير، صغّره وجرّب مرة تانية.", en: "The file or request is too large. Reduce it and retry." },
  GOOGLE_SIGNIN_NOT_CONFIGURED: { ar: "تسجيل الدخول عبر Google غير مفعّل.", en: "Google sign-in is not enabled." },
  PLAN_NOT_PENDING: { ar: "هذه الخطة لم تعد بانتظار القرار.", en: "This plan is no longer waiting for a decision." },
  PLAN_APPROVAL_REQUIRED: { ar: "هذه الخطة تحتاج إلى موافقتك أولاً.", en: "This plan needs your approval first." },
  REVIEW_EXHAUSTED: { ar: "استُنفدت محاولات المراجعة لهذه المهمة.", en: "The review attempts for this task are used up." },
  NO_RESULT: { ar: "لا توجد نتيجة لهذه المهمة بعد.", en: "There is no result for this task yet." },
  INVALID_PAIRING_CODE: { ar: "رمز الاقتران غير صحيح أو منتهي.", en: "The pairing code is invalid or expired." },
  HANDOFF_CAP_REACHED: { ar: "تم بلوغ الحد الأقصى لتحويلات المهام.", en: "The task handoff limit has been reached." },
  CHILD_CAP_REACHED: { ar: "تم بلوغ الحد الأقصى للمهام الفرعية.", en: "The sub-task limit has been reached." },
  COMMAND_NOT_ALLOWED: { ar: "هذا الأمر غير مسموح به.", en: "This command is not allowed." },
  CSRF_FAILED: { ar: "تعذّر التحقق من الطلب، حدّث الصفحة وأعد المحاولة.", en: "The request could not be verified. Refresh and retry." },
  // Added with the W14 sweep; AR wording is a placeholder for the owner's review.
  UPSTREAM_UNAVAILABLE: { ar: "الخدمة الخارجية مو متاحة هلق، جرّب بعد شوي.", en: "An external service is unavailable right now. Try again shortly." },
  PLAN_BUDGET_EXCEEDED: { ar: "ميزانية المهام الفرعية بتتخطى ميزانية الخطة.", en: "The sub-task budgets would exceed the plan budget." },
  TENANT_BUDGET_EXCEEDED: { ar: "وصلت للحد المسموح من الميزانية.", en: "The workspace budget limit has been reached." },
  FETCH_BLOCKED: { ar: "هذا العنوان غير مسموح للمراقبة.", en: "That address is not allowed for monitoring." },
  QUOTA_EXCEEDED: { ar: "وصلت للحد المسموح، جرّب لاحقاً.", en: "A usage limit has been reached. Try again later." },
  NETWORK_ERROR: { ar: "تعذّر الاتصال بالخادم. تأكد من الإنترنت وأعد المحاولة.", en: "Unable to reach the server. Check your connection and retry." },
  // b7 error-copy audit: codes the API really emits that fell through to a wrong or generic line.
  // INVALID_CREDENTIALS is a 403 (wrong current password) and used to read "not allowed for your account".
  // AR wording is mine (Levantine), pending the owner's review.
  INVALID_CREDENTIALS: { ar: "كلمة المرور الحالية مو صحيحة، جرّب مرة تانية.", en: "The current password is incorrect. Try again." },
  REQUEST_TIMEOUT: { ar: "الطلب أخد وقت طويل، أعد المحاولة.", en: "The request took too long. Please retry." },
  UPSTREAM_TIMEOUT: { ar: "الخادم تأخر بالرد، أعد المحاولة.", en: "The server took too long to answer, retry." },
  UNSUPPORTED_MEDIA_TYPE: { ar: "نوع الملف هاد مو مدعوم.", en: "This file type is not supported." },
  METHOD_NOT_ALLOWED: { ar: "هالإجراء مو متاح، حدّث الصفحة وجرّب مرة تانية.", en: "This action is not available. Refresh and try again." },
  // Wave 7 (S34 web side): LLM quota exhausted -> 503 + Retry-After. AR is a placeholder for the owner's review.
  LLM_QUOTA_EXHAUSTED: { ar: "المساعد مو متاح مؤقتاً، جرّب بعد لحظة.", en: "The assistant is temporarily unavailable. Try again in a moment." },
  // B116 contract sweep: codes main.py's HTTP status map can emit that previously fell back to the
  // status line. AR wording is mine (Levantine), pending the owner's review.
  BAD_REQUEST: { ar: "الطلب غير صحيح، راجع المدخلات وأعد المحاولة.", en: "The request is invalid. Check your input and retry." },
  GONE: { ar: "هذا العنصر لم يعد متاحاً.", en: "This item is no longer available." },
  REQUEST_TOO_LARGE: { ar: "الملف أو الطلب كبير كتير، صغّره وجرّب مرة تانية.", en: "The file or request is too large. Reduce it and retry." },
  HTTP_ERROR: { ar: "فشل الطلب، أعد المحاولة.", en: "The request failed, please retry." },
};

export const ERROR_COPY_BY_STATUS: Record<number, ErrorCopy> = {
  400: { ar: "الطلب غير صحيح، راجع المدخلات وأعد المحاولة.", en: "The request is invalid. Check your input and retry." },
  401: { ar: "انتهت الجلسة، سجّل الدخول من جديد.", en: "Your session expired. Sign in again." },
  403: { ar: "هذا الإجراء غير مسموح لحسابك.", en: "This action is not allowed for your account." },
  404: { ar: "العنصر المطلوب غير موجود.", en: "The requested item was not found." },
  408: { ar: "الطلب أخد وقت طويل، أعد المحاولة.", en: "The request took too long. Please retry." },
  409: { ar: "في تعارض مع بيانات موجودة، حدّث الصفحة وأعد المحاولة.", en: "This conflicts with existing data. Refresh and retry." },
  413: { ar: "الطلب كبير كتير، صغّره وجرّب مرة تانية.", en: "The request is too large. Reduce it and retry." },
  422: { ar: "في قيمة غير صحيحة بالمدخلات، راجعها وأعد المحاولة.", en: "Some input is invalid. Check it and retry." },
  429: { ar: "محاولات كتيرة، انتظر شوي وأعد المحاولة.", en: "Too many attempts. Wait a moment and retry." },
  500: { ar: "صار خطأ بالخادم، أعد المحاولة بعد شوي.", en: "A server error occurred. Retry in a moment." },
  502: { ar: "الخادم عم يصحى، أعد المحاولة بعد لحظات.", en: "The server is waking up, retry in a moment." },
  503: { ar: "الخدمة مو متاحة هلق، جرّب بعد شوي.", en: "The service is unavailable right now. Try again shortly." },
  504: { ar: "الخادم تأخر بالرد، أعد المحاولة.", en: "The server took too long to answer, retry." },
};

/** Code first, then HTTP status, then the generic line. Never raw server text. */
export function errorCopyFor(code: string, status: number, lang: "ar" | "en"): string {
  const row = ERROR_COPY_BY_CODE[code] ?? ERROR_COPY_BY_STATUS[status] ?? GENERIC_ERROR;
  return row[lang];
}

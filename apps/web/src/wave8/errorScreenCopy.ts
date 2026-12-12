// Static copy for the crash and 404 screens. They must render without the
// i18n provider or any async dictionary load, so they keep their own small
// table. errorScreenCopy.test.ts keeps it equal to the full dictionaries.
export const ERROR_SCREEN_COPY = {
  ar: {
    w8NotFoundTitle: "الصفحة مش موجودة",
    w8NotFoundBody: "هالعنوان مش موجود. تأكد من الرابط أو ارجع للتطبيق.",
    w8GoHome: "ارجع للرئيسية",
    w8ErrorTitle: "صار في خطأ",
    w8ErrorBody: "الصفحة واجهت خطأ مش متوقع. بياناتك بأمان. أعد التحميل وجرّب مرة تانية.",
    w8Reload: "إعادة تحميل",
  },
  en: {
    w8NotFoundTitle: "Page not found",
    w8NotFoundBody: "This address does not exist. Check the link, or go back to the app.",
    w8GoHome: "Back home",
    w8ErrorTitle: "Something went wrong",
    w8ErrorBody: "The page hit an unexpected error. Your data is safe. Reload to try again.",
    w8Reload: "Reload",
  },
} as const;

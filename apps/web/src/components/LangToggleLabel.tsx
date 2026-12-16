import React from "react";

// The language button shows the *other* language's name with its direction
// tag, e.g. "English (LTR)" inside an Arabic page. Without isolation the
// bidi algorithm moves the closing paren to the wrong side ("(English (LTR").
// <bdi> with an explicit dir keeps each label as its own isolated run.
export function langToggleText(target: "ar" | "en"): string {
  return target === "en" ? "English (LTR)" : "العربية (RTL)";
}

export function LangToggleLabel({ current }: { current: "ar" | "en" }) {
  const target = current === "ar" ? "en" : "ar";
  return <bdi dir={target === "en" ? "ltr" : "rtl"}>{langToggleText(target)}</bdi>;
}

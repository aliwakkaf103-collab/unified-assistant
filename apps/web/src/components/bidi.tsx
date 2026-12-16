import React from "react";

// W12: emails and phone numbers inside Arabic text keep left-to-right order.
// <bdi dir="ltr"> isolates them so punctuation does not jump to the wrong side.
const EMAIL_OR_PHONE = /[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}|\+\d[\d\s().-]{6,}\d|\b\d{3}[\s.-]\d{3}[\s.-]\d{4}\b/g;

export function wrapBidi(text: string, keyPrefix = "b"): React.ReactNode[] {
  const out: React.ReactNode[] = [];
  let cursor = 0;
  for (const m of text.matchAll(EMAIL_OR_PHONE)) {
    const start = m.index ?? 0;
    if (start > cursor) out.push(text.slice(cursor, start));
    out.push(<bdi key={`${keyPrefix}${start}`} dir="ltr">{m[0]}</bdi>);
    cursor = start + m[0].length;
  }
  if (cursor < text.length) out.push(text.slice(cursor));
  return out;
}

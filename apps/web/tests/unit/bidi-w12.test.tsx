import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { wrapBidi } from "../../src/components/bidi";

const src = (p: string) => readFileSync(resolve(__dirname, "../../src", p), "utf8");

describe("W12 mixed-direction text", () => {
  it("wraps emails and phone numbers in bdi dir=ltr", () => {
    const html = renderToStaticMarkup(<>{wrapBidi("راسل ali@example.com أو +963 11 123 4567 اليوم")}</>);
    expect(html).toContain('<bdi dir="ltr">ali@example.com</bdi>');
    expect(html).toContain('<bdi dir="ltr">+963 11 123 4567</bdi>');
    expect(html).toContain("راسل");
  });
  it("leaves plain Arabic text untouched", () => {
    expect(renderToStaticMarkup(<>{wrapBidi("مرحبا بك")}</>)).toBe("مرحبا بك");
  });
  it.each([
    ["admin/security/EmailLogPanel.tsx", '<bdi dir="ltr">{m.recipient}</bdi>'],
    ["attachments/MessageAttachments.tsx", '<bdi dir="auto">{name}</bdi>'],
    ["subscriber/SubscriberDocumentsList.tsx", '<td data-label={t("subDocsColType")} dir="ltr">{String(doc.mime_type'],
    ["admin/security/RulesEditorPanel.tsx", '<td data-label={t("ruleKey")} dir="ltr">{r.rule_key}</td>'],
    ["screens/ConversationsScreen.tsx", "wrapBidi("],
  ])("%s isolates its identifiers", (file, needle) => {
    expect(src(file)).toContain(needle);
  });
});

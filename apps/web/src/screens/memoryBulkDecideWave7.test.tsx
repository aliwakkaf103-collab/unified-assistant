import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { TRANSLATIONS } from "../i18n/translations";
import { MemoryBulkDecideBar } from "./MemoryBulkDecideBar";

const noop = () => undefined;

describe("MemoryBulkDecideBar (W27)", () => {
  it("renders one checkbox per pending candidate plus select-all and both actions", () => {
    const candidates = [
      { id: "11111111-1111-1111-1111-111111111111", subject: "likes tea", status: "candidate" },
      { id: "22222222-2222-2222-2222-222222222222", subject: "lives in Paris", status: "candidate" },
    ];
    const html = renderToStaticMarkup(<I18nProvider><MemoryBulkDecideBar candidates={candidates} onDone={noop} onError={noop} /></I18nProvider>);
    expect(html.match(/type="checkbox"/g)?.length).toBe(3);
    expect(html).toContain(TRANSLATIONS.ar.approvalBulkApprove);
    expect(html).toContain(TRANSLATIONS.ar.approvalBulkReject);
    expect(html).toContain("likes tea");
  });

  it("renders nothing when there are no pending candidates", () => {
    const html = renderToStaticMarkup(<I18nProvider><MemoryBulkDecideBar candidates={[]} onDone={noop} onError={noop} /></I18nProvider>);
    expect(html).toBe("");
  });
});

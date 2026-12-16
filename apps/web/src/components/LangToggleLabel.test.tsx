import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { LangToggleLabel, langToggleText } from "./LangToggleLabel";

describe("LangToggleLabel", () => {
  it("isolates the English label as LTR when the page is Arabic", () => {
    expect(renderToStaticMarkup(<LangToggleLabel current="ar" />)).toBe('<bdi dir="ltr">English (LTR)</bdi>');
  });
  it("isolates the Arabic label as RTL when the page is English", () => {
    expect(renderToStaticMarkup(<LangToggleLabel current="en" />)).toBe('<bdi dir="rtl">العربية (RTL)</bdi>');
  });
  it("keeps the label text unchanged", () => {
    expect(langToggleText("en")).toBe("English (LTR)");
    expect(langToggleText("ar")).toBe("العربية (RTL)");
  });
});

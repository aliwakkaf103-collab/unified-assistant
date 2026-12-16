import React from "react";
import { renderToString } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { TaskTreeView } from "./TaskTree";

const data = {
  children: [{ id: "c1", title: "Child", status: "running", budget_max_usd: 1, cost_usd: 0 }],
  rollup: { child_count: 1, child_cap: 5, slots_left: 4, budget_usd: 5, allocated_usd: 1, spent_usd: 0 },
};

describe("TaskTreeView child status", () => {
  it("uses the localized label when provided", () => {
    const html = renderToString(<TaskTreeView data={data} lang="ar" statusLabel={() => "قيد التشغيل"} />);
    expect(html).toContain("قيد التشغيل");
    expect(html).not.toContain("· running ·");
  });
  it("falls back to the raw status", () => {
    expect(renderToString(<TaskTreeView data={data} lang="en" />)).toContain("running");
  });
});

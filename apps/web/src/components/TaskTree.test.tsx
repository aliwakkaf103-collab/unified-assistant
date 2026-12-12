import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { ReviewBadge, TaskTreeView } from "./TaskTree";

const data = {
  children: [{ id: "c1", title: "Research", status: "completed", budget_max_usd: 0.5, cost_usd: 0.01 }],
  rollup: { child_count: 1, child_cap: 8, slots_left: 7, budget_usd: 5, allocated_usd: 0.5, spent_usd: 0.01 },
};

describe("TaskTreeView", () => {
  it("renders EN rollup and child row", () => {
    const html = renderToStaticMarkup(<TaskTreeView data={data} lang="en" />);
    expect(html).toContain("1/8");
    expect(html).toContain("Slots left: 7");
    expect(html).toContain('dir="auto">Research');
  });
  it("renders AR strings and the empty state", () => {
    expect(renderToStaticMarkup(<TaskTreeView data={data} lang="ar" />)).toContain("المهام الفرعية");
    expect(renderToStaticMarkup(<TaskTreeView data={{ ...data, children: [] }} lang="ar" />)).toContain("لا توجد مهام فرعية");
  });
  it("shows approve/reject only while pending_approval and cancel while children are live", () => {
    const gated = { ...data, parent: { id: "p", status: "pending_approval" }, children: [{ ...data.children[0], status: "pending" }] };
    const html = renderToStaticMarkup(<TaskTreeView data={gated} lang="en" onAction={() => {}} />);
    expect(html).toContain("Approve plan");
    expect(html).toContain("Reject plan");
    expect(html).toContain("Cancel plan");
    const done = renderToStaticMarkup(<TaskTreeView data={data} lang="en" onAction={() => {}} />);
    expect(done).not.toContain("Approve plan");
    expect(done).not.toContain("Cancel plan");
    expect(renderToStaticMarkup(<TaskTreeView data={gated} lang="en" />)).not.toContain("Approve plan");
  });
});

describe("TaskTreeView review", () => {
  const rv = { score: 42, verdict: "fail" as const, heuristic: true, final_state: "retry_queued" as const };
  it("shows Review on completed children and a score badge", () => {
    const html = renderToStaticMarkup(<TaskTreeView data={data} lang="en" onReview={() => {}} reviews={{ c1: rv }} />);
    expect(html).toContain("Review</button>");
    expect(html).toContain("42 · Retry queued · Heuristic");
  });
  it("hides Review for running children and after review_failed", () => {
    const running = { ...data, children: [{ ...data.children[0], status: "running" }] };
    expect(renderToStaticMarkup(<TaskTreeView data={running} lang="en" onReview={() => {}} />)).not.toContain("review-btn");
    const done = renderToStaticMarkup(<TaskTreeView data={data} lang="en" onReview={() => {}} reviews={{ c1: { ...rv, final_state: "review_failed" } }} />);
    expect(done).not.toContain("review-btn");
    expect(done).toContain("Review failed");
  });
  it("renders AR badge with western digits", () => {
    expect(renderToStaticMarkup(<ReviewBadge review={{ ...rv, score: 87, verdict: "pass", final_state: "passed", heuristic: false }} lang="ar" />)).toContain("87 · ناجح");
  });
});

// @vitest-environment jsdom
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { Pager, SortableTh, useTableControls } from "./tableControls";

type Row = { name: string; n: number };
const rows: Row[] = [
  { name: "ب", n: 2 },
  { name: "أ", n: 3 },
  { name: "c", n: 1 },
];

function setup(items: Row[] = rows, pageSize = 10) {
  return renderHook(
    ({ items }) =>
      useTableControls<Row>(items, {
        name: (r) => r.name,
        n: (r) => r.n,
      }, undefined, "asc", pageSize),
    { initialProps: { items } },
  );
}

describe("useTableControls", () => {
  it("keeps input order until a column is clicked, then sorts and toggles direction", () => {
    const { result } = setup();
    expect(result.current.pageItems.map((r) => r.n)).toEqual([2, 3, 1]);
    act(() => result.current.toggleSort("n"));
    expect(result.current.pageItems.map((r) => r.n)).toEqual([1, 2, 3]);
    expect(result.current.sortDir).toBe("asc");
    act(() => result.current.toggleSort("n"));
    expect(result.current.pageItems.map((r) => r.n)).toEqual([3, 2, 1]);
    expect(result.current.sortDir).toBe("desc");
  });

  it("paginates and hides the pager for a single page", () => {
    const many = Array.from({ length: 12 }, (_, i) => ({ name: `r${i}`, n: i }));
    const { result } = setup(many, 10);
    expect(result.current.pageCount).toBe(2);
    expect(result.current.pageItems).toHaveLength(10);
    act(() => result.current.setPage(1));
    expect(result.current.pageItems).toHaveLength(2);
    const single = renderToStaticMarkup(
      <I18nProvider>
        <Pager controls={setup(rows).result.current} />
      </I18nProvider>,
    );
    expect(single).toBe("");
  });

  it("renders the pager with Western digits and a sortable header button", () => {
    const many = Array.from({ length: 12 }, (_, i) => ({ name: `r${i}`, n: i }));
    const { result } = setup(many, 10);
    const pager = renderToStaticMarkup(
      <I18nProvider>
        <Pager controls={result.current} />
      </I18nProvider>,
    );
    expect(pager).toContain("صفحة 1 من 2"); // Arabic label, Western digits
    const th = renderToStaticMarkup(
      <table>
        <thead>
          <tr>
            <SortableTh label="Name" col="name" controls={result.current} />
          </tr>
        </thead>
      </table>,
    );
    expect(th).toContain('class="th-sort"');
    expect(th).toContain('aria-sort="none"');
    act(() => result.current.toggleSort("name"));
    const thActive = renderToStaticMarkup(
      <table>
        <thead>
          <tr>
            <SortableTh label="Name" col="name" controls={result.current} />
          </tr>
        </thead>
      </table>,
    );
    expect(thActive).toContain('aria-sort="ascending"');
  });
});

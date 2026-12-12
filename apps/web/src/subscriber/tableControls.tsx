import React, { useMemo, useState } from "react";
import { useI18n } from "../i18n/I18nContext";

/**
 * Wave 8: client-side sort + pagination for subscriber tables.
 * The hook keeps the incoming row order until a column header is clicked
 * (or a default sort key is given); the pager only renders when the sorted
 * rows span more than one page. RTL-safe: labels come from i18n, numbers
 * stay Western digits.
 */

export type SortDir = "asc" | "desc";

export interface TableControls<T> {
  sortKey: string | null;
  sortDir: SortDir;
  toggleSort: (key: string) => void;
  page: number;
  pageCount: number;
  setPage: (p: number) => void;
  pageItems: T[];
}

export function useTableControls<T>(
  items: T[],
  columns: Record<string, (item: T) => string | number>,
  defaultSortKey?: string,
  defaultSortDir: SortDir = "asc",
  pageSize = 10,
): TableControls<T> {
  const [sortKey, setSortKey] = useState<string | null>(defaultSortKey ?? null);
  const [sortDir, setSortDir] = useState<SortDir>(defaultSortDir);
  const [page, setPage] = useState(0);

  const sorted = useMemo(() => {
    if (!sortKey || !columns[sortKey]) return items;
    const acc = columns[sortKey];
    const dir = sortDir === "asc" ? 1 : -1;
    return [...items].sort((a, b) => {
      const av = acc(a);
      const bv = acc(b);
      if (typeof av === "number" && typeof bv === "number") return (av - bv) * dir;
      return String(av).localeCompare(String(bv)) * dir;
    });
    // columns is an inline literal per panel; items/sort state drive re-sort.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [items, sortKey, sortDir]);

  const pageCount = Math.max(1, Math.ceil(sorted.length / pageSize));
  const safePage = Math.min(page, pageCount - 1);
  const pageItems = useMemo(
    () => sorted.slice(safePage * pageSize, safePage * pageSize + pageSize),
    [sorted, safePage, pageSize],
  );

  const toggleSort = (key: string) => {
    if (key === sortKey) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir("asc");
    }
    setPage(0);
  };

  return { sortKey, sortDir, toggleSort, page: safePage, pageCount, setPage, pageItems };
}

export function SortableTh<T>(props: { label: string; col: string; controls: TableControls<T> }) {
  const { label, col, controls } = props;
  const active = controls.sortKey === col;
  const ariaSort = active ? (controls.sortDir === "asc" ? "ascending" : "descending") : "none";
  return (
    <th scope="col" aria-sort={ariaSort}>
      <button type="button" className="th-sort" onClick={() => controls.toggleSort(col)}>
        {label}
        {active ? (controls.sortDir === "asc" ? " ▲" : " ▼") : ""}
      </button>
    </th>
  );
}

export function Pager<T>(props: { controls: TableControls<T> }) {
  const { controls } = props;
  const { t } = useI18n();
  if (controls.pageCount <= 1) return null;
  return (
    <div className="table-pager">
      <button type="button" className="btn btn-secondary" disabled={controls.page === 0} onClick={() => controls.setPage(controls.page - 1)}>
        {t("tablePrev")}
      </button>
      <span className="pager-info">
        {t("tablePageOf").replace("{page}", String(controls.page + 1)).replace("{pages}", String(controls.pageCount))}
      </span>
      <button type="button" className="btn btn-secondary" disabled={controls.page >= controls.pageCount - 1} onClick={() => controls.setPage(controls.page + 1)}>
        {t("tableNext")}
      </button>
    </div>
  );
}

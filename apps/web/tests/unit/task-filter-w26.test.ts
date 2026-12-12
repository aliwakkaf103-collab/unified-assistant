import { describe, expect, it } from "vitest";
import { TASK_FILTER_ALL, filterTasksByStatus, presentStatuses, readTaskStatusFilter } from "../../src/screens/taskFilter";
import { TRANSLATIONS } from "../../src/i18n/translations";

const TASKS = [
  { id: "1", status: "running" },
  { id: "2", status: "completed" },
  { id: "3", status: "failed" },
  { id: "4", status: "completed" },
];

describe("W26 task status filter", () => {
  it("reads the filter from the URL, defaulting to all", () => {
    expect(readTaskStatusFilter("")).toBe(TASK_FILTER_ALL);
    expect(readTaskStatusFilter("?x=1")).toBe(TASK_FILTER_ALL);
    expect(readTaskStatusFilter("?task_status=failed")).toBe("failed");
    expect(readTaskStatusFilter("?x=1&task_status=completed")).toBe("completed");
    expect(readTaskStatusFilter("?task_status=")).toBe(TASK_FILTER_ALL);
  });
  it("filters by exact status and keeps all otherwise", () => {
    expect(filterTasksByStatus(TASKS, TASK_FILTER_ALL)).toHaveLength(4);
    expect(filterTasksByStatus(TASKS, "completed").map((t) => t.id)).toEqual(["2", "4"]);
    expect(filterTasksByStatus(TASKS, "failed")).toHaveLength(1);
    expect(filterTasksByStatus(TASKS, "queued")).toHaveLength(0);
  });
  it("lists distinct statuses in first-seen order", () => {
    expect(presentStatuses(TASKS)).toEqual(["running", "completed", "failed"]);
    expect(presentStatuses([])).toEqual([]);
  });
  it("filter strings exist in Arabic and English", () => {
    expect(TRANSLATIONS.ar.filterAllStatuses).toBeTruthy();
    expect(TRANSLATIONS.en.filterAllStatuses).toBeTruthy();
  });
});

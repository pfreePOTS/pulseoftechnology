// @vitest-environment node

import { describe, expect, it } from "vitest";

import { defaultSortDir, sortPositioningRows, type PositioningSortRow } from "./positioningSort";

const rows: PositioningSortRow[] = [
  {
    name: "AI Chip Leadership",
    domain: "AI",
    articles_primary_window: 5,
    articles_prior_window: 11,
    trend: "down",
    label: "Volume ↓",
    note: "b",
  },
  {
    name: "State-Sponsored Espionage",
    domain: "Security",
    articles_primary_window: 13,
    articles_prior_window: 9,
    trend: "up",
    label: "Volume ↑",
    note: "a",
  },
  {
    name: "AI in Aviation Operations",
    domain: "Other",
    articles_primary_window: 0,
    articles_prior_window: 3,
    trend: "flat",
    label: "Steady",
    note: "c",
  },
];

const names = (list: PositioningSortRow[]) => list.map((r) => r.name);

describe("positioningSort", () => {
  it("sorts counts largest to smallest by default", () => {
    expect(defaultSortDir("primary")).toBe("desc");
    expect(names(sortPositioningRows(rows, "primary", "desc"))).toEqual([
      "State-Sponsored Espionage",
      "AI Chip Leadership",
      "AI in Aviation Operations",
    ]);
    expect(names(sortPositioningRows(rows, "prior", "asc"))).toEqual([
      "AI in Aviation Operations",
      "State-Sponsored Espionage",
      "AI Chip Leadership",
    ]);
  });

  it("sorts text columns A to Z by default", () => {
    expect(defaultSortDir("name")).toBe("asc");
    expect(names(sortPositioningRows(rows, "name", "asc"))).toEqual([
      "AI Chip Leadership",
      "AI in Aviation Operations",
      "State-Sponsored Espionage",
    ]);
    expect(names(sortPositioningRows(rows, "domain", "desc"))[0]).toBe("State-Sponsored Espionage");
  });

  it("orders trend up, flat, down when descending", () => {
    expect(sortPositioningRows(rows, "trend", "desc").map((r) => r.trend)).toEqual([
      "up",
      "flat",
      "down",
    ]);
  });

  it("does not mutate the input", () => {
    const before = names(rows);
    sortPositioningRows(rows, "primary", "asc");
    expect(names(rows)).toEqual(before);
  });
});

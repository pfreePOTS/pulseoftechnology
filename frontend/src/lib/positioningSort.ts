export type PositioningSortColumn = "name" | "domain" | "primary" | "prior" | "trend" | "label" | "note";

export type SortDir = "asc" | "desc";

export type PositioningSortRow = {
  name: string;
  domain: string;
  articles_primary_window: number;
  articles_prior_window: number;
  trend: string;
  label: string;
  note: string;
};

const NUMERIC_COLUMNS = new Set<PositioningSortColumn>(["primary", "prior", "trend"]);

const TREND_RANK: Record<string, number> = { up: 2, flat: 1, down: 0 };

/** Numbers and trend open largest-first; text columns open A to Z. */
export function defaultSortDir(column: PositioningSortColumn): SortDir {
  return NUMERIC_COLUMNS.has(column) ? "desc" : "asc";
}

function sortValue(row: PositioningSortRow, column: PositioningSortColumn): number | string {
  switch (column) {
    case "primary":
      return row.articles_primary_window;
    case "prior":
      return row.articles_prior_window;
    case "trend":
      return TREND_RANK[row.trend] ?? 1;
    default:
      return (row[column] ?? "").toString();
  }
}

export function sortPositioningRows<T extends PositioningSortRow>(
  rows: T[],
  column: PositioningSortColumn,
  dir: SortDir,
): T[] {
  const sign = dir === "asc" ? 1 : -1;
  return [...rows].sort((a, b) => {
    const av = sortValue(a, column);
    const bv = sortValue(b, column);
    const delta =
      typeof av === "number" && typeof bv === "number"
        ? av - bv
        : String(av).localeCompare(String(bv), undefined, { sensitivity: "base", numeric: true });
    if (delta !== 0) return delta * sign;
    return a.name.localeCompare(b.name, undefined, { sensitivity: "base" });
  });
}

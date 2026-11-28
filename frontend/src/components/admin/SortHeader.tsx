"use client";

export type SortDir = "asc" | "desc";

export function SortHeader<C extends string>({
  label,
  column,
  sortColumn,
  sortDir,
  onSort,
  headerTitle,
  align = "left",
  className = "",
}: {
  label: string;
  column: C;
  sortColumn: C | null;
  sortDir: SortDir;
  onSort: (c: C) => void;
  /** Optional: longer hint for column meaning (shown on hover over header). */
  headerTitle?: string;
  align?: "left" | "right";
  className?: string;
}) {
  const active = sortColumn === column;
  return (
    <th
      className={`px-3 py-3 ${align === "right" ? "text-right" : ""} ${className}`.trim()}
      aria-sort={active ? (sortDir === "asc" ? "ascending" : "descending") : "none"}
    >
      <button
        type="button"
        title={headerTitle}
        onClick={(e) => {
          e.stopPropagation();
          onSort(column);
        }}
        className={`inline-flex items-center gap-1 font-semibold uppercase tracking-wide hover:text-gray-300 ${
          align === "right" ? "flex-row-reverse" : ""
        } ${active ? "text-indigo-300" : "text-gray-500"}`}
      >
        {label}
        <span className="text-[10px] tabular-nums" aria-hidden>
          {active ? (sortDir === "asc" ? "↑" : "↓") : "↕"}
        </span>
      </button>
    </th>
  );
}

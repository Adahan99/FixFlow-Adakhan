"use client";

import { flexRender, getCoreRowModel, useReactTable, type ColumnDef } from "@tanstack/react-table";
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export interface SortState {
  field: string;
  order: "asc" | "desc";
}

export type Column<T> = ColumnDef<T> & {
  /** Backend sort field; present = the header is a sort button. */
  sortKey?: string;
  /** Show this column's header as a label in the card layout (default true). */
  cardLabel?: boolean;
  className?: string;
};

/**
 * Server-driven table (pagination and sorting happen in SQL). Rows are 44px, the header is
 * sticky, a row click opens the detail view, and below `md` every row becomes a card (WEB-06).
 */
export function DataTable<T>({
  data,
  columns,
  total,
  page,
  pageSize,
  onPageChange,
  sort,
  onSortChange,
  onRowClick,
  rowLabel,
  getRowId,
  fetching,
}: {
  data: T[];
  columns: Column<T>[];
  total: number;
  page: number;
  pageSize: number;
  onPageChange: (page: number) => void;
  sort?: SortState;
  onSortChange?: (sort: SortState) => void;
  onRowClick?: (row: T) => void;
  rowLabel?: (row: T) => string;
  getRowId: (row: T) => string;
  fetching?: boolean;
}) {
  // eslint-disable-next-line react-hooks/incompatible-library
  const table = useReactTable({
    data,
    columns,
    getCoreRowModel: getCoreRowModel(),
    getRowId,
    manualPagination: true,
    manualSorting: true,
  });
  const from = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const to = Math.min(page * pageSize, total);
  const lastPage = Math.max(1, Math.ceil(total / pageSize));
  const colMeta = (id: string) => columns.find((c) => (c.id ?? ("accessorKey" in c ? String(c.accessorKey) : "")) === id);

  function toggleSort(key: string) {
    if (!onSortChange) return;
    onSortChange(sort?.field === key && sort.order === "desc" ? { field: key, order: "asc" } : { field: key, order: "desc" });
  }

  return (
    <div className={cn("transition-opacity", fetching && "opacity-70")} aria-busy={fetching}>
      {/* Wide layout */}
      <div className="hidden max-h-[70vh] overflow-auto md:block">
        <table className="w-full border-separate border-spacing-0 text-left text-sm">
          <thead>
            {table.getHeaderGroups().map((group) => (
              <tr key={group.id}>
                {group.headers.map((header) => {
                  const col = colMeta(header.column.id);
                  const key = col?.sortKey;
                  const active = key && sort?.field === key;
                  return (
                    <th
                      key={header.id}
                      scope="col"
                      aria-sort={active ? (sort?.order === "asc" ? "ascending" : "descending") : undefined}
                      className="sticky top-0 z-10 whitespace-nowrap border-b border-border bg-surface-muted px-3 py-2.5 text-xs font-medium uppercase tracking-wide text-muted"
                    >
                      {key ? (
                        <button
                          type="button"
                          onClick={() => toggleSort(key)}
                          className="inline-flex items-center gap-1 uppercase hover:text-foreground"
                        >
                          {flexRender(header.column.columnDef.header, header.getContext())}
                          {active &&
                            (sort?.order === "asc" ? (
                              <ArrowUp className="size-3" aria-hidden />
                            ) : (
                              <ArrowDown className="size-3" aria-hidden />
                            ))}
                        </button>
                      ) : (
                        flexRender(header.column.columnDef.header, header.getContext())
                      )}
                    </th>
                  );
                })}
              </tr>
            ))}
          </thead>
          <tbody>
            {table.getRowModel().rows.map((row) => (
              <tr
                key={row.id}
                tabIndex={onRowClick ? 0 : undefined}
                aria-label={rowLabel?.(row.original)}
                onClick={onRowClick ? () => onRowClick(row.original) : undefined}
                onKeyDown={
                  onRowClick
                    ? (e) => {
                        if (e.key === "Enter") onRowClick(row.original);
                      }
                    : undefined
                }
                className={cn("h-11 hover:bg-surface-muted", onRowClick && "cursor-pointer")}
              >
                {row.getVisibleCells().map((cell) => (
                  <td
                    key={cell.id}
                    className={cn(
                      "max-w-72 border-b border-border px-3 py-2 align-middle",
                      colMeta(cell.column.id)?.className,
                    )}
                  >
                    {flexRender(cell.column.columnDef.cell, cell.getContext())}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Narrow layout: cards */}
      <ul className="divide-y divide-border md:hidden">
        {table.getRowModel().rows.map((row) => (
          <li
            key={row.id}
            tabIndex={onRowClick ? 0 : undefined}
            onClick={onRowClick ? () => onRowClick(row.original) : undefined}
            onKeyDown={
              onRowClick
                ? (e) => {
                    if (e.key === "Enter") onRowClick(row.original);
                  }
                : undefined
            }
            className={cn("space-y-1.5 px-4 py-3", onRowClick && "cursor-pointer active:bg-surface-muted")}
          >
            {row.getVisibleCells().map((cell) => {
              const meta = colMeta(cell.column.id);
              const header = cell.column.columnDef.header;
              return (
                <div key={cell.id} className="flex items-start justify-between gap-3">
                  {meta?.cardLabel !== false && typeof header === "string" && (
                    <span className="shrink-0 pt-0.5 text-xs text-muted">{header}</span>
                  )}
                  <div className="min-w-0 text-right first:text-left first:font-medium">
                    {flexRender(cell.column.columnDef.cell, cell.getContext())}
                  </div>
                </div>
              );
            })}
          </li>
        ))}
      </ul>

      <nav
        aria-label="Pagination"
        className="flex flex-wrap items-center justify-between gap-2 border-t border-border px-4 py-3"
      >
        <p className="num text-xs text-muted" aria-live="polite">
          {total === 0 ? "No results" : `${from}–${to} of ${total}`}
        </p>
        <div className="flex items-center gap-1">
          <Button size="sm" onClick={() => onPageChange(page - 1)} disabled={page <= 1} aria-label="Previous page">
            <ChevronLeft className="size-4" aria-hidden />
          </Button>
          <span className="num px-2 text-xs text-muted">
            {page} / {lastPage}
          </span>
          <Button size="sm" onClick={() => onPageChange(page + 1)} disabled={page >= lastPage} aria-label="Next page">
            <ChevronRight className="size-4" aria-hidden />
          </Button>
        </div>
      </nav>
    </div>
  );
}

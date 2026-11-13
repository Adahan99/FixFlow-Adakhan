"use client";

import { Search, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/input";
import { useUrlParams } from "@/hooks/use-url-params";

export interface FilterDef {
  key: string;
  label: string;
  options: { value: string; label: string }[];
}

/** Search + selects whose state lives in the URL, with removable chips and "Clear all". */
export function FilterBar({
  filters,
  searchKey = "q",
  searchPlaceholder = "Search",
  showSearch = true,
}: {
  filters: FilterDef[];
  searchKey?: string;
  searchPlaceholder?: string;
  showSearch?: boolean;
}) {
  const { get, set, clear } = useUrlParams();
  const urlSearch = get(searchKey);
  // `draft` is what the user is typing; null means "show whatever the URL says" (e.g. after Clear all).
  const [draft, setDraft] = useState<string | null>(null);
  const text = draft ?? urlSearch;

  // Debounced so typing does not fire a request per keystroke.
  useEffect(() => {
    if (draft === null) return;
    const timer = setTimeout(() => {
      set({ [searchKey]: draft.trim() || null });
      setDraft(null);
    }, 350);
    return () => clearTimeout(timer);
  }, [draft, searchKey, set]);

  const active = filters
    .map((f) => ({ f, value: get(f.key) }))
    .filter((x) => x.value)
    .map(({ f, value }) => ({
      key: f.key,
      text: `${f.label}: ${f.options.find((o) => o.value === value)?.label ?? value}`,
    }));
  if (urlSearch) active.unshift({ key: searchKey, text: `Search: ${urlSearch}` });

  return (
    <div className="space-y-3" role="search">
      <div className="flex flex-wrap items-center gap-2">
        {showSearch && (
          <div className="relative min-w-52 flex-1 sm:max-w-xs">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 size-4 text-muted" aria-hidden />
            <Input
              aria-label={searchPlaceholder}
              placeholder={searchPlaceholder}
              value={text}
              onChange={(e) => setDraft(e.target.value)}
              className="pl-8"
            />
          </div>
        )}
        {filters.map((f) => (
          <div key={f.key} className="w-[calc(50%-4px)] sm:w-auto sm:min-w-36">
            <Select aria-label={f.label} value={get(f.key)} onChange={(e) => set({ [f.key]: e.target.value })}>
              <option value="">{f.label}: all</option>
              {f.options.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </Select>
          </div>
        ))}
      </div>
      {active.length > 0 && (
        <div className="flex flex-wrap items-center gap-2" aria-label="Active filters">
          {active.map((chip) => (
            <button
              key={chip.key}
              type="button"
              onClick={() => clear([chip.key])}
              className="inline-flex items-center gap-1 rounded-full border border-border-strong bg-surface px-2.5 py-1 text-xs hover:bg-surface-muted"
              aria-label={`Remove filter ${chip.text}`}
            >
              {chip.text}
              <X className="size-3" aria-hidden />
            </button>
          ))}
          <Button variant="link" size="sm" onClick={() => clear([searchKey, ...filters.map((f) => f.key)])}>
            Clear all
          </Button>
        </div>
      )}
    </div>
  );
}

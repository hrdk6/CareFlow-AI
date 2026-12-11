"use client";

import {
  ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight, Database, Download, ExternalLink, Search, Table2, X,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button, IconButton } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ErrorState, Skeleton } from "@/components/ui/feedback";
import { Input, Select } from "@/components/ui/form";
import { qs } from "@/lib/api";
import { cn } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { DatasetColumn, DatasetPage } from "@/lib/types";

const ROLE_TONE = { feature: "success", target: "violet", excluded: "neutral" } as const;
const ROLE_LABEL = { feature: "Feature", target: "Target", excluded: "Excluded" } as const;

function colSummaryText(col: DatasetColumn): string {
  const s = col.summary;
  if (!s) return col.unit || col.dtype;
  if (s.positive_rate !== undefined) return `${(s.positive_rate * 100).toFixed(1)}% positive`;
  if (s.min !== undefined && s.max !== undefined) return `${s.min} – ${s.max} (med ${s.median})`;
  if (s.categories) return Object.entries(s.categories).map(([k, v]) => `${k}: ${v.toLocaleString()}`).join(", ");
  if (s.unique !== undefined) return `${s.unique.toLocaleString()} unique`;
  return col.unit || col.dtype;
}

/** Shows the dataset citation, one-click button to inspect all 100,000 rows, and every feature column used. */
export function DatasetSummaryCard({
  dataset,
  catalog,
  onInspect,
}: {
  dataset: {
    id?: string; name: string; publisher?: string; license: string; source_url?: string;
    rows_used: number; sha256: string; total_columns?: number; feature_columns?: number;
  };
  catalog?: DatasetColumn[];
  onInspect: () => void;
}) {
  const [showExcluded, setShowExcluded] = useState(false);
  const features = useMemo(() => (catalog ?? []).filter((c) => c.role === "feature"), [catalog]);
  const target = useMemo(() => (catalog ?? []).find((c) => c.role === "target"), [catalog]);
  const excluded = useMemo(() => (catalog ?? []).filter((c) => c.role === "excluded"), [catalog]);
  const datasetId = dataset.id ?? "microsoft_hospital_los";

  const groups = useMemo(() => {
    const map = new Map<string, DatasetColumn[]>();
    for (const c of features) map.set(c.group, [...(map.get(c.group) ?? []), c]);
    return [...map.entries()];
  }, [features]);

  return (
    <Card
      title={
        <span className="flex items-center gap-2">
          <Database className="h-4 w-4 text-accent" aria-hidden />
          Training dataset & features used
        </span>
      }
      subtitle={`${dataset.name} · ${dataset.rows_used.toLocaleString()} inpatient encounters · ${features.length} clinical features used`}
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" onClick={onInspect}>
            <Table2 className="h-3.5 w-3.5" aria-hidden />
            View entire dataset ({dataset.rows_used.toLocaleString()} rows)
          </Button>
          <a href={`/api/ml/datasets/${datasetId}/download`} download={`${datasetId}.csv`}>
            <Button size="sm" variant="secondary">
              <Download className="h-3.5 w-3.5" aria-hidden /> Download CSV
            </Button>
          </a>
        </div>
      }
    >
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl border border-line bg-sunken/70 px-4 py-3 text-xs text-ink-2">
          <span><strong className="text-ink">Dataset:</strong> {dataset.name}</span>
          {dataset.publisher && <span><strong className="text-ink">Publisher:</strong> {dataset.publisher}</span>}
          <Badge tone="info">{dataset.license} License</Badge>
          <span><strong className="text-ink">Rows:</strong> {dataset.rows_used.toLocaleString()}</span>
          <span><strong className="text-ink">Columns:</strong> {dataset.total_columns ?? (catalog?.length ?? 28)} total ({features.length} features, 1 target, {excluded.length} excluded)</span>
          <span className="font-mono text-[11px] text-muted">sha256 {dataset.sha256.slice(0, 12)}…</span>
          {dataset.source_url && (
            <a
              href={dataset.source_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 font-medium text-accent hover:underline"
            >
              Source repository <ExternalLink className="h-3 w-3" aria-hidden />
            </a>
          )}
        </div>

        {groups.length > 0 && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-muted">
                All {features.length} clinical features used by the model
              </h3>
              {target && (
                <span className="text-xs text-muted">
                  Target column: <code className="rounded bg-ai-tint px-1.5 py-0.5 font-mono text-ai">{target.name}</code> ({target.unit})
                </span>
              )}
            </div>
            <div className="grid gap-3 lg:grid-cols-2">
              {groups.map(([group, cols]) => (
                <div key={group} className="rounded-xl border border-line bg-panel p-3">
                  <div className="mb-2 flex items-center justify-between">
                    <span className="text-xs font-semibold text-ink">{group}</span>
                    <span className="text-[11px] text-muted">{cols.length} {cols.length === 1 ? "feature" : "features"}</span>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs">
                      <thead>
                        <tr className="border-b border-line text-left text-[11px] text-muted">
                          <th className="pb-1 pr-2 font-medium">CSV column</th>
                          <th className="pb-1 pr-2 font-medium">Clinical feature</th>
                          <th className="pb-1 font-medium">CareFlow DB source</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-line/60">
                        {cols.map((c) => (
                          <tr key={c.name}>
                            <td className="py-1 pr-2 font-mono text-[11px] text-accent">{c.name}</td>
                            <td className="py-1 pr-2 text-ink">
                              {c.label}
                              {c.unit && <span className="ml-1 text-[11px] text-muted">({c.unit})</span>}
                            </td>
                            <td className="py-1 text-[11px] text-muted">{c.db_source}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {excluded.length > 0 && (
          <div className="rounded-xl border border-line bg-sunken/50 px-3.5 py-2.5 text-xs">
            <button
              type="button"
              onClick={() => setShowExcluded((v) => !v)}
              className="flex w-full items-center justify-between text-left font-medium text-ink-2 hover:text-ink"
            >
              <span>
                {excluded.length} columns explicitly excluded from training ({excluded.map((c) => c.name).join(", ")})
              </span>
              <span className="text-accent">{showExcluded ? "Hide" : "Why excluded?"}</span>
            </button>
            {showExcluded && (
              <ul className="mt-2 space-y-1.5 border-t border-line pt-2 text-muted">
                {excluded.map((c) => (
                  <li key={c.name} className="flex flex-wrap gap-x-2">
                    <code className="font-mono text-ink">{c.name}</code>
                    <span>({c.label}) — {c.reason}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
    </Card>
  );
}

/** Full-width modal allowing one-click inspection of all 100,000 rows, column roles, splits and CSV export. */
export function DatasetViewerModal({
  open,
  onClose,
  datasetId = "microsoft_hospital_los",
}: {
  open: boolean;
  onClose: () => void;
  datasetId?: string;
}) {
  const [limit, setLimit] = useState(50);
  const [offset, setOffset] = useState(0);
  const [split, setSplit] = useState("");
  const [target, setTarget] = useState("");
  const [search, setSearch] = useState("");
  const [colFilter, setColFilter] = useState<"all" | "features" | "features_target" | "excluded">("all");
  const [pageInput, setPageInput] = useState("1");

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = prev;
      window.removeEventListener("keydown", onKey);
    };
  }, [open, onClose]);

  const url = open
    ? `/ml/datasets/${datasetId}${qs({ limit, offset, split, target, search: search.trim() || undefined })}`
    : null;
  const { data, error, loading, reload } = useApi<DatasetPage>(url);

  const visibleColumns = useMemo(() => {
    const cols = data?.columns ?? [];
    if (colFilter === "features") return cols.filter((c) => c.role === "feature");
    if (colFilter === "features_target") return cols.filter((c) => c.role !== "excluded");
    if (colFilter === "excluded") return cols.filter((c) => c.role === "excluded");
    return cols;
  }, [data, colFilter]);

  const total = data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / limit));
  const currentPage = Math.floor(offset / limit) + 1;

  function goToPage(page: number) {
    const clamped = Math.max(1, Math.min(totalPages, page));
    setOffset((clamped - 1) * limit);
    setPageInput(String(clamped));
  }

  if (!open) return null;

  return (
    <div
      className="animate-fade-in fixed inset-0 z-50 flex items-center justify-center bg-[#0e2326]/55 p-3 sm:p-5"
      onMouseDown={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Full training dataset explorer"
        onMouseDown={(e) => e.stopPropagation()}
        className="animate-pop-in flex h-[92vh] w-full max-w-[96vw] flex-col overflow-hidden rounded-2xl border border-line bg-panel shadow-e3"
      >
        {/* Header */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line bg-panel px-5 py-3.5">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <Database className="h-4 w-4 text-accent" aria-hidden />
              <h2 className="text-[17px] font-semibold text-ink">
                {data?.dataset.name ?? "Microsoft Hospital Length of Stay (LengthOfStay.csv)"}
              </h2>
              {data && <Badge tone="info">{data.dataset.license} License</Badge>}
              {data && <Badge tone="success">{data.dataset.total_rows.toLocaleString()} rows × {data.dataset.total_columns} cols</Badge>}
            </div>
            {data && (
              <p className="mt-0.5 text-xs text-muted">
                {data.dataset.publisher} · Split: Train {data.dataset.split_counts.train.toLocaleString()} / Val{" "}
                {data.dataset.split_counts.validation.toLocaleString()} / Test {data.dataset.split_counts.test.toLocaleString()} ·{" "}
                <span className="font-mono">sha256 {data.dataset.sha256.slice(0, 12)}…</span> ·{" "}
                <a href={data.dataset.source_url} target="_blank" rel="noreferrer" className="text-accent hover:underline">
                  {data.dataset.source_url}
                </a>
              </p>
            )}
          </div>
          <div className="flex items-center gap-2">
            <a href={`/api/ml/datasets/${datasetId}/download`} download={`${datasetId}.csv`}>
              <Button size="sm" variant="secondary">
                <Download className="h-3.5 w-3.5" aria-hidden /> Download full CSV
              </Button>
            </a>
            <IconButton size="sm" label="Close dataset viewer" onClick={onClose}>
              <X className="h-4 w-4" />
            </IconButton>
          </div>
        </div>

        {/* Controls */}
        <div className="flex flex-wrap items-center gap-2 border-b border-line bg-sunken/70 px-5 py-2.5 text-xs">
          <div className="flex flex-wrap items-center gap-1 rounded-lg border border-line bg-panel p-0.5">
            {([
              ["all", `All columns (${data?.columns.length ?? 28})`],
              ["features", `Features used (${data?.dataset.feature_columns ?? 23})`],
              ["features_target", `Features + Target (${(data?.dataset.feature_columns ?? 23) + 1})`],
              ["excluded", `Excluded (${data?.dataset.excluded_columns ?? 4})`],
            ] as const).map(([id, label]) => (
              <button
                key={id}
                type="button"
                onClick={() => setColFilter(id)}
                className={cn(
                  "rounded-md px-2.5 py-1 text-xs font-medium transition-colors",
                  colFilter === id ? "bg-accent text-white" : "text-ink-2 hover:bg-sunken hover:text-ink",
                )}
              >
                {label}
              </button>
            ))}
          </div>

          <div className="relative min-w-[180px] flex-1 sm:max-w-xs">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted" aria-hidden />
            <Input
              aria-label="Search dataset rows"
              placeholder="Filter eid, date, F/M, facid..."
              value={search}
              onChange={(e) => { setSearch(e.target.value); setOffset(0); setPageInput("1"); }}
              className="h-8 pl-8 text-xs"
            />
          </div>

          <Select
            aria-label="Dataset split"
            className="h-8 w-36 text-xs"
            value={split}
            onChange={(e) => { setSplit(e.target.value); setOffset(0); setPageInput("1"); }}
            placeholder="All splits"
            options={[
              { value: "train", label: "Train (70%)" },
              { value: "validation", label: "Validation (15%)" },
              { value: "test", label: "Test (15%)" },
            ]}
          />

          <Select
            aria-label="Target class"
            className="h-8 w-44 text-xs"
            value={target}
            onChange={(e) => { setTarget(e.target.value); setOffset(0); setPageInput("1"); }}
            placeholder="All stay lengths"
            options={[
              { value: "prolonged", label: "Prolonged stay (≥ 5d)" },
              { value: "standard", label: "Standard stay (< 5d)" },
            ]}
          />

          <Select
            aria-label="Rows per page"
            className="h-8 w-28 text-xs"
            value={limit}
            onChange={(e) => { setLimit(Number(e.target.value)); setOffset(0); setPageInput("1"); }}
            options={[
              { value: 25, label: "25 / page" },
              { value: 50, label: "50 / page" },
              { value: 100, label: "100 / page" },
            ]}
          />
        </div>

        {/* Table body */}
        <div className="scroll-thin relative flex-1 overflow-auto">
          {error && <div className="p-5"><ErrorState error={error} onRetry={reload} /></div>}
          {loading && !data && <div className="p-5"><Skeleton lines={10} /></div>}
          {data && (
            <table className={cn("w-full border-collapse text-xs", loading && "opacity-60")}>
              <thead className="sticky top-0 z-10 bg-sunken shadow-[0_1px_0_var(--color-line)]">
                <tr>
                  <th className="whitespace-nowrap border-r border-line px-2.5 py-2 text-left font-medium text-muted">
                    Row / Split
                  </th>
                  {visibleColumns.map((col) => (
                    <th
                      key={col.name}
                      title={`${col.label}${col.unit ? ` (${col.unit})` : ""}\nSummary: ${colSummaryText(col)}\nCareFlow DB: ${col.db_source}${col.reason ? `\nNote: ${col.reason}` : ""}`}
                      className={cn(
                        "whitespace-nowrap border-r border-line px-2.5 py-2 text-left align-top",
                        col.role === "target" && "bg-ai-tint/70",
                        col.role === "excluded" && "bg-raised/60",
                      )}
                    >
                      <div className="flex items-center gap-1.5">
                        <span className="font-mono text-[11px] font-semibold text-ink">{col.name}</span>
                        <Badge tone={ROLE_TONE[col.role]} className="px-1.5 py-0 text-[10px]">
                          {ROLE_LABEL[col.role]}
                        </Badge>
                      </div>
                      <div className="mt-0.5 text-[10px] font-normal text-muted">{col.label}</div>
                      <div className="text-[10px] font-normal text-faint">{colSummaryText(col)}</div>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {data.rows.map((row, idx) => (
                  <tr key={`${row.eid ?? idx}-${offset + idx}`} className="hover:bg-sunken/60">
                    <td className="whitespace-nowrap border-r border-line px-2.5 py-1.5 tabular-nums">
                      <span className="mr-1.5 font-mono text-[11px] text-muted">#{(offset + idx + 1).toLocaleString()}</span>
                      <Badge tone={row._split === "test" ? "warning" : row._split === "validation" ? "info" : "neutral"} className="text-[10px]">
                        {row._split === "validation" ? "val" : row._split}
                      </Badge>
                    </td>
                    {visibleColumns.map((col) => {
                      const val = row[col.name];
                      return (
                        <td
                          key={col.name}
                          className={cn(
                            "whitespace-nowrap border-r border-line/60 px-2.5 py-1.5 tabular-nums",
                            col.role === "target" && "bg-ai-tint/30 font-semibold text-ink",
                            col.role === "excluded" && "text-muted",
                          )}
                        >
                          {col.name === "lengthofstay" ? (
                            <span className="inline-flex items-center gap-1.5">
                              <span>{String(val)} d</span>
                              <Badge tone={row._prolonged ? "danger" : "success"} className="text-[10px]">
                                {row._prolonged ? "prolonged" : "standard"}
                              </Badge>
                            </span>
                          ) : col.dtype === "binary" ? (
                            <span className={val === 1 ? "font-semibold text-accent" : "text-faint"}>{String(val)}</span>
                          ) : (
                            String(val ?? "—")
                          )}
                        </td>
                      );
                    })}
                  </tr>
                ))}
                {data.rows.length === 0 && (
                  <tr>
                    <td colSpan={visibleColumns.length + 1} className="px-6 py-10 text-center text-sm text-muted">
                      No dataset rows match the current filter.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          )}
        </div>

        {/* Pagination footer */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line bg-sunken px-5 py-2.5 text-xs text-muted">
          <div className="tabular-nums">
            Showing <strong className="text-ink">{total === 0 ? 0 : (offset + 1).toLocaleString()}</strong>–
            <strong className="text-ink">{Math.min(offset + limit, total).toLocaleString()}</strong> of{" "}
            <strong className="text-ink">{total.toLocaleString()}</strong> matching rows
          </div>
          <div className="flex items-center gap-1.5">
            <Button size="sm" variant="secondary" disabled={currentPage <= 1} onClick={() => goToPage(1)} aria-label="First page">
              <ChevronsLeft className="h-3.5 w-3.5" />
            </Button>
            <Button size="sm" variant="secondary" disabled={currentPage <= 1} onClick={() => goToPage(currentPage - 1)} aria-label="Previous page">
              <ChevronLeft className="h-3.5 w-3.5" />
            </Button>
            <form
              onSubmit={(e) => { e.preventDefault(); goToPage(Number(pageInput) || 1); }}
              className="flex items-center gap-1.5 px-1"
            >
              <span>Page</span>
              <input
                aria-label="Page number"
                type="number"
                min={1}
                max={totalPages}
                value={pageInput}
                onChange={(e) => setPageInput(e.target.value)}
                className="h-7 w-16 rounded border border-line-strong bg-panel px-2 text-center text-xs tabular-nums text-ink"
              />
              <span>of {totalPages.toLocaleString()}</span>
            </form>
            <Button size="sm" variant="secondary" disabled={currentPage >= totalPages} onClick={() => goToPage(currentPage + 1)} aria-label="Next page">
              <ChevronRight className="h-3.5 w-3.5" />
            </Button>
            <Button size="sm" variant="secondary" disabled={currentPage >= totalPages} onClick={() => goToPage(totalPages)} aria-label="Last page">
              <ChevronsRight className="h-3.5 w-3.5" />
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}

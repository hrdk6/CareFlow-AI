"use client";

import { Table2 } from "lucide-react";
import { useState } from "react";

import { BarList, ConfusionMatrix, LineChart } from "@/components/charts";
import { DatasetSummaryCard, DatasetViewerModal } from "@/components/ml/dataset-viewer";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, PageHeader, StatCard } from "@/components/ui/card";
import { ErrorState, Notice, Skeleton } from "@/components/ui/feedback";
import { Tabs } from "@/components/ui/tabs";
import { num, pct } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { ModelCard } from "@/lib/types";

type Metrics = Record<string, number | Record<string, number> | [number, number][] | { mean_predicted: number; observed_rate: number }[]>;

export default function AnalyticsPage() {
  const [tab, setTab] = useState<"prolonged" | "los" | "rag" | "similarity">("prolonged");
  const [datasetOpen, setDatasetOpen] = useState(false);
  const { data: cards, error, loading, reload } = useApi<ModelCard[]>("/ml/models");
  const prolonged = cards?.find((c) => c.model_name === "prolonged_stay" && c.is_active);
  const los = cards?.find((c) => c.model_name === "length_of_stay" && c.is_active);

  return (
    <>
      <PageHeader
        title="Model performance"
        subtitle="Held-out test evaluation for CareFlow's clinical prediction models, retrieval pipeline, and patient similarity. Every number is produced directly by the training and evaluation scripts."
        actions={
          <Button onClick={() => setDatasetOpen(true)}>
            <Table2 className="h-4 w-4" aria-hidden />
            View full dataset (100,000 rows)
          </Button>
        }
      />
      <Tabs
        active={tab}
        onChange={setTab}
        tabs={[
          { id: "prolonged", label: "Classification · Prolonged stay" },
          { id: "los", label: "Regression · Length of stay" },
          { id: "rag", label: "RAG evaluation" },
          { id: "similarity", label: "Patient similarity" },
        ]}
      />
      <div className="mt-4">
        {error && <ErrorState error={error} onRetry={reload} />}
        {loading && !cards && <Skeleton lines={8} />}
        {tab === "prolonged" && prolonged && <ProlongedStayCard card={prolonged} onInspect={() => setDatasetOpen(true)} />}
        {tab === "los" && los && <LosCard card={los} onInspect={() => setDatasetOpen(true)} />}
        {tab === "rag" && <RagEval />}
        {tab === "similarity" && <SimilarityEval />}
      </div>
      <DatasetViewerModal open={datasetOpen} onClose={() => setDatasetOpen(false)} />
    </>
  );
}

function ModelHeader({ card }: { card: ModelCard }) {
  const d = card.dataset as {
    name: string; publisher?: string; license: string; rows_used: number; sha256: string;
    rows_excluded: Record<string, number>;
  };
  const split = card.extra.split as { method: string; train: number; validation: number; test: number } | undefined;
  return (
    <Card>
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-sm font-semibold text-ink">{card.model_name}@{card.version}</span>
        <Badge tone="success">active</Badge>
        <Badge tone="info">{card.algorithm}</Badge>
        <Badge tone="violet">{card.task}</Badge>
        <span className="text-xs text-muted">trained {card.trained_at.slice(0, 10)}</span>
      </div>
      <p className="mt-2 text-sm text-ink-2">{card.intended_use}</p>
      <div className="mt-2 text-xs text-muted">
        Target: <span className="font-medium text-ink-2">{String(card.extra.target ?? "")}</span>
      </div>
      <div className="mt-1 text-xs text-muted">
        Dataset: {d.name} ({d.license}) · {d.rows_used.toLocaleString()} encounters used
        {split ? ` · Train ${split.train.toLocaleString()} / Val ${split.validation.toLocaleString()} / Test ${split.test.toLocaleString()}` : ""}
        {" "}· selection by {String(card.extra.selection_metric)}
      </div>
    </Card>
  );
}

function ProlongedStayCard({ card, onInspect }: { card: ModelCard; onInspect: () => void }) {
  const t = card.metrics.test as unknown as Metrics & { confusion_matrix: { tn: number; fp: number; fn: number; tp: number } };
  const base = card.metrics.baseline_validation as Record<string, number>;
  const cal = card.extra.calibration as Record<string, number>;
  const ablation = card.leakage_ablation as {
    clean_features_test: Record<string, number>;
    with_date_leakage_test: Record<string, number>;
    excluded_columns?: string[];
    note: string;
  };
  const d = card.dataset as {
    id?: string; name: string; publisher?: string; license: string; source_url?: string;
    rows_used: number; sha256: string; total_columns?: number; feature_columns?: number;
  };
  return (
    <div className="space-y-4">
      <ModelHeader card={card} />
      <div className="grid gap-3 sm:grid-cols-3 xl:grid-cols-6">
        <StatCard label="Accuracy (test)" value={pct(t.accuracy as number)} hint={`n = ${(t.n as number).toLocaleString()} test`} />
        <StatCard label="Precision (test)" value={pct(t.precision as number)} hint={`threshold ${num(t.threshold as number, 3)}`} />
        <StatCard label="Recall (test)" value={pct(t.recall as number)} hint="prolonged ≥ 5d" />
        <StatCard label="F1 Score" value={pct(t.f1 as number)} />
        <StatCard label="ROC-AUC (test)" value={num(t.roc_auc as number, 4)} hint="0.5 = chance" />
        <StatCard label="PR-AUC (test)" value={num(t.pr_auc as number, 4)} hint={`base ${num(t.prevalence as number, 3)} · Brier ${num(t.brier as number, 4)}`} />
      </div>
      <DatasetSummaryCard dataset={d} catalog={card.features.catalog} onInspect={onInspect} />
      <div className="grid gap-4 xl:grid-cols-3">
        <Card title="ROC curve (test)">
          <LineChart
            diagonal xDomain={[0, 1]} yDomain={[0, 1]} xLabel="False positive rate" yLabel="True positive rate"
            series={[{ name: "model", color: "var(--color-ok)", points: t.roc_curve as [number, number][] }]}
            xFormat={(v) => v.toFixed(1)} yFormat={(v) => v.toFixed(1)}
          />
        </Card>
        <Card title="Precision–recall (test)">
          <LineChart
            xDomain={[0, 1]} yDomain={[0, 1]} xLabel="Recall" yLabel="Precision"
            refLines={[{ y: t.prevalence as number, label: "prevalence", color: "var(--color-muted)" }]}
            series={[{ name: "model", color: "var(--color-ai)", points: t.pr_curve as [number, number][] }]}
          />
        </Card>
        <Card title="Calibration (test deciles)">
          <LineChart
            diagonal xDomain={[0, 1]} yDomain={[0, 1]} xLabel="Mean predicted" yLabel="Observed rate"
            series={[{
              name: "calibrated", color: "var(--color-warn)",
              points: (t.calibration as { mean_predicted: number; observed_rate: number }[]).map((b) => [b.mean_predicted, b.observed_rate]),
            }]}
            xFormat={(v) => v.toFixed(1)} yFormat={(v) => v.toFixed(1)}
          />
        </Card>
      </div>
      <div className="grid gap-4 xl:grid-cols-3">
        <Card title="Confusion matrix (test)">
          <ConfusionMatrix {...t.confusion_matrix} />
          <p className="mt-3 text-xs text-muted">
            Isotonic calibration fitted on validation (Brier {num(cal.test_brier_uncalibrated, 4)} → {num(cal.test_brier_calibrated, 4)}); threshold chosen on validation to maximise F1.
          </p>
        </Card>
        <Card title="Global feature importance" subtitle="mean |SHAP| on held-out test sample" className="xl:col-span-2">
          <BarList
            items={Object.entries(card.global_importance).slice(0, 12).map(([k, v]) => ({
              label: `${card.features.labels[k] ?? k} (${k})`, value: v,
            }))}
            format={(v) => v.toFixed(4)}
          />
        </Card>
      </div>
      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="Candidate models" subtitle="Selected on validation PR-AUC" bodyClassName="p-0">
          <CandidatesTable rows={card.candidates} kind="classification" />
        </Card>
        <Card title="Leakage prevention & ablation">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-line text-left text-xs text-muted">
                <th className="py-1.5">Feature set</th><th>Accuracy</th><th>Precision</th><th>ROC-AUC</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              <tr>
                <td className="py-1.5">Clean admission-time clinical (deployed)</td>
                <td className="tabular-nums">{pct(ablation.clean_features_test.accuracy)}</td>
                <td className="tabular-nums">{pct(ablation.clean_features_test.precision)}</td>
                <td className="tabular-nums">{num(ablation.clean_features_test.roc_auc, 4)}</td>
              </tr>
              <tr>
                <td className="py-1.5">With date leakage (discharged − vdate)</td>
                <td className="tabular-nums">{pct(ablation.with_date_leakage_test.accuracy)}</td>
                <td className="tabular-nums">{pct(ablation.with_date_leakage_test.precision)}</td>
                <td className="tabular-nums">{num(ablation.with_date_leakage_test.roc_auc, 4)}</td>
              </tr>
            </tbody>
          </table>
          <p className="mt-2 text-xs text-muted">{ablation.note}</p>
          <p className="mt-2 text-xs text-muted">
            Baseline (predict prevalence) validation: ROC-AUC {num(base.roc_auc, 3)}, PR-AUC {num(base.pr_auc, 3)}.
          </p>
        </Card>
      </div>
      <Limitations items={card.limitations} />
    </div>
  );
}

function LosCard({ card, onInspect }: { card: ModelCard; onInspect: () => void }) {
  const t = card.metrics.test as Record<string, number>;
  const b = card.metrics.baseline_test as Record<string, number>;
  const pi = card.extra.prediction_interval as Record<string, number>;
  const ab = card.leakage_ablation as {
    admission_time_features_test: Record<string, number>;
    with_date_leakage_test: Record<string, number>;
    extra_features: string[];
    note: string;
  };
  const d = card.dataset as {
    id?: string; name: string; publisher?: string; license: string; source_url?: string;
    rows_used: number; sha256: string; total_columns?: number; feature_columns?: number;
  };
  return (
    <div className="space-y-4">
      <ModelHeader card={card} />
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="R² Score (test)" value={num(t.r2, 4)} hint={`${(t.r2 * 100).toFixed(1)}% variance explained`} />
        <StatCard label="MAE (test)" value={`${num(t.mae, 3)} d`} hint={`median baseline ${num(b.mae, 2)} d`} />
        <StatCard label="RMSE (test)" value={`${num(t.rmse, 3)} d`} hint={`baseline ${num(b.rmse, 2)} d`} />
        <StatCard
          label="80% interval coverage"
          value={`${(pi.test_coverage * 100).toFixed(1)}%`}
          hint={`${num(pi.lower_residual, 2)} / +${num(pi.upper_residual, 2)} d`}
        />
      </div>
      <DatasetSummaryCard dataset={d} catalog={card.features.catalog} onInspect={onInspect} />
      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="Candidate models" subtitle="Selected on validation MAE" bodyClassName="p-0">
          <CandidatesTable rows={card.candidates} kind="regression" />
        </Card>
        <Card title="Leakage prevention & ablation">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-line text-left text-xs text-muted">
                <th className="py-1.5">Feature set</th><th>Test R²</th><th>Test MAE</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              <tr>
                <td className="py-1.5">Admission-time clinical (deployed)</td>
                <td className="tabular-nums">{num(ab.admission_time_features_test.r2, 4)}</td>
                <td className="tabular-nums">{num(ab.admission_time_features_test.mae, 3)} d</td>
              </tr>
              <tr>
                <td className="py-1.5">+ date leakage ({ab.extra_features.join(", ")})</td>
                <td className="tabular-nums">{num(ab.with_date_leakage_test.r2, 4)}</td>
                <td className="tabular-nums">{num(ab.with_date_leakage_test.mae, 3)} d</td>
              </tr>
            </tbody>
          </table>
          <p className="mt-2 text-xs text-muted">{ab.note}</p>
        </Card>
      </div>
      <Card title="Global feature importance (days)" subtitle="mean |SHAP| on held-out test sample">
        <BarList
          items={Object.entries(card.global_importance).slice(0, 12).map(([k, v]) => ({
            label: `${card.features.labels[k] ?? k} (${k})`, value: v,
          }))}
          format={(v) => v.toFixed(4)}
        />
      </Card>
      <Limitations items={card.limitations} />
    </div>
  );
}

function CandidatesTable({ rows, kind }: { rows: Record<string, unknown>[]; kind: "classification" | "regression" }) {
  if (kind === "classification") {
    return (
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="border-b border-line text-left text-[11px] font-medium text-muted">
              <th className="px-3 py-2">Candidate</th>
              <th className="px-2">Val Acc</th>
              <th className="px-2">Val Prec</th>
              <th className="px-2">Val PR-AUC</th>
              <th className="px-2">Test Acc</th>
              <th className="px-2">Test Prec</th>
              <th className="px-2">Test F1</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {rows.map((r) => {
              const v = r.validation as Record<string, number>, te = r.test as Record<string, number>;
              return (
                <tr key={String(r.candidate)}>
                  <td className="px-3 py-1.5 font-mono">{String(r.candidate)}</td>
                  <td className="px-2 tabular-nums">{pct(v.accuracy)}</td>
                  <td className="px-2 tabular-nums">{pct(v.precision)}</td>
                  <td className="px-2 tabular-nums">{num(v.pr_auc, 3)}</td>
                  <td className="px-2 tabular-nums">{pct(te.accuracy)}</td>
                  <td className="px-2 tabular-nums">{pct(te.precision)}</td>
                  <td className="px-2 tabular-nums">{pct(te.f1)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    );
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-xs">
        <thead>
          <tr className="border-b border-line text-left text-[11px] font-medium text-muted">
            <th className="px-3 py-2">Candidate</th>
            <th className="px-2">Val R²</th>
            <th className="px-2">Val MAE</th>
            <th className="px-2">Val RMSE</th>
            <th className="px-2">Test R²</th>
            <th className="px-2">Test MAE</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {rows.map((r) => {
            const v = r.validation as Record<string, number>, te = r.test as Record<string, number>;
            return (
              <tr key={String(r.candidate)}>
                <td className="px-3 py-1.5 font-mono">{String(r.candidate)}</td>
                <td className="px-2 tabular-nums">{num(v.r2, 4)}</td>
                <td className="px-2 tabular-nums">{num(v.mae, 3)}</td>
                <td className="px-2 tabular-nums">{num(v.rmse, 3)}</td>
                <td className="px-2 tabular-nums">{num(te.r2, 4)}</td>
                <td className="px-2 tabular-nums">{num(te.mae, 3)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function Limitations({ items }: { items: string[] }) {
  return <Card title="Limitations"><ul className="list-disc space-y-1 pl-5 text-sm text-ink-2">{items.map((l) => <li key={l}>{l}</li>)}</ul></Card>;
}

interface RagResult { status?: string; generated_at: string; k: number; questions: number; answerable: number; modes: Record<string, Record<string, number | null | Record<string, { n: number; "recall@5": number }>>> }

function RagEval() {
  const { data, error } = useApi<RagResult>("/ml/evaluation/rag");
  const { data: server } = useApi<{ reranker: string }>("/ai/status");
  if (error) return <ErrorState error={error} />;
  if (!data) return <Skeleton lines={6} />;
  if (data.status === "not_run") return <Notice tone="info">Run <code>python -m rag.evaluation.run_eval</code> to produce retrieval results.</Notice>;
  const metrics: [string, string][] = [["recall@1", "Recall@1"], ["recall@5", "Recall@5"], ["mrr", "MRR"], ["context_precision", "Context precision"],
    ["answer_correctness", "Answer correctness"], ["faithfulness", "Faithfulness"], ["citation_precision", "Citation precision"], ["abstention_accuracy", "Abstention"], ["latency_ms_p50", "p50 latency (ms)"]];
  const modes = Object.keys(data.modes);
  const cats = Object.keys(data.modes[modes[0]].by_category as object);
  return (
    <div className="space-y-4">
      {server?.reranker === "none" && (
        <Notice tone="info">
          This server runs without the reranker to fit a small hosting plan, so its document search matches the{" "}
          <b>hybrid</b> column below rather than <b>hybrid_rerank</b>.
        </Notice>
      )}
      <Card title="Vector vs keyword vs hybrid vs hybrid + reranking" subtitle={`${data.questions} benchmark questions (${data.answerable} answerable) · top-k ${data.k} · generated ${data.generated_at}`} bodyClassName="p-0">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="border-b border-line text-left text-xs font-medium text-muted"><th className="px-3 py-2">Metric</th>{modes.map((m) => <th key={m} className="px-3">{m}</th>)}</tr></thead>
            <tbody className="divide-y divide-line">
              {metrics.map(([k, label]) => {
                const values = modes.map((m) => data.modes[m][k] as number | null);
                const best = k === "latency_ms_p50" ? Math.min(...values.map((v) => v ?? Infinity)) : Math.max(...values.map((v) => v ?? -Infinity));
                return (
                  <tr key={k}><td className="px-3 py-1.5 text-ink-2">{label}</td>
                    {values.map((v, i) => <td key={modes[i]} className={`px-3 tabular-nums ${v === best ? "font-semibold text-accent" : ""}`}>{v === null ? "—" : k === "latency_ms_p50" ? v.toFixed(0) : v.toFixed(3)}</td>)}</tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>
      <Card title="Recall@5 by question category" bodyClassName="p-0">
        <table className="w-full text-sm">
          <thead><tr className="border-b border-line text-left text-xs font-medium text-muted"><th className="px-3 py-2">Category</th>{modes.map((m) => <th key={m} className="px-3">{m}</th>)}</tr></thead>
          <tbody className="divide-y divide-line">
            {cats.map((c) => <tr key={c}><td className="px-3 py-1.5">{c.replace("_", " ")} <span className="text-xs text-faint">n={(data.modes[modes[0]].by_category as Record<string, { n: number }>)[c].n}</span></td>
              {modes.map((m) => <td key={m} className="px-3 tabular-nums">{(data.modes[m].by_category as Record<string, { "recall@5": number }>)[c]["recall@5"].toFixed(2)}</td>)}</tr>)}
          </tbody>
        </table>
      </Card>
      <Notice tone="info">The benchmark is small and was written alongside the synthetic corpus, so absolute numbers are optimistic; the relative comparison between retrieval modes is the useful signal. Answer metrics use the same extractive generator for every mode.</Notice>
    </div>
  );
}

interface SimResult { status?: string; patients: number; k: number; generated_at: string; overall_readmission_rate: number; variants: Record<string, Record<string, number | null>>; note: string }

function SimilarityEval() {
  const { data, error } = useApi<SimResult>("/ml/evaluation/similarity");
  if (error) return <ErrorState error={error} />;
  if (!data) return <Skeleton lines={6} />;
  if (data.status === "not_run") return <Notice tone="info">Run <code>python -m ml.evaluation.evaluate_similarity</code> to produce results.</Notice>;
  return (
    <Card title="Similarity validation (proxy metrics)" subtitle={`${data.patients} synthetic patients · k=${data.k} · overall 30-day readmission rate ${(data.overall_readmission_rate * 100).toFixed(1)}%`} bodyClassName="p-0">
      <table className="w-full text-sm">
        <thead><tr className="border-b border-line text-left text-xs font-medium text-muted"><th className="px-3 py-2">Variant</th><th>Dept agreement@k</th><th>Diagnosis Jaccard</th><th>Neighbour readmit (readmitted)</th><th>(not readmitted)</th></tr></thead>
        <tbody className="divide-y divide-line">
          {Object.entries(data.variants).map(([name, v]) => (
            <tr key={name}><td className="px-3 py-1.5">{name}</td><td className="tabular-nums">{num(v.department_agreement, 3)}</td><td className="tabular-nums">{num(v.diagnosis_jaccard, 3)}</td>
              <td className="tabular-nums">{num(v.neighbour_readmission_rate_if_readmitted, 3)}</td><td className="tabular-nums">{num(v.neighbour_readmission_rate_if_not, 3)}</td></tr>
          ))}
        </tbody>
      </table>
      <p className="px-3 py-2 text-xs text-muted">{data.note}</p>
    </Card>
  );
}

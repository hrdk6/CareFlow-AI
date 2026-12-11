"""Render human-readable evaluation reports (Markdown) from a model's metadata.json.

Numbers are copied verbatim from the training run's metadata; nothing is hand-edited.
"""
import json
from pathlib import Path

REPORTS = Path(__file__).resolve().parent / "reports"


def _load(path: Path) -> dict:
    return json.loads(Path(path).read_text())


def write_prolonged_stay_report(metadata_path: Path) -> Path:
    m = _load(metadata_path)
    t = m["metrics"]["test"]
    cm = t["confusion_matrix"]
    d = m["dataset"]
    lines = [
        f"# Prolonged stay risk classifier report - v{m['version']}",
        "",
        f"*Generated from `{metadata_path.as_posix().split('ml/')[-1]}` at training time ({m['trained_at']}).*",
        "",
        f"- **Selected model:** `{m['algorithm']}` (selection: {m['selection_metric']})",
        f"- **Target:** {m['target']}",
        f"- **Dataset:** {d['name']} ({d['license']}, {d['source_url']}), rows used {d['rows_used']:,}"
        f" (excluded: {d['rows_excluded']})",
        f"- **SHA-256:** `{d['sha256']}`",
        f"- **Split:** {m['split']['method']} - train {m['split']['train']:,} / val {m['split']['validation']:,}"
        f" / test {m['split']['test']:,}",
        f"- **Test prevalence:** {t['prevalence']:.3f}",
        f"- **Features used ({len(m['features']['numeric']) + len(m['features']['categorical'])}):** "
        + ", ".join(m["features"]["numeric"] + m["features"]["categorical"]),
        "",
        "## Test-set metrics (held out, evaluated once)",
        "",
        "| Accuracy | Precision | Recall | F1 | ROC-AUC | PR-AUC | Brier | Threshold |",
        "|---|---|---|---|---|---|---|---|",
        f"| {t['accuracy']:.4f} | {t['precision']:.4f} | {t['recall']:.4f} | {t['f1']:.4f} | {t['roc_auc']:.4f}"
        f" | {t['pr_auc']:.4f} | {t['brier']:.4f} | {t['threshold']:.4f} |",
        "",
        "Confusion matrix at the threshold:",
        "",
        "| | Predicted standard (<5d) | Predicted prolonged (>=5d) |",
        "|---|---|---|",
        f"| **Actual standard (<5d)** | {cm['tn']:,} | {cm['fp']:,} |",
        f"| **Actual prolonged (>=5d)** | {cm['fn']:,} | {cm['tp']:,} |",
        "",
        f"Baseline (predict prevalence) validation PR-AUC: {m['metrics']['baseline_validation']['pr_auc']:.3f}"
        f", ROC-AUC: {m['metrics']['baseline_validation']['roc_auc']:.3f}",
        "",
        "## Candidate comparison (validation / test)",
        "",
        "| Candidate | Val Accuracy | Val Precision | Val PR-AUC | Test Accuracy | Test Precision | Test F1 | Test ROC-AUC | Fit (s) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for c in m["candidates"]:
        v, te = c["validation"], c["test"]
        lines.append(
            f"| {c['candidate']} | {v['accuracy']:.4f} | {v['precision']:.4f} | {v['pr_auc']:.4f}"
            f" | {te['accuracy']:.4f} | {te['precision']:.4f} | {te['f1']:.4f} | {te['roc_auc']:.4f} | {c['fit_seconds']} |"
        )
    cal = m["calibration"]
    ab = m["leakage_ablation"]
    lines += [
        "",
        "## Calibration",
        "",
        f"Isotonic calibration fitted on validation. Test Brier: {cal['test_brier_uncalibrated']:.4f} (raw)"
        f" -> {cal['test_brier_calibrated']:.4f} (calibrated).",
        "",
        "## Leakage ablation",
        "",
        "| Feature set | Test Accuracy | Test Precision | Test ROC-AUC | Test PR-AUC |",
        "|---|---|---|---|---|",
        f"| Clean admission-time clinical features (deployed) | {ab['clean_features_test']['accuracy']:.4f}"
        f" | {ab['clean_features_test']['precision']:.4f} | {ab['clean_features_test']['roc_auc']:.4f}"
        f" | {ab['clean_features_test']['pr_auc']:.4f} |",
        f"| With date-subtraction leakage (discharged − vdate) | {ab['with_date_leakage_test']['accuracy']:.4f}"
        f" | {ab['with_date_leakage_test']['precision']:.4f} | {ab['with_date_leakage_test']['roc_auc']:.4f}"
        f" | {ab['with_date_leakage_test']['pr_auc']:.4f} |",
        "",
        ab["note"],
        "",
        "## Global feature importance (mean |SHAP|, " + m["explanation_space"] + ")",
        "",
        "| Feature | Mean abs. attribution |",
        "|---|---|",
    ]
    for f, v in list(m["global_importance"].items())[:15]:
        lines.append(f"| {m['features']['labels'].get(f, f)} (`{f}`) | {v:.4f} |")
    lines += ["", "## Limitations", ""] + [f"- {x}" for x in m["limitations"]]
    REPORTS.mkdir(exist_ok=True)
    out = REPORTS / f"prolonged_stay_v{m['version']}.md"
    out.write_text("\n".join(lines) + "\n")
    return out


def write_los_report(metadata_path: Path) -> Path:
    m = _load(metadata_path)
    t, b = m["metrics"]["test"], m["metrics"]["baseline_test"]
    ab = m["leakage_ablation"]
    pi = m["prediction_interval"]
    d = m["dataset"]
    lines = [
        f"# Length-of-stay model report - v{m['version']}",
        "",
        f"*Generated from training metadata ({m['trained_at']}).*",
        "",
        f"- **Selected model:** `{m['algorithm']}` (selection: {m['selection_metric']})",
        f"- **Dataset:** {d['name']} ({d['license']}, {d['source_url']}), rows used {d['rows_used']:,}",
        f"- **SHA-256:** `{d['sha256']}`",
        f"- **Split:** {m['split']['method']} - train {m['split']['train']:,} / val {m['split']['validation']:,}"
        f" / test {m['split']['test']:,}",
        f"- **Features ({len(m['features']['numeric']) + len(m['features']['categorical'])} admission-time clinical):** "
        + ", ".join(m["features"]["numeric"] + m["features"]["categorical"]),
        "",
        "## Test-set metrics",
        "",
        "| Model | R2 | MAE (days) | RMSE (days) |",
        "|---|---|---|---|",
        f"| Selected ({m['algorithm']}) | {t['r2']:.4f} | {t['mae']:.4f} | {t['rmse']:.4f} |",
        f"| Baseline (median) | {b['r2']:.4f} | {b['mae']:.4f} | {b['rmse']:.4f} |",
        "",
        "## Candidates (validation / test)",
        "",
        "| Candidate | Val R2 | Val MAE | Val RMSE | Test R2 | Test MAE | Fit (s) |",
        "|---|---|---|---|---|---|---|",
    ]
    for c in m["candidates"]:
        v, te = c["validation"], c["test"]
        lines.append(
            f"| {c['candidate']} | {v['r2']:.4f} | {v['mae']:.4f} | {v['rmse']:.4f}"
            f" | {te['r2']:.4f} | {te['mae']:.4f} | {c['fit_seconds']} |"
        )
    lt, ll = ab["admission_time_features_test"], ab["with_date_leakage_test"]
    lines += [
        "",
        "## Prediction interval",
        "",
        f"80% empirical interval from validation residuals: prediction {pi['lower_residual']:+.3f} /"
        f" {pi['upper_residual']:+.3f} days; observed test coverage {pi['test_coverage']:.1%}.",
        "",
        "## Leakage ablation",
        "",
        "| Feature set | Test R2 | Test MAE |",
        "|---|---|---|",
        f"| Admission-time clinical features (deployed) | {lt['r2']:.4f} | {lt['mae']:.4f} |",
        f"| + date leakage ({', '.join(ab['extra_features'])}) | {ll['r2']:.4f} | {ll['mae']:.4f} |",
        "",
        ab["note"],
        "",
        "## Global feature importance",
        "",
        "| Feature | Mean abs. attribution (days) |",
        "|---|---|",
    ]
    for f, v in list(m["global_importance"].items())[:15]:
        lines.append(f"| {m['features']['labels'].get(f, f)} (`{f}`) | {v:.4f} |")
    lines += ["", "## Limitations", ""] + [f"- {x}" for x in m["limitations"]]
    REPORTS.mkdir(exist_ok=True)
    out = REPORTS / f"length_of_stay_v{m['version']}.md"
    out.write_text("\n".join(lines) + "\n")
    return out

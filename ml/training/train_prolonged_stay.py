"""Train and select the prolonged inpatient stay classifier (stay >= 5 days).

    uv run --project backend python -m ml.training.train_prolonged_stay [--version 1.0.0] [--force]

Dataset: Microsoft Hospital Length of Stay (LengthOfStay.csv, 100,000 inpatient encounters, MIT License)
Source:  https://github.com/microsoft/r-server-hospital-length-of-stay

Pipeline: load -> verify zero duplicates -> 23 admission-time clinical features (no IDs, dates, or facility codes)
-> stratified 70/15/15 split -> baseline + candidates (LR / RF / XGBoost x {unweighted, class-weighted})
-> select on VALIDATION PR-AUC -> isotonic calibration on validation -> F1-optimal threshold on validation
-> single evaluation on the untouched TEST split -> ablation -> artifact + model card + report.
"""
import argparse
import time

import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from xgboost import XGBClassifier

from app.ml.explain import global_importance
from app.ml.feature_contract import (
    DATASET_COLUMNS,
    DATASET_ID,
    DATASET_LICENSE,
    DATASET_NAME,
    DATASET_PUBLISHER,
    DATASET_URL,
    FEATURE_LABELS,
    PROLONGED_STAY_DAYS,
    PROLONGED_STAY_FEATURES,
)
from ml.evaluation.report import write_prolonged_stay_report
from ml.preprocessing.hospital_los import load_and_prepare, stratified_split
from ml.training.common import (
    SEED,
    best_f1_threshold,
    build_pipeline,
    classification_metrics,
    save_artifact,
)

MODEL_NAME = "prolonged_stay"


def candidates(pos_weight: float):
    xgb_params = dict(
        n_estimators=500, learning_rate=0.05, max_depth=6, subsample=0.8, colsample_bytree=0.8,
        min_child_weight=5, reg_lambda=1.0, tree_method="hist", n_jobs=-1, random_state=SEED,
    )
    rf_params = dict(n_estimators=250, min_samples_leaf=5, max_features="sqrt", n_jobs=-1, random_state=SEED)
    return [
        ("logistic_regression", "none", LogisticRegression(max_iter=2000)),
        ("logistic_regression", "class_weight", LogisticRegression(max_iter=2000, class_weight="balanced")),
        ("random_forest", "none", RandomForestClassifier(**rf_params)),
        ("random_forest", "class_weight", RandomForestClassifier(**rf_params, class_weight="balanced_subsample")),
        ("xgboost", "none", XGBClassifier(**xgb_params)),
        ("xgboost", "class_weight", XGBClassifier(**xgb_params, scale_pos_weight=pos_weight)),
    ]


def main(version: str, force: bool) -> None:
    data = load_and_prepare()
    fs = PROLONGED_STAY_FEATURES
    X = data.features[list(fs.all)]
    y = data.prolonged_stay.to_numpy()
    tr, va, te = stratified_split(y, seed=SEED)
    pos_weight = float((y[tr] == 0).sum() / (y[tr] == 1).sum())
    print(f"rows={len(X)} train={len(tr)} val={len(va)} test={len(te)} prevalence={y.mean():.4f}")

    # Baseline: predicts the training prevalence for everyone.
    base = build_pipeline(list(fs.numeric), list(fs.categorical), DummyClassifier(strategy="prior"))
    base.fit(X.iloc[tr], y[tr])
    baseline_val = classification_metrics(y[va], base.predict_proba(X.iloc[va])[:, 1], 0.5)

    results, fitted = [], {}
    for algo, imbalance, est in candidates(pos_weight):
        pipe = build_pipeline(list(fs.numeric), list(fs.categorical), est)
        t0 = time.perf_counter()
        pipe.fit(X.iloc[tr], y[tr])
        fit_s = time.perf_counter() - t0
        p_val = pipe.predict_proba(X.iloc[va])[:, 1]
        thr = best_f1_threshold(y[va], p_val)
        val = classification_metrics(y[va], p_val, thr)
        test = classification_metrics(y[te], pipe.predict_proba(X.iloc[te])[:, 1], thr)
        key = f"{algo}:{imbalance}"
        fitted[key] = pipe
        results.append({
            "candidate": key, "algorithm": algo, "imbalance": imbalance,
            "fit_seconds": round(fit_s, 1), "validation": val, "test": test,
        })
        print(
            f"{key:36s} val Acc={val['accuracy']:.4f} Prec={val['precision']:.4f} "
            f"PR-AUC={val['pr_auc']:.4f} ROC-AUC={val['roc_auc']:.4f} ({fit_s:.1f}s)"
        )

    best = max(results, key=lambda r: r["validation"]["pr_auc"])
    pipe = fitted[best["candidate"]]
    print(f"selected: {best['candidate']}")

    # Probability calibration (isotonic on validation) so predicted probabilities match observed rates.
    raw_val = pipe.predict_proba(X.iloc[va])[:, 1]
    calibrator = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0).fit(raw_val, y[va])
    cal_val = calibrator.predict(raw_val)
    threshold = best_f1_threshold(y[va], cal_val)
    raw_test = pipe.predict_proba(X.iloc[te])[:, 1]
    cal_test = calibrator.predict(raw_test)
    test_metrics = classification_metrics(y[te], cal_test, threshold, curves=True)
    test_uncalibrated_brier = classification_metrics(y[te], raw_test, 0.5)["brier"]

    base_rate = float(y[tr].mean())
    bands = {"moderate": round(base_rate, 4), "high": round(min(0.75, 1.75 * base_rate), 4)}

    background = None
    if best["algorithm"] == "logistic_regression":
        rng = np.random.default_rng(SEED)
        sample = X.iloc[rng.choice(tr, size=500, replace=False)]
        background = pipe.named_steps["preprocess"].transform(sample)
    sample_idx = np.random.default_rng(SEED).choice(te, size=min(3000, len(te)), replace=False)
    importance = global_importance(pipe, X.iloc[sample_idx], background)

    # Leakage ablation: compare clean admission-time features vs leaking discharge-date duration (discharged - vdate).
    X_leaky = X.copy()
    X_leaky["date_diff_days"] = data.date_diff_days
    leaky_est = candidates(pos_weight)[[f"{a}:{i}" for a, i, _ in candidates(pos_weight)].index(best["candidate"])][2]
    leaky_pipe = build_pipeline(list(fs.numeric) + ["date_diff_days"], list(fs.categorical), leaky_est)
    leaky_pipe.fit(X_leaky.iloc[tr], y[tr])
    p_leaky = leaky_pipe.predict_proba(X_leaky.iloc[te])[:, 1]
    leaky_metrics = classification_metrics(y[te], p_leaky, 0.5)
    ablation = {
        "clean_features_test": {k: test_metrics[k] for k in ("accuracy", "precision", "roc_auc", "pr_auc")},
        "with_date_leakage_test": {k: leaky_metrics[k] for k in ("accuracy", "precision", "roc_auc", "pr_auc")},
        "excluded_columns": ["eid", "vdate", "discharged", "facid"],
        "note": (
            "Admission and discharge dates (vdate, discharged) are excluded because discharged − vdate trivially "
            "determines stay duration (100% leakage). Facility ID (facid) and encounter ID (eid) are excluded "
            "so the model generalizes across hospitals."
        ),
    }

    metadata = {
        "task": "classification",
        "algorithm": best["candidate"],
        "target": f"prolonged inpatient stay (lengthofstay >= {PROLONGED_STAY_DAYS} days)",
        "dataset": {
            "id": DATASET_ID,
            "name": DATASET_NAME,
            "publisher": DATASET_PUBLISHER,
            "license": DATASET_LICENSE,
            "source_url": DATASET_URL,
            "sha256": data.dataset_sha256,
            "rows_raw": data.rows_raw,
            "rows_used": int(len(X)),
            "rows_excluded": data.rows_excluded,
            "total_columns": len(DATASET_COLUMNS),
            "feature_columns": len(fs.all),
        },
        "features": {
            "set": fs.name,
            "numeric": list(fs.numeric),
            "categorical": list(fs.categorical),
            "labels": {f: FEATURE_LABELS[f] for f in fs.all},
            "catalog": DATASET_COLUMNS,
        },
        "split": {
            "method": "stratified 70/15/15 (zero duplicate rows)",
            "train": int(len(tr)),
            "validation": int(len(va)),
            "test": int(len(te)),
            "seed": SEED,
        },
        "selection_metric": "validation PR-AUC",
        "threshold": {"value": round(threshold, 4), "method": "F1-optimal on calibrated validation scores"},
        "risk_bands": {**bands, "definition": "moderate >= training base rate, high >= 1.75x base rate"},
        "calibration": {
            "method": "isotonic (validation)",
            "test_brier_uncalibrated": test_uncalibrated_brier,
            "test_brier_calibrated": test_metrics["brier"],
        },
        "metrics": {"test": test_metrics, "baseline_validation": baseline_val},
        "candidates": results,
        "global_importance": importance,
        "leakage_ablation": ablation,
        "explanation_space": "log_odds" if best["algorithm"] != "random_forest" else "probability",
        "intended_use": (
            f"Decision support at admission to flag patients likely to require a prolonged inpatient stay "
            f"(>= {PROLONGED_STAY_DAYS} days) for early bed management and transitional-care planning. "
            "Not a diagnosis. Not validated for clinical use."
        ),
        "limitations": [
            "Trained on the public Microsoft Hospital Length of Stay benchmark (100,000 synthetic hospital encounters); "
            "local hospital validation is required before clinical deployment.",
            "Features not recorded in CareFlow (e.g., BMI, BUN) are median-imputed inside the pipeline.",
            "SHAP attributions explain how the model produced its score, not causal clinical effects.",
        ],
    }
    payload = {"pipeline": pipe, "calibrator": calibrator, "background": background, "feature_set": fs.name}
    target = save_artifact(MODEL_NAME, version, payload, metadata, force=force)
    write_prolonged_stay_report(target / "metadata.json")
    print(f"saved {target}")
    print({k: test_metrics[k] for k in ("accuracy", "precision", "recall", "f1", "roc_auc", "pr_auc", "brier")})


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="1.0.0")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    main(a.version, a.force)

"""Train and select the inpatient length-of-stay regressor (predicted at admission time).

    uv run --project backend python -m ml.training.train_los [--version 2.0.0] [--force]

Dataset: Microsoft Hospital Length of Stay (LengthOfStay.csv, 100,000 inpatient encounters, MIT License)
Source:  https://github.com/microsoft/r-server-hospital-length-of-stay

Only 23 hospital-agnostic admission-time clinical features are used (IDs, dates and facility codes are
excluded). An ablation compares clean clinical features against adding facility ID (site portability)
and against date-derived leakage (discharged - vdate).
"""
import argparse
import time

import numpy as np
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from xgboost import XGBRegressor

from app.ml.explain import global_importance
from app.ml.feature_contract import (
    DATASET_COLUMNS,
    DATASET_ID,
    DATASET_LICENSE,
    DATASET_NAME,
    DATASET_PUBLISHER,
    DATASET_URL,
    FEATURE_LABELS,
    LOS_FEATURES,
)
from ml.evaluation.report import write_los_report
from ml.preprocessing.hospital_los import load_and_prepare, stratified_split
from ml.training.common import SEED, build_pipeline, regression_metrics, save_artifact

MODEL_NAME = "length_of_stay"


def candidates():
    return [
        ("ridge", Ridge(alpha=1.0)),
        ("random_forest", RandomForestRegressor(
            n_estimators=250, min_samples_leaf=5, max_features=0.7, n_jobs=-1, random_state=SEED)),
        ("xgboost", XGBRegressor(
            n_estimators=600, learning_rate=0.05, max_depth=6, subsample=0.8, colsample_bytree=0.8,
            min_child_weight=5, reg_lambda=1.0, tree_method="hist", n_jobs=-1, random_state=SEED)),
    ]


def main(version: str, force: bool) -> None:
    data = load_and_prepare()
    fs = LOS_FEATURES
    X = data.features[list(fs.all)]
    y = data.length_of_stay.to_numpy()
    tr, va, te = stratified_split(data.prolonged_stay, seed=SEED)
    num, cat = list(fs.numeric), list(fs.categorical)

    baseline = build_pipeline(num, cat, DummyRegressor(strategy="median")).fit(X.iloc[tr], y[tr])
    baseline_val = regression_metrics(y[va], baseline.predict(X.iloc[va]))
    baseline_test = regression_metrics(y[te], baseline.predict(X.iloc[te]))

    results, fitted = [], {}
    for algo, est in candidates():
        pipe = build_pipeline(num, cat, est)
        t0 = time.perf_counter()
        pipe.fit(X.iloc[tr], y[tr])
        fit_s = time.perf_counter() - t0
        val = regression_metrics(y[va], pipe.predict(X.iloc[va]))
        test = regression_metrics(y[te], pipe.predict(X.iloc[te]))
        fitted[algo] = pipe
        results.append({"candidate": algo, "fit_seconds": round(fit_s, 1), "validation": val, "test": test})
        print(f"{algo:14s} val MAE={val['mae']:.3f} RMSE={val['rmse']:.3f} R2={val['r2']:.4f} "
              f"| test R2={test['r2']:.4f} ({fit_s:.1f}s)")

    best = min(results, key=lambda r: r["validation"]["mae"])
    pipe = fitted[best["candidate"]]
    print(f"selected: {best['candidate']}")

    # Empirical prediction interval from validation residuals (10th-90th percentile).
    residuals = y[va] - pipe.predict(X.iloc[va])
    interval = {
        "lower_residual": round(float(np.quantile(residuals, 0.10)), 3),
        "upper_residual": round(float(np.quantile(residuals, 0.90)), 3),
        "coverage_target": 0.8,
    }
    pred_test = pipe.predict(X.iloc[te])
    res_test = y[te] - pred_test
    interval["test_coverage"] = round(float(np.mean(
        (res_test >= interval["lower_residual"]) & (res_test <= interval["upper_residual"]))), 4)

    background = None
    if best["candidate"] == "ridge":
        background = pipe.named_steps["preprocess"].transform(X.iloc[tr[:500]])
    sample_idx = np.random.default_rng(SEED).choice(te, size=min(3000, len(te)), replace=False)
    importance = global_importance(pipe, X.iloc[sample_idx], background)

    # Leakage ablation: clean admission-time features vs adding date-derived stay duration (discharged - vdate).
    X_leaky = X.copy()
    X_leaky["date_diff_days"] = data.date_diff_days
    leaky_est = dict(candidates())[best["candidate"]]
    leaky = build_pipeline(num + ["date_diff_days"], cat, leaky_est).fit(X_leaky.iloc[tr], y[tr])
    ablation = {
        "admission_time_features_test": regression_metrics(y[te], pred_test),
        "with_date_leakage_test": regression_metrics(y[te], leaky.predict(X_leaky.iloc[te])),
        "extra_features": ["vdate", "discharged (discharged − vdate)"],
        "note": (
            "Admission and discharge dates (vdate, discharged) are strictly excluded because discharged − vdate "
            "equals lengthofstay (trivial target leakage). Facility ID (facid) and encounter ID (eid) are also "
            "excluded so predictions transfer across hospitals."
        ),
    }

    metadata = {
        "task": "regression",
        "algorithm": best["candidate"],
        "target": "inpatient length of stay in days (Microsoft 'lengthofstay', range 1-17)",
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
            "numeric": num,
            "categorical": cat,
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
        "selection_metric": "validation MAE",
        "prediction_interval": interval,
        "metrics": {
            "test": regression_metrics(y[te], pred_test),
            "baseline_test": baseline_test,
            "baseline_validation": baseline_val,
        },
        "candidates": results,
        "global_importance": importance,
        "leakage_ablation": ablation,
        "intended_use": (
            "Operational estimate of inpatient stay duration at admission for bed planning and discharge coordination. "
            "Decision support only; not a clinical judgement."
        ),
        "limitations": [
            "Trained on the public Microsoft Hospital Length of Stay benchmark (100,000 synthetic hospital encounters, stays 1-17 days).",
            "Features not captured in CareFlow (e.g., BMI, BUN) are median-imputed inside the pipeline.",
            "SHAP attributions describe the model's behaviour, not causal clinical effects.",
        ],
    }
    payload = {"pipeline": pipe, "background": background, "feature_set": fs.name}
    target = save_artifact(MODEL_NAME, version, payload, metadata, force=force)
    write_los_report(target / "metadata.json")
    print(f"saved {target}")
    print(metadata["metrics"]["test"], "baseline", baseline_test)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="2.0.0")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    main(a.version, a.force)

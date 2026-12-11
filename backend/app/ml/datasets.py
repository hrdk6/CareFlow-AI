"""Read-only inspector for the training datasets behind CareFlow's ML models.

Serves paginated slices, column roles (feature vs target vs excluded), summary statistics and full CSV
downloads so clinicians and reviewers can inspect the exact dataset and features used in training.
"""
import gzip
import hashlib
import threading
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

from app.core.config import REPO_DIR
from app.core.errors import NotFoundError
from app.ml.feature_contract import (
    DATASET_COLUMNS,
    DATASET_ID,
    DATASET_LICENSE,
    DATASET_NAME,
    DATASET_PUBLISHER,
    DATASET_URL,
    PROLONGED_STAY_DAYS,
)

SEED = 42


@dataclass
class LoadedDataset:
    id: str
    path: Path
    sha256: str
    df: pd.DataFrame
    splits: np.ndarray
    split_counts: dict[str, int]
    prolonged_count: int
    columns_meta: list[dict[str, Any]]


_LOCK = threading.Lock()
_CACHE: dict[str, LoadedDataset] = {}


def _resolve_path(dataset_id: str) -> Path:
    if dataset_id != DATASET_ID:
        raise NotFoundError(f"Unknown dataset '{dataset_id}'")
    raw = REPO_DIR / "ml" / "data" / "raw" / "LengthOfStay.csv"
    if raw.exists():
        return raw
    gz = REPO_DIR / "ml" / "data" / "datasets" / "microsoft_hospital_los.csv.gz"
    if gz.exists():
        return gz
    raise NotFoundError("Dataset file not found on disk (run: python -m ml.data.download)")


def _sha256_csv(path: Path) -> str:
    h = hashlib.sha256()
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _column_summary(df: pd.DataFrame, col: dict[str, str]) -> dict[str, Any]:
    name, dtype = col["name"], col["dtype"]
    s = df[name]
    if dtype == "binary":
        pos = int((s == 1).sum())
        return {"positive_count": pos, "positive_rate": round(pos / len(df), 4)}
    if dtype == "numeric":
        vals = s.replace("5+", 5).astype(float) if name == "rcount" else s.astype(float)
        return {
            "min": round(float(vals.min()), 2),
            "median": round(float(vals.median()), 2),
            "mean": round(float(vals.mean()), 2),
            "max": round(float(vals.max()), 2),
        }
    if dtype == "categorical":
        counts = {str(k): int(v) for k, v in s.value_counts().items()}
        return {"categories": counts}
    if dtype == "date":
        return {"unique": int(s.nunique())}
    return {"unique": int(s.nunique())}


def get_dataset(dataset_id: str) -> LoadedDataset:
    if dataset_id in _CACHE:
        return _CACHE[dataset_id]
    with _LOCK:
        if dataset_id in _CACHE:
            return _CACHE[dataset_id]
        path = _resolve_path(dataset_id)
        df = pd.read_csv(path)
        y = (df["lengthofstay"].astype(float) >= PROLONGED_STAY_DAYS).astype(int).to_numpy()
        idx = np.arange(len(df))
        tr, tmp = train_test_split(idx, test_size=0.30, random_state=SEED, stratify=y)
        va, te = train_test_split(tmp, test_size=0.50, random_state=SEED, stratify=y[tmp])
        splits = np.empty(len(df), dtype=object)
        splits[tr] = "train"
        splits[va] = "validation"
        splits[te] = "test"
        cols = [{**c, "summary": _column_summary(df, c)} for c in DATASET_COLUMNS]
        loaded = LoadedDataset(
            id=dataset_id,
            path=path,
            sha256=_sha256_csv(path),
            df=df,
            splits=splits,
            split_counts={"train": int(len(tr)), "validation": int(len(va)), "test": int(len(te))},
            prolonged_count=int(y.sum()),
            columns_meta=cols,
        )
        _CACHE[dataset_id] = loaded
        return loaded


def query_dataset(
    dataset_id: str,
    *,
    limit: int = 50,
    offset: int = 0,
    search: str | None = None,
    split: str | None = None,
    target: str | None = None,
) -> dict[str, Any]:
    ds = get_dataset(dataset_id)
    df = ds.df
    mask = np.ones(len(df), dtype=bool)
    if split in ("train", "validation", "test"):
        mask &= ds.splits == split
    if target == "prolonged":
        mask &= df["lengthofstay"].to_numpy() >= PROLONGED_STAY_DAYS
    elif target == "standard":
        mask &= df["lengthofstay"].to_numpy() < PROLONGED_STAY_DAYS
    if search and search.strip():
        q = search.strip().lower()
        if q.isdigit():
            mask &= (
                df["eid"].astype(str).str.contains(q, regex=False).to_numpy()
                | (df["lengthofstay"].astype(str) == q).to_numpy()
                | df["rcount"].astype(str).str.lower().str.contains(q, regex=False).to_numpy()
            )
        else:
            mask &= (
                df["gender"].astype(str).str.lower().eq(q).to_numpy()
                | df["facid"].astype(str).str.lower().eq(q).to_numpy()
                | df["vdate"].astype(str).str.lower().str.contains(q, regex=False).to_numpy()
                | df["discharged"].astype(str).str.lower().str.contains(q, regex=False).to_numpy()
                | df["rcount"].astype(str).str.lower().str.contains(q, regex=False).to_numpy()
            )

    matching = np.flatnonzero(mask)
    total = int(len(matching))
    page_idx = matching[offset:offset + limit]
    slice_df = df.iloc[page_idx]
    rows: list[dict[str, Any]] = []
    for pos, rec in zip(page_idx, slice_df.to_dict(orient="records"), strict=True):
        clean_rec = {k: (round(v, 2) if isinstance(v, float) else v) for k, v in rec.items()}
        clean_rec["_split"] = str(ds.splits[pos])
        clean_rec["_prolonged"] = bool(rec["lengthofstay"] >= PROLONGED_STAY_DAYS)
        rows.append(clean_rec)

    return {
        "dataset": {
            "id": ds.id,
            "name": DATASET_NAME,
            "publisher": DATASET_PUBLISHER,
            "license": DATASET_LICENSE,
            "source_url": DATASET_URL,
            "sha256": ds.sha256,
            "total_rows": int(len(df)),
            "total_columns": len(ds.columns_meta),
            "feature_columns": sum(1 for c in ds.columns_meta if c["role"] == "feature"),
            "excluded_columns": sum(1 for c in ds.columns_meta if c["role"] == "excluded"),
            "prolonged_threshold_days": PROLONGED_STAY_DAYS,
            "prolonged_count": ds.prolonged_count,
            "prolonged_rate": round(ds.prolonged_count / len(df), 4),
            "split_counts": ds.split_counts,
        },
        "columns": ds.columns_meta,
        "total": total,
        "limit": limit,
        "offset": offset,
        "rows": rows,
    }


def iter_csv_bytes(dataset_id: str) -> Iterator[bytes]:
    """Stream the full raw CSV file without holding duplicate copies in memory."""
    path = _resolve_path(dataset_id)
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rb") as f:
        while chunk := f.read(65536):
            yield chunk

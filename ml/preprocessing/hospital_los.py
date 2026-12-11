"""Clean the Microsoft Hospital Length of Stay dataset into the CareFlow feature contract.

Dataset: Microsoft Machine Learning Server — Hospital Length of Stay (LengthOfStay.csv)
Source:  https://github.com/microsoft/r-server-hospital-length-of-stay
License: MIT. 100,000 de-identified inpatient hospital encounters across 28 columns.
"""
import gzip
import hashlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

from app.ml.feature_contract import CLINICAL_STAY_FEATURES, PROLONGED_STAY_DAYS

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
RAW_CSV = DATA_DIR / "raw" / "LengthOfStay.csv"
PACKAGED_GZ = DATA_DIR / "datasets" / "microsoft_hospital_los.csv.gz"


@dataclass
class PreparedStayData:
    raw: pd.DataFrame
    features: pd.DataFrame
    prolonged_stay: pd.Series      # binary: lengthofstay >= 5 days
    length_of_stay: pd.Series      # continuous: lengthofstay in days (1-17)
    facid: pd.Series               # kept separately for site-portability ablation only
    date_diff_days: pd.Series      # discharged - vdate, kept for leakage ablation only
    dataset_sha256: str
    rows_raw: int
    rows_excluded: dict[str, int]


def _sha256_csv(path: Path) -> str:
    h = hashlib.sha256()
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def resolve_dataset_path() -> Path:
    if RAW_CSV.exists():
        return RAW_CSV
    if PACKAGED_GZ.exists():
        return PACKAGED_GZ
    raise FileNotFoundError(f"Neither {RAW_CSV} nor {PACKAGED_GZ} found - run: python -m ml.data.download")


def load_and_prepare(path: Path | None = None) -> PreparedStayData:
    src = path or resolve_dataset_path()
    df = pd.read_csv(src)
    rows_raw = len(df)
    excluded: dict[str, int] = {}

    mask_gender = df["gender"].isin(["F", "M"])
    excluded["invalid_gender"] = int((~mask_gender).sum())
    df = df[mask_gender].copy()

    dup_mask = df.duplicated(subset=[c for c in df.columns if c != "eid"])
    excluded["duplicate_rows"] = int(dup_mask.sum())
    if dup_mask.any():
        df = df[~dup_mask].copy()
    df = df.reset_index(drop=True)

    feats = pd.DataFrame(index=df.index)
    feats["rcount"] = df["rcount"].replace("5+", 5).astype(float)
    feats["gender"] = df["gender"].astype(str)
    for col in CLINICAL_STAY_FEATURES.numeric:
        if col == "rcount":
            continue
        feats[col] = df[col].astype(float)
    feats = feats[list(CLINICAL_STAY_FEATURES.all)]

    los = df["lengthofstay"].astype(float).reset_index(drop=True)
    prolonged = (los >= PROLONGED_STAY_DAYS).astype(int).reset_index(drop=True)
    vdate = pd.to_datetime(df["vdate"], format="%m/%d/%Y")
    discharged = pd.to_datetime(df["discharged"], format="%m/%d/%Y")
    date_diff = (discharged - vdate).dt.days.astype(float).reset_index(drop=True)

    return PreparedStayData(
        raw=df,
        features=feats,
        prolonged_stay=prolonged,
        length_of_stay=los,
        facid=df["facid"].astype(str).reset_index(drop=True),
        date_diff_days=date_diff,
        dataset_sha256=_sha256_csv(src),
        rows_raw=rows_raw,
        rows_excluded=excluded,
    )


def stratified_split(y: pd.Series | np.ndarray, seed: int = 42, val: float = 0.15, test: float = 0.15):
    """Deterministic 70/15/15 stratified train/validation/test split indices."""
    y_arr = np.asarray(y)
    idx = np.arange(len(y_arr))
    tr, tmp = train_test_split(idx, test_size=val + test, random_state=seed, stratify=y_arr)
    va, te = train_test_split(tmp, test_size=test / (val + test), random_state=seed, stratify=y_arr[tmp])
    return np.sort(tr), np.sort(va), np.sort(te)

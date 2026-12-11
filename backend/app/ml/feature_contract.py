"""Feature contract shared by offline training (Microsoft Hospital LOS) and online inference (hospital DB).

Both sides must produce exactly these 23 clinical admission-time columns with these vocabularies and
plausible ranges. The serialized sklearn pipeline embeds preprocessing, so this contract is the single
coupling point between training and serving.

Dataset: Microsoft Hospital Length of Stay (LengthOfStay.csv, 100,000 inpatient encounters, MIT License)
Source:  https://github.com/microsoft/r-server-hospital-length-of-stay
"""
from dataclasses import dataclass

from app.core.errors import ValidationFailedError

DATASET_ID = "microsoft_hospital_los"
DATASET_NAME = "Microsoft Hospital Length of Stay (LengthOfStay.csv)"
DATASET_PUBLISHER = "Microsoft Machine Learning Server (open-source benchmark)"
DATASET_LICENSE = "MIT"
DATASET_URL = "https://github.com/microsoft/r-server-hospital-length-of-stay"
DATASET_RAW_URL = "https://raw.githubusercontent.com/microsoft/r-server-hospital-length-of-stay/master/Data/LengthOfStay.csv"
PROLONGED_STAY_DAYS = 5  # classification target: inpatient stay >= 5 days

CATEGORY_VALUES: dict[str, tuple[str, ...]] = {
    "gender": ("F", "M"),
}

# Plausible ranges (inclusive). Values outside are rejected rather than silently clipped.
NUMERIC_RANGES: dict[str, tuple[float, float]] = {
    "rcount": (0, 5),
    "dialysisrenalendstage": (0, 1),
    "asthma": (0, 1),
    "irondef": (0, 1),
    "pneum": (0, 1),
    "substancedependence": (0, 1),
    "psychologicaldisordermajor": (0, 1),
    "depress": (0, 1),
    "psychother": (0, 1),
    "fibrosisandother": (0, 1),
    "malnutrition": (0, 1),
    "hemo": (0, 1),
    "hematocrit": (0, 40),
    "neutrophils": (0, 300),
    "sodium": (100, 180),
    "glucose": (-5, 1000),
    "bloodureanitro": (0, 750),
    "creatinine": (0, 25),
    "bmi": (10, 80),
    "pulse": (20, 220),
    "respiration": (0, 40),
    "secondarydiagnosisnonicd9": (0, 20),
}

FEATURE_LABELS: dict[str, str] = {
    "rcount": "Prior readmissions (180 days)",
    "gender": "Sex",
    "dialysisrenalendstage": "End-stage / advanced renal disease",
    "asthma": "Asthma",
    "irondef": "Iron deficiency / anemia",
    "pneum": "Pneumonia",
    "substancedependence": "Substance dependence",
    "psychologicaldisordermajor": "Major psychological disorder",
    "depress": "Depression",
    "psychother": "Other psychiatric disorder",
    "fibrosisandother": "Pulmonary / organ fibrosis",
    "malnutrition": "Malnutrition / dehydration risk",
    "hemo": "Hematologic disorder",
    "hematocrit": "Hemoglobin / hematocrit index (g/dL)",
    "neutrophils": "Neutrophils / WBC count (10^9/L)",
    "sodium": "Serum sodium (mmol/L)",
    "glucose": "Serum glucose (mg/dL)",
    "bloodureanitro": "Blood urea nitrogen (mg/dL)",
    "creatinine": "Serum creatinine (mg/dL)",
    "bmi": "Body mass index (kg/m²)",
    "pulse": "Heart rate / pulse (bpm)",
    "respiration": "Respiration index",
    "secondarydiagnosisnonicd9": "Secondary diagnosis count",
}

BINARY_FLAGS: tuple[str, ...] = (
    "dialysisrenalendstage", "asthma", "irondef", "pneum", "substancedependence",
    "psychologicaldisordermajor", "depress", "psychother", "fibrosisandother",
    "malnutrition", "hemo",
)

# Complete column catalog for all 28 columns of LengthOfStay.csv (used in model cards & Dataset Explorer).
DATASET_COLUMNS: list[dict[str, str]] = [
    {"name": "eid", "label": "Encounter ID", "role": "excluded", "dtype": "identifier", "unit": "",
     "group": "Excluded", "db_source": "Admission.id",
     "reason": "Row identifier — carries no clinical signal and must never be fed to a model."},
    {"name": "vdate", "label": "Admission date", "role": "excluded", "dtype": "date", "unit": "",
     "group": "Excluded", "db_source": "Admission.admitted_at",
     "reason": "Excluded with discharge date to prevent date-subtraction target leakage."},
    {"name": "rcount", "label": "Prior readmissions (180 days)", "role": "feature", "dtype": "numeric",
     "unit": "0–5+", "group": "Utilization", "db_source": "Admissions in prior 180 days (capped at 5)"},
    {"name": "gender", "label": "Sex", "role": "feature", "dtype": "categorical", "unit": "F / M",
     "group": "Demographics", "db_source": "Patient.sex"},
    {"name": "dialysisrenalendstage", "label": "End-stage / advanced renal disease", "role": "feature",
     "dtype": "binary", "unit": "0 / 1", "group": "Comorbidities", "db_source": "Diagnosis N18.* with low eGFR"},
    {"name": "asthma", "label": "Asthma", "role": "feature", "dtype": "binary", "unit": "0 / 1",
     "group": "Comorbidities", "db_source": "Diagnosis J45.*"},
    {"name": "irondef", "label": "Iron deficiency / anemia", "role": "feature", "dtype": "binary",
     "unit": "0 / 1", "group": "Comorbidities", "db_source": "Diagnosis D50.* or low HGB (< 11.5 g/dL)"},
    {"name": "pneum", "label": "Pneumonia", "role": "feature", "dtype": "binary", "unit": "0 / 1",
     "group": "Comorbidities", "db_source": "Diagnosis J18.*"},
    {"name": "substancedependence", "label": "Substance dependence", "role": "feature", "dtype": "binary",
     "unit": "0 / 1", "group": "Comorbidities", "db_source": "Diagnosis F10–F19"},
    {"name": "psychologicaldisordermajor", "label": "Major psychological disorder", "role": "feature",
     "dtype": "binary", "unit": "0 / 1", "group": "Comorbidities", "db_source": "Diagnosis F20–F31 / F33"},
    {"name": "depress", "label": "Depression", "role": "feature", "dtype": "binary", "unit": "0 / 1",
     "group": "Comorbidities", "db_source": "Diagnosis F32.*"},
    {"name": "psychother", "label": "Other psychiatric disorder", "role": "feature", "dtype": "binary",
     "unit": "0 / 1", "group": "Comorbidities", "db_source": "Other F* psychiatric diagnosis"},
    {"name": "fibrosisandother", "label": "Pulmonary / organ fibrosis", "role": "feature", "dtype": "binary",
     "unit": "0 / 1", "group": "Comorbidities", "db_source": "Diagnosis J44.* / J84.*"},
    {"name": "malnutrition", "label": "Malnutrition / dehydration risk", "role": "feature", "dtype": "binary",
     "unit": "0 / 1", "group": "Comorbidities", "db_source": "Diagnosis E40–E46 / E86.0"},
    {"name": "hemo", "label": "Hematologic disorder", "role": "feature", "dtype": "binary", "unit": "0 / 1",
     "group": "Comorbidities", "db_source": "Diagnosis D55–D77"},
    {"name": "hematocrit", "label": "Hemoglobin / hematocrit index", "role": "feature", "dtype": "numeric",
     "unit": "g/dL", "group": "Laboratory", "db_source": "LabReport (HGB)"},
    {"name": "neutrophils", "label": "Neutrophils / WBC count", "role": "feature", "dtype": "numeric",
     "unit": "10^9/L", "group": "Laboratory", "db_source": "LabReport (WBC)"},
    {"name": "sodium", "label": "Serum sodium", "role": "feature", "dtype": "numeric", "unit": "mmol/L",
     "group": "Laboratory", "db_source": "LabReport (NA)"},
    {"name": "glucose", "label": "Serum glucose", "role": "feature", "dtype": "numeric", "unit": "mg/dL",
     "group": "Laboratory", "db_source": "LabReport (GLU)"},
    {"name": "bloodureanitro", "label": "Blood urea nitrogen (BUN)", "role": "feature", "dtype": "numeric",
     "unit": "mg/dL", "group": "Laboratory", "db_source": "LabReport (BUN; median-imputed if absent)"},
    {"name": "creatinine", "label": "Serum creatinine", "role": "feature", "dtype": "numeric", "unit": "mg/dL",
     "group": "Laboratory", "db_source": "LabReport (CREAT)"},
    {"name": "bmi", "label": "Body mass index (BMI)", "role": "feature", "dtype": "numeric", "unit": "kg/m²",
     "group": "Vitals & Complexity", "db_source": "Median-imputed (not stored on Patient)"},
    {"name": "pulse", "label": "Heart rate / pulse", "role": "feature", "dtype": "numeric", "unit": "bpm",
     "group": "Vitals & Complexity", "db_source": "VitalSigns.heart_rate"},
    {"name": "respiration", "label": "Respiration index", "role": "feature", "dtype": "numeric", "unit": "index",
     "group": "Vitals & Complexity", "db_source": "VitalSigns.respiratory_rate (scaled)"},
    {"name": "secondarydiagnosisnonicd9", "label": "Secondary diagnosis count", "role": "feature",
     "dtype": "numeric", "unit": "count", "group": "Vitals & Complexity",
     "db_source": "Count of active / admission secondary diagnoses"},
    {"name": "discharged", "label": "Discharge date", "role": "excluded", "dtype": "date", "unit": "",
     "group": "Excluded", "db_source": "Admission.discharged_at",
     "reason": "Direct target leakage: discharged − vdate equals lengthofstay exactly."},
    {"name": "facid", "label": "Facility ID (A–E)", "role": "excluded", "dtype": "categorical",
     "unit": "A / B / C / D / E", "group": "Excluded", "db_source": "Not used (hospital-specific site code)",
     "reason": "Site-specific ID excluded so models generalize across hospitals (portability ablation ΔR² = 0.0008)."},
    {"name": "lengthofstay", "label": "Length of stay (target)", "role": "target", "dtype": "numeric",
     "unit": "days (1–17)", "group": "Target", "db_source": "Admission.length_of_stay_days",
     "reason": "Regression target (days); classification target is lengthofstay >= 5 days (prolonged stay)."},
]


@dataclass(frozen=True)
class FeatureSet:
    name: str
    numeric: tuple[str, ...]
    categorical: tuple[str, ...]

    @property
    def all(self) -> tuple[str, ...]:
        return self.numeric + self.categorical


# 23 clean admission-time clinical features (22 numeric + 1 categorical; no IDs, dates, or site codes).
CLINICAL_STAY_FEATURES = FeatureSet(
    name="hospital_stay_clinical_v2",
    numeric=(
        "rcount",
        *BINARY_FLAGS,
        "hematocrit",
        "neutrophils",
        "sodium",
        "glucose",
        "bloodureanitro",
        "creatinine",
        "bmi",
        "pulse",
        "respiration",
        "secondarydiagnosisnonicd9",
    ),
    categorical=("gender",),
)

PROLONGED_STAY_FEATURES = CLINICAL_STAY_FEATURES
LOS_FEATURES = CLINICAL_STAY_FEATURES


def validate_features(feature_set: FeatureSet, raw: dict) -> tuple[dict, list[str]]:
    """Validate an inference payload against the contract.

    Returns (clean_features, missing_features). Missing numeric values stay None (the pipeline
    imputes with the training median); required categoricals without an unknown bucket raise 422.
    """
    unexpected = set(raw) - set(feature_set.all)
    if unexpected:
        raise ValidationFailedError(f"Unexpected features: {sorted(unexpected)}")
    clean: dict = {}
    missing: list[str] = []
    for name in feature_set.numeric:
        value = raw.get(name)
        if value is None:
            missing.append(name)
            clean[name] = None
            continue
        if isinstance(value, bool):
            value = int(value)
        if not isinstance(value, (int, float)):
            raise ValidationFailedError(f"Feature '{name}' must be numeric")
        lo, hi = NUMERIC_RANGES[name]
        if not lo <= value <= hi:
            raise ValidationFailedError(f"Feature '{name}'={value} outside plausible range [{lo}, {hi}]")
        clean[name] = float(value)
    for name in feature_set.categorical:
        value = raw.get(name)
        allowed = CATEGORY_VALUES[name]
        if value is None:
            missing.append(name)
            raise ValidationFailedError(f"Required feature '{name}' is missing")
        if value not in allowed:
            raise ValidationFailedError(f"Feature '{name}'='{value}' not in {list(allowed)}")
        clean[name] = value
    return clean, missing

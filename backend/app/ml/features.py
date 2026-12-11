"""Online feature engineering: hospital database -> Microsoft Hospital LOS clinical feature contract.

Both models (prolonged stay risk classifier and length-of-stay regressor) score a patient's current
admission or, if not admitted, their most recent discharge using 23 admission-time clinical features:
prior 180-day readmissions, sex, comorbidity flags, laboratory values, vitals and secondary diagnoses.
"""
from dataclasses import dataclass, field
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Admission, Diagnosis, LabReport, Patient, VitalSigns


@dataclass
class FeatureBuild:
    features: dict
    admission: Admission
    notes: list[str] = field(default_factory=list)
    in_training_population: bool = True


def reference_admission(db: Session, patient_id: int) -> Admission | None:
    current = db.scalar(
        select(Admission)
        .where(Admission.patient_id == patient_id, Admission.status == "admitted")
        .order_by(Admission.admitted_at.desc())
    )
    if current is not None:
        return current
    return db.scalar(
        select(Admission)
        .where(Admission.patient_id == patient_id)
        .order_by(Admission.admitted_at.desc())
        .limit(1)
    )


def _latest_labs(db: Session, patient_id: int, adm: Admission) -> dict[str, float]:
    """Admission-level lab means, falling back to the patient's latest lab within 90 days before admission."""
    rows = db.execute(
        select(LabReport.test_code, LabReport.value)
        .where(LabReport.admission_id == adm.id, LabReport.value.is_not(None))
    ).all()
    grouped: dict[str, list[float]] = {}
    for code, val in rows:
        grouped.setdefault(code, []).append(float(val))
    out = {code: sum(vals) / len(vals) for code, vals in grouped.items()}

    needed = {"HGB", "WBC", "NA", "GLU", "CREAT", "EGFR"} - set(out)
    if needed:
        since = adm.admitted_at - timedelta(days=90)
        fallback = db.execute(
            select(LabReport.test_code, LabReport.value)
            .where(
                LabReport.patient_id == patient_id,
                LabReport.test_code.in_(needed),
                LabReport.value.is_not(None),
                LabReport.collected_at >= since,
                LabReport.collected_at <= adm.admitted_at + timedelta(days=1),
            )
            .order_by(LabReport.collected_at.desc())
        ).all()
        for code, val in fallback:
            out.setdefault(code, float(val))
    return out


def _latest_vitals(db: Session, patient_id: int, adm: Admission) -> VitalSigns | None:
    v = db.scalar(
        select(VitalSigns)
        .where(VitalSigns.admission_id == adm.id)
        .order_by(VitalSigns.recorded_at.desc())
        .limit(1)
    )
    if v is not None:
        return v
    return db.scalar(
        select(VitalSigns)
        .where(VitalSigns.patient_id == patient_id)
        .order_by(VitalSigns.recorded_at.desc())
        .limit(1)
    )


def stay_clinical_features(db: Session, patient: Patient, adm: Admission) -> FeatureBuild:
    """Build all 23 admission-time clinical features for the Microsoft Hospital LOS contract."""
    notes: list[str] = []

    # Prior admissions within 180 days (matches rcount 0..5+ in LengthOfStay.csv).
    since_180 = adm.admitted_at - timedelta(days=180)
    prior_180 = db.scalar(
        select(func.count())
        .select_from(Admission)
        .where(
            Admission.patient_id == patient.id,
            Admission.id != adm.id,
            Admission.admitted_at >= since_180,
            Admission.admitted_at < adm.admitted_at,
        )
    ) or 0

    dx_codes = set(
        db.scalars(
            select(Diagnosis.icd10_code).where(
                Diagnosis.patient_id == patient.id,
                (Diagnosis.admission_id == adm.id)
                | (Diagnosis.is_chronic & (Diagnosis.diagnosed_on <= adm.admitted_at.date())),
            )
        ).all()
    )

    labs = _latest_labs(db, patient.id, adm)
    vitals = _latest_vitals(db, patient.id, adm)

    egfr = labs.get("EGFR")
    hgb = labs.get("HGB")
    has_renal = any(c.startswith(("N18.4", "N18.5", "N18.6")) for c in dx_codes) or (
        any(c.startswith("N18") for c in dx_codes) and egfr is not None and egfr < 45
    )
    has_asthma = any(c.startswith("J45") for c in dx_codes)
    has_irondef = any(c.startswith("D50") for c in dx_codes) or (hgb is not None and hgb < 11.5)
    has_pneum = any(c.startswith("J18") for c in dx_codes)
    has_substance = any(c.startswith(tuple(f"F1{i}" for i in range(10))) for c in dx_codes)
    has_psych_major = any(c.startswith(("F2", "F30", "F31", "F33")) for c in dx_codes)
    has_depress = any(c.startswith("F32") for c in dx_codes)
    has_psych_other = any(
        c.startswith("F") and not c.startswith(("F1", "F2", "F30", "F31", "F32", "F33")) for c in dx_codes
    )
    has_fibrosis = any(c.startswith(("J44", "J84")) for c in dx_codes)
    has_malnutrition = any(c.startswith(("E40", "E41", "E42", "E43", "E44", "E45", "E46", "E86")) for c in dx_codes)
    has_hemo = any(c.startswith(("D55", "D56", "D57", "D58", "D59", "D6", "D7")) for c in dx_codes)

    # Secondary diagnosis count: distinct diagnoses beyond the primary problem (capped to dataset range).
    secondary_dx = float(min(max(0, len(dx_codes) - 1), 10))

    pulse = float(vitals.heart_rate) if vitals is not None else None
    # Microsoft LengthOfStay.csv uses a scaled respiration index (median 6.5, range 0.2-10.0).
    respiration = (
        round(min(10.0, max(0.2, float(vitals.respiratory_rate) / 2.5)), 2) if vitals is not None else None
    )

    feats = {
        "rcount": float(min(prior_180, 5)),
        "gender": patient.sex if patient.sex in ("F", "M") else None,
        "dialysisrenalendstage": float(has_renal),
        "asthma": float(has_asthma),
        "irondef": float(has_irondef),
        "pneum": float(has_pneum),
        "substancedependence": float(has_substance),
        "psychologicaldisordermajor": float(has_psych_major),
        "depress": float(has_depress),
        "psychother": float(has_psych_other),
        "fibrosisandother": float(has_fibrosis),
        "malnutrition": float(has_malnutrition),
        "hemo": float(has_hemo),
        "hematocrit": round(hgb, 2) if hgb is not None else None,
        "neutrophils": round(labs["WBC"], 2) if "WBC" in labs else None,
        "sodium": round(labs["NA"], 2) if "NA" in labs else None,
        "glucose": round(labs["GLU"], 2) if "GLU" in labs else None,
        "bloodureanitro": None,
        "creatinine": round(labs["CREAT"], 2) if "CREAT" in labs else None,
        "bmi": None,
        "pulse": round(pulse, 1) if pulse is not None else None,
        "respiration": respiration,
        "secondarydiagnosisnonicd9": secondary_dx,
    }

    imputed = [k for k in ("bmi", "bloodureanitro", "pulse", "respiration") if feats[k] is None]
    if imputed:
        notes.append(
            f"Unrecorded fields ({', '.join(imputed)}) are imputed with training-set medians inside the pipeline."
        )
    return FeatureBuild(feats, adm, notes, in_training_population=True)


# Compatibility aliases used across service and tests
prolonged_stay_features = stay_clinical_features
readmission_features = stay_clinical_features
los_features = stay_clinical_features

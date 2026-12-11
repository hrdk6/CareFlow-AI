"""Feature contract, registry/versioning, inference, explanations, dataset inspector and similarity."""
import copy

import numpy as np
import pandas as pd
import pytest
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sqlalchemy import select

from app.core.errors import ServiceUnavailableError, ValidationFailedError
from app.ml.explain import grouped_contributions
from app.ml.feature_contract import CATEGORY_VALUES, PROLONGED_STAY_FEATURES, validate_features
from app.ml.features import reference_admission, stay_clinical_features
from app.ml.registry import ModelRegistry, get_registry, limit_threads
from app.ml.service import predict_from_features
from app.models import Admission, MLPrediction, ModelVersion, Patient

BASE = {
    "rcount": 0,
    "gender": "F",
    "dialysisrenalendstage": 0,
    "asthma": 0,
    "irondef": 0,
    "pneum": 0,
    "substancedependence": 0,
    "psychologicaldisordermajor": 0,
    "depress": 0,
    "psychother": 0,
    "fibrosisandother": 0,
    "malnutrition": 0,
    "hemo": 0,
    "hematocrit": 12.2,
    "neutrophils": 9.0,
    "sodium": 138.0,
    "glucose": 115.0,
    "bloodureanitro": 12.0,
    "creatinine": 1.0,
    "bmi": 27.5,
    "pulse": 74.0,
    "respiration": 6.5,
    "secondarydiagnosisnonicd9": 1,
}


# ------------------------------------------------------------------ feature contract / preprocessing
def test_contract_accepts_valid_and_imputes_missing():
    raw = {**BASE}
    raw.pop("bmi")
    raw.pop("bloodureanitro")
    clean, missing = validate_features(PROLONGED_STAY_FEATURES, raw)
    assert clean["bmi"] is None and clean["bloodureanitro"] is None
    assert set(missing) == {"bmi", "bloodureanitro"}


@pytest.mark.parametrize(
    "patch,msg",
    [
        ({"gender": "Z"}, "not in"),
        ({"rcount": 99}, "outside plausible"),
        ({"pulse": "fast"}, "numeric"),
        ({"shoe_size": 42}, "Unexpected"),
    ],
)
def test_contract_rejects_invalid_inputs(patch, msg):
    with pytest.raises(ValidationFailedError, match=msg):
        validate_features(PROLONGED_STAY_FEATURES, {**BASE, **patch})


def test_required_categorical_without_unknown_bucket():
    raw = {**BASE}
    raw.pop("gender")
    with pytest.raises(ValidationFailedError, match="missing"):
        validate_features(PROLONGED_STAY_FEATURES, raw)


# ------------------------------------------------------------------ registry / versioning & quality gates
def test_registry_loads_versioned_artifacts_with_model_cards():
    reg = get_registry()
    assert set(reg.active_versions()) == {"prolonged_stay", "length_of_stay"}
    clf = reg.get("prolonged_stay")
    assert {"pipeline", "calibrator"} <= set(clf.payload)
    meta = clf.metadata
    assert meta["version"] == clf.version and len(meta["dataset"]["sha256"]) == 64
    assert meta["dataset"]["id"] == "microsoft_hospital_los"
    test_cls = meta["metrics"]["test"]
    assert test_cls["accuracy"] > 0.80 and test_cls["precision"] > 0.80
    assert 0.80 < test_cls["roc_auc"] <= 1.0 and "confusion_matrix" in test_cls

    los = reg.get("length_of_stay")
    assert los.metadata["metrics"]["test"]["r2"] >= 0.85


def test_model_versions_are_mirrored_in_database(db):
    rows = db.scalars(select(ModelVersion).where(ModelVersion.is_active)).all()
    assert {r.model_name for r in rows} == {"prolonged_stay", "length_of_stay"}
    assert all(r.dataset_version and r.metrics and r.feature_config for r in rows)


def test_missing_model_raises_service_unavailable(tmp_path):
    reg = ModelRegistry(tmp_path)
    with pytest.raises(ServiceUnavailableError):
        reg.get("prolonged_stay")
    (tmp_path / "registry.json").write_text('{"prolonged_stay": "9.9.9"}')
    with pytest.raises(ServiceUnavailableError, match="missing"):
        reg.get("prolonged_stay")


# ------------------------------------------------------------------ inference
def test_inference_is_sane_and_monotone_in_prior_admissions_and_acuity():
    low = predict_from_features("prolonged_stay", BASE)["value"]
    high_payload = {
        **BASE,
        "rcount": 5,
        "dialysisrenalendstage": 1,
        "pneum": 1,
        "hemo": 1,
        "malnutrition": 1,
        "hematocrit": 8.5,
        "secondarydiagnosisnonicd9": 6,
    }
    high = predict_from_features("prolonged_stay", high_payload)["value"]
    assert 0 <= low < high <= 1

    los_low = predict_from_features("length_of_stay", BASE)["value"]
    los_high = predict_from_features("length_of_stay", high_payload)["value"]
    assert 1 <= los_low < los_high <= 17


def test_explanations_are_additive():
    model = get_registry().get("prolonged_stay")
    clean, _ = validate_features(PROLONGED_STAY_FEATURES, BASE)
    X = pd.DataFrame([clean], columns=list(PROLONGED_STAY_FEATURES.all))
    frame, base, space = grouped_contributions(model.payload["pipeline"], X, model.payload.get("background"))
    raw = model.payload["pipeline"].predict_proba(X)[0, 1]
    total = frame.iloc[0].sum() + base[0]
    if space == "log_odds":
        total = 1 / (1 + np.exp(-total))
    assert abs(total - raw) < 1e-3
    assert set(frame.columns) == set(PROLONGED_STAY_FEATURES.all)  # one-hot columns summed back per feature


def test_tree_path_explanations_are_additive_and_close_to_shap():
    """The light explainer for RandomForest ensembles adds up to the forest's probability and tracks SHAP."""
    rng = np.random.default_rng(7)
    rows = []
    labels = []
    for _ in range(120):
        rc = int(rng.integers(0, 6))
        hemo = int(rng.random() < 0.3)
        rows.append({**BASE, "rcount": float(rc), "hemo": float(hemo), "hematocrit": float(rng.normal(12, 2))})
        labels.append(int(rc >= 3 or (rc >= 2 and hemo == 1)))
    df = pd.DataFrame(rows, columns=list(PROLONGED_STAY_FEATURES.all))
    pre = ColumnTransformer([
        ("num", Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler())]),
         list(PROLONGED_STAY_FEATURES.numeric)),
        ("cat", OneHotEncoder(categories=[list(CATEGORY_VALUES["gender"])], sparse_output=False), ["gender"]),
    ])
    rf = Pipeline([("preprocess", pre), ("model", RandomForestClassifier(n_estimators=20, max_depth=4, random_state=7))])
    rf.fit(df, labels)
    X = df.iloc[[0]]
    fast, base, space = grouped_contributions(rf, X, None, "tree_path")
    exact, _, _ = grouped_contributions(rf, X, None, "shap")
    assert space == "probability"
    assert abs(fast.iloc[0].sum() + base[0] - rf.predict_proba(X)[0, 1]) < 1e-6
    top = lambda frame: set(frame.iloc[0].abs().sort_values(ascending=False).index[:3])  # noqa: E731
    assert len(top(fast) & top(exact)) >= 2


def test_risk_endpoint_reports_the_explainer_in_use(client, auth, demo_patient, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "ml_explainer", "tree_path")
    body = client.get(f"/patients/{demo_patient.id}/risk", headers=auth("doctor")).json()
    assert body["explanation_method"] == "shap" and body["factors"]  # XGBoost keeps exact native TreeSHAP
    los = client.get(f"/patients/{demo_patient.id}/length-of-stay", headers=auth("doctor")).json()
    assert los["explanation_method"] == "shap"


def test_thread_limit_leaves_predictions_unchanged():
    model = get_registry().get("prolonged_stay")
    clean, _ = validate_features(PROLONGED_STAY_FEATURES, BASE)
    X = pd.DataFrame([clean], columns=list(PROLONGED_STAY_FEATURES.all))
    limited = copy.deepcopy(model.payload)
    limit_threads(limited, 1)
    assert limited["pipeline"].named_steps["model"].n_jobs == 1
    assert abs(limited["pipeline"].predict_proba(X)[0, 1] - model.payload["pipeline"].predict_proba(X)[0, 1]) < 1e-6


def test_db_feature_engineering_for_demo_patient(db, demo_patient):
    adm = reference_admission(db, demo_patient.id)
    fb = stay_clinical_features(db, demo_patient, adm)
    f = fb.features
    assert f["rcount"] == 2.0  # 2 admissions within 180 days prior to the latest stay
    assert f["gender"] == "F"
    assert f["malnutrition"] == 1.0  # E86.0 dehydration coded on latest admission
    assert f["glucose"] is not None and f["sodium"] is not None and f["creatinine"] is not None
    assert fb.in_training_population


def test_risk_endpoint_returns_versioned_explained_prediction(client, auth, demo_patient, db):
    r = client.get(f"/patients/{demo_patient.id}/risk", headers=auth("doctor"))
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["model_version"] == "1.0.0" and body["predicted_at"]
    assert 0 <= body["value"] <= 1 and body["label"] in ("low", "moderate", "high")
    assert body["context"]["test_accuracy"] > 0.80 and body["context"]["test_precision"] > 0.80
    assert body["factors"] and all("contribution" in f and f["direction"] in ("up", "down") for f in body["factors"])
    assert "not a diagnosis" in body["disclaimer"] and body["limitations"]
    again = client.get(f"/patients/{demo_patient.id}/risk", headers=auth("doctor")).json()
    assert again["prediction_id"] == body["prediction_id"]  # identical input -> reused, not duplicated
    assert db.get(MLPrediction, body["prediction_id"]).model_version.version == "1.0.0"


def test_los_endpoint_includes_interval_and_actual(client, auth, demo_patient):
    body = client.get(f"/patients/{demo_patient.id}/length-of-stay", headers=auth("doctor")).json()
    lo, hi = body["interval"]
    assert lo <= body["value"] <= hi and body["reference"]["actual_length_of_stay_days"] == pytest.approx(6.9, 0.2)
    assert body["context"]["test_r2"] >= 0.85


def test_prediction_not_applicable_without_admission(client, auth, db):
    pid = db.scalar(select(Patient.id).where(~Patient.id.in_(select(Admission.patient_id))).limit(1))
    body = client.get(f"/patients/{pid}/risk", headers=auth("admin")).json()
    assert body["status"] == "not_applicable" and body["value"] is None


# ------------------------------------------------------------------ dataset inspector API
def test_dataset_inspector_and_csv_download(client, auth):
    r = client.get("/ml/datasets/microsoft_hospital_los?limit=25&offset=0", headers=auth("doctor"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["dataset"]["total_rows"] == 100000
    assert body["dataset"]["feature_columns"] == 23
    assert body["dataset"]["excluded_columns"] == 4
    assert body["total"] == 100000 and len(body["rows"]) == 25
    assert sum(body["dataset"]["split_counts"].values()) == 100000
    roles = {c["name"]: c["role"] for c in body["columns"]}
    assert roles["lengthofstay"] == "target"
    assert roles["discharged"] == "excluded" and roles["vdate"] == "excluded"
    assert roles["rcount"] == "feature" and roles["hematocrit"] == "feature"

    # Filtering by split & target
    te = client.get("/ml/datasets/microsoft_hospital_los?split=test&target=prolonged&limit=10", headers=auth("doctor")).json()
    assert 0 < te["total"] < 15000 and all(row["_split"] == "test" and row["_prolonged"] for row in te["rows"])

    # Unknown dataset -> 404; unauthorized role -> 403
    assert client.get("/ml/datasets/does_not_exist", headers=auth("doctor")).status_code == 404
    assert client.get("/ml/datasets/microsoft_hospital_los", headers=auth("reception")).status_code == 403

    # Full CSV download
    dl = client.get("/ml/datasets/microsoft_hospital_los/download", headers=auth("doctor"))
    assert dl.status_code == 200 and dl.headers["content-type"].startswith("text/csv")
    assert dl.text.splitlines()[0].startswith("eid,vdate,rcount,gender")


# ------------------------------------------------------------------ similarity
def test_similarity_is_authorized_ranked_and_excludes_self(client, auth, demo_patient, restricted_patient):
    body = client.get(f"/patients/{demo_patient.id}/similar?k=8", headers=auth("doctor")).json()
    ids = [r["patient_id"] for r in body["results"]]
    sims = [r["similarity"] for r in body["results"]]
    assert ids and demo_patient.id not in ids and restricted_patient.id not in ids
    assert sims == sorted(sims, reverse=True)
    assert body["metric"].startswith("cosine") and "do not share" in body["disclaimer"]
    assert "diabetes" in body["results"][0]["shared_diagnosis_categories"]
    assert body["cohort_patterns"]["cohort_size"] == len(ids)


def test_similarity_representation_dimension():
    from app.ml.similarity import FEATURE_NAMES, vectorize

    profile = {
        "age": 67, "sex": "F", "admissions_2y": 3, "ed_visits_2y": 1, "mean_los_days": 5,
        "active_medications": 5, "chronic_conditions": 4, "last_hba1c": None, "last_egfr": 44,
        "diagnosis_categories": {"diabetes"}, "medication_groups": {"insulin"},
    }
    vec = vectorize(profile)
    assert len(vec) == len(FEATURE_NAMES) == 32
    assert vec[FEATURE_NAMES.index("num:last_hba1c")] == 0.0  # missing -> reference mean

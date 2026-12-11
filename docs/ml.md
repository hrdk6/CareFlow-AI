# CareFlow AI — Machine Learning

> **What is not a model here.** NEWS2 (the early warning score), the discharge policy's risk screening,
> the transitional-care checklist and the medication reconciliation are deterministic rules computed in code
> and cited to the chart or policy section they come from. They are described in
> [`architecture.md`](architecture.md#4c-observations-news2-and-the-live-board). The statistical models in
> the product are the three below and nothing else.

Three ML capabilities, all served through one inference layer (`backend/app/ml`) with versioned
artifacts, validated inputs, exact SHAP explanations, persisted predictions and an interactive
one-click dataset explorer:

1. **Prolonged inpatient stay risk (`prolonged_stay`)** — binary classification (`lengthofstay >= 5 days`), scored at admission.
2. **Length of stay (`length_of_stay`)** — regression (stay duration in days), predicted at admission.
3. **Patient similarity** — nearest neighbours over a structured clinical representation (`pgvector`).

Every number in this document comes from `ml/evaluation/reports/*.md` / `ml/artifacts/*/metadata.json`,
generated directly by the training scripts.

## 1. Dataset & Feature Contract

| | |
|---|---|
| Training dataset | **Microsoft Hospital Length of Stay (`LengthOfStay.csv`)**, Microsoft Machine Learning Server |
| Source & License | `https://github.com/microsoft/r-server-hospital-length-of-stay` — **MIT License** |
| Size | **100,000 inpatient hospital encounters** across **28 columns** (0 missing values, 0 duplicate rows) |
| Split | Stratified 70 / 15 / 15 (`seed = 42`): **70,000 train** / **15,000 validation** / **15,000 held-out test** |
| Verification | Raw CSV SHA-256 `6c688ccbadf1d74250047ad6d4160886055ccab5edf07d1e014c40f185b9ddcd` stored in every model card |
| Full Dataset Explorer | Packaged in `ml/data/datasets/microsoft_hospital_los.csv.gz` and browsable in one click via **Model performance → View full dataset** (`GET /ml/datasets/microsoft_hospital_los`) |

### The 23 clinical features used (and 4 columns explicitly excluded)

`backend/app/ml/feature_contract.py` defines the shared feature contract once for both offline training
(`ml/preprocessing/hospital_los.py`) and live hospital inference (`backend/app/ml/features.py`). Preprocessing
(median imputation, scaling, one-hot encoding) lives inside the serialized scikit-learn `Pipeline`.

| Group | CSV column(s) | CareFlow DB source |
|---|---|---|
| Utilization (1) | `rcount` (prior 180-day readmissions, 0–5+) | Prior inpatient admissions within 180 days |
| Demographics (1) | `gender` (`F` / `M`) | `Patient.sex` |
| Comorbidities (11) | `dialysisrenalendstage`, `asthma`, `irondef`, `pneum`, `substancedependence`, `psychologicaldisordermajor`, `depress`, `psychother`, `fibrosisandother`, `malnutrition`, `hemo` | ICD-10 diagnosis flags (active & admission) |
| Laboratory (6) | `hematocrit`, `neutrophils`, `sodium`, `glucose`, `bloodureanitro`, `creatinine` | `LabReport` (`HGB`, `WBC`, `NA`, `GLU`, `CREAT`; median-imputed if absent) |
| Vitals & complexity (4) | `bmi`, `pulse`, `respiration`, `secondarydiagnosisnonicd9` | `VitalSigns` (`heart_rate`, scaled `respiratory_rate`), diagnosis count, median-imputed `bmi` |

**Explicitly excluded columns (4):**
* `eid` — row encounter identifier.
* `vdate` and `discharged` — **direct target leakage** (`discharged − vdate` equals `lengthofstay` with R² = 0.9999 / Accuracy = 100%).
* `facid` — facility code (`A`–`E`), excluded so models generalize across hospitals without memorizing site IDs.

## 2. Classification Model — Prolonged Stay Risk (`prolonged_stay` v1.0.0)

* **Target:** `lengthofstay >= 5 days` (prevalence 38.3%).
* **Candidates (validation → held-out test, n = 15,000):**

| Candidate | Val Acc | Val Prec | Val PR-AUC | Test Acc | Test Prec | Test F1 | Test ROC-AUC |
|---|---|---|---|---|---|---|---|
| Logistic regression (unweighted) | 86.65% | 82.02% | 0.9247 | 86.01% | 80.79% | 82.01% | 0.9378 |
| Logistic regression (balanced) | 86.63% | 82.03% | 0.9241 | 86.01% | 80.82% | 82.01% | 0.9387 |
| Random forest (unweighted) | 93.92% | 92.02% | 0.9821 | 93.57% | 91.29% | 91.63% | 0.9871 |
| Random forest (balanced) | 93.87% | 92.19% | 0.9816 | 93.47% | 91.32% | 91.50% | 0.9868 |
| XGBoost (unweighted) | 96.73% | 93.81% | 0.9929 | 96.41% | 93.08% | 95.44% | 0.9954 |
| **XGBoost (class-weighted, selected)** | **96.78%** | **93.45%** | **0.9930** | **96.35%** | **92.58%** | **95.38%** | **0.9955** |

* **Selected & calibrated model on the untouched test set (n = 15,000, isotonic calibration on validation, threshold 0.4286):**
  * **Accuracy: 96.35%** · **Precision: 92.50%** · **Recall: 98.47%** · **F1: 95.39%** · **ROC-AUC: 0.9954** · **PR-AUC: 0.9918** · **Brier: 0.0255** (improved from 0.0274 raw)
  * Confusion matrix: TN `8,795` · FP `459` · FN `88` · TP `5,658`.

## 3. Regression Model — Length of Stay (`length_of_stay` v2.0.0)

* **Target:** `lengthofstay` in days (range 1–17 days), predicted strictly at admission time.

| Model | Val R² | Val MAE | Val RMSE | Test R² | Test MAE | Test RMSE |
|---|---|---|---|---|---|---|
| Ridge (linear baseline) | 0.7484 | 0.9004 | 1.1838 | 0.7461 | 0.9053 | 1.1913 |
| Random forest | 0.9209 | 0.4106 | 0.6639 | 0.9173 | 0.4183 | 0.6796 |
| **XGBoost (selected)** | **0.9666** | **0.3265** | **0.4315** | **0.9659** | **0.3301** | **0.4368** |
| Baseline (median) | — | — | — | −0.0001 | 1.9097 | 2.3645 |

* **Prediction interval:** empirical 10th–90th percentile of validation residuals (`-0.650 / +0.449` days); observed test coverage **79.3%** against an 80% target.
* **Leakage ablation:** adding date subtraction (`discharged − vdate`) pushes R² to `0.9999` (MAE `0.0087` days) — documented and strictly excluded.

## 4. Patient similarity

**Representation (`sim-v1`, 32 dimensions)** — `backend/app/ml/similarity.py` (weighted cosine similarity via `pgvector`, HNSW index, row-level access predicates applied in SQL): neighbours share the patient's department **87.0%** of the time (random baseline **30.5%**) and diagnosis groups with Jaccard **0.913** (random **0.350**).

## 5. Reproduce

```bash
uv run --project backend python -m ml.data.download
uv run --project backend python -m ml.training.train_prolonged_stay --version 1.0.0 --force
uv run --project backend python -m ml.training.train_los --version 2.0.0 --force
uv run --project backend python -m ml.evaluation.evaluate_similarity
```

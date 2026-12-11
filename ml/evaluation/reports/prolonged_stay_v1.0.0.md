# Prolonged stay risk classifier report - v1.0.0

*Generated from `artifacts/prolonged_stay/1.0.0/metadata.json` at training time (2026-12-11T19:25:03+00:00).*

- **Selected model:** `xgboost:class_weight` (selection: validation PR-AUC)
- **Target:** prolonged inpatient stay (lengthofstay >= 5 days)
- **Dataset:** Microsoft Hospital Length of Stay (LengthOfStay.csv) (MIT, https://github.com/microsoft/r-server-hospital-length-of-stay), rows used 100,000 (excluded: {'invalid_gender': 0, 'duplicate_rows': 0})
- **SHA-256:** `6c688ccbadf1d74250047ad6d4160886055ccab5edf07d1e014c40f185b9ddcd`
- **Split:** stratified 70/15/15 (zero duplicate rows) - train 70,000 / val 15,000 / test 15,000
- **Test prevalence:** 0.383
- **Features used (23):** rcount, dialysisrenalendstage, asthma, irondef, pneum, substancedependence, psychologicaldisordermajor, depress, psychother, fibrosisandother, malnutrition, hemo, hematocrit, neutrophils, sodium, glucose, bloodureanitro, creatinine, bmi, pulse, respiration, secondarydiagnosisnonicd9, gender

## Test-set metrics (held out, evaluated once)

| Accuracy | Precision | Recall | F1 | ROC-AUC | PR-AUC | Brier | Threshold |
|---|---|---|---|---|---|---|---|
| 0.9635 | 0.9250 | 0.9847 | 0.9539 | 0.9954 | 0.9918 | 0.0255 | 0.4286 |

Confusion matrix at the threshold:

| | Predicted standard (<5d) | Predicted prolonged (>=5d) |
|---|---|---|
| **Actual standard (<5d)** | 8,795 | 459 |
| **Actual prolonged (>=5d)** | 88 | 5,658 |

Baseline (predict prevalence) validation PR-AUC: 0.383, ROC-AUC: 0.500

## Candidate comparison (validation / test)

| Candidate | Val Accuracy | Val Precision | Val PR-AUC | Test Accuracy | Test Precision | Test F1 | Test ROC-AUC | Fit (s) |
|---|---|---|---|---|---|---|---|---|
| logistic_regression:none | 0.8665 | 0.8202 | 0.9247 | 0.8601 | 0.8079 | 0.8201 | 0.9378 | 0.2 |
| logistic_regression:class_weight | 0.8663 | 0.8203 | 0.9241 | 0.8601 | 0.8082 | 0.8201 | 0.9387 | 0.2 |
| random_forest:none | 0.9392 | 0.9202 | 0.9821 | 0.9357 | 0.9129 | 0.9163 | 0.9871 | 2.9 |
| random_forest:class_weight | 0.9387 | 0.9219 | 0.9816 | 0.9347 | 0.9132 | 0.9150 | 0.9868 | 2.6 |
| xgboost:none | 0.9673 | 0.9381 | 0.9929 | 0.9641 | 0.9308 | 0.9544 | 0.9954 | 1.8 |
| xgboost:class_weight | 0.9678 | 0.9345 | 0.9930 | 0.9635 | 0.9258 | 0.9538 | 0.9955 | 1.6 |

## Calibration

Isotonic calibration fitted on validation. Test Brier: 0.0274 (raw) -> 0.0255 (calibrated).

## Leakage ablation

| Feature set | Test Accuracy | Test Precision | Test ROC-AUC | Test PR-AUC |
|---|---|---|---|---|
| Clean admission-time clinical features (deployed) | 0.9635 | 0.9250 | 0.9954 | 0.9918 |
| With date-subtraction leakage (discharged − vdate) | 1.0000 | 1.0000 | 1.0000 | 1.0000 |

Admission and discharge dates (vdate, discharged) are excluded because discharged − vdate trivially determines stay duration (100% leakage). Facility ID (facid) and encounter ID (eid) are excluded so the model generalizes across hospitals.

## Global feature importance (mean |SHAP|, log_odds)

| Feature | Mean abs. attribution |
|---|---|
| Prior readmissions (180 days) (`rcount`) | 3.9918 |
| Major psychological disorder (`psychologicaldisordermajor`) | 0.9605 |
| Serum creatinine (mg/dL) (`creatinine`) | 0.8377 |
| Serum sodium (mmol/L) (`sodium`) | 0.8325 |
| Body mass index (kg/m²) (`bmi`) | 0.8194 |
| Heart rate / pulse (bpm) (`pulse`) | 0.8182 |
| Hemoglobin / hematocrit index (g/dL) (`hematocrit`) | 0.8051 |
| Serum glucose (mg/dL) (`glucose`) | 0.8016 |
| Respiration index (`respiration`) | 0.7965 |
| Neutrophils / WBC count (10^9/L) (`neutrophils`) | 0.3888 |
| Hematologic disorder (`hemo`) | 0.3588 |
| Iron deficiency / anemia (`irondef`) | 0.3286 |
| Blood urea nitrogen (mg/dL) (`bloodureanitro`) | 0.2698 |
| Substance dependence (`substancedependence`) | 0.2415 |
| Pneumonia (`pneum`) | 0.1629 |

## Limitations

- Trained on the public Microsoft Hospital Length of Stay benchmark (100,000 synthetic hospital encounters); local hospital validation is required before clinical deployment.
- Features not recorded in CareFlow (e.g., BMI, BUN) are median-imputed inside the pipeline.
- SHAP attributions explain how the model produced its score, not causal clinical effects.

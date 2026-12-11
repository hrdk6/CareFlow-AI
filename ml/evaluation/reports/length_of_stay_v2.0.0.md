# Length-of-stay model report - v2.0.0

*Generated from training metadata (2026-12-11T19:25:20+00:00).*

- **Selected model:** `xgboost` (selection: validation MAE)
- **Dataset:** Microsoft Hospital Length of Stay (LengthOfStay.csv) (MIT, https://github.com/microsoft/r-server-hospital-length-of-stay), rows used 100,000
- **SHA-256:** `6c688ccbadf1d74250047ad6d4160886055ccab5edf07d1e014c40f185b9ddcd`
- **Split:** stratified 70/15/15 (zero duplicate rows) - train 70,000 / val 15,000 / test 15,000
- **Features (23 admission-time clinical):** rcount, dialysisrenalendstage, asthma, irondef, pneum, substancedependence, psychologicaldisordermajor, depress, psychother, fibrosisandother, malnutrition, hemo, hematocrit, neutrophils, sodium, glucose, bloodureanitro, creatinine, bmi, pulse, respiration, secondarydiagnosisnonicd9, gender

## Test-set metrics

| Model | R2 | MAE (days) | RMSE (days) |
|---|---|---|---|
| Selected (xgboost) | 0.9659 | 0.3301 | 0.4368 |
| Baseline (median) | -0.0001 | 1.9097 | 2.3645 |

## Candidates (validation / test)

| Candidate | Val R2 | Val MAE | Val RMSE | Test R2 | Test MAE | Fit (s) |
|---|---|---|---|---|---|---|
| ridge | 0.7484 | 0.9004 | 1.1838 | 0.7461 | 0.9053 | 0.1 |
| random_forest | 0.9209 | 0.4106 | 0.6639 | 0.9173 | 0.4183 | 9.6 |
| xgboost | 0.9666 | 0.3265 | 0.4315 | 0.9659 | 0.3301 | 1.8 |

## Prediction interval

80% empirical interval from validation residuals: prediction -0.650 / +0.449 days; observed test coverage 79.3%.

## Leakage ablation

| Feature set | Test R2 | Test MAE |
|---|---|---|
| Admission-time clinical features (deployed) | 0.9659 | 0.3301 |
| + date leakage (vdate, discharged (discharged − vdate)) | 0.9999 | 0.0087 |

Admission and discharge dates (vdate, discharged) are strictly excluded because discharged − vdate equals lengthofstay (trivial target leakage). Facility ID (facid) and encounter ID (eid) are also excluded so predictions transfer across hospitals.

## Global feature importance

| Feature | Mean abs. attribution (days) |
|---|---|
| Prior readmissions (180 days) (`rcount`) | 1.4922 |
| Major psychological disorder (`psychologicaldisordermajor`) | 0.4155 |
| Hemoglobin / hematocrit index (g/dL) (`hematocrit`) | 0.2950 |
| Serum creatinine (mg/dL) (`creatinine`) | 0.2844 |
| Body mass index (kg/m²) (`bmi`) | 0.2837 |
| Heart rate / pulse (bpm) (`pulse`) | 0.2775 |
| Serum glucose (mg/dL) (`glucose`) | 0.2761 |
| Serum sodium (mmol/L) (`sodium`) | 0.2727 |
| Respiration index (`respiration`) | 0.2524 |
| Neutrophils / WBC count (10^9/L) (`neutrophils`) | 0.1441 |
| Hematologic disorder (`hemo`) | 0.1347 |
| Iron deficiency / anemia (`irondef`) | 0.1211 |
| Blood urea nitrogen (mg/dL) (`bloodureanitro`) | 0.0984 |
| Substance dependence (`substancedependence`) | 0.0955 |
| Asthma (`asthma`) | 0.0574 |

## Limitations

- Trained on the public Microsoft Hospital Length of Stay benchmark (100,000 synthetic hospital encounters, stays 1-17 days).
- Features not captured in CareFlow (e.g., BMI, BUN) are median-imputed inside the pipeline.
- SHAP attributions describe the model's behaviour, not causal clinical effects.

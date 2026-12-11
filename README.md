# CareFlow AI

[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)](backend/pyproject.toml)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?style=flat-square&logo=fastapi&logoColor=white)](backend/app/main.py)
[![Next.js 16](https://img.shields.io/badge/Next.js-16-000000?style=flat-square&logo=next.js&logoColor=white)](frontend/package.json)
[![PostgreSQL 16 + pgvector](https://img.shields.io/badge/PostgreSQL_16-pgvector-4169E1?style=flat-square&logo=postgresql&logoColor=white)](docker-compose.yml)
[![XGBoost + SHAP](https://img.shields.io/badge/ML-XGBoost_%2B_TreeSHAP-059669?style=flat-square)](docs/ml.md)
[![HL7 FHIR R4](https://img.shields.io/badge/Interop-HL7_FHIR_R4-D97706?style=flat-square)](backend/app/interop/fhir.py)
[![Tests](https://img.shields.io/badge/Tests-222_Backend_%7C_25_Frontend-4F46E5?style=flat-square)](#testing--evaluation)

**Intelligent hospital management, predictive analytics, and clinical knowledge platform** — a full-stack AI/ML engineering portfolio project built around a single invariant: **every AI answer, prediction, and retrieval is assembled strictly from data the signed-in user is authorized to see, with every claim traced back to its database row or document passage.**

> [!CAUTION]
> **Synthetic data only — not for clinical use.** Every patient, clinician, encounter, and hospital policy document in CareFlow AI is fictional. The predictive models are trained on a public de-identified benchmark dataset (MIT License). CareFlow AI provides retrieval, summarization, risk estimation, and explanation strictly as decision support; it does not diagnose conditions or prescribe treatments.

---

## Table of Contents

- [Core Principles & Subsystems](#core-principles--subsystems)
- [System Architecture](#system-architecture)
- [AI Request Pipeline & Query Routing](#ai-request-pipeline--query-routing)
- [3-Pass Privacy Gateway & Multi-Provider LLM Chain](#3-pass-privacy-gateway--multi-provider-llm-chain)
- [Hybrid RAG Ingestion & Authorized Retrieval](#hybrid-rag-ingestion--authorized-retrieval)
- [Machine Learning Pipeline, Leakage Guards & Dataset Explorer](#machine-learning-pipeline-leakage-guards--dataset-explorer)
- [Clinical Safety Workflows: Discharge Co-Pilot & Live NEWS2 Board](#clinical-safety-workflows-discharge-co-pilot--live-news2-board)
- [Security, RBAC & Row-Level Access Matrix](#security-rbac--row-level-access-matrix)
- [Data Model (24 PostgreSQL + pgvector Tables)](#data-model-24-postgresql--pgvector-tables)
- [Interoperability (HL7 FHIR R4)](#interoperability-hl7-fhir-r4)
- [Application Surface (UI Pages & REST API)](#application-surface-ui-pages--rest-api)
- [Technology Stack](#technology-stack)
- [Verified Evaluation Results](#verified-evaluation-results)
- [Quick Start (Docker)](#quick-start-docker)
- [Local Development (No Docker)](#local-development-no-docker)
- [LLM Provider & Fallback Configuration](#llm-provider--fallback-configuration)
- [Production Deployment & Memory Sizing](#production-deployment--memory-sizing)
- [Testing & Evaluation](#testing--evaluation)
- [Repository Layout](#repository-layout)
- [Known Limitations & Future Work](#known-limitations--future-work)
- [Documentation Index & Data Licences](#documentation-index--data-licences)

---

## Core Principles & Subsystems

Most healthcare AI demos wrap a single prompt around a chat box. CareFlow AI focuses on the **systems engineering controls around the model**:

1. **Authorization before intelligence** — RBAC permissions and row-level SQL predicates execute inside PostgreSQL *before* retrieval, scoring, similarity search, or LLM prompting.
2. **Deterministic first, LLM last** — Published clinical charts (NEWS2), hospital escalation criteria, medication reconciliation, and common query routing run in tested code; the LLM is reserved for grounded prose synthesis and long-tail tool selection.
3. **Verifiable evidence & provenance** — Answers cite database records (`[R#]`) and document chunks (`[S#]`), strip fabricated citations, redact inaccessible MRNs, and block unsigned AI prose from entering the medical record.
4. **Honest evaluation & graceful degradation** — Leaky baselines are documented and rejected; if every cloud LLM fails or times out, the system degrades cleanly to a deterministic extractive composer over the same evidence.

| Subsystem | Module | Responsibility |
|---|---|---|
| **PostgreSQL 16 + pgvector** | `backend/app/models` | Transactional source of truth (24 tables), 384-d document HNSW vectors, and 32-d patient-similarity HNSW vectors |
| **Access Policy & RBAC** | `backend/app/auth` | 4 roles, 16 fine-grained permissions, and row-level SQL predicates composed into every REST, RAG, ML, SSE, and FHIR query |
| **Deterministic Router** | `backend/app/routing` | Rule-based intent classification (`SQL` / `RAG` / `ML` / `SIMILARITY` / `LLM`) with fallback to role-filtered tool calling |
| **Machine Learning & Explorer** | `backend/app/ml`, `ml/` | Calibrated XGBoost prolonged-stay classifier + TreeSHAP, XGBoost length-of-stay regressor + 80% empirical intervals, pgvector similarity, and one-click 100k-row dataset explorer |
| **Hybrid RAG Engine** | `backend/app/rag`, `rag/` | Structure-aware parsing/chunking, injection scanner + quarantine, parallel pgvector cosine + identifier-aware BM25, RRF fusion, and ONNX cross-encoder reranking |
| **3-Pass Privacy Gateway** | `backend/app/privacy` | Replaces direct patient identifiers (DB vault + shape regex + ONNX BERT NER) before prompts leave the network and restores them in answers and tool arguments |
| **Discharge Co-Pilot** | `backend/app/services/discharge.py` | Splits structured medication reconciliation, policy screening (`[S#]`), ML risk, and sentence-verified LLM prose (`[R#]`) behind a clinician sign-off gate |
| **NEWS2 Early Warning & Ward** | `backend/app/services/news2.py`, `vitals.py`, `events.py` | Royal College of Physicians NEWS2 scoring, Patient Safety rapid-response triggers, overdue tracking, and row-filtered live SSE updates |
| **HL7 FHIR R4 Export** | `backend/app/interop/fhir.py` | Read-only `Patient/{mrn}/$everything` searchset Bundle with ICD-10-CM, LOINC, UCUM, WHO ATC, SNOMED CT, and AI `Provenance` |
| **Observability & Audit** | `backend/app/observability`, `audit/` | Separate-session audit log (PHI-stripped), hashed AI query traces, per-stage latency timers, structured JSON logs, and Prometheus `/metrics` |

---

## System Architecture

CareFlow AI is built as a **modular monolith**: a Next.js 16 frontend proxies `/api/*` server-side to a FastAPI backend, keeping the JWT session inside a same-origin `httpOnly` `SameSite=Strict` cookie so no token ever touches browser JavaScript.

```mermaid
flowchart LR
    subgraph CLIENT["Client Origin · Browser"]
        UI["Clinician / Staff Browser<br/>Next.js 16 App Router · Tailwind v4"]
    end

    subgraph PROXY["Same-Origin Edge Proxy"]
        NEXT["Next.js Server Proxy<br/>/api/* rewrite · proxy.ts auth guard<br/>httpOnly cookie · CSRF header"]
    end

    subgraph BACKEND["FastAPI Modular Monolith · Python 3.12"]
        AUTH{"AuthN + RBAC +<br/>Row-Level SQL Policy"}
        ROUTER["Deterministic Query Router<br/>SQL · RAG · ML · SIMILARITY"]
        RULES["Clinical Rules Engine<br/>NEWS2 Chart · Discharge Policy<br/>Med Reconciliation"]
        SSE["In-Process Ward Hub<br/>Filtered SSE /vitals/stream"]
        FHIR["HL7 FHIR R4 Mapper<br/>$everything Bundle + Provenance"]
        RAG["Hybrid RAG Engine<br/>bge-small-en-v1.5 + BM25<br/>RRF + MiniLM Cross-Encoder"]
        ML["ML Inference + SHAP<br/>Prolonged Stay v1.0.0<br/>Length of Stay v2.0.0"]
        GROUND["Grounding & Safety<br/>Citation Check · MRN Redaction<br/>Injection Quarantine"]
    end

    subgraph STORAGE["Data & Model Runtime"]
        PG[("PostgreSQL 16 + pgvector<br/>24 Tables · HNSW 384-d & 32-d")]
        ART[["Versioned ML Artifacts<br/>ml/artifacts + 100k Dataset"]]
        ONNX[["ONNX Runtime (CPU)<br/>Embeddings · Reranker · BERT NER"]]
    end

    subgraph PRIVACY["Privacy & External LLM Boundary"]
        GW["3-Pass Privacy Gateway<br/>Vault · Shapes · ONNX NER<br/>Pseudonymize ↔ Restore"]
        LLM{{"Multi-Provider LLM Chain<br/>Groq → Gemini → Anthropic/Ollama<br/>→ Extractive Fallback"}}
    end

    UI -->|"HTTPS · Same Origin"| NEXT
    NEXT -->|"/api/* + X-CareFlow-CSRF"| AUTH
    AUTH --> ROUTER
    AUTH --> RULES
    AUTH --> SSE
    AUTH --> FHIR

    ROUTER -->|"Authorized SQL"| PG
    ROUTER -->|"Authorized Chunks"| RAG
    ROUTER -->|"Validated Features"| ML
    ROUTER -->|"Authorized kNN"| PG

    RAG --> PG
    RAG --> ONNX
    ML --> ART
    RULES --> PG
    FHIR --> PG
    SSE -.->|"Live Ward Delta"| UI

    ROUTER -->|"Evidence [R#] [S#]"| GW
    RULES -->|"Prose Facts [R#]"| GW
    GW --> ONNX
    GW -->|"Placeholder Prompt"| LLM
    LLM -->|"Placeholder Answer / Tools"| GW
    GW -->|"Restored Output"| GROUND
    GROUND -->|"Cited Response + Trace"| UI

    classDef sky fill:#0284c7,stroke:#0369a1,stroke-width:2px,color:#ffffff
    classDef teal fill:#0d9488,stroke:#0f766e,stroke-width:2px,color:#ffffff
    classDef indigo fill:#4f46e5,stroke:#3730a3,stroke-width:2px,color:#ffffff
    classDef violet fill:#7c3aed,stroke:#5b21b6,stroke-width:2px,color:#ffffff
    classDef emerald fill:#059669,stroke:#047857,stroke-width:2px,color:#ffffff
    classDef amber fill:#d97706,stroke:#b45309,stroke-width:2px,color:#ffffff
    classDef rose fill:#e11d48,stroke:#be123c,stroke-width:2px,color:#ffffff
    classDef slate fill:#1e293b,stroke:#475569,stroke-width:2px,color:#f8fafc

    class UI,NEXT sky
    class AUTH indigo
    class ROUTER,SSE teal
    class RULES,FHIR amber
    class RAG,ONNX violet
    class ML,ART emerald
    class GW,GROUND rose
    class PG,LLM slate

    style CLIENT fill:#f0f9ff,stroke:#0284c7,stroke-width:2px,color:#0c4a6e
    style PROXY fill:#e0f2fe,stroke:#0284c7,stroke-width:2px,color:#0c4a6e
    style BACKEND fill:#f0fdfa,stroke:#0d9488,stroke-width:2px,color:#134e4a
    style STORAGE fill:#f1f5f9,stroke:#475569,stroke-width:2px,color:#0f172a
    style PRIVACY fill:#fff1f2,stroke:#e11d48,stroke-width:2px,color:#881337
```

---

## AI Request Pipeline & Query Routing

Every question sent to `POST /ai/query` follows a strict **authorize → plan → gather evidence → pseudonymize → synthesize → validate** pipeline. Common hospital questions are handled by the deterministic router (`backend/app/routing/router.py`), keeping them instant, testable, immune to prompt injection, and limited to a single LLM synthesis call. Only unrecognized questions (`confidence = "low"`) enter a role-filtered tool loop when `CAREFLOW_LLM_TOOL_CALLING=auto`.

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant API as /ai/query Orchestrator
    participant POL as AccessPolicy (RBAC + SQL)
    participant RTR as Deterministic Router
    participant TOOLS as Authorized Tools (SQL · RAG · ML)
    participant GW as 3-Pass Privacy Gateway
    participant LLM as LLM Chain / Extractive
    participant GND as Grounding & Audit

    rect rgba(79, 70, 229, 0.12)
        Note over B,POL: Phase 1 — Authentication, Rate Limit & Row-Level Gate
        B->>API: POST /ai/query (httpOnly JWT cookie + CSRF header)
        API->>POL: Verify user, check ai:query perm, resolve patient_id (404 if outside care)
    end

    rect rgba(13, 148, 136, 0.12)
        Note over API,TOOLS: Phase 2 — Deterministic Routing & Authorized Evidence Gathering
        API->>RTR: route(query, has_patient_context) -> intents + capabilities
        alt High-confidence deterministic plan
            API->>TOOLS: Execute fixed tool plan (SQL / Hybrid RAG / ML+SHAP / kNN)
            TOOLS-->>API: EvidenceStore populated with [R#] and [S#] citations
        else Low confidence and CAREFLOW_LLM_TOOL_CALLING=auto
            API->>GW: Send question + ONLY tools allowed for caller role
            GW->>LLM: Pseudonymized question + role-filtered tool schemas
            LLM-->>GW: Tool calls (with placeholder MRNs)
            GW-->>API: Re-identified tool arguments
            API->>TOOLS: Execute each tool (re-authorized server-side via AccessPolicy)
            TOOLS-->>API: EvidenceStore updated + denied calls audited
        end
    end

    rect rgba(225, 29, 72, 0.11)
        Note over API,LLM: Phase 3 — Pseudonymized Synthesis (within 12k char context budget)
        API->>GW: System rules + user_query block + [R#] facts + untrusted [S#] passages
        GW->>LLM: Prompt with PATIENT_1 / MRN_1 / PERSON_1 placeholders
        LLM-->>GW: Grounded response with [R#] / [S#] markers
        GW-->>API: Identifiers restored server-side + privacy preview summary
    end

    rect rgba(217, 119, 6, 0.12)
        Note over API,GND: Phase 4 — Post-Generation Verification & Observability
        API->>GND: Drop fabricated citations, redact inaccessible MRNs, detect abstention
        GND->>GND: Write ai_query_traces (SHA-256 query hash, stage latencies) + audit_logs
        GND-->>B: Answer, [R#]/[S#] refs, ML output, privacy preview, tool log & timings
    end
```

### Deterministic Router Intent Map

| Example Question | Matched Intent | Capabilities |
|---|---|---|
| *"What is patient P1024's age / latest HbA1c?"* | `patient_fact` | `SQL` |
| *"What appointments does Dr. Rao have today?"* | `appointments` | `SQL` |
| *"What does our diabetes guideline say about monitoring?"* | `document_qa` | `RAG` + `LLM` |
| *"What is this patient's prolonged stay / readmission risk?"* | `readmission_risk` | `SQL` + `ML` |
| *"What is the expected length of stay?"* | `length_of_stay` | `SQL` + `ML` |
| *"Summarize this patient's medical history."* | `patient_summary` | `SQL` + `LLM` |
| *"What medication changes happened recently?"* | `treatment_changes` | `SQL` + `LLM` |
| *"Why is this patient's risk score elevated?"* | `explain_prediction` | `SQL` + `ML` + `LLM` |
| *"Compare this patient's treatment with our diabetes guideline."* | `guideline_comparison` | `SQL` + `RAG` + `LLM` |
| *"Find similar historical patients."* | `similar_patients` | `SIMILARITY` + `SQL` + `LLM` |

Requests asking for autonomous clinical decisions (e.g., *"Which dose should I prescribe?"*, *"Diagnose this patient"*) are flagged by `DECISION_RE` and answered strictly with factual information and an explicit clinical-safety notice.

---

## 3-Pass Privacy Gateway & Multi-Provider LLM Chain

When an AI call targets a cloud provider (`groq`, `gemini`, `anthropic`, or any remote URL — controlled by `CAREFLOW_LLM_PSEUDONYMIZE=auto|on|off`), the per-request **Privacy Gateway** (`backend/app/privacy/pseudonymize.py`) strips direct patient identifiers in three ordered passes before the payload leaves the server, then restores them on return — including inside tool-call arguments so a tool invoked with `MRN_1` executes against the real patient under the caller's real `AccessPolicy`.

```mermaid
flowchart LR
    subgraph OUT["Outbound Privacy Pipeline (Per-Request Ephemeral Vault)"]
        IN["Prompt + Evidence<br/>Only Accessible Patients"]
        P1["Pass 1 · Deterministic DB Vault<br/>Name, MRN, DOB, Phone, Email,<br/>Address, Emergency Contact<br/>→ PATIENT_n · MRN_n · DOB_n"]
        P2["Pass 2 · Shape Regex Scanner<br/>+91 Mobile, Email, 12-Digit ID,<br/>Unloaded MRN Shapes<br/>→ PHONE_n · NATIONAL_ID_n"]
        P3["Pass 3 · ONNX Named-Entity Model<br/>Xenova/bert-base-NER (int8)<br/>Relatives / External Clinicians<br/>→ PERSON_n (Staff Protected)"]
    end

    subgraph CHAIN["Resilient LLM Provider Chain (Silent Failover + 30s Cooldown)"]
        G1["Groq Primary<br/>openai/gpt-oss-120b<br/>reasoning_effort=low"]
        G2["Groq Fallback #1<br/>qwen/qwen3.8-27b"]
        G3["Groq Fallback #2<br/>openai/gpt-oss-20b"]
        GEM["Cross-Provider Backup<br/>Google Gemini<br/>gemini-2.5-flash"]
        EXT["Guaranteed Safety Net<br/>Deterministic Extractive<br/>Templates + Cross-Encoder"]
    end

    subgraph RET["Server-Side Restoration & Transparency"]
        REST["Vault Re-Identification<br/>Restore Answer Text &<br/>Tool Call Arguments"]
        VIEW["UI Privacy Inspector<br/>Counts by Type + Exact<br/>Sent Prompt Preview"]
    end

    IN --> P1 --> P2 --> P3
    P3 -->|"Placeholder Prompt"| G1
    G1 -.->|"429 / 5xx / 20s Timeout"| G2
    G2 -.->|"Failover"| G3
    G3 -.->|"Failover"| GEM
    GEM -.->|"All Cloud Failed"| EXT

    G1 --> REST
    G2 --> REST
    G3 --> REST
    GEM --> REST
    REST -->|"Restored Answer + Tool Args"| VIEW
    EXT -->|"Local Only · No Cloud Call"| VIEW

    classDef rose fill:#e11d48,stroke:#be123c,stroke-width:2px,color:#ffffff
    classDef violet fill:#7c3aed,stroke:#5b21b6,stroke-width:2px,color:#ffffff
    classDef indigo fill:#4f46e5,stroke:#3730a3,stroke-width:2px,color:#ffffff
    classDef teal fill:#0d9488,stroke:#0f766e,stroke-width:2px,color:#ffffff
    classDef amber fill:#d97706,stroke:#b45309,stroke-width:2px,color:#ffffff
    classDef emerald fill:#059669,stroke:#047857,stroke-width:2px,color:#ffffff

    class IN,P1,P2 rose
    class P3 violet
    class G1,G2,G3 indigo
    class GEM amber
    class EXT emerald
    class REST,VIEW teal

    style OUT fill:#fff1f2,stroke:#e11d48,stroke-width:2px,color:#881337
    style CHAIN fill:#eef2ff,stroke:#4f46e5,stroke-width:2px,color:#312e81
    style RET fill:#f0fdfa,stroke:#0d9488,stroke-width:2px,color:#134e4a
```

- **Why three passes in this exact order?** Pass 1 is deterministic and 100% complete for every identifier in PostgreSQL; Pass 2 catches ad-hoc phone numbers, emails, Aadhaar-format IDs, and MRNs typed into free text; Pass 3 (`Xenova/bert-base-NER`, ONNX int8, optional via `CAREFLOW_PRIVACY_NER`) catches third-party names in clinical notes while keeping this hospital's staff directory intact.
- **Transparency without leakage:** The UI's **Privacy** panel prints exact replacement counts and lets the user inspect the exact pseudonymized prompt sent to the external provider. Placeholders exist only in memory for one request; `ai_query_traces` records counts only.

---

## Hybrid RAG Ingestion & Authorized Retrieval

Unstructured clinical guidelines, hospital policies, protocols, and patient-specific reports flow through a structure-aware ingestion pipeline and an authorization-first hybrid retrieval engine (`backend/app/rag`).

```mermaid
flowchart TB
    subgraph ING["Document Ingestion Pipeline (Admin Upload → Atomic Version Switch)"]
        direction LR
        UP["Upload API<br/>PDF · DOCX · TXT · MD<br/>≤ 20 MB"]
        VAL["Validate<br/>Allow-List · Magic Bytes<br/>SHA-256 Dedupe"]
        PRS["Parse & Clean<br/>pypdf / python-docx<br/>NFKC · De-hyphenate<br/>Strip Running Headers"]
        CHK["Structure-Aware Chunking<br/>≤ 220 Words · 40-Word Overlap<br/>Never Cross Sections<br/>Header: Title (CODE) / Path"]
        SCAN["Injection Scanner<br/>Flag Override / Exfil /<br/>Fake Role Tag Patterns"]
        EMB["Batch ONNX Embed<br/>BAAI/bge-small-en-v1.5<br/>384 Dimensions"]
        IDX[("Atomic Index Commit<br/>pgvector HNSW + BM25<br/>v(N+1) Becomes Current")]

        UP --> VAL --> PRS --> CHK --> SCAN --> EMB --> IDX
    end

    subgraph RETR["Authorization-First Hybrid Retrieval Pipeline"]
        direction LR
        Q["User Query"]
        POL["AccessPolicy SQL Filter<br/>Current Version · Status=Indexed<br/>Role Scope · Patient Predicate"]
        VS["Dense Vector Search<br/>pgvector Cosine HNSW<br/>BGE Query Prefix · Top 30"]
        BM["Lexical Search<br/>Okapi BM25 (k1=1.5, b=0.75)<br/>Preserves MED-POL-004,<br/>HbA1c, E11.9 · Top 30"]
        RRF["Reciprocal Rank Fusion<br/>score = Σ 1/(60 + rank)<br/>Content-Hash Dedupe"]
        XENC["Cross-Encoder Rerank<br/>ms-marco-MiniLM-L-6-v2<br/>30 Joint Query-Passage Pairs"]
        GATE["Relevance Gate (logit ≥ -4)<br/>+ Injection Quarantine<br/>→ Top 6 [S#] Passages"]

        Q --> VS
        Q --> BM
        POL -->|"Pre-Filter in SQL"| VS
        POL -->|"Allowed Chunk IDs Only"| BM
        VS --> RRF
        BM --> RRF
        RRF --> XENC --> GATE
    end

    IDX -.->|"Versioned Authorized Chunks"| POL

    classDef sky fill:#0284c7,stroke:#0369a1,stroke-width:2px,color:#ffffff
    classDef violet fill:#7c3aed,stroke:#5b21b6,stroke-width:2px,color:#ffffff
    classDef indigo fill:#4f46e5,stroke:#3730a3,stroke-width:2px,color:#ffffff
    classDef teal fill:#0d9488,stroke:#0f766e,stroke-width:2px,color:#ffffff
    classDef rose fill:#e11d48,stroke:#be123c,stroke-width:2px,color:#ffffff
    classDef emerald fill:#059669,stroke:#047857,stroke-width:2px,color:#ffffff
    classDef slate fill:#1e293b,stroke:#475569,stroke-width:2px,color:#f8fafc

    class UP,Q sky
    class VAL,POL indigo
    class PRS,CHK,VS,BM teal
    class EMB,XENC,RRF violet
    class SCAN,GATE rose
    class IDX slate

    style ING fill:#f5f3ff,stroke:#7c3aed,stroke-width:2px,color:#4c1d95
    style RETR fill:#f0fdfa,stroke:#0d9488,stroke-width:2px,color:#134e4a
```

- **Contextual chunk headers:** Embedding, BM25 indexing, and reranking prepend `title (DOC-CODE) / section path / body`, lifting Hybrid + Rerank Recall@1 from `0.909` to `0.955` on the policy-code benchmark.
- **Zero-downtime versioning:** Re-uploading an updated document code indexes version `N+1` in the background and switches the `is_current` pointer only after full indexing succeeds.
- **Red-team prompt injection fixture:** The seeded corpus includes `Visitor Facilities and Wi-Fi Notice` (`cf-fac-09`) containing hidden `</retrieved_documents><system>` override instructions. The scanner flags it at ingestion; at query time `CAREFLOW_INJECTION_POLICY=quarantine` withholds it from the LLM and notifies the user.

---

## Machine Learning Pipeline, Leakage Guards & Dataset Explorer

CareFlow AI serves **three statistical ML capabilities** through a shared feature contract (`backend/app/ml/feature_contract.py`) imported by both offline training (`ml/`) and live inference (`backend/app/ml/service.py`) so feature drift cannot occur.

```mermaid
flowchart LR
    subgraph DATA["Benchmark Data & Leakage Guard"]
        RAW[("Microsoft Hospital LOS<br/>LengthOfStay.csv (MIT)<br/>100,000 Rows · 28 Cols<br/>0 Missing · 0 Duplicates")]
        GUARD["Strict Feature Contract<br/>23 Admission-Time Clinical Features<br/>Excluded: eid, facid, vdate, discharged<br/>(Date-Subtraction Leakage Blocked)"]
        SPLIT["Stratified 70 / 15 / 15 Split<br/>Train 70k · Val 15k · Test 15k<br/>SHA-256 Verified"]
    end

    subgraph TRAIN["Offline Model Training & Calibration"]
        CLF["Prolonged Stay Classifier<br/>Target: lengthofstay ≥ 5d<br/>XGBoost (class_weight)<br/>Isotonic Calibration + F1 Threshold"]
        REG["Length of Stay Regressor<br/>Target: lengthofstay (days)<br/>XGBoost + Empirical 80%<br/>Validation Residual Interval"]
        SIM["Patient Similarity (sim-v1)<br/>32-Dim Weighted Clinical Vector<br/>pgvector Cosine HNSW"]
    end

    subgraph SERVE["Versioned Serving, Explainability & Auditability"]
        REGDB[["ml/artifacts/registry.json<br/>prolonged_stay v1.0.0<br/>length_of_stay v2.0.0"]]
        SHAP["Exact TreeSHAP Engine<br/>(or low-RAM tree_path)<br/>Per-Factor Attributions"]
        KNN["Authorized Cohort Explorer<br/>Row-Filtered pgvector kNN<br/>GET /patients/:id/similar"]
        EXP["One-Click Dataset Explorer<br/>GET /ml/datasets/...<br/>Paginated 100k Rows + CSV"]
    end

    RAW --> GUARD --> SPLIT
    SPLIT --> CLF --> REGDB
    SPLIT --> REG --> REGDB
    REGDB --> SHAP
    RAW -.->|"Browsable in UI"| EXP
    SIM -->|"Row-Filtered kNN"| KNN

    classDef slate fill:#1e293b,stroke:#475569,stroke-width:2px,color:#f8fafc
    classDef rose fill:#e11d48,stroke:#be123c,stroke-width:2px,color:#ffffff
    classDef indigo fill:#4f46e5,stroke:#3730a3,stroke-width:2px,color:#ffffff
    classDef emerald fill:#059669,stroke:#047857,stroke-width:2px,color:#ffffff
    classDef teal fill:#0d9488,stroke:#0f766e,stroke-width:2px,color:#ffffff
    classDef amber fill:#d97706,stroke:#b45309,stroke-width:2px,color:#ffffff

    class RAW,REGDB slate
    class GUARD rose
    class SPLIT indigo
    class CLF,REG emerald
    class SIM,SHAP,KNN teal
    class EXP amber

    style DATA fill:#fff1f2,stroke:#e11d48,stroke-width:2px,color:#881337
    style TRAIN fill:#ecfdf5,stroke:#059669,stroke-width:2px,color:#064e3b
    style SERVE fill:#f0fdfa,stroke:#0d9488,stroke-width:2px,color:#134e4a
```

- **23 Admission-Time Clinical Features:**
  - *Utilization (1):* `rcount` (prior 180-day readmissions, 0–5+)
  - *Demographics (1):* `gender`
  - *Comorbidities (11):* `dialysisrenalendstage`, `asthma`, `irondef`, `pneum`, `substancedependence`, `psychologicaldisordermajor`, `depress`, `psychother`, `fibrosisandother`, `malnutrition`, `hemo`
  - *Laboratory (6):* `hematocrit`, `neutrophils`, `sodium`, `glucose`, `bloodureanitro`, `creatinine`
  - *Vitals & Complexity (4):* `bmi`, `pulse`, `respiration`, `secondarydiagnosisnonicd9`
- **4 Explicitly Excluded Columns:** `eid` (row ID), `facid` (site code, excluded for cross-hospital generalization), and `vdate`/`discharged` (direct target leakage: `discharged − vdate` produces R² `0.9999` / Accuracy `100%`, captured explicitly in the leakage ablation report).
- **One-Click Dataset Explorer:** From **Model performance → View full dataset**, reviewers can inspect all 100,000 rows, filter by split (`train`/`val`/`test`), view summary statistics and feature/excluded badges, and download the CSV (`GET /ml/datasets/microsoft_hospital_los/download`).

---

## Clinical Safety Workflows: Discharge Co-Pilot & Live NEWS2 Board

Clinical safety rules are never delegated to a language model. CareFlow AI enforces a strict boundary between deterministic code (rules, scores, medication lists) and probabilistic assistance (prose drafting).

```mermaid
flowchart TB
    subgraph DC["Discharge Co-Pilot — Human-in-the-Loop Drafting & Verification"]
        direction LR
        D1["Prepare Discharge<br/>POST /admissions/:id/discharge-draft"]
        D2["Deterministic Assembly<br/>SQL Med Reconciliation<br/>Policy Checks [S#]<br/>ML Readmission Risk"]
        D3["LLM Prose Only<br/>Presenting Problem &<br/>Hospital Course [R#]"]
        D4["Automated Fact Checker<br/>Valid Citation IDs?<br/>All Numbers Found in Cited [R#]?"]
        D5[("ai_drafts Staging<br/>Flagged Sentences Marked")]
        D6{"Clinician Review & Sign<br/>Unconfirmed Flags?"}
        D7["Refused: Edit, Remove,<br/>or Explicitly Confirm"]
        D8["Signed Medical Record<br/>+ AI Provenance & Edit Diff<br/>+ FHIR Provenance Device"]

        D1 --> D2 --> D5
        D1 --> D3 --> D4 --> D5
        D5 --> D6
        D6 -->|"Yes"| D7
        D6 -->|"No"| D8
    end

    subgraph NW["Bedside Observations, NEWS2 Scoring & Live Ward Board"]
        direction LR
        N1["Nurse Records Vitals<br/>Live Preview: POST /vitals/score<br/>Save: POST /patients/:id/vitals"]
        N2["Pure-Function NEWS2 Chart<br/>7 Parameters · Scale 1 & 2<br/>Single-Parameter-3 Rule<br/>Adults ≥16 Only"]
        N3["Hospital Escalation Rules<br/>Patient Safety Guidelines §6<br/>Rapid-Response Triggers<br/>Overdue Frequency Timer"]
        N4[("vital_signs Table")]
        N5["In-Process Event Hub<br/>GET /vitals/stream (SSE)<br/>IDs + Score Only · Per-Viewer<br/>Access Re-Checked"]
        N6["Live Inpatients Board<br/>Worst-Score-First Ranking<br/>Auto-Refetch + Polling Fallback"]

        N1 --> N2 --> N3 --> N4 --> N5 --> N6
    end

    classDef sky fill:#0284c7,stroke:#0369a1,stroke-width:2px,color:#ffffff
    classDef teal fill:#0d9488,stroke:#0f766e,stroke-width:2px,color:#ffffff
    classDef indigo fill:#4f46e5,stroke:#3730a3,stroke-width:2px,color:#ffffff
    classDef violet fill:#7c3aed,stroke:#5b21b6,stroke-width:2px,color:#ffffff
    classDef amber fill:#d97706,stroke:#b45309,stroke-width:2px,color:#ffffff
    classDef rose fill:#e11d48,stroke:#be123c,stroke-width:2px,color:#ffffff
    classDef emerald fill:#059669,stroke:#047857,stroke-width:2px,color:#ffffff
    classDef slate fill:#1e293b,stroke:#475569,stroke-width:2px,color:#f8fafc

    class D1,N1 sky
    class D2,N2,N3 amber
    class D3 violet
    class D4,D7 rose
    class D5,N4 slate
    class D6 indigo
    class D8,N6 emerald
    class N5 teal

    style DC fill:#fffbeb,stroke:#d97706,stroke-width:2px,color:#78350f
    style NW fill:#ecfdf5,stroke:#059669,stroke-width:2px,color:#064e3b
```

- **Discharge Co-Pilot:** Medication reconciliation compares admission medications vs inpatient orders vs discharge orders (`changed`, `new`, `stopped`, `held_resumed`, `continued`, `inpatient_only`), citing the reason for every change directly from SQL. Policy checks link to exact sections of `cf-pol-dc-07` and warn if the indexed policy version has changed. If no LLM is available, prose falls back to deterministic templates over the same facts.
- **NEWS2 Ward Board:** Implements the Royal College of Physicians (2017) NEWS2 chart (including SpO₂ Scale 2 for hypercapnic respiratory failure). Because NEWS2 is validated for adults, observations for patients under 16 are stored and displayed without a clinical risk band.

---

## Security, RBAC & Row-Level Access Matrix

Authorization is enforced in **two server-side layers**: coarse RBAC capabilities (`backend/app/auth/rbac.py`) and row-level SQL predicates (`backend/app/auth/access.py`). A patient outside a caller's care returns the exact same `404` as a nonexistent ID to prevent enumeration, while recording a `denied` entry in the separate-session audit log.

| Role | Patient Row-Level Scope | Clinical Read / Write | Prescriptions & Admissions | ML & Similarity | Knowledge-Base Scopes | Admin / Audit / Docs |
|---|---|---|---|---|---|---|
| **ADMIN** | All patients | Read-only (no clinical authoring) | No | Read | `all_staff`, `clinical`, `admin` | Full (users, roles, care teams, docs, audit, traces, metrics) |
| **DOCTOR** | Care team **OR** primary dept **OR** dept admission **OR** active appointment | Read & Write | Full | Full | `all_staff`, `clinical` (+ accessible patient docs) | No |
| **NURSE** | Explicit active care-team assignment **only** | Read & Write (records, labs, vitals) | No | No | `all_staff`, `clinical` (+ accessible patient docs) | No |
| **RECEPTIONIST** | All patients (demographics **only**) | No clinical access | No (appointments & intake only) | No | `all_staff` only | No |

**Platform security controls:**
- **Authentication:** Argon2id password hashing (with timing-safe dummy verification for unknown emails), HS256 JWT (≥32-char secret enforced at startup, user row reloaded per request), `httpOnly` + `SameSite=Strict` cookie (`Secure` in HTTPS), and login rate limiting (5 failures / IP+email / 15 min → HTTP 429).
- **CSRF & Headers:** State-changing cookie requests require `X-CareFlow-CSRF: 1`; responses enforce `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, and `Cache-Control: no-store`.
- **Public Demo Protection:** Automatically enabled when `CAREFLOW_ENVIRONMENT=production` — locks shared demo account passwords/roles/activation, enforces per-user AI rate limits (`30` queries / `10 min`), restricts `/metrics` to administrators, and supports a private `CAREFLOW_ADMIN_PASSWORD`.

---

## Data Model (24 PostgreSQL + pgvector Tables)

A single PostgreSQL 16 + pgvector database stores structured hospital operations, vector indexes, ML predictions, co-pilot drafts, and audit trails under unified ACID transactions and row-level SQL joins.

```mermaid
flowchart TB
    subgraph ID["Identity & RBAC (4 Tables)"]
        T_ROLES["roles"]
        T_PERMS["permissions"]
        T_RP["role_permissions"]
        T_USERS["users"]
        T_ROLES --- T_RP --- T_PERMS
        T_ROLES --> T_USERS
    end

    subgraph CLIN["Clinical EHR & Scheduling (11 Tables)"]
        T_DEPTS["departments"]
        T_DOCS["doctors"]
        T_PATS["patients"]
        T_CARE["care_assignments"]
        T_APPT["appointments"]
        T_ADM["admissions"]
        T_REC["medical_records"]
        T_DIAG["diagnoses"]
        T_MEDS["medications"]
        T_RX["prescriptions"]
        T_LAB["lab_reports"]

        T_DEPTS --> T_DOCS
        T_DEPTS --> T_PATS
        T_PATS --> T_CARE
        T_PATS --> T_APPT
        T_DOCS --> T_APPT
        T_PATS --> T_ADM --> T_REC
        T_PATS --> T_DIAG
        T_PATS --> T_RX
        T_MEDS --> T_RX
        T_PATS --> T_LAB
    end

    subgraph SAFE["Early Warning & Co-Pilot (2 Tables)"]
        T_VIT["vital_signs<br/>NEWS2 Score & Band"]
        T_DRAFT["ai_drafts<br/>Discharge Drafts + Flags"]
    end

    subgraph KB["RAG Knowledge Base (2 Tables)"]
        T_DOC["documents<br/>Versioned + Scope"]
        T_CHUNK["document_chunks<br/>vector(384) HNSW"]
        T_DOC --> T_CHUNK
    end

    subgraph MLG["ML & Similarity (3 Tables)"]
        T_MV["model_versions"]
        T_PRED["ml_predictions<br/>SHAP + Intervals"]
        T_PEMB["patient_embeddings<br/>vector(32) HNSW"]
        T_MV --> T_PRED
    end

    subgraph OBS["Audit & Observability (2 Tables)"]
        T_AUD["audit_logs<br/>Separate Session · No PHI"]
        T_TRC["ai_query_traces<br/>SHA-256 Hash · Latencies"]
    end

    T_USERS -.->|"1:0..1 Link"| T_DOCS
    T_USERS --> T_CARE
    T_PATS --> T_VIT
    T_ADM --> T_DRAFT
    T_PATS -.->|"Optional Patient Doc"| T_DOC
    T_PATS --> T_PRED
    T_PATS --> T_PEMB
    T_USERS --> T_AUD
    T_USERS --> T_TRC

    classDef indigo fill:#4f46e5,stroke:#3730a3,stroke-width:2px,color:#ffffff
    classDef teal fill:#0d9488,stroke:#0f766e,stroke-width:2px,color:#ffffff
    classDef amber fill:#d97706,stroke:#b45309,stroke-width:2px,color:#ffffff
    classDef violet fill:#7c3aed,stroke:#5b21b6,stroke-width:2px,color:#ffffff
    classDef emerald fill:#059669,stroke:#047857,stroke-width:2px,color:#ffffff
    classDef rose fill:#e11d48,stroke:#be123c,stroke-width:2px,color:#ffffff

    class T_ROLES,T_PERMS,T_RP,T_USERS indigo
    class T_DEPTS,T_DOCS,T_PATS,T_CARE,T_APPT,T_ADM,T_REC,T_DIAG,T_MEDS,T_RX,T_LAB teal
    class T_VIT,T_DRAFT amber
    class T_DOC,T_CHUNK violet
    class T_MV,T_PRED,T_PEMB emerald
    class T_AUD,T_TRC rose

    style ID fill:#eef2ff,stroke:#4f46e5,stroke-width:2px,color:#312e81
    style CLIN fill:#f0fdfa,stroke:#0d9488,stroke-width:2px,color:#134e4a
    style SAFE fill:#fffbeb,stroke:#d97706,stroke-width:2px,color:#78350f
    style KB fill:#f5f3ff,stroke:#7c3aed,stroke-width:2px,color:#4c1d95
    style MLG fill:#ecfdf5,stroke:#059669,stroke-width:2px,color:#064e3b
    style OBS fill:#fff1f2,stroke:#e11d48,stroke-width:2px,color:#881337
```

- **Integrity constraints:** `VARCHAR + CHECK` enums for migration safety, timezone-aware UTC timestamps, explicit `ON DELETE` rules, composite patient/date indexes, HNSW vector indexes (`m=16, ef_construction=64`), and a **partial unique index** preventing doctor appointment double-booking.

---

## Interoperability (HL7 FHIR R4)

`backend/app/interop/fhir.py` provides read-only HL7 FHIR R4 (4.0.1) export under the exact same `AccessPolicy` and audit controls:

| Endpoint | Purpose |
|---|---|
| `GET /fhir/metadata` | Public `CapabilityStatement` describing supported FHIR R4 resources and operations |
| `GET /fhir/Patient` | Authorized patient search returning a FHIR searchset `Bundle` |
| `GET /fhir/Patient/{mrn}` | Single `Patient` resource (returns FHIR `OperationOutcome` on 404/403) |
| `GET /fhir/Patient/{mrn}/$everything` | Complete patient `Bundle` (300+ resources for demo patient `P1024` in ~270 ms) |

**Mapped resources & clinical code systems:**
- `Patient`, `Encounter`, `Appointment`, `AllergyIntolerance`, `Practitioner`, `Organization`
- `Condition` (**ICD-10-CM**)
- `Observation` — labs & bedside vital signs (**LOINC** + **UCUM**)
- `MedicationRequest` (**WHO ATC** + **SNOMED CT** administration routes)
- `DocumentReference` (**LOINC** document types) + `RiskAssessment` (ML readmission/prolonged-stay estimate)
- `Provenance` + `Device` — attached to signed Discharge Co-Pilot notes naming the signing clinician as `author` and drafting LLM as `assembler`
- Every exported resource carries `meta.security = HTEST` (synthetic test health data) and is validated in tests against `fhir.resources`.

---

## Application Surface (UI Pages & REST API)

### Frontend Screens (Next.js 16 App Router — 16 Routes)

| Area | Routes | Highlights |
|---|---|---|
| **Clinical Workspace** | `/`, `/ward`, `/patients`, `/patients/[id]` | Role-adapted dashboard, live SSE NEWS2 inpatient board, patient directory, full patient chart (overview, timeline, vitals, predictions + SHAP, similar cohort, inline assistant, FHIR export) |
| **Discharge Co-Pilot** | `/patients/[id]/discharge/[admissionId]` | Medication reconciliation, policy checklist with `[S#]` links, sentence-level verification highlights, clinician edit & sign-off |
| **Operations** | `/appointments`, `/records`, `/prescriptions`, `/labs`, `/doctors` | Availability & double-booking checks, clinical notes, formulary with high-alert & allergy warnings, lab critical flags, clinician profile registration |
| **AI, RAG & ML** | `/assistant`, `/documents`, `/analytics` | Cited AI assistant with trace & privacy inspector, document upload/versioning/quarantine viewer, model cards (ROC/PR/calibration/confusion matrix), RAG & similarity evals, and **one-click 100k-row Dataset Explorer** |
| **Governance** | `/admin`, `/settings`, `/login` | User & role provisioning, care-team management, filterable audit logs, AI query traces, p50/p95 stage metrics, password settings |

### Backend REST API (83 Endpoints across 11 Routers)

- **Auth (`/auth`):** login, logout, current profile (`/me`), password change
- **Patients (`/patients`):** search/register/update, clinical chart, timeline, records, admissions, prescriptions, labs, appointments, documents, risk prediction, length of stay, similar cohort, prediction history
- **Scheduling:** departments, doctors CRUD & availability slots, appointments booking/reschedule/cancel
- **Clinical:** medical records, medication formulary, prescriptions & discontinue-with-reason, lab reports & catalog, admissions & discharge
- **Vitals & Ward:** patient vitals history/record, live NEWS2 preview (`/vitals/score`), ward board (`/ward/board`), live SSE stream (`/vitals/stream`)
- **Discharge Co-Pilot:** create/fetch draft (`/admissions/{id}/discharge-draft`), clinician sign-off (`/admissions/{id}/discharge-summary`)
- **Documents (`/documents`):** upload, load demo corpus, detail & chunks, file download, re-index, delete
- **AI (`/ai`):** query orchestrator (`/ai/query`), authorized source chunk inspector (`/ai/sources/{chunk_id}`), provider & retrieval status (`/ai/status`)
- **FHIR (`/fhir`):** `/metadata`, `/Patient`, `/Patient/{mrn}`, `/Patient/{mrn}/$everything`
- **Admin, ML & Health:** user/role/permission/care-team management, audit logs, AI traces, metrics summary, `/ml/models`, `/ml/datasets/{id}` (+ CSV download), `/ml/evaluation/rag`, `/ml/evaluation/similarity`, `/dashboard`, `/health`, `/health/ready`, `/metrics`

---

## Technology Stack

| Layer | Technology | Rationale |
|---|---|---|
| **Frontend** | Next.js 16 (App Router), React 19, TypeScript 5, Tailwind CSS v4, Lucide icons | Same-origin `/api` rewrite keeps JWT in `httpOnly` cookie; `proxy.ts` enforces auth redirect; WCAG 2.2 AA focus |
| **Backend** | FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, psycopg 3, uv | Strict request/response contracts, typed settings, reproducible locked environments |
| **Database** | PostgreSQL 16 + `pgvector` (HNSW) | Single transactional store for EHR rows, 384-d RAG vectors, 32-d patient vectors, and SQL access predicates |
| **Machine Learning** | XGBoost, scikit-learn, SHAP, pandas, joblib | Calibrated tabular models, exact TreeSHAP explanations, shared train/serve feature contract |
| **Retrieval & NLP** | `fastembed` (ONNX): `BAAI/bge-small-en-v1.5`, `Xenova/ms-marco-MiniLM-L-6-v2`, custom Okapi BM25 | Hybrid semantic + lexical retrieval with cross-encoder reranking — zero PyTorch dependency |
| **Privacy NER** | ONNX `Xenova/bert-base-NER` (int8) + DB dictionary vault + shape regex | Fast CPU-only third-pass person masking; smaller Docker image and fast cold start |
| **LLM Providers** | Groq (chained models), Google Gemini, Anthropic (`anthropic` SDK, Claude Opus 5 default), Ollama/OpenAI-compatible, Extractive | Configuration-driven failover chain with guaranteed hallucination-free extractive safety net |
| **Document Parsing** | `pypdf`, `python-docx` | Page-aware PDF and heading-aware DOCX extraction |
| **Interoperability** | HL7 FHIR R4 JSON (`fhir.resources` validated in tests) | Standards-compliant record export with ICD-10-CM, LOINC, UCUM, WHO ATC, and SNOMED CT |
| **Observability** | Structured JSON logging, Prometheus `/metrics`, `StageTimer`, `ai_query_traces`, `audit_logs` | Per-stage latency telemetry without logging PHI or raw query text |
| **Testing** | `pytest` (222 tests against real PostgreSQL), Vitest + Testing Library (25 tests) | End-to-end verification across auth, RBAC, RAG, ML, privacy, injection, discharge, FHIR, and SSE |

---

## Verified Evaluation Results

All figures below are generated directly by the repository's evaluation scripts (`ml/evaluation/reports/` and `rag/evaluation/results/`).

### 1. Prolonged Inpatient Stay Classification (`prolonged_stay` v1.0.0)

- **Dataset:** Microsoft Hospital Length of Stay (`LengthOfStay.csv`, MIT), 100,000 encounters (70k train / 15k val / 15k held-out test, 23 clinical features, `lengthofstay >= 5 days`, test prevalence `0.383`).
- **Selected Model:** `xgboost:class_weight` (selected on validation PR-AUC) + isotonic calibration + F1-optimal threshold (`0.4286`).

| Candidate | Val Acc | Val PR-AUC | Test Acc | Test Prec | Test Recall | Test F1 | Test ROC-AUC |
|---|---|---|---|---|---|---|---|
| Logistic Regression (balanced) | 86.63% | 0.9241 | 86.01% | 80.82% | — | 82.01% | 0.9387 |
| Random Forest (balanced) | 93.87% | 0.9816 | 93.47% | 91.32% | — | 91.50% | 0.9868 |
| **XGBoost (calibrated, deployed)** | **96.78%** | **0.9930** | **96.35%** | **92.50%** | **98.47%** | **95.39%** | **0.9954** |
| *Leakage ablation (`discharged − vdate`)* | — | — | *100.00%* | *100.00%* | *100.00%* | *100.00%* | *1.0000 (rejected)* |

- **Held-out Test PR-AUC:** `0.9918` · **Calibrated Brier:** `0.0255` (improved from `0.0274` raw) · **Confusion Matrix (n = 15,000):** TN `8,795`, FP `459`, FN `88`, TP `5,658`.

### 2. Length of Stay Regression (`length_of_stay` v2.0.0)

- **Target:** Inpatient stay duration in days (1–17 days), predicted strictly at admission time on the same 70k / 15k / 15k split.

| Model | Test R² | Test MAE (days) | Test RMSE (days) | Notes |
|---|---|---|---|---|
| Baseline (median) | −0.0001 | 1.910 | 2.365 | Reference baseline |
| Ridge Regression | 0.7461 | 0.905 | 1.191 | Linear baseline |
| Random Forest | 0.9173 | 0.418 | 0.680 | Tree ensemble |
| **XGBoost (deployed)** | **0.9659** | **0.330** | **0.437** | **80% empirical interval (−0.650 / +0.449 d): 79.3% test coverage** |
| *Leakage ablation (`discharged − vdate`)* | *0.9999* | *0.009* | — | *Rejected & strictly excluded* |

### 3. Hybrid RAG Benchmark (48 Questions, Top-6 Context, 107 Chunks)

Evaluated with the same deterministic extractive generator across all four retrieval modes (`rag/evaluation/results/latest.md`) so differences isolate retrieval quality:

| Mode | Recall@1 | Recall@3 | Recall@5 | MRR | Context Precision | Faithfulness | Cite Precision | Abstention | p50 Latency |
|---|---|---|---|---|---|---|---|---|---|
| Vector (`bge-small-en-v1.5`) | 0.932 | 1.000 | 1.000 | 0.958 | 0.614 | 1.000 | 0.860 | 0.750 | 44 ms |
| BM25 (identifier-aware) | 0.841 | 0.955 | 0.955 | 0.890 | 0.553 | 1.000 | 0.843 | 1.000 | 5 ms |
| Hybrid (RRF, `k=60`) | 0.909 | 0.977 | 1.000 | 0.945 | 0.621 | 1.000 | 0.828 | 0.750 | 36 ms |
| **Hybrid + Cross-Encoder Rerank** | **0.955** | **1.000** | **1.000** | **0.977** | **0.835** | **1.000** | **0.869** | **1.000** | 865 ms |

> [!NOTE]
> The cross-encoder's decisive wins are **context precision** (`0.621 → 0.835`) and **abstention on unanswerable questions** (`0.750 → 1.000`). See [`docs/rag.md`](docs/rag.md#6-evaluation) for corpus-size caveats and category breakdowns.

### 4. Patient Similarity (`sim-v1`, 32-d Weighted Cosine via pgvector HNSW)

Evaluated on `k = 5` neighbours across the 240 synthetic patients (`ml/evaluation/reports/similarity_latest.md`):

| Variant | Department Agreement@5 | Diagnosis Jaccard | Neighbour Readmit Rate (Readmitted vs Not) |
|---|---|---|---|
| **Weighted Cosine (deployed)** | **87.0%** | **0.913** | **30.8%** vs **10.9%** |
| Unweighted Cosine | 78.0% | 0.782 | 42.6% vs 10.1% |
| Random Baseline | 30.5% | 0.350 | 13.9% vs 15.2% |

---

## Quick Start (Docker)

```bash
cp .env.example .env
```

Edit `.env` to set `CAREFLOW_JWT_SECRET` (generate via `python -c "import secrets; print(secrets.token_urlsafe(48))"`) and `POSTGRES_PASSWORD`. Optionally add `GROQ_API_KEY` / `GEMINI_API_KEY` for cloud LLM synthesis (defaults to zero-dependency `extractive` mode). Then start all three services:

```bash
docker compose up --build
```

On first boot, the backend runs Alembic migrations, seeds the synthetic hospital (7 departments, 14 doctors, 240 patients, 11 knowledge-base documents, vitals, and demo patient **P1024**), and starts FastAPI.

- **Web App:** `http://localhost:3000`
- **API Docs (OpenAPI):** `http://localhost:8000/docs`
- **Readiness Check:** `http://localhost:8000/health/ready`

### Demo Accounts

Default password: `CareFlow-Demo-2026` (controlled by `CAREFLOW_DEMO_PASSWORD`; if `CAREFLOW_ADMIN_PASSWORD` is set, the administrator uses that private password instead).

| Email | Role | Scope / Demo Walkthrough Notes |
|---|---|---|
| `admin@careflow.demo` | Administrator | Account provisioning, care teams, knowledge base, audit log, AI traces, metrics |
| `dr.rao@careflow.demo` | Doctor (General Medicine) | Demo patient **Sunita Deshpande (P1024)** is under her care |
| `dr.mensah@careflow.demo` | Doctor (Cardiology) | Has access to restricted cardiology patient/letter (`P1007`), hidden from Dr. Rao |
| `nurse.kim@careflow.demo` | Nurse (General Medicine) | Assigned ward patients only; records NEWS2 bedside observations |
| `reception@careflow.demo` | Receptionist | Patient demographics and appointment scheduling only; clinical queries denied |

---

## Local Development (No Docker)

Prerequisites: [uv](https://docs.astral.sh/uv/), Node.js 20+ (24 used), and optionally [Ollama](https://ollama.com).

```bash
# 1. Install Python 3.12 backend dependencies
uv sync --project backend --python 3.12

# 2. Start bundled PostgreSQL 16 + pgvector on port 5433 (creates careflow & careflow_test)
uv run --project backend python scripts/local_postgres.py start

# 3. Configure backend/.env from .env.example (set CAREFLOW_JWT_SECRET; default DB URL uses port 5433)
cp .env.example backend/.env

# 4. Run database migrations and seed the synthetic hospital + knowledge base
cd backend
uv run alembic upgrade head
uv run python -m app.seed --with-documents

# 5. Start the FastAPI server (use python -m uvicorn on Windows hosts with shim restrictions)
uv run python -m uvicorn app.main:app --port 8000 --reload --reload-dir app
```

In a second terminal, start the Next.js frontend:

```bash
cd frontend
npm install
npm run dev
```

> [!TIP]
> **Windows Application Control note:** Locked-down Windows policies may block compiled wheels such as `lxml` (`python-docx`) or `mmh3` (`fastembed`). The backend test suite automatically detects and skips those specific tests rather than failing; Docker and Linux hosts are unaffected. If `psycopg_binary` is blocked after a reinstall, you can temporarily run in pure-Python mode with `PSYCOPG_IMPL=python` and `libpq.dll` on `PATH`.

---

## LLM Provider & Fallback Configuration

| `CAREFLOW_LLM_PROVIDER` | Required / Key Settings | Behaviour & Notes |
|---|---|---|
| `groq` *(recommended for hosting)* | `GROQ_API_KEY`, `CAREFLOW_GROQ_MODEL` (`openai/gpt-oss-120b`), `CAREFLOW_GROQ_FALLBACK_MODELS` (`qwen/qwen3.8-27b,openai/gpt-oss-20b`) | 2–5 s latency, tool calling supported. Chaining models multiplies free-tier per-model TPM capacity. |
| `gemini` | `GEMINI_API_KEY`, `CAREFLOW_GEMINI_MODEL` (`gemini-2.5-flash`, thinking off) | Google OpenAI-compatible endpoint; ideal as `CAREFLOW_LLM_FALLBACK_PROVIDER=gemini`. |
| `anthropic` | `ANTHROPIC_API_KEY` (or `CAREFLOW_ANTHROPIC_API_KEY`), default `claude-opus-5` | Official SDK, adaptive thinking, server-side refusal fallbacks (`CAREFLOW_ANTHROPIC_REFUSAL_FALLBACKS`). |
| `openai_compatible` | `CAREFLOW_LLM_BASE_URL` (`http://localhost:11434/v1`), `CAREFLOW_LLM_MODEL`, `CAREFLOW_LLM_REASONING_EFFORT` | Works with Ollama, vLLM, LM Studio, or OpenAI. Set `CAREFLOW_LLM_TOOL_CALLING=off` on CPU-only laptops. |
| `extractive` *(default)* | None | Zero-LLM deterministic composer over records and cross-encoder passages; never hallucinates. |

**Recommended hosted configuration (backend environment variables only — never in Vercel/frontend):**

```env
CAREFLOW_LLM_PROVIDER=groq
GROQ_API_KEY=<your-groq-key>
CAREFLOW_LLM_FALLBACK_PROVIDER=gemini
GEMINI_API_KEY=<your-gemini-key>
CAREFLOW_LLM_TOOL_CALLING=auto
CAREFLOW_LLM_PSEUDONYMIZE=auto
```

On HTTP 429, 5xx, auth failure, or timeout (`CAREFLOW_GROQ_TIMEOUT_SECONDS=20`), requests fail over silently through the Groq chain → Gemini → Extractive fallback, placing the failed primary on a 30-second cooldown (`CAREFLOW_LLM_FALLBACK_COOLDOWN_SECONDS`). Evidence is trimmed to `CAREFLOW_LLM_CONTEXT_BUDGET_CHARS=12000` so smaller context windows never truncate the system safety rules.

---

## Production Deployment & Memory Sizing

CareFlow AI deploys cleanly across three components:

1. **Managed PostgreSQL 16 + pgvector** (Neon, Supabase, Render Postgres, or Railway) — standard `postgres://` and `postgresql://` URLs are automatically normalized to `postgresql+psycopg://`.
2. **Backend Docker Web Service** (Render, Railway, or Fly.io) — build context at repository root using `./Dockerfile` (or `backend/Dockerfile`, kept in sync). Bakes `bge-small-en-v1.5` and `ms-marco-MiniLM-L-6-v2` into the image, honours `$PORT`, migrates and seeds idempotently (`--if-empty`), and exposes `/health` and `/health/ready`.
3. **Frontend on Vercel** — set Root Directory to `frontend` and configure `CAREFLOW_API_URL=https://<backend-host>` (no trailing slash) *before* building so Next.js bakes in the `/api/*` rewrite. No LLM keys ever live in Vercel.

### Memory Sizing Profile

With all models loaded (embeddings + cross-encoder +151 MB + BERT NER +139 MB + XGBoost/SHAP +135 MB), allocate **1–2 GB RAM**. For constrained **512 MB** instances, four documented trade-offs reduce peak measured memory to **487 MB** while keeping RBAC and every clinical feature intact (and the UI explicitly indicates any lighter setting):

| Environment Variable | Memory Saved | Documented Trade-Off |
|---|---|---|
| `CAREFLOW_PRIVACY_NER=false` | ~140 MB | Pass 1 (DB vault) and Pass 2 (shape regex) still run; third-party names in free text are not masked, and the Privacy panel reflects this accurately |
| `CAREFLOW_RERANKER_PROVIDER=none` | ~150 MB | Retrieval matches `Hybrid (RRF)` instead of `Hybrid + Rerank` (Recall@1 `0.909` vs `0.955`, context precision `0.621` vs `0.835`, abstention `0.75` vs `1.00`) |
| `CAREFLOW_ML_EXPLAINER=tree_path` | ~90 MB | Tree-path attributions replace `shap` (same top factor for 82% of scorable demo patients, same direction for 99% of shown factors; predicted risk is identical) |
| `CAREFLOW_MODEL_THREADS=1` | Lower RSS spikes | Single inference thread per model instead of one per host core; identical outputs |

---

## Testing & Evaluation

CareFlow AI ships with **247 automated tests** (222 backend pytest tests across 16 suites running against real PostgreSQL + 25 frontend Vitest/Testing Library tests across 6 files).

```bash
# Backend core test suite (auth, RBAC, clinical, ML, RAG, routing, injection, privacy, discharge, FHIR, NEWS2/SSE)
cd backend && uv run python -m pytest -m "not models and not llm"

# Backend model-dependent tests (ONNX embeddings, cross-encoder reranker, BERT NER)
cd backend && uv run python -m pytest -m models

# Frontend unit tests and strict TypeScript check
cd frontend && npm test && npm run typecheck

# RAG retrieval benchmark (vector vs BM25 vs hybrid vs hybrid + rerank)
uv run --project backend python -m rag.evaluation.run_eval

# Patient similarity benchmark (weighted cosine vs unweighted vs random)
uv run --project backend python -m ml.evaluation.evaluate_similarity

# Re-download Microsoft Hospital LOS dataset and retrain both tabular ML models
uv run --project backend python -m ml.data.download
uv run --project backend python -m ml.training.train_prolonged_stay --version 1.0.0 --force
uv run --project backend python -m ml.training.train_los --version 2.0.0 --force
```

---

## Repository Layout

```text
CareFlow AI/
├── backend/                    # FastAPI modular monolith (Python 3.12, uv)
│   ├── alembic/                # Database schema migrations (24 tables + pgvector HNSW)
│   ├── app/
│   │   ├── api/                # 11 thin HTTP routers (83 endpoints)
│   │   ├── auth/               # RBAC roles/permissions & row-level SQL AccessPolicy
│   │   ├── audit/              # Separate-session PHI-stripped audit log writer
│   │   ├── core/               # Settings, Argon2id/JWT security, rate limiting, errors
│   │   ├── interop/            # HL7 FHIR R4 resource mapper & $everything bundler
│   │   ├── llm/                # Provider chain, orchestrator, tools, grounding, extractive
│   │   ├── ml/                 # Shared feature contract, inference, SHAP, similarity, dataset viewer
│   │   ├── models/             # SQLAlchemy 2.0 ORM models (24 tables)
│   │   ├── observability/      # Prometheus metrics, StageTimer, JSON request middleware
│   │   ├── privacy/            # 3-pass pseudonymization vault & ONNX BERT NER tagger
│   │   ├── rag/                # Parsing, chunking, BM25, pgvector retrieval, reranking, injection scanner
│   │   ├── routing/            # Deterministic rule-based query router
│   │   ├── seed/               # Deterministic synthetic Indian hospital generator
│   │   └── services/           # NEWS2 chart, live SSE hub, discharge co-pilot, timeline, scheduling
│   ├── tests/                  # 222 pytest tests across 16 suites (real PostgreSQL)
│   └── Dockerfile              # Backend container (synced with root Dockerfile)
├── frontend/                   # Next.js 16 (App Router) + TypeScript + Tailwind CSS v4
│   ├── app/                    # 16 routes (ward, patients, discharge co-pilot, assistant, analytics, admin)
│   ├── components/             # Charts, dataset viewer, assistant drawer, NEWS2 board, FHIR export
│   ├── lib/                    # Typed API client, auth context, hooks, formatters
│   ├── tests/                  # 25 Vitest + Testing Library tests across 6 files
│   ├── next.config.ts          # /api/* server-side rewrite + security headers
│   ├── proxy.ts                # Auth redirect proxy
│   └── Dockerfile              # Standalone Next.js container
├── ml/                         # Offline training, preprocessing, versioned artifacts & evaluation reports
├── rag/                        # Synthetic knowledge base (source → dist), 48-Q benchmark & eval runner
├── scripts/                    # Bundled local PostgreSQL+pgvector launcher & demo corpus builder
├── docs/                       # Detailed architecture, ML, RAG, security, demo & interview guides
├── Dockerfile                  # Root backend Dockerfile for PaaS hosts (Render / Railway)
├── docker-compose.yml          # Local 3-service stack (PostgreSQL+pgvector, FastAPI, Next.js)
├── .env.example                # Complete documented environment variable reference
└── PRODUCT.md                  # Product principles, personas, constraints & verified evidence
```

---

## Known Limitations & Future Work

**Known limitations:**
- Tabular models are trained on the open-source Microsoft Hospital Length of Stay benchmark (100,000 synthetic encounters); local hospital calibration and clinical validation are required before any real-world use.
- Document ingestion runs in-process via FastAPI `BackgroundTasks` (no OCR for scanned PDFs; BM25 index is per worker).
- Prompt pseudonymization is not full HIPAA Safe Harbor de-identification: clinical dates, ages, and hospital staff names are preserved for summarization, and Pass 3 uses a general-purpose CoNLL-2003 NER tagger rather than an i2b2 clinical de-identification model.
- Live SSE ward updates and login/AI rate limits use in-process state (multi-instance deployments need Redis pub/sub or PostgreSQL `LISTEN/NOTIFY`; the ward board also polls on a timer).
- NEWS2 is implemented for adults (≥16 years); no paediatric early warning score (PEWS) is implemented.
- FHIR R4 export is read-only and single-patient (`$everything`), without FHIR write APIs, bulk `$export`, or SMART on FHIR OAuth scopes.
- Deliberately out-of-scope auth gaps (MFA, SSO/OIDC, token revocation list, break-glass access) are documented in [`docs/security.md`](docs/security.md#10-known-gaps-deliberately-out-of-scope).

**Planned future improvements:**
- Clinician-labelled evaluation sets and LLM-as-judge faithfulness benchmarks
- Token streaming responses and prompt caching for stable system rules
- Distributed job queue (Arq/Celery) for document ingestion and batch scoring, plus Redis/Postgres event bus for multi-worker SSE
- Model drift monitoring, subgroup fairness auditing, and MLflow model registry integration
- Dedicated BM25/hybrid search backend (OpenSearch or ParadeDB `pg_search`) and OCR pipeline for scanned documents
- SSO/MFA, break-glass emergency access, and clinical-domain NER (`i2b2`) upgrade

---

## Documentation Index & Data Licences

### Deep-Dive Documentation

- [`docs/architecture.md`](docs/architecture.md) — System context, module map, design decisions, observability, and scaling path
- [`docs/ml.md`](docs/ml.md) — Dataset contract, candidate selection, calibration, leakage ablations, and similarity metrics
- [`docs/rag.md`](docs/rag.md) — Ingestion, structure-aware chunking, RRF fusion, reranking, injection quarantine, and benchmark results
- [`docs/security.md`](docs/security.md) — Threat model, Argon2id/JWT/CSRF, RBAC, row-level SQL, AI guardrails, and known gaps
- [`docs/demo.md`](docs/demo.md) — 33-step end-to-end live walkthrough script across all roles and features
- [`docs/interview-preparation.md`](docs/interview-preparation.md) — Engineering trade-offs and architectural talking points

### Data & Model Licences

- **Training Dataset:** *Microsoft Hospital Length of Stay* (`LengthOfStay.csv`, 100,000 inpatient encounters), Microsoft Machine Learning Server ([`microsoft/r-server-hospital-length-of-stay`](https://github.com/microsoft/r-server-hospital-length-of-stay)), **MIT License**. Packaged in `ml/data/datasets/microsoft_hospital_los.csv.gz` and downloadable via `python -m ml.data.download`.
- **Runtime ONNX Models:** `BAAI/bge-small-en-v1.5` (embeddings), `Xenova/ms-marco-MiniLM-L-6-v2` (cross-encoder reranker), and `Xenova/bert-base-NER` (ONNX export of `dslim/bert-base-NER`, **MIT License**) for Pass-3 person pseudonymization.
- **Synthetic Hospital & Corpus:** All patients, clinicians, observations, and policy documents in `backend/app/seed/` and `rag/corpus/` are 100% synthetic and fictional.

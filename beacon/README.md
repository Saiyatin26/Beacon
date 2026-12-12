# BEACON — Behavioral Equivalence Certification Framework

Replication package for the manuscript "BEACON: Evidence-calibrated behavioral equivalence certification for AI-assisted legacy modernization".

**To reproduce the paper's results, start with [README_REVISION.md](README_REVISION.md)**: environment, commands, expected outputs, and a map from each table and figure to its result file. `README_EXPERIMENTS.md` covers the first-round experiments.

BEACON is a verification layer for assessing whether modernized code preserves legacy behavior. It
supports established oracle-driven workflows and a Full BEACON EDABC workflow that extracts
source-grounded rules independently from both implementations, tests them with paired execution,
and issues a certificate only when behavioral and evidence gates pass.

---

## BEACON V2 Authoritative Roadmap

- **Phase 1** — V2 Foundation
- **Phase 2** — Adapter Framework
- **Phase 3** — Real Execution + Evidence
- **Phase 4** — Behavioral Evaluation
- **Phase 5** — Controlled Business Rules
- **Phase 6** — Rule Discovery
- **Phase 7** — Rule Reconciliation + OracleSet
- **Phase 8** — Dynamic / Evidence-Driven Thresholds
- **Phase 9** — Company Knowledge RAG
- **Phase 10** — Intelligent Agent + Detailed Certification Explanations
- **Phase 11** — Integration Hardening
- **Phase 12** — End-to-End Certification
- **Phase 13** — Evidence/Audit/Cryptographic Hardening
- **Phase 14** — Testing/Security/Performance
- **Phase 15** — Final Validation/UI/Documentation/Demo

---

## Full BEACON EDABC Lifecycle

```
Legacy source ──┐
                ├─> Independent AI rule extraction with provider provenance
Modern source ──┘              │
                               ▼
                   Source-line/hash validation
                               │
                               ▼
                    Rule alignment and gap review
                               │
                               ▼
                 Rule-directed input/test generation
                               │
                               ▼
              Paired execution on both implementations
                               │
                               ▼
       Persisted output/error/state evidence and comparison
                               │
                               ▼
          Existing evidence-quality score + mandatory gates
                               │
                               ▼
       Certificate only when behavior and evidence gates pass
```

---

Full BEACON keeps AI-generated rules as untrusted candidates. The AI does not execute code or make the certification decision. Full-mode extraction requires recorded calls to the configured supported provider; fallback or missing provider provenance blocks certification. Rules must have exact source anchors, be aligned across both source trees, and receive targeted paired execution evidence before they count toward coverage. The standard oracle-based workflows remain available separately; Full BEACON no longer uses that path to generate its source-grounded behavioral rules.

## The Core Separation Principle: AI Discovery, Deterministic Certification

BEACON preserves a strict separation of concerns:
- **Full BEACON discovery**: AI independently proposes rules for legacy and modern source, corresponding alignments, and targeted tests. Provider/model provenance is recorded; unsupported output, missing source evidence, unresolved alignment, or generation failure is not treated as success.
- **Validation and execution**: Local source-anchor checks and deterministic assertions qualify the candidates, then both real implementations run against the same test inputs. Actual outputs, execution statuses, errors, and available state evidence are compared and linked to the rules and inputs.
- **Certification**: Scoring and mandatory evidence gates are deterministic. A high score cannot compensate for stale source/input evidence, incomplete provider provenance, unresolved rules, incomplete targeted coverage, or execution/evaluation failures.

The current source-rule contract deliberately supports a single input comparison and one flat scalar output-field assertion per rule. Behavior that cannot be represented or validated under that contract remains an evidence gap; it must not be promoted to certified rule coverage. BEACON provides evidence over executed inputs, not a proof of universal program equivalence.

---

## Formal Certification Outcomes & Policy Semantics

- **`MATCH`**: Both legacy and modern implementations satisfy the oracle on the applicable input.
- **`MODERN_REGRESSION`**: Reference satisfies the oracle, but the modernized implementation violates it. Captures exact counterexamples and blocks certification (`NOT_CERTIFIED`).
- **`REFERENCE_INCONSISTENT`**: Reference implementation contradicts a validated oracle. Directly reduces equivalence score and strictly blocks certification (`REFERENCE_INCONSISTENT`).
- **`MUTUAL_VIOLATION`**: Both reference and modern implementations contradict the same oracle for an applicable input. Reduces equivalence score and blocks certification (`NOT_CERTIFIED`).
- **`INSUFFICIENT_COVERAGE`**: The tested input domain or exercised oracle count is insufficient to support the configured certification policy (`INSUFFICIENT_COVERAGE`).
- **`CERTIFIED_WITH_WARNINGS`**: Permitted only when policy explicitly allows non-critical warnings and zero critical blocking failures exist.
- **`CERTIFIED`**: High equivalence score ($\ge 80\%$), 100% oracle coverage, 0 regressions, 0 reference inconsistencies, 0 mutual violations, and 0 execution errors.

> **Methodological Limitation Notice**: BEACON does not mathematically prove universal program equivalence; it certifies oracle-relative behavioral equivalence over the validated oracle set and tested input domain under a versioned certification policy.

For Full BEACON, the coverage gate means every aligned source rule has validated targeted paired-execution evidence. It does not imply universal coverage of all possible program behavior.

## Phase 12 — Scientific Reproducibility & Benchmark Hardening

BEACON provides a cryptographically auditable, configuration-sensitive certification framework across multi-domain benchmarks.

### 1. The Scientific Reproducibility Contract
Every certification execution generates an immutable, content-addressed `CertificationArtifact` tied to an authoritative `CertificationContext` containing:
- **`benchmark_id`**, **`benchmark_version`**, **`benchmark_name`**, **`benchmark_provenance`** (e.g. `REALISTIC_SYNTHETIC`, `PUBLIC`, `CONTROLLED`).
- **`dataset_id`**, **`dataset_version`**, **`dataset_checksum`** (SHA-256 over raw dataset content).
- **`evaluation_mode`** (`CONTROLLED` vs `FULL_BEACON`).
- **`modernization_variant_id`**, **`modernization_variant_name`**, **`modernization_provenance`** (`INDEPENDENT_REIMPLEMENTATION`, `CONTROLLED_MUTATION`).
- **`legacy_implementation_id`**, **`legacy_implementation_hash`** (deterministic SHA-256 AST/directory digest).
- **`modernized_implementation_id`**, **`modernized_implementation_hash`**.
- **`oracle_set_id`**, **`oracle_set_hash`**, **`oracle_source_type`** (`CONTROLLED_ORACLE_SET`, `FULL_BEACON_DISCOVERED`, `FULL_BEACON_OFFLINE_FALLBACK`).
- **`provider`** (actual model provider used, e.g. `openrouter`, `anthropic`, `ollama`, `offline`), **`model`**, **`generation_method`**, **`provider_metadata`** (containing `requested_provider`, `actual_provider`, `actual_model`, `fallback_occurred`, `fallback_chain`, `fallback_reason`).
- **`policy_id`**, **`policy_hash`**.

### 2. Disambiguated Evaluation Metrics
To eliminate all ambiguity, metrics are exposed and asserted independently:
- **`unique_input_count`**: Number of distinct test inputs in the active dataset.
- **`certification_case_count`**: Total execution cases evaluated ($N_{inputs} \times N_{oracles}$).
- **`oracle_count`**: Number of active oracles in the certified `OracleSet`.
- **`oracle_evaluation_count`**: Number of times oracles were triggered and evaluated.
- **`matching_case_count`**: Number of cases where both implementations agreed.
- **`regression_case_count`**: Number of cases where modernized code violated a validated invariant.
- **`execution_error_count`**: Unhandled runtime exceptions in adapters during evaluation.
- **`counterexample_count`**: Concrete minimal inputs disproving invariants or modernized equivalence.

### 3. Provider Hierarchy & Truthful Provenance
The discovery pipeline supports a 4-tier provider hierarchy:
1. **OpenRouter** (Primary Cloud LLM via configurable models).
2. **Anthropic** (Secondary Direct Cloud Fallback).
3. **Ollama** (Local Model Fallback, e.g. Mistral / Qwen).
4. **Deterministic Offline Fallback** (Static AST + Dynamic Trace candidate generator when models are unavailable).

The actual provider that produced the accepted response is truthfully preserved in `OracleProvenance.reproducibility["actual_provider"]` and `CertificationContext.provider`. Zero secrets, authorization headers, or private keys are ever stored or exposed.

That hierarchy describes the standard discovery workflows. Full BEACON requires provenance for each configured legacy extraction, modern extraction, alignment, and test-generation call; fallback calls do not satisfy its provider gate.

### 4. Canonical Discovery Configuration Hashing
In `FULL_BEACON` mode, OracleSets are cached and content-addressed by a 18-parameter canonical JSON SHA-256 digest: `SET-{BENCHMARK}-FULL-{config_hash[:12]}`. Mutating any element (model, provider, prompt version, candidate generator version, evidence hash, validator version, or dataset checksum) invalidates the cache and forces fresh execution.

### 6. Phase 13 — Production-Grade 9-Step Certification Workflow
Phase 13 establishes a production-grade, step-by-step guided certification interface:
- **Step 1:** Target Benchmark Selection (Retail, Payroll, Medical, Loan Demo).
- **Step 2:** Real-Time Dataset Specifications & Provenance Inspection.
- **Step 3:** Evaluation Mode Selection (`CONTROLLED` vs `FULL_BEACON`).
- **Step 4:** Multi-Tier Provider Hierarchy Configuration (`OpenRouter → Anthropic → Ollama → Offline`).
- **Step 5:** Target Modernization Variant Selection (`Clean` vs `Buggy`).
- **Step 6:** Pre-Flight Validation with Dataset Record & Adapter Verification.
- **Step 7:** Execution with Atomic State Clearing & Duplicate Protection.
- **Step 8:** Authoritative Status Outcome (`CERTIFIED`, `NOT_CERTIFIED`, `INSUFFICIENT_COVERAGE`) with Plain-Language Summaries.
- **Step 9:** Interactive Evidence Drill-Down, Expandable Per-Oracle Verification, Case Explorer, Cryptographic Audit Verification, and JSON/Markdown/CSV Dossier Exports.

---

## Repository Layout

```
beacon/
├── benchmarks/            Phase 12 — External & Public Benchmark Suites
├── backend/
│   ├── common/            Shared config, SQLite/Atlas client, Pydantic models
│   ├── ingestion/         Static AST parsing + dynamic runtime tracer
│   ├── evidence/          UnifiedEvidencePackage builder & correlated facts
│   ├── llm/               Decoupled Multi-Provider LLM Abstraction Layer
│   │   ├── base.py                LLMProvider ABC & standardized LLMResponse
│   │   ├── openrouter_provider.py OpenRouter Cloud Provider (Primary)
│   │   ├── anthropic_provider.py  Anthropic Cloud Provider (Supported)
│   │   ├── ollama_provider.py     Local Ollama Provider (Qwen/Mistral)
│   │   ├── offline_provider.py    Deterministic Rule Synthesizer (Fallback)
│   │   └── manager.py             ProviderManager with auto-fallback & status
│   ├── mining/            Adversarial invariant mining & validation sub-pipeline
│   │   ├── base_generator.py      CandidateGenerator interface
│   │   ├── offline_miner.py       Deterministic local invariant miner
│   │   ├── candidate_generator.py Multi-provider decoupled candidate miner
│   │   ├── evidence_selector.py   Relevance scoring & top-K selection
│   │   ├── prompt_builder.py      Structured LLM prompt with guardrails
│   │   ├── normalizer.py          Commutative AST boolean canonicalization
│   │   ├── grounding_checker.py   Semantic evidence grounding & anti-hallucination
│   │   ├── adversarial.py         Multi-strategy boundary/diverse validation & shrinking
│   │   ├── validator.py           Invariant validation routing
│   │   ├── confidence_scorer.py   Weighted confidence formula & 0.8 gate
│   │   └── pipeline.py            Canonical mining & validation orchestrator
│   ├── oracle/            Phase 8 — Language-Independent Oracle DSL Subsystem
│   │   ├── models.py              Canonical AST models, Schemas, OracleSet
│   │   ├── serializer.py          Canonical JSON serializer & SHA-256 hasher
│   │   ├── compiler.py            Validation-gated oracle compiler
│   │   ├── evaluator.py           Pure AST evaluator & 5-way status reporter
│   │   └── registry.py            Versioned immutable oracle & oracle set registry
│   ├── certification/     Phase 9, 10 & 11 — Equivalence, Certification & Evidence Reproducibility
│   │   ├── models.py              Observation, Policy, Artifact, CertificationInputSet, CertificationCase
│   │   ├── adapters.py            Generic ImplementationAdapter, LegacyAdapter, ModernizedAdapter
│   │   ├── adapter_registry.py    Registry resolving application adapters generically
│   │   ├── input_generator.py     Shared test suite generator & deterministic replay
│   │   ├── engine.py              Cross-version 4-way comparison engine
│   │   ├── certification_engine.py Policy-driven certification & atomic evidence synthesis
│   │   ├── repository.py          Thread-safe immutable certificate, input-set & case storage with 8-point integrity verification
│   │   ├── report_generator.py    Human-readable HTML & Markdown audit reports
│   │   └── runner.py              Backward-compatible certification runner
│   ├── benchmarks/        Phase 12 — Benchmark Registry, Schema Validator & Dataset Loader
│   │   ├── models.py              BenchmarkSpec, DatasetSpec, ProvenanceCategory, Manifest
│   │   ├── dataset_loader.py      Deterministic loader with SHA-256 validation
│   │   └── registry.py            Benchmark registry & adapter lifecycle wiring
│   ├── drift/             Phase 10 — Post-Migration Drift Foundation
│   │   ├── models.py              DriftObservation, DriftEvent, DriftPolicy
│   │   └── evaluator.py           Runtime observation evaluation against frozen OracleSet
│   ├── cli.py             BEACON Command Line Interface
│   └── api/               FastAPI REST API with modern lifespan, health/readiness probes & audit exports
├── frontend/              React + Vite + Recharts dashboard with 9-Step Production Workflow & Audit Trail
├── docs/                  Baseline documentation & architectural verification
├── DEPLOYMENT.md          Comprehensive production deployment & topology guide
├── RELEASE_CHECKLIST.md   Production release candidate verification checklist
├── BACKUP_AND_RECOVERY.md SQLite backup, WAL snapshots & disaster recovery guide
├── scripts/               End-to-end demo runner
└── tests/                 Comprehensive pytest test suite (480 passed tests)
```

---

## Phase 2 Application Input Resolution Contract

BEACON enforces a strict, fail-closed input resolution hierarchy for real-world applications:

1. **Explicit Dataset (Primary)**:
   - Configured via `dataset_path`, registered `dataset_id`, or inline records.
   - If configured dataset is missing, corrupted, or invalid, BEACON fails closed immediately (`ApplicationResolutionError`). It will never silently invent inputs.

2. **Explicit Input Contract Fields**:
   - Generated deterministically based on defined field schemas and constraints in `InputContract`.
   - If contract generation fails, BEACON fails closed immediately.

3. **Synthetic Input Fallback (Strictly TEST/DEVELOPMENT ONLY)**:
   - Real application inputs are required by default. BEACON does not automatically understand or guess arbitrary application inputs in production.
   - If neither a dataset nor input contract fields exist, execution **fails closed** with a validation/configuration error unless synthetic fallback is explicitly enabled (`allow_synthetic_inputs=True` or `BEACON_ALLOW_SYNTHETIC_INPUTS=true`).
   - When explicitly enabled for test/dev, synthetic inputs are tagged with explicit provenance (`source="phase2_test_development_fallback"`, `mode="test_development_fallback_only"`, `synthetic=True`, `explicitly_enabled=True`).

---

## Running Locally

### 1. Python Environment Setup
```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

The requirements file includes `pymongo`, used by the optional MongoDB-backed
domain storage. Install the full requirements file rather than installing only
the API framework dependencies.

### 2. GnuCOBOL Runtime (Windows)

The genuine COBOL adapter compiles and runs programs in the `Ubuntu` WSL
distribution. Install GnuCOBOL there before running the real COBOL integration
tests:

```powershell
wsl.exe --install -d Ubuntu
# Start Ubuntu once and complete its initial username setup.
wsl.exe -d Ubuntu -- sudo apt-get update
wsl.exe -d Ubuntu -- sudo apt-get install -y gnucobol
wsl.exe -d Ubuntu -- cobc --version
```

### 3. Backend & Dashboard
```powershell
# Terminal 1: Backend API (Development Mode)
.\.venv\Scripts\python.exe -m uvicorn backend.api.main:app --reload --port 8000

# Terminal 2: Frontend Dashboard
cd frontend
npm.cmd install
npm.cmd run dev
```

### 4. CLI Command
```powershell
.\.venv\Scripts\python.exe -m backend.cli certify --implementation buggy --format text
```

### 5. Static Audit, Tests & Production Build
```powershell
# Run the complete backend suite, including real WSL/GnuCOBOL integration tests
.\.venv\Scripts\python.exe -m pytest -q backend\tests

# Run BEACON's backend static audit
.\.venv\Scripts\python.exe scripts\static_audit.py

# Run frontend production build
Push-Location frontend
npm.cmd ci
npm.cmd run build
Pop-Location
```

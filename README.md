# Dispute Triage Lab

An interactive payment dispute triage platform that transforms
transaction context and supporting evidence into explainable,
rule-based recommendations for human review.

![Python](https://img.shields.io/badge/Python-3.11+-3776AB)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688)
![SQLite](https://img.shields.io/badge/SQLite-Audit%20Logging-003B57)
![CI](https://github.com/VenkataSriSaiSuryaMandava/Dispute-Triage-Lab/actions/workflows/ci.yml/badge.svg)

## Application Preview

![Dispute Triage Lab Dashboard](docs/images/dashboard.png)

## Problem Statement

Payment dispute investigation requires analysts to evaluate transaction
records, supporting documents, dispute reasons, and applicable evidence
requirements before determining an appropriate response.

Manual investigation can become repetitive, time-consuming, and
inconsistent when information is incomplete.

Dispute Triage Lab explores an evidence-driven approach that makes
these decisions reproducible, explainable, and auditable while
preserving human oversight.

## Key Features

- Interactive dashboard for payment dispute investigation.
- Ten synthetic USD dispute scenarios.
- Reason-specific evidence requirements and weighted scoring.
- Critical-evidence validation and configurable decision thresholds.
- Dynamic evidence updates and repeatable case evaluation.
- Five-stage simulated investigation workflow.
- Structured recommendations for human review.
- SQLite-backed audit logging.
- Local execution metrics and performance benchmarking.
- Automated regression tests.

## System Architecture

```mermaid
flowchart TD
    A[Interactive Dashboard] --> B[FastAPI REST API]
    B --> C[Synthetic Case Context]
    C --> D[Reason Normalization]
    D --> E[Evidence Evaluation Engine]
    E --> F{Score and Critical Evidence}
    F -->|Requirements satisfied| G[Contest Recommendation]
    F -->|Insufficient evidence| H[Accept Recommendation]
    G --> I[Human Review]
    H --> I
    B --> J[SQLite Audit Log]
    J --> K[Execution Metrics]
    B --> L[Workflow Trace]
```

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | HTML, CSS, JavaScript |
| Backend | Python, FastAPI, Uvicorn |
| Input validation | Pydantic |
| Decision engine | Deterministic weighted evidence evaluation |
| Persistence | SQLite |
| Concurrency control | Python RLock |
| Testing | Python unittest |
| CI/CD | GitHub Actions |
| Benchmarking | Python high-resolution performance counters |

## Decision Workflow

1. Normalize the dispute reason.
2. Retrieve available synthetic transaction context.
3. Identify reason-specific evidence requirements.
4. Calculate weighted evidence coverage.
5. Validate critical evidence requirements.
6. Generate a recommendation for human review.
7. Record the evaluation in the local audit log.

The evidence score is calculated as:

    Evidence coverage = Earned evidence weight / Total required weight

A contest recommendation requires both sufficient evidence coverage
and the absence of unresolved critical evidence gaps.

The default 55% threshold is a configurable open-source heuristic,
not a card-network policy or probability of winning a dispute.

## Engineering Design Decisions

### Evidence-first evaluation

A document is useful only when it satisfies a requirement relevant
to the dispute reason. Adding evidence does not automatically
justify contesting a dispute.

### Deterministic decision boundaries

The application separates evidence evaluation from response
generation. Identical case inputs and rules produce reproducible
recommendations.

### Controlled evidence updates

Evidence submissions are validated against the requirements and
allowed alternatives for the selected dispute category.

### Human oversight

Recommendations remain advisory. The application does not submit
disputes, authorize payments, issue refunds, or connect to a
financial network.

### Auditability

Triage decisions and evidence updates are recorded in SQLite,
providing visibility into the evaluation history.

## Live Demo

| Scenario | Evidence Coverage | Recommendation |
|---|---:|---|
| Delivered order with supporting evidence | 100% | Contest for review |
| Unauthorized transaction without evidence | 0% | Accept for review |
| Unauthorized transaction after adding a receipt | 15% | Accept for review |

The third scenario demonstrates that additional evidence can improve
coverage without satisfying the critical requirements for contesting
a dispute.

## Getting Started

### Prerequisites

- Python 3.11 or newer
- Git

### Installation

```bash
git clone https://github.com/VenkataSriSaiSuryaMandava/Dispute-Triage-Lab.git
cd Dispute-Triage-Lab

python3 -m venv .venv
source .venv/bin/activate

python -m pip install -r requirements.txt
```

### Start the application

```bash
python -m uvicorn web_app:app --host 127.0.0.1 --port 8000
```

Open the dashboard at:

http://127.0.0.1:8000

Interactive API documentation:

http://127.0.0.1:8000/docs

## REST API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | /api/cases | List synthetic dispute cases |
| GET | /api/cases/{case_id} | Retrieve case context |
| POST | /api/cases/{case_id}/triage | Evaluate dispute evidence |
| POST | /api/cases/{case_id}/evidence | Add or update evidence |
| GET | /api/audit | Retrieve recent audit events |
| GET | /api/metrics | Retrieve local execution metrics |
| POST | /api/reset | Reset synthetic cases and audit history |
| GET | /health | Application health and execution mode |

## Performance Evaluation

The offline benchmark evaluates the deterministic evidence engine
across ten synthetic dispute scenarios.

| Metric | Observed local result |
|---|---:|
| Synthetic scenarios | 10 |
| Engine evaluations | 10,000 |
| Median latency (P50) | 0.009 ms |
| P95 latency | 0.0135 ms |
| P99 latency | 0.016 ms |
| Mean latency | 0.0091 ms |
| Failed evaluations | 0 |
| Automated tests passed | 5/5 |

These results were observed in a local development environment.
The benchmark measures CaseEngine.plan() only and excludes HTTP,
browser rendering, database operations, LLM inference, and external
network latency. Results vary by hardware and execution environment.

Reproduce the benchmark:

```bash
python benchmark.py --iterations 1000
```

## Testing

```bash
python -m unittest discover -s tests -v
```

The test suite covers synthetic case consistency, evidence scoring,
critical-evidence handling, input validation, audit logging, and
local-only execution boundaries.

## Repository Structure

```text
Dispute-Triage-Lab/
├── .github/workflows/     # Continuous integration
├── docs/                 # Architecture documentation
├── tests/                # Regression tests
├── upstream/             # Licensed evidence engine
├── benchmark.py          # Performance evaluation
├── demo_cases.py         # Synthetic USD case adapter
├── index.html            # Interactive dashboard
├── web_app.py            # REST API and audit integration
├── requirements.txt     # Python dependencies
└── README.md
```

## Limitations and Scope

This is an independent local prototype using synthetic data.

The workflow trace is simulated, and response generation uses
deterministic templates rather than live LLM inference.

Case state is maintained in memory, while audit events are persisted
locally in SQLite. The application is intended for demonstration
and experimentation rather than multi-tenant production deployment.

## Architecture Documentation

See [System Design](docs/ARCHITECTURE.md) for implementation details,
design trade-offs, and potential production extensions.

## Acknowledgments

The underlying evidence evaluation engine is provided by
[opensyndicate/dispute-agent](https://github.com/opensyndicate/dispute-agent)
under the MIT License.

The dashboard, REST API integration, synthetic USD case adapter,
workflow visualization, audit integration, and test harness form
the companion application layer.

Original source and license notices are preserved in upstream/.


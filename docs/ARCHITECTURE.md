# System Architecture

## Overview

Dispute Triage Lab is a local evidence-driven dispute investigation
application that combines an interactive frontend, REST API,
deterministic evidence evaluation, and persistent audit logging.

## Component Architecture

```mermaid
flowchart LR
    UI[Browser Dashboard] --> API[FastAPI]
    API --> STATE[In-Memory Case State]
    API --> ENGINE[Evidence Engine]
    ENGINE --> RULES[Reason and Evidence Mapping]
    ENGINE --> TEMPLATE[Template Response]
    API --> TRACE[Simulated Workflow Trace]
    API --> DB[(SQLite Audit Database)]
    DB --> METRICS[Execution Metrics]
```

## Component Responsibilities

### Frontend

index.html provides the interactive case selection interface,
evidence inspection, recommendation display, workflow visualization,
and audit history.

### API Layer

web_app.py exposes case retrieval, evidence updates, triage,
metrics, audit, reset, and health endpoints.

Pydantic validates evidence payloads. An RLock serializes access
to shared mutable case state within the application process.

### Synthetic Case Adapter

demo_cases.py adapts ten example disputes into consistent USD
scenarios. Monetary amounts are represented in minor units.

### Evidence Engine

The MIT-licensed upstream engine normalizes dispute reasons,
selects evidence requirements, calculates weighted coverage,
and checks critical evidence gaps.

The application forces template-based response generation,
so no external language model is invoked.

### Audit Persistence

SQLite records evidence updates and triage events, including
case identifiers, timestamps, recommendation details, and
evaluation latency.

## Request Lifecycle

```mermaid
sequenceDiagram
    participant U as Dashboard
    participant A as FastAPI
    participant E as Evidence Engine
    participant D as SQLite

    U->>A: Request case triage
    A->>A: Retrieve synthetic case
    A->>E: Evaluate evidence
    E-->>A: Score, gaps, recommendation
    A->>A: Construct workflow trace
    A->>D: Record triage event
    A-->>U: Structured result and trace
```

## Design Trade-offs

| Decision | Benefit | Limitation |
|---|---|---|
| Deterministic scoring | Reproducibility | Requires maintained evidence rules |
| Template responses | Predictable local execution | Limited natural-language flexibility |
| In-memory case state | Simple demonstration | State is lost on restart |
| SQLite audit storage | Lightweight persistence | Limited distributed scalability |
| Process-level locking | Consistent local updates | Serializes operations |
| Human-review recommendations | Controlled decision boundaries | Does not automate final adjudication |

## Source Map

| Component | Implementation |
|---|---|
| Synthetic cases | ../demo_cases.py |
| REST API | ../web_app.py |
| Dashboard | ../index.html |
| Evidence requirements | ../upstream/src/dispute_agent/reasons.py |
| Scoring and critical gates | ../upstream/src/dispute_agent/caseengine.py |
| Template and optional model orchestration | ../upstream/src/dispute_agent/agent.py |
| Benchmark | ../benchmark.py |
| Regression tests | ../tests/test_demo.py |

## Potential Production Extensions

The following are proposed extensions, not implemented capabilities:

- Authenticated access and role-based permissions.
- Persistent case storage using PostgreSQL.
- Asynchronous processing and event-driven workflows.
- Controlled retrieval from authorized transaction services.
- Optional LLM-assisted investigation with structured tool calls.
- Distributed tracing and operational monitoring.
- Idempotent requests and durable audit retention.
- Human override tracking and evaluation against labeled cases.

## Scope

All demonstration cases are synthetic. No external financial
services, live language models, payment authorization systems,
or dispute submission gateways are connected.


# Dispute Lab v2 — Visa-aligned presentation companion (synthetic)

This is an **independent, local** presentation demo. It is aligned to the *concepts* in the finalized STAR PowerPoint—ambiguous dispute intake, gathering context, deterministic business rules, and human-review routing—but **does not implement or reproduce Visa's internal code or systems**. The simulator does not run an LLM, LangGraph, Java, Spring Boot, gRPC, a live transaction service, or a card-network API.

The **source engine** is the MIT-licensed [`opensyndicate/dispute-agent`](https://github.com/opensyndicate/dispute-agent), preserved unchanged in `upstream/` with its license. Presentation-only additions are `demo_cases.py`, `web_app.py`, `index.html`, `benchmark.py`, and tests. The app adapts the upstream example cases to **illustrative USD amounts** without changing the upstream generator. These are not actual Visa or merchant disputes.

## Run on macOS (from extracted `dispute-demo-v2`)

**Stop the old demo first** if it is still running: click its Terminal window and press `Ctrl+C`.

```bash
cd /path/to/dispute-demo-v2
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn web_app:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000** in Chrome. On later runs, activate `.venv` again and run the Uvicorn command. Python 3.11+ required. Do not use `--break-system-packages`.

## Show this in the presentation (PPT slides 6, 8, 9, 10, 12)

1. **Slide 6, boundary:** Enterprise experience: controlled AI agent over Java/gRPC services. This **separate Python demo** only simulates the corresponding steps. It cannot prove Visa-specific integration.
2. **Slides 8–9, evidence gate:** Click **01 Strong evidence** (delivered order, $250) → expected **100%, contest for human review**. Show the mapped evidence.
3. Click **02 Missing critical proof** → expected **0%, accept recommendation**. Point to the missing critical requirements.
4. Click **03 Evidence update** → sample receipt is prefilled. Click **Save evidence**, then **Run evidence triage** → expected **15%, accept recommendation**. Explain that score change alone isn't sufficient.
5. **Slide 10, engineering choices:** Expand the **Simulated workflow trace**. Explain why the underlying business rule stays deterministic and the next action goes to human review. Note clearly: this is an illustrative trace, not a running LangGraph agent.
6. **Slide 12, prototype result:** Show the audit trail and current-session counters. Do not confuse this metric panel with the separate, earlier 10k-call benchmark in the PPT.

Use **Reset synthetic demo** between rehearsals.

## Code to show (open GitHub directly)

Use GitHub's file finder: press **`t`** in the [repository](https://github.com/opensyndicate/dispute-agent), type the filename, and press Enter. The snapshot in `upstream/` has these local line numbers; GitHub lines may shift after upstream changes.

| Purpose | Upstream file in this ZIP | Snapshot starting line |
|---|---|---|
| Reason-specific evidence requirements & weights | `upstream/src/dispute_agent/reasons.py` | `EvidenceReq` line 24; `FRAUDULENT` spec ~72 |
| Normalize reason codes | `upstream/src/dispute_agent/reasons.py` | `normalize_reason` line 655 |
| Weighted evidence scoring and blockers | `upstream/src/dispute_agent/caseengine.py` | `score_evidence` line 270; `CaseEngine.plan` line 337 |
| Optional model vs template fallback | `upstream/src/dispute_agent/agent.py` | `DisputeAgent.triage` line 254 |
| New dashboard's simulated trace | `web_app.py` | `trace_for` line 111; `triage_case` line 167 |
| Synthetic USD example conversion | `demo_cases.py` | `generate_usd_cases` line 44 |

**Attribution:** The reason maps and decision rules are upstream work, not new original contributions. The new work in this ZIP is the visualization, USD case adapter, trace, API wrapper, audit and test harness. The presenter should only discuss their actual employer-specific work when they can personally substantiate it.

## Validate on your Mac

```bash
python -m unittest discover -s tests -v
python benchmark.py --iterations 1000
```

The offline benchmark measures repeated **`CaseEngine.plan()` only**, not HTTP, browser, network, LLM, or manual handling time. Its P99 depends on hardware and may differ from Slide 12's earlier measured benchmark. The in-dashboard P95 instead measures local calls to `DisputeAgent.triage`, including template rendering, and should not be compared with `CaseEngine.plan()` P99.

## Safety and scope

- No credit card numbers, credentials, secrets, personal records, or gateway connections are required. Use synthetic evidence text only.
- No dispute submission, adjudication, refund, account change, or payment action is performed.
- All recommendations are advisory; the upstream 55% threshold is an open-source heuristic, **not Visa policy** and not a win-rate prediction.
- Temporary actions are stored locally in `demo_audit.sqlite3`, which Reset clears. Do not upload real records.
- The PowerPoint's reported Visa-role results (40% handling-time reduction, ~60% triage automation, ~92% evaluation routing accuracy, ~30% initial processing-time reduction) are separate, user-supplied experience claims and **are not measured or proven by this demo**.

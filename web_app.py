"""Local synthetic dispute lab aligned to the STAR presentation.

Public MIT-licensed CaseEngine/DisputeAgent remain in upstream/. Companion code
adds USD presentation cases, a deterministic workflow trace, API, and SQLite
local audit. It is NOT Visa code, a LangGraph agent, an LLM, or a live gateway.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import threading
import time
from dataclasses import dataclass, replace
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE / 'upstream' / 'src'))

from dispute_agent import DisputeAgent  # noqa: E402
from dispute_agent.models import Evidence  # noqa: E402
from dispute_agent.reasons import normalize_reason, adjust_requirements, spec_for  # noqa: E402
from demo_cases import generate_usd_cases  # noqa: E402

DB_FILE = BASE / 'demo_audit.sqlite3'
STATIC_FILE = BASE / 'index.html'
app = FastAPI(title='Dispute Lab — Synthetic, USD, Local-Only', version='2.0.0')
LOCK = threading.RLock()


@dataclass
class DemoCase:
    label: str
    detail: str
    case: object
    category: str


LABELS = [
    ('Fraud · well supported', 'Strong fraud-supporting evidence', 'OTHER'),
    ('Fraud · no evidence', 'Unauthorized-payment claim; no supporting records', 'DEMO 2'),
    ('Delivered order', '$250 retail delivery dispute with proof on file', 'DEMO 1'),
    ('Delivery · proof missing', 'Receipt exists; critical delivery documentation is absent', 'OTHER'),
    ('Digital download', 'Access logs instead of physical delivery records', 'OTHER'),
    ('Product quality issue', 'Weak evidence in a merchandise-quality dispute', 'OTHER'),
    ('Duplicate transaction', 'Two separate purchases initially appear duplicated', 'OTHER'),
    ('Canceled subscription', 'Account usage after an alleged cancellation', 'OTHER'),
    ('Refund already issued', 'Synthetic refund records support the merchant claim', 'OTHER'),
    ('Refund · policy missing', 'Refund claim with weak policy documentation', 'OTHER'),
]


def seed_cases() -> dict[str, DemoCase]:
    cases = list(generate_usd_cases())
    assert len(cases) == len(LABELS), 'Upstream demo case order changed'
    return {c.id: DemoCase(label, description, c, category)
            for (label, description, category), c in zip(LABELS, cases)}


WORKING = seed_cases()


def connect_db() -> sqlite3.Connection:
    db = sqlite3.connect(DB_FILE, timeout=10)
    db.execute('''CREATE TABLE IF NOT EXISTS audit (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_time TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
        case_id TEXT NOT NULL,
        event TEXT NOT NULL,
        detail TEXT NOT NULL,
        elapsed_ms REAL
    )''')
    db.commit()
    return db


def log_event(case_id: str, event: str, detail: object, elapsed_ms: float | None = None) -> None:
    with connect_db() as db:
        db.execute('INSERT INTO audit (case_id,event,detail,elapsed_ms) VALUES (?,?,?,?)',
                   (case_id, event, json.dumps(detail, ensure_ascii=False), elapsed_ms))


def get_case(case_id: str) -> DemoCase:
    item = WORKING.get(case_id)
    if item is None:
        raise HTTPException(404, 'No such synthetic case')
    return item


def context_snapshot(item: DemoCase) -> dict:
    """No external retrieval: all items come from the in-memory synthetic case."""
    c = item.case
    t = c.transaction
    kinds = c.present_kinds()
    return {
        'transaction': {'available': bool(t), 'reference': t.id if t else None,
                        'order': t.order_id if t else None, 'currency': c.currency},
        'account': {'available': bool(t and t.customer_id),
                    'reference': t.customer_id if t else None},
        'dispute_history': {'available': 'prior_transactions' in kinds,
                            'note': 'Example evidence only; no historical database queried'},
        'policy': {'available': True,
                   'source': 'Public upstream reason-to-evidence map (not Visa proprietary rules)'},
    }


def trace_for(item: DemoCase, result: dict) -> list[dict]:
    case = item.case
    gaps = result.get('gaps', [])
    critical = [g for g in gaps if g.get('critical')]
    context = context_snapshot(item)
    kind = normalize_reason(case.reason_code, case.network_reason_code)
    return [
        {'step': '01', 'title': 'Intake & classify', 'status': 'completed',
         'detail': f'{kind.replace("_", " ").title()} · network code {case.network_reason_code or "N/A"}',
         'source': 'Provided synthetic case + upstream reason mapping'},
        {'step': '02', 'title': 'Gather case context', 'status': 'completed',
         'detail': f'Transaction and account: present · previous dispute history: {"present" if context["dispute_history"]["available"] else "not available"}',
         'source': 'Local sample record only; no service or database retrieval'},
        {'step': '03', 'title': 'Apply decision guardrails', 'status': 'completed',
         'detail': f'{round(float(result["score"])*100)}% evidence coverage · {len(critical)} critical gap(s) · upstream threshold 55%',
         'source': 'Upstream CaseEngine; deterministic rules'},
        {'step': '04', 'title': 'Recommend human review', 'status': 'review',
         'detail': ('Evidence ready for contest review' if result['recommendation'] == 'fight'
                    else 'Insufficient evidence: accept recommendation for review'),
         'source': 'Advisory route; no payment or gateway action'},
        {'step': '05', 'title': 'Record the decision', 'status': 'completed',
         'detail': 'Local triage event written to SQLite audit log',
         'source': 'Companion demonstration layer'},
    ]


class EvidencePayload(BaseModel):
    kind: str = Field(min_length=3, max_length=80, pattern=r'^[a-z][a-z0-9_]+$')
    content: str = Field(min_length=3, max_length=500)


@app.get('/', response_class=HTMLResponse)
def index():
    return STATIC_FILE.read_text(encoding='utf-8')


@app.get('/api/cases')
def list_cases():
    with LOCK:
        return [{'id': key, 'label': item.label, 'detail': item.detail,
                 'reason': item.case.reason_code, 'network_code': item.case.network_reason_code,
                 'amount': item.case.amount, 'currency': item.case.currency,
                 'evidence_count': len(item.case.evidence), 'category': item.category}
                for key, item in WORKING.items()]


@app.get('/api/cases/{case_id}')
def case_details(case_id: str):
    with LOCK:
        item = get_case(case_id)
        return {'label': item.label, 'detail': item.detail,
                'category': item.category, 'case': item.case.to_dict(),
                'context': context_snapshot(item)}


@app.post('/api/cases/{case_id}/triage')
def triage_case(case_id: str):
    with LOCK:
        item = get_case(case_id)
        started = time.perf_counter_ns()
        # force_templates is deliberate: this demo does not run an LLM agent.
        result = DisputeAgent(force_templates=True).triage(item.case)
        elapsed_ms = (time.perf_counter_ns() - started) / 1_000_000
        payload = result.to_dict()
        trace = trace_for(item, payload)
        log_event(case_id, 'triage', {'recommendation': result.recommendation,
                                     'score': result.score,
                                     'critical_gaps': sum(bool(g.critical) for g in result.gaps),
                                     'submitted': result.submitted,
                                     'workflow': 'deterministic_synthetic'}, elapsed_ms)
        return {'result': payload, 'trace': trace,
                'context': context_snapshot(item),
                'elapsed_ms': round(elapsed_ms, 4),
                'execution': 'public_caseengine_with_template_draft',
                'simulation': True, 'llm_invoked': False, 'gateway_submissions': 0}


@app.post('/api/cases/{case_id}/evidence')
def append_evidence(case_id: str, payload: EvidencePayload):
    with LOCK:
        item = get_case(case_id)
        # Only permit evidence required for THIS case, including alternatives.
        required = adjust_requirements(
            spec_for(normalize_reason(item.case.reason_code, item.case.network_reason_code)),
            is_digital=bool(item.case.transaction and item.case.transaction.is_digital),
            is_subscription=bool(item.case.transaction and item.case.transaction.is_subscription))
        allowed = {r.kind for r in required}
        allowed.update(a for r in required for a in r.alternatives)
        if payload.kind not in allowed:
            raise HTTPException(422, 'Evidence kind is not relevant to this dispute reason')
        content = payload.content.strip()
        if len(content) < 3:
            raise HTTPException(422, 'Provide at least 3 characters of example evidence text')
        updated = replace(item.case,
                          evidence=[e for e in item.case.evidence if e.kind != payload.kind]
                          + [Evidence(kind=payload.kind, content=content, present=True)])
        WORKING[case_id] = replace(item, case=updated)
        log_event(case_id, 'evidence_added', {'kind': payload.kind,
                                              'content_length': len(content)})
        return {'ok': True, 'case': updated.to_dict()}


@app.get('/api/audit')
def audit():
    with LOCK, connect_db() as db:
        rows = db.execute('''SELECT id,event_time,case_id,event,detail,elapsed_ms
                             FROM audit ORDER BY id DESC LIMIT 50''').fetchall()
    return [{'id': i, 'time': at, 'case_id': cid, 'event': evt,
             'detail': json.loads(detail), 'elapsed_ms': elapsed}
            for i, at, cid, evt, detail, elapsed in rows]


@app.get('/api/metrics')
def metrics():
    with LOCK, connect_db() as db:
        samples = [row[0] for row in db.execute(
            "SELECT elapsed_ms FROM audit WHERE event='triage' AND elapsed_ms IS NOT NULL")]
        count = db.execute("SELECT COUNT(*) FROM audit WHERE event='evidence_added'").fetchone()[0]
    samples.sort()
    def pct(p: float):
        return round(samples[max(0, int((len(samples)-1)*p))], 4) if samples else None
    return {'triage_runs': len(samples), 'evidence_events': count,
            'p50_ms': pct(.50), 'p95_ms': pct(.95), 'p99_ms': pct(.99),
            'mode': 'deterministic synthetic', 'gateway_submissions': 0,
            'note': 'Current-session local wall time; not the deck benchmark or Visa latency'}


@app.post('/api/reset')
def reset():
    with LOCK:
        WORKING.clear()
        WORKING.update(seed_cases())
        with connect_db() as db:
            db.execute('DELETE FROM audit')
    return {'ok': True, 'cases': len(WORKING)}


@app.get('/health')
def health():
    return {'ok': True, 'mode': 'synthetic_only', 'currency': 'USD',
            'llm_invoked': False, 'gateway_connected': False}

"""Dispute-agent: triage a chargeback, score evidence, draft the response.

v0 does not submit a dispute to a card network or a payment gateway.
"""

from dispute_agent.agent import DEFAULT_MODEL, DisputeAgent, triage
from dispute_agent.caseengine import CaseEngine, EngineConfig, decide, list_gaps, score_evidence
from dispute_agent.models import (
    CasePlan,
    Dispute,
    Evidence,
    EvidenceGap,
    EvidenceKind,
    ReasonCode,
    ResponsePackage,
    Transaction,
)
from dispute_agent.reasons import (
    CORE_CATEGORIES,
    SPECS,
    normalize_reason,
    required_evidence,
    spec_for,
)
from dispute_agent.sources import generate_demo, load_case
from dispute_agent.templates import build_package, draft_narrative

__version__ = "0.1.0"

__all__ = [
    "CORE_CATEGORIES",
    "DEFAULT_MODEL",
    "CaseEngine",
    "CasePlan",
    "Dispute",
    "DisputeAgent",
    "EngineConfig",
    "Evidence",
    "EvidenceGap",
    "EvidenceKind",
    "ReasonCode",
    "ResponsePackage",
    "SPECS",
    "Transaction",
    "__version__",
    "build_package",
    "decide",
    "draft_narrative",
    "generate_demo",
    "list_gaps",
    "load_case",
    "normalize_reason",
    "required_evidence",
    "score_evidence",
    "spec_for",
    "triage",
]


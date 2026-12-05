"""Deterministic case engine: score evidence, list gaps, accept or fight.

No API key. No network. The agent layer in ``agent.py`` only drafts tone
on top of this plan.
"""

from __future__ import annotations

from dataclasses import dataclass

from dispute_agent.models import CasePlan, Dispute, EvidenceGap
from dispute_agent.reasons import (
    EvidenceReq,
    ReasonSpec,
    adjust_requirements,
    spec_for,
)


@dataclass(frozen=True)
class EngineConfig:
    """Thresholds for the accept-or-fight decision."""

    fight_threshold: float = 0.55
    strong_threshold: float = 0.80
    require_critical: bool = True

    def __post_init__(self) -> None:
        for name in ("fight_threshold", "strong_threshold"):
            val = getattr(self, name)
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                raise ValueError(f"{name} must be a finite number")
            if val != val or val in (float("inf"), float("-inf")):
                raise ValueError(f"{name} must be a finite number")


def _txn_flags(dispute: Dispute) -> tuple[bool, bool]:
    txn = dispute.transaction
    if txn is None:
        return False, False
    return bool(txn.is_digital), bool(txn.is_subscription)


def _present(dispute: Dispute) -> set[str]:
    return dispute.present_kinds()


def _gap_for(req: EvidenceReq) -> EvidenceGap:
    alts = ""
    if req.alternatives:
        joined = ", ".join(req.alternatives)
        alts = f" Also satisfied by: {joined}."
    return EvidenceGap(
        kind=req.kind,
        description=(req.description + alts).strip(),
        critical=req.critical,
        weight=req.weight,
        how_to_obtain=req.how_to_obtain,
    )


def _strength(score: float, config: EngineConfig) -> str:
    if score >= config.strong_threshold:
        return "strong"
    if score >= config.fight_threshold:
        return "moderate"
    return "weak"


def _pick_argument(
    spec: ReasonSpec,
    present: set[str],
    dispute: Dispute,
    missing_critical: list[str],
) -> str:
    """Choose the strongest factual line the merchant can lead with."""
    amount = f"{dispute.currency} {dispute.amount}"
    txn = dispute.transaction
    if txn is not None:
        from dispute_agent.models import format_money

        amount = format_money(txn.amount, txn.currency)

    if missing_critical:
        missing = ", ".join(missing_critical)
        return (
            f"Critical evidence is missing ({missing}). A representment on "
            f"{spec.label.lower()} is unlikely to succeed on the current file."
        )

    for kind in spec.strongest_order:
        if kind not in present:
            continue
        snippet = _argument_for_kind(kind, spec.category, amount, dispute)
        if snippet:
            return snippet

    if present:
        kinds = ", ".join(sorted(present))
        return (
            f"The file has {kinds}. Lead with the documents that directly "
            f"answer the {spec.label.lower()} claim."
        )
    return (
        f"No evidence is on file for this {spec.label.lower()} dispute "
        f"({amount}). Accept unless documents can be attached before the deadline."
    )


def _argument_for_kind(kind: str, category: str, amount: str, dispute: Dispute) -> str:
    content = ""
    for item in dispute.evidence:
        if item.kind == kind and item.has_content():
            content = (item.content or item.filename or "").strip()
            break
    clipped = content[:180] if content else ""

    if kind == "three_d_secure":
        extra = f" Record: {clipped}." if clipped else ""
        return (
            f"The cardholder authenticated the {amount} charge with 3-D Secure, "
            f"which is compelling evidence on a fraud claim.{extra}"
        )
    if kind == "avs_cvc":
        extra = f" Result: {clipped}." if clipped else ""
        return (
            f"AVS and CVC matched at authorization for {amount}, which supports "
            f"that the person at checkout knew the card details.{extra}"
        )
    if kind == "customer_purchase_ip":
        extra = f" IP/device: {clipped}." if clipped else ""
        return (
            f"Checkout IP and device data are on file for the {amount} payment "
            f"and can be compared with the cardholder's usual activity.{extra}"
        )
    if kind == "shipping_documentation":
        extra = f" Proof: {clipped}." if clipped else ""
        return (
            f"Shipment or delivery documentation shows the goods for {amount} "
            f"left the merchant and reached the stated address.{extra}"
        )
    if kind == "shipping_tracking_number":
        extra = f" Tracking: {clipped}." if clipped else ""
        return (
            f"A carrier tracking number is on file for the {amount} order "
            f"and can be verified independently.{extra}"
        )
    if kind == "access_activity_log":
        extra = f" Log: {clipped}." if clipped else ""
        return (
            f"Access or download logs show the customer used the digital product "
            f"tied to the {amount} charge.{extra}"
        )
    if kind == "service_documentation":
        extra = f" Record: {clipped}." if clipped else ""
        return (
            f"Service records show the work for {amount} was completed.{extra}"
        )
    if kind == "product_description":
        extra = f" Listing: {clipped}." if clipped else ""
        return (
            f"The listing as sold matches what was delivered for {amount}. "
            f"Any quality claim should have gone through the return process first.{extra}"
        )
    if kind == "duplicate_charge_documentation":
        extra = f" Logs: {clipped}." if clipped else ""
        return (
            f"Authorization logs show the {amount} charge is not a second capture "
            f"of the same order.{extra}"
        )
    if kind == "duplicate_charge_id":
        extra = f" Other id: {clipped}." if clipped else ""
        return (
            f"The alleged duplicate is a different payment id, so this {amount} "
            f"charge stands on its own.{extra}"
        )
    if kind == "duplicate_charge_explanation":
        extra = f" {clipped}." if clipped else ""
        return (
            f"The two charges cover different orders or dates, not a double "
            f"post of {amount}.{extra}"
        )
    if kind == "cancellation_rebuttal":
        extra = f" Log: {clipped}." if clipped else ""
        return (
            f"The subscription log shows no timely cancellation before this "
            f"{amount} renewal.{extra}"
        )
    if kind == "usage_logs":
        extra = f" Use: {clipped}." if clipped else ""
        return (
            f"The account was used after the date the cardholder says they "
            f"canceled, which undercuts a {amount} subscription-canceled claim.{extra}"
        )
    if kind == "cancellation_policy":
        extra = f" Policy: {clipped}." if clipped else ""
        return (
            f"The customer agreed to a cancellation cutoff before this {amount} "
            f"renewal billed.{extra}"
        )
    if kind == "refund_confirmation":
        extra = f" Refund: {clipped}." if clipped else ""
        return (
            f"A refund for the {amount} charge already posted, so a credit-not-processed "
            f"claim is stale.{extra}"
        )
    if kind == "refund_refusal_explanation":
        extra = f" {clipped}." if clipped else ""
        return (
            f"The refund policy the customer accepted does not require a credit "
            f"on this {amount} charge.{extra}"
        )
    if kind == "refund_policy":
        extra = f" Policy: {clipped}." if clipped else ""
        return (
            f"Checkout refund terms govern this {amount} claim.{extra}"
        )
    if kind == "customer_communication":
        extra = f" Thread: {clipped}." if clipped else ""
        return (
            f"Customer messages before the dispute support that the {amount} "
            f"purchase was recognized.{extra}"
        )
    if kind == "receipt":
        extra = f" Receipt: {clipped}." if clipped else ""
        return (
            f"The receipt documents the {amount} purchase the cardholder is disputing.{extra}"
        )
    if kind == "prior_transactions":
        extra = f" History: {clipped}." if clipped else ""
        return (
            f"The same card or account has prior undisputed purchases, which "
            f"supports that this {amount} charge is not first-time fraud.{extra}"
        )
    if category:
        return ""
    return ""


def _rationale(
    spec: ReasonSpec,
    score: float,
    recommendation: str,
    present: list[str],
    gaps: list[EvidenceGap],
    missing_critical: list[str],
) -> str:
    n_req = len(present) + len(gaps)
    n_present = len(present)
    score_pct = int(round(score * 100))
    if recommendation == "fight":
        action = (
            f"Fight. Evidence coverage is {score_pct}% "
            f"({n_present} of {n_req} required kinds)."
        )
    else:
        action = (
            f"Accept. Evidence coverage is {score_pct}% "
            f"({n_present} of {n_req} required kinds), below the fight bar."
        )
    if missing_critical:
        action += f" Missing critical: {', '.join(missing_critical)}."
    optional_gaps = [g.kind for g in gaps if not g.critical]
    if optional_gaps and recommendation == "fight":
        action += f" Optional still missing: {', '.join(optional_gaps)}."
    action += f" Category: {spec.label}."
    return action


def score_evidence(dispute: Dispute, config: EngineConfig | None = None) -> CasePlan:
    """Score the case, list gaps, and recommend accept or fight."""
    if not isinstance(dispute, Dispute):
        raise TypeError(f"dispute must be a Dispute, not {type(dispute).__name__}")
    config = config or EngineConfig()
    spec = spec_for(dispute.category)
    is_digital, is_subscription = _txn_flags(dispute)
    reqs = adjust_requirements(spec, is_digital=is_digital, is_subscription=is_subscription)
    present_set = _present(dispute)

    total_weight = sum(req.weight for req in reqs) or 1.0
    earned = 0.0
    gaps: list[EvidenceGap] = []
    present: list[str] = []
    missing_critical: list[str] = []
    required_kinds: list[str] = []

    for req in reqs:
        required_kinds.append(req.kind)
        if req.satisfied_by(present_set):
            earned += req.weight
            if req.kind in present_set:
                if req.kind not in present:
                    present.append(req.kind)
            else:
                matched_alt = next((alt for alt in req.alternatives if alt in present_set), req.kind)
                if matched_alt not in present:
                    present.append(matched_alt)
        else:
            gaps.append(_gap_for(req))
            if req.critical:
                missing_critical.append(req.kind)

    score = round(earned / total_weight, 4)
    if score < 0:
        score = 0.0
    if score > 1:
        score = 1.0

    blocked = bool(config.require_critical and missing_critical)
    recommendation = "fight" if (score >= config.fight_threshold and not blocked) else "accept"
    strength = _strength(score, config)
    argument = _pick_argument(spec, present_set, dispute, missing_critical)
    rationale = _rationale(spec, score, recommendation, present, gaps, missing_critical)

    return CasePlan(
        dispute_id=dispute.id,
        recommendation=recommendation,
        score=score,
        strength=strength,
        category=spec.category,
        network_codes=spec.network_codes,
        gaps=gaps,
        present=present,
        strongest_argument=argument,
        rationale=rationale,
        required_kinds=required_kinds,
        missing_critical=missing_critical,
    )


class CaseEngine:
    """Thin object wrapper around ``score_evidence``."""

    def __init__(self, config: EngineConfig | None = None) -> None:
        self.config = config or EngineConfig()

    def plan(self, dispute: Dispute) -> CasePlan:
        return score_evidence(dispute, self.config)

    def recommend(self, dispute: Dispute) -> str:
        return self.plan(dispute).recommendation


def list_gaps(dispute: Dispute, config: EngineConfig | None = None) -> list[EvidenceGap]:
    return score_evidence(dispute, config).gaps


def decide(dispute: Dispute, config: EngineConfig | None = None) -> str:
    """Return ``fight`` or ``accept``."""
    return score_evidence(dispute, config).recommendation


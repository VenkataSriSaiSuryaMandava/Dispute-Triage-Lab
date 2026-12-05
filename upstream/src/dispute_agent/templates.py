"""Templated representment narrative. Used when no API key is set.

The model layer may replace the body. Nothing here is submitted.
"""

from __future__ import annotations

from dispute_agent.models import (
    CasePlan,
    Dispute,
    ResponsePackage,
    format_money,
)


def _amount(dispute: Dispute) -> str:
    if dispute.transaction is not None:
        return format_money(dispute.transaction.amount, dispute.transaction.currency)
    return format_money(dispute.amount, dispute.currency)


def _txn_line(dispute: Dispute) -> str:
    txn = dispute.transaction
    amount = _amount(dispute)
    if txn is None:
        return f"Transaction amount {amount}."
    when = txn.occurred_at.strftime("%Y-%m-%d") if txn.occurred_at is not None else "unknown date"
    bits = [f"Payment {txn.id} for {amount} on {when}"]
    if txn.order_id:
        bits.append(f"order {txn.order_id}")
    if txn.product_description:
        bits.append(txn.product_description)
    if txn.is_digital:
        bits.append("digital fulfillment")
    if txn.is_subscription:
        bits.append("recurring billing")
    return ", ".join(bits) + "."


def _evidence_block(dispute: Dispute, plan: CasePlan) -> str:
    lines = []
    by_kind = {item.kind: item for item in dispute.evidence if item.has_content()}
    for kind in plan.present:
        item = by_kind.get(kind)
        if item is None:
            # Satisfied via an alternative that is on the dispute.
            for alt in dispute.evidence:
                if alt.has_content() and alt.kind not in {e.split(":")[0] for e in lines}:
                    snippet = (alt.content or alt.filename or "").strip()
                    extra = f": {snippet[:160]}" if snippet else ""
                    lines.append(f"- {alt.kind}{extra}")
                    break
            else:
                lines.append(f"- {kind}")
            continue
        snippet = (item.content or item.filename or "").strip()
        extra = f": {snippet[:160]}" if snippet else ""
        lines.append(f"- {kind}{extra}")
    if not lines:
        return "None attached."
    # Deduplicate while keeping order
    seen: set[str] = set()
    unique = []
    for line in lines:
        if line in seen:
            continue
        seen.add(line)
        unique.append(line)
    return "\n".join(unique)


def _gap_block(plan: CasePlan) -> str:
    if not plan.gaps:
        return "None. Required kinds for this reason code are on file."
    lines = []
    for gap in plan.gaps:
        flag = "critical" if gap.critical else "useful"
        how = f" {gap.how_to_obtain}" if gap.how_to_obtain else ""
        lines.append(f"- {gap.kind} ({flag}): {gap.description}{how}")
    return "\n".join(lines)


def draft_narrative(dispute: Dispute, plan: CasePlan) -> str:
    """Factual representment letter. Not submitted."""
    amount = _amount(dispute)
    codes = ", ".join(plan.network_codes) if plan.network_codes else "n/a"
    due = ""
    if dispute.due_by is not None:
        due = f" Respond by {dispute.due_by.strftime('%Y-%m-%d')}."
    claim = dispute.cardholder_claim.strip()
    claim_line = f" Cardholder claim: {claim}." if claim else ""

    if plan.recommendation == "accept":
        header = (
            f"Recommendation: accept dispute {dispute.id}. Do not represent.\n\n"
        )
        body = (
            f"{header}"
            f"Reason category: {plan.category} (network codes {codes}). "
            f"Amount {amount}.{claim_line}{due}\n\n"
            f"{_txn_line(dispute)}\n\n"
            f"Why accept: {plan.rationale}\n\n"
            f"Strongest available line: {plan.strongest_argument}\n\n"
            f"Evidence on file:\n{_evidence_block(dispute, plan)}\n\n"
            f"Gaps:\n{_gap_block(plan)}\n\n"
            f"This is a draft recommendation. It has not been submitted to a "
            f"card network or a payment gateway."
        )
        return body

    header = f"Recommendation: fight dispute {dispute.id} (representment draft).\n\n"
    body = (
        f"{header}"
        f"Reason category: {plan.category} (network codes {codes}). "
        f"Amount {amount}. Strength {plan.strength} "
        f"(score {plan.score:.2f}).{claim_line}{due}\n\n"
        f"{_txn_line(dispute)}\n\n"
        f"Merchant position: {plan.strongest_argument}\n\n"
        f"{plan.rationale}\n\n"
        f"Evidence to attach:\n{_evidence_block(dispute, plan)}\n\n"
        f"Gaps still open:\n{_gap_block(plan)}\n\n"
        f"This package is a draft. It has not been submitted to a card "
        f"network or a payment gateway."
    )
    return body


def build_package(
    dispute: Dispute,
    plan: CasePlan,
    *,
    narrative: str | None = None,
    used_model: bool = False,
) -> ResponsePackage:
    text = narrative if narrative and narrative.strip() else draft_narrative(dispute, plan)
    return ResponsePackage(
        dispute_id=dispute.id,
        recommendation=plan.recommendation,
        score=plan.score,
        strength=plan.strength,
        reason_code=dispute.reason_code,
        category=plan.category,
        gaps=list(plan.gaps),
        present_kinds=list(plan.present),
        narrative=text,
        argument=plan.strongest_argument,
        evidence_index=list(plan.present),
        used_model=used_model,
        submitted=False,
        rationale=plan.rationale,
        plan=plan,
    )


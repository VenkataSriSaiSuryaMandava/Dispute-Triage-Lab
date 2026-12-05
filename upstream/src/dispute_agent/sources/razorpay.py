"""Map a Razorpay dispute object (public docs) onto ``Dispute``.

Field names follow the public contest/fetch payload:
https://razorpay.com/docs/api/disputes/contest/

This is a pure function. It does not call the Razorpay API, does not
use a key, and does not submit a contest.
"""

from __future__ import annotations

from typing import Any

from dispute_agent.models import (
    Dispute,
    Evidence,
    Transaction,
    _currency,
    _parse_int,
    parse_optional_dt,
    utcnow,
)
from dispute_agent.sources.generic import LoadError, _as_dict

# Razorpay evidence object keys -> canonical EvidenceKind.
# Docs: shipping_proof, billing_proof, cancellation_proof, customer_communication,
# proof_of_service, explanation_letter, refund_confirmation, access_activity_log,
# refund_cancellation_policy, term_and_conditions, others, summary.
RAZORPAY_EVIDENCE_MAP: dict[str, str] = {
    "shipping_proof": "shipping_documentation",
    "billing_proof": "receipt",
    "cancellation_proof": "cancellation_rebuttal",
    "customer_communication": "customer_communication",
    "proof_of_service": "service_documentation",
    "explanation_letter": "explanation_letter",
    "refund_confirmation": "refund_confirmation",
    "access_activity_log": "access_activity_log",
    "refund_cancellation_policy": "refund_policy",
    "term_and_conditions": "terms_and_conditions",
    "summary": "uncategorized",
}

OTHER_TYPE_MAP: dict[str, str] = {
    "receipt_signed_by_customer": "customer_signature",
    "customer_signature": "customer_signature",
    "tracking": "shipping_tracking_number",
    "invoice": "receipt",
    "3ds": "three_d_secure",
    "avs_cvc": "avs_cvc",
    "ip": "customer_purchase_ip",
}


def looks_like_razorpay(payload: dict[str, Any]) -> bool:
    if not isinstance(payload, dict):
        return False
    if payload.get("entity") == "dispute":
        return True
    nested = _unwrap(payload)
    if isinstance(nested, dict) and nested.get("entity") == "dispute":
        return True
    # Razorpay fetch/contest payloads always include payment_id plus phase or respond_by.
    if payload.get("payment_id") and (payload.get("phase") or payload.get("respond_by")):
        return True
    return False


def from_razorpay_object(payload: dict[str, Any]) -> Dispute:
    """Map a Razorpay dispute entity or webhook envelope."""
    if not isinstance(payload, dict):
        raise LoadError("expected a Razorpay dispute object")
    entity = _unwrap(payload)
    if not isinstance(entity, dict):
        raise LoadError("expected a Razorpay dispute object")

    payment_id = str(entity.get("payment_id") or entity.get("payment") or "pay_unknown")
    try:
        amount = _parse_int(entity.get("amount"), field="amount")
        raw_currency = entity.get("currency")
        if raw_currency is None or (isinstance(raw_currency, str) and not raw_currency.strip()):
            currency = "INR"
        else:
            currency = _currency(raw_currency)
    except (TypeError, ValueError) as exc:
        raise LoadError(f"invalid Razorpay dispute object: {exc}") from exc
    created = parse_optional_dt(entity.get("created_at"))
    notes = entity.get("notes") if isinstance(entity.get("notes"), dict) else {}

    transaction = Transaction(
        id=payment_id,
        amount=amount,
        currency=currency,
        occurred_at=created or parse_optional_dt(notes.get("paid_at")) or utcnow(),
        payment_method=str(notes.get("method") or "card"),
        merchant_descriptor=str(notes.get("descriptor") or ""),
        customer_id=str(notes.get("customer_id") or "") or None,
        customer_email=str(notes.get("email") or "") or None,
        customer_name=str(notes.get("name") or "") or None,
        order_id=str(entity.get("order_id") or notes.get("order_id") or "") or None,
        product_description=str(notes.get("description") or notes.get("product") or "") or None,
        is_subscription=bool(notes.get("subscription_id") or entity.get("subscription_id")),
        is_digital=bool(notes.get("is_digital")),
        ip_address=str(notes.get("ip") or "") or None,
        metadata={k: v for k, v in notes.items() if isinstance(k, str)},
    )

    reason = str(entity.get("reason_code") or entity.get("reason") or "chargeback")
    evidence_blob = entity.get("evidence")
    if evidence_blob is None or evidence_blob == "":
        evidence_blob = {}
    if evidence_blob and not isinstance(evidence_blob, dict):
        raise LoadError("Razorpay evidence must be an object")
    evidence = _evidence_from_razorpay(evidence_blob)

    return Dispute(
        id=str(entity.get("id") or "disp_unknown"),
        reason_code=reason,
        amount=amount,
        currency=currency,
        status=str(entity.get("status") or "open"),
        network=str(notes.get("network") or ""),
        network_reason_code=str(entity.get("network_reason_code") or notes.get("network_reason_code") or ""),
        gateway="razorpay",
        due_by=parse_optional_dt(entity.get("respond_by")),
        created_at=created,
        transaction=transaction,
        evidence=evidence,
        cardholder_claim=str(entity.get("reason_description") or ""),
        metadata={
            "phase": entity.get("phase"),
            "payment_id": payment_id,
            "amount_deducted": entity.get("amount_deducted"),
        },
    )


def load_razorpay(data: dict[str, Any] | str) -> Dispute:
    payload = _as_dict(data) if not isinstance(data, dict) else data
    try:
        return from_razorpay_object(payload)
    except LoadError:
        raise
    except (KeyError, TypeError, ValueError) as exc:
        raise LoadError(f"invalid Razorpay dispute object: {exc}") from exc


def _unwrap(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return payload
    body = payload.get("payload", payload)
    if isinstance(body, dict) and "dispute" in body:
        nested = body["dispute"]
        if isinstance(nested, dict):
            return nested.get("entity", nested) if isinstance(nested.get("entity"), dict) else nested
    if isinstance(body, dict) and "entity" in body and body.get("entity") == "dispute":
        return body
    if payload.get("entity") == "dispute":
        return payload
    if payload.get("object") == "dispute":
        return payload
    return payload


def _evidence_from_razorpay(blob: Any) -> list[Evidence]:
    items: list[Evidence] = []
    if not isinstance(blob, dict):
        return items
    for raw_key, raw_val in blob.items():
        if raw_key in {"amount", "submitted_at"}:
            continue
        if raw_key == "others":
            items.extend(_from_others(raw_val))
            continue
        kind = RAZORPAY_EVIDENCE_MAP.get(str(raw_key), str(raw_key))
        content = _stringify_proof(raw_val)
        if not content:
            continue
        items.append(Evidence(kind=kind, content=content, present=True))
        # refund_cancellation_policy also counts as cancellation_policy.
        if raw_key == "refund_cancellation_policy":
            items.append(Evidence(kind="cancellation_policy", content=content, present=True))
    return items


def _from_others(raw_val: Any) -> list[Evidence]:
    rows: list[Evidence] = []
    if not isinstance(raw_val, list):
        return rows
    for entry in raw_val:
        if not isinstance(entry, dict):
            continue
        other_type = str(entry.get("type") or "uncategorized")
        kind = OTHER_TYPE_MAP.get(other_type, other_type)
        ids = entry.get("document_ids") or entry.get("documents") or []
        content = _stringify_proof(ids) or other_type
        rows.append(Evidence(kind=kind, content=content, filename=None, present=True))
    return rows


def _stringify_proof(value: Any) -> str:
    if value is None or value is False or value == "":
        return ""
    if isinstance(value, list):
        parts = [str(v).strip() for v in value if v not in (None, "", [])]
        return ", ".join(parts)
    if isinstance(value, dict):
        return json_dumps_safe(value)
    return str(value).strip()


def json_dumps_safe(value: dict[str, Any]) -> str:
    import json

    return json.dumps(value, default=str)


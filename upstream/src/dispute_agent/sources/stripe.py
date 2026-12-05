"""Map a Stripe dispute object (public docs) onto ``Dispute``.

Field names follow the public Dispute object:
https://docs.stripe.com/api/disputes/object

This is a pure function. It does not call the Stripe API, does not use
a key, and does not submit evidence.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from dispute_agent.models import (
    Dispute,
    Evidence,
    Transaction,
    _currency,
    _parse_int,
    parse_optional_dt,
)
from dispute_agent.sources.generic import LoadError, _as_dict

# Stripe evidence hash keys that already match canonical kinds, plus aliases.
STRIPE_EVIDENCE_MAP: dict[str, str] = {
    "access_activity_log": "access_activity_log",
    "billing_address": "billing_address",
    "cancellation_policy": "cancellation_policy",
    "cancellation_policy_disclosure": "cancellation_policy",
    "cancellation_rebuttal": "cancellation_rebuttal",
    "customer_communication": "customer_communication",
    "customer_email_address": "customer_email",
    "customer_name": "customer_name",
    "customer_purchase_ip": "customer_purchase_ip",
    "customer_signature": "customer_signature",
    "duplicate_charge_documentation": "duplicate_charge_documentation",
    "duplicate_charge_explanation": "duplicate_charge_explanation",
    "duplicate_charge_id": "duplicate_charge_id",
    "product_description": "product_description",
    "receipt": "receipt",
    "refund_policy": "refund_policy",
    "refund_policy_disclosure": "refund_policy",
    "refund_refusal_explanation": "refund_refusal_explanation",
    "service_date": "service_documentation",
    "service_documentation": "service_documentation",
    "shipping_address": "shipping_address",
    "shipping_carrier": "shipping_carrier",
    "shipping_date": "shipping_date",
    "shipping_documentation": "shipping_documentation",
    "shipping_tracking_number": "shipping_tracking_number",
    "uncategorized_file": "uncategorized",
    "uncategorized_text": "explanation_letter",
}


def looks_like_stripe(payload: dict[str, Any]) -> bool:
    if not isinstance(payload, dict):
        return False
    if payload.get("object") == "dispute":
        return True
    ident = str(payload.get("id") or "")
    if ident.startswith("du_"):
        return True
    nested = _unwrap(payload)
    if nested is not payload and isinstance(nested, dict) and nested.get("object") == "dispute":
        return True
    return False


def from_stripe_object(payload: dict[str, Any]) -> Dispute:
    """Map a Stripe dispute, or a webhook ``data.object`` envelope."""
    if not isinstance(payload, dict):
        raise LoadError("expected a Stripe dispute object")
    entity = _unwrap(payload)
    if not isinstance(entity, dict):
        raise LoadError("expected a Stripe dispute object")

    try:
        amount = _parse_int(entity.get("amount"), field="amount")
        currency = _currency(entity.get("currency") or "usd")
    except (TypeError, ValueError) as exc:
        raise LoadError(f"invalid Stripe dispute object: {exc}") from exc
    created = parse_optional_dt(entity.get("created"))
    evidence_details = entity.get("evidence_details") or {}
    due_by = parse_optional_dt(
        evidence_details.get("due_by") if isinstance(evidence_details, dict) else None
    )
    pmd = entity.get("payment_method_details") or {}
    card = pmd.get("card") if isinstance(pmd, dict) else {}
    network = ""
    network_code = ""
    if isinstance(card, dict):
        network = str(card.get("network") or card.get("brand") or "")
        network_code = str(card.get("network_reason_code") or "")

    charge = entity.get("charge")
    payment_intent = entity.get("payment_intent")
    txn_id = ""
    if isinstance(charge, str):
        txn_id = charge
    elif isinstance(charge, dict):
        txn_id = str(charge.get("id") or "")
    if not txn_id and isinstance(payment_intent, str):
        txn_id = payment_intent
    elif not txn_id and isinstance(payment_intent, dict):
        txn_id = str(payment_intent.get("id") or "")
    if not txn_id:
        txn_id = str(entity.get("id") or "ch_unknown")

    evidence_blob = entity.get("evidence")
    if evidence_blob is None or evidence_blob == "":
        evidence_blob = {}
    if evidence_blob and not isinstance(evidence_blob, dict):
        raise LoadError("Stripe evidence must be an object")
    evidence = _evidence_from_stripe(evidence_blob)
    ip = ""
    email = ""
    name = ""
    product = ""
    if isinstance(evidence_blob, dict):
        ip = str(evidence_blob.get("customer_purchase_ip") or "")
        email = str(evidence_blob.get("customer_email_address") or "")
        name = str(evidence_blob.get("customer_name") or "")
        product = str(evidence_blob.get("product_description") or "")

    metadata = entity.get("metadata") if isinstance(entity.get("metadata"), dict) else {}
    transaction = Transaction(
        id=txn_id,
        amount=amount,
        currency=currency,
        occurred_at=created or datetime.now(timezone.utc),
        payment_method="card",
        merchant_descriptor=str(metadata.get("descriptor") or ""),
        customer_id=str(entity.get("customer") or metadata.get("customer_id") or "") or None,
        customer_email=email or None,
        customer_name=name or None,
        order_id=str(metadata.get("order_id") or "") or None,
        product_description=product or None,
        is_subscription=bool(metadata.get("subscription") or metadata.get("is_subscription")),
        is_digital=bool(metadata.get("is_digital")),
        ip_address=ip or None,
        metadata={k: v for k, v in metadata.items() if isinstance(k, str)},
    )

    return Dispute(
        id=str(entity.get("id") or "du_unknown"),
        reason_code=str(entity.get("reason") or "general"),
        amount=amount,
        currency=currency,
        status=str(entity.get("status") or "needs_response"),
        network=network,
        network_reason_code=network_code,
        gateway="stripe",
        due_by=due_by,
        created_at=created,
        transaction=transaction,
        evidence=evidence,
        cardholder_claim=str(entity.get("reason") or ""),
        metadata={
            "charge": txn_id,
            "is_charge_refundable": entity.get("is_charge_refundable"),
        },
    )


def load_stripe(data: dict[str, Any] | str) -> Dispute:
    payload = _as_dict(data) if not isinstance(data, dict) else data
    try:
        return from_stripe_object(payload)
    except LoadError:
        raise
    except (KeyError, TypeError, ValueError) as exc:
        raise LoadError(f"invalid Stripe dispute object: {exc}") from exc


def _unwrap(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return payload
    if payload.get("object") == "event" or "data" in payload:
        data = payload.get("data") or {}
        if isinstance(data, dict) and isinstance(data.get("object"), dict):
            return data["object"]
    if payload.get("object") == "dispute":
        return payload
    return payload


def _evidence_from_stripe(blob: Any) -> list[Evidence]:
    items: list[Evidence] = []
    if not isinstance(blob, dict):
        return items
    for raw_key, raw_val in blob.items():
        if raw_val is None or raw_val == "" or raw_val is False:
            continue
        kind = STRIPE_EVIDENCE_MAP.get(str(raw_key), str(raw_key))
        content = str(raw_val).strip()
        if not content:
            continue
        items.append(Evidence(kind=kind, content=content, present=True))
    return items


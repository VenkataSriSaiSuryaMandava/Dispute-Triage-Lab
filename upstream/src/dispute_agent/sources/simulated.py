"""Deterministic generated cases covering the six core reason codes."""

from __future__ import annotations

from datetime import datetime, timezone

from dispute_agent.models import Dispute, Evidence, Transaction
from dispute_agent.reasons import CORE_CATEGORIES

DEMO_NOW = datetime(2026, 8, 21, 12, 0, tzinfo=timezone.utc)


def generate_cases(seed: int = 42) -> list[Dispute]:
    """Build a fixed mix of strong and weak cases. ``seed`` only tags ids."""

    tag = seed % 1000
    cases = [
        _fraud_strong(tag),
        _fraud_empty(tag),
        _pnr_delivered(tag),
        _pnr_missing(tag),
        _pnr_digital(tag),
        _unacceptable_weak(tag),
        _duplicate_explained(tag),
        _subscription_usage(tag),
        _credit_refunded(tag),
        _credit_no_policy(tag),
    ]
    assert {c.reason_code for c in cases} >= set(CORE_CATEGORIES)
    return cases


def generate_demo(seed: int = 42) -> list[Dispute]:
    return generate_cases(seed=seed)


def _txn(
    tag: int,
    slug: str,
    amount: int,
    *,
    is_digital: bool = False,
    is_subscription: bool = False,
    product: str = "Widget",
    order: str | None = None,
) -> Transaction:
    return Transaction(
        id=f"pay_{tag}_{slug}",
        amount=amount,
        currency="INR",
        occurred_at=DEMO_NOW,
        payment_method="card",
        merchant_descriptor="DEMO*STORE",
        customer_id=f"cus_{slug}",
        customer_email=f"{slug}@example.com",
        customer_name="Ada Lovelace",
        order_id=order or f"ord_{tag}_{slug}",
        product_description=product,
        is_digital=is_digital,
        is_subscription=is_subscription,
        ip_address="203.0.113.10",
    )


def _disp(
    tag: int,
    slug: str,
    reason: str,
    amount: int,
    evidence: list[Evidence],
    *,
    network_code: str = "",
    is_digital: bool = False,
    is_subscription: bool = False,
    product: str = "Widget",
    claim: str = "",
) -> Dispute:
    return Dispute(
        id=f"disp_{tag}_{slug}",
        reason_code=reason,
        amount=amount,
        currency="INR",
        status="needs_response",
        network="visa",
        network_reason_code=network_code,
        gateway="simulated",
        due_by=DEMO_NOW,
        created_at=DEMO_NOW,
        transaction=_txn(
            tag,
            slug,
            amount,
            is_digital=is_digital,
            is_subscription=is_subscription,
            product=product,
        ),
        evidence=evidence,
        cardholder_claim=claim,
    )


def _e(kind: str, content: str) -> Evidence:
    return Evidence(kind=kind, content=content, present=True)


def _fraud_strong(tag: int) -> Dispute:
    return _disp(
        tag,
        "fraud_strong",
        "fraudulent",
        49900,
        [
            _e("receipt", "INV-1001 checkout confirmation 2026-08-01"),
            _e("customer_purchase_ip", "203.0.113.10 device fp abc123"),
            _e("avs_cvc", "AVS Y, CVC match"),
            _e("three_d_secure", "3DS transStatus=Y ECI=05"),
            _e("access_activity_log", "login 2026-08-01T12:04Z from 203.0.113.10"),
            _e("customer_communication", "customer emailed 'got my order, thanks'"),
            _e("prior_transactions", "pay_old_1 29900 on 2026-06-01, undisputed"),
        ],
        network_code="10.4",
        product="Pro monthly",
        is_subscription=True,
        is_digital=True,
        claim="I did not make this purchase",
    )


def _fraud_empty(tag: int) -> Dispute:
    return _disp(
        tag,
        "fraud_empty",
        "fraudulent",
        120000,
        [],
        network_code="4837",
        claim="Unrecognized charge",
    )


def _pnr_delivered(tag: int) -> Dispute:
    return _disp(
        tag,
        "pnr_delivered",
        "product_not_received",
        249900,
        [
            _e("shipping_documentation", "BlueDart POD signed at gate 12, 2026-08-03"),
            _e("shipping_tracking_number", "BD123456789IN"),
            _e("shipping_address", "12 Baker Street, Mumbai 400001"),
            _e("shipping_date", "2026-08-02"),
            _e("receipt", "INV-2044 mechanical keyboard"),
            _e("customer_communication", "customer asked 'where is my order' on 2026-08-02"),
            _e("terms_and_conditions", "delivery 3-5 business days, accepted at checkout"),
        ],
        network_code="13.1",
        product="Mechanical keyboard",
        claim="Package never arrived",
    )


def _pnr_missing(tag: int) -> Dispute:
    return _disp(
        tag,
        "pnr_missing",
        "product_not_received",
        8900,
        [_e("receipt", "INV-9 sticker pack")],
        network_code="4855",
        product="Sticker pack",
        claim="Never received",
    )


def _pnr_digital(tag: int) -> Dispute:
    return _disp(
        tag,
        "pnr_digital",
        "product_not_received",
        19900,
        [
            _e("access_activity_log", "download 2026-08-01T12:10Z pdf-license.bin"),
            _e("receipt", "INV-88 software license"),
            _e("customer_communication", "password-reset email opened"),
            _e("terms_and_conditions", "digital goods delivered by download"),
        ],
        network_code="13.1",
        is_digital=True,
        product="PDF license",
        claim="I never got the file",
    )


def _unacceptable_weak(tag: int) -> Dispute:
    return _disp(
        tag,
        "unacceptable_weak",
        "product_unacceptable",
        159900,
        [_e("receipt", "INV-77 headphones")],
        network_code="13.3",
        product="Headphones",
        claim="Not as described",
    )


def _duplicate_explained(tag: int) -> Dispute:
    return _disp(
        tag,
        "duplicate_explained",
        "duplicate",
        50000,
        [
            _e(
                "duplicate_charge_documentation",
                "pay_a 2026-08-01 10:00 SKU-1; pay_b 2026-08-01 16:00 SKU-2",
            ),
            _e(
                "duplicate_charge_explanation",
                "Two separate checkouts: morning keyboard, afternoon mouse. Different order ids.",
            ),
            _e("duplicate_charge_id", "pay_b_mouse"),
            _e("receipt", "INV-A keyboard; INV-B mouse"),
            _e("customer_communication", "we emailed the two invoices on 2026-08-02"),
        ],
        network_code="12.6.1",
        product="Keyboard and mouse",
        claim="Charged twice",
    )


def _subscription_usage(tag: int) -> Dispute:
    return _disp(
        tag,
        "sub_usage",
        "subscription_canceled",
        99900,
        [
            _e("cancellation_policy", "cancel 24h before renewal, accepted 2026-01-01"),
            _e("cancellation_rebuttal", "no cancel event before 2026-08-01 renewal"),
            _e("usage_logs", "dashboard login 2026-08-04 after alleged cancel"),
            _e("customer_communication", "renewal reminder emailed 2026-07-25"),
            _e("terms_and_conditions", "monthly auto-renew"),
        ],
        network_code="13.2",
        is_subscription=True,
        is_digital=True,
        product="Pro monthly",
        claim="I canceled last month",
    )


def _credit_refunded(tag: int) -> Dispute:
    return _disp(
        tag,
        "credit_refunded",
        "credit_not_processed",
        32000,
        [
            _e("refund_policy", "14-day refund, accepted at checkout"),
            _e("refund_confirmation", "rfnd_91 32000 INR posted 2026-08-10"),
            _e("refund_refusal_explanation", "credit already issued; no second refund due"),
            _e("customer_communication", "RMA approved 2026-08-08"),
            _e("receipt", "INV-91"),
            _e("terms_and_conditions", "refunds post in 5-7 days"),
        ],
        network_code="13.6",
        product="Returned mug",
        claim="Refund never arrived",
    )


def _credit_no_policy(tag: int) -> Dispute:
    return _disp(
        tag,
        "credit_no_policy",
        "credit_not_processed",
        75000,
        [_e("receipt", "INV-55")],
        network_code="4860",
        product="Course",
        claim="I returned it, no credit",
    )


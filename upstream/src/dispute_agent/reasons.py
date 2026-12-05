"""Reason-code to required-evidence map.

Each spec is data: network codes, aliases, weighted evidence, and a short
sourced comment. The case engine reads this file. It does not call a
network or a model.

Sources (public merchant-facing docs, not issuer rulebooks):
- Stripe, "Dispute reason codes", https://docs.stripe.com/disputes/reason-codes-defense-requirements
- Stripe, "The Dispute object", https://docs.stripe.com/api/disputes/object
- Visa / Mastercard / Amex codes as listed in that Stripe table
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from dispute_agent.models import EvidenceKind, ReasonCode

# Stripe category table: https://docs.stripe.com/disputes/reason-codes-defense-requirements
STRIPE_REASON_CODES_URL = "https://docs.stripe.com/disputes/reason-codes-defense-requirements"


@dataclass(frozen=True)
class EvidenceReq:
    """One evidence kind the issuer typically wants for this reason code."""

    kind: str
    weight: float
    critical: bool = False
    alternatives: tuple[str, ...] = ()
    description: str = ""
    how_to_obtain: str = ""

    def satisfied_by(self, present: set[str]) -> bool:
        if self.kind in present:
            return True
        return any(alt in present for alt in self.alternatives)


@dataclass(frozen=True)
class ReasonSpec:
    """Canonical category plus the evidence the networks ask for."""

    category: str
    label: str
    description: str
    network_codes: tuple[str, ...]
    aliases: tuple[str, ...]
    required: tuple[EvidenceReq, ...]
    source: str
    source_url: str = STRIPE_REASON_CODES_URL
    strongest_order: tuple[str, ...] = ()


def _slug(value: str) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="replace")
    text = str(value).strip().lower()
    for ch in (" ", "-", "/", "."):
        text = text.replace(ch, "_")
    while "__" in text:
        text = text.replace("__", "_")
    return text.strip("_")


# Visa 10.4 Other Fraud, card-absent (Stripe "Fraudulent" table).
# Mastercard 4837 No Cardholder Authorization. Amex F29 Card Not Present.
# Compelling evidence: AVS/CVV, device/IP, 3-D Secure, access logs, prior orders.
FRAUDULENT = ReasonSpec(
    category=ReasonCode.FRAUDULENT.value,
    label="Fraudulent / unauthorized",
    description=(
        "Cardholder claims they did not authorize or participate in the "
        "transaction (card-not-present fraud is the common e-commerce case)."
    ),
    network_codes=("10.4", "10.3", "4837", "F29", "F10"),
    aliases=(
        "fraudulent",
        "fraud",
        "unrecognized",
        "unauthorized",
        "unauthorised",
        "no_cardholder_authorization",
        "other_fraud_card_absent",
        "debit_not_authorized",
        "10_4",
        "10_3",
        "4837",
        "f29",
        "f10",
    ),
    required=(
        EvidenceReq(
            kind=EvidenceKind.RECEIPT.value,
            weight=0.15,
            critical=True,
            description="Order confirmation or receipt tying the card to the purchase.",
            how_to_obtain="Export the checkout receipt, invoice, or order confirmation email.",
        ),
        EvidenceReq(
            kind=EvidenceKind.CUSTOMER_PURCHASE_IP.value,
            weight=0.20,
            critical=True,
            alternatives=(EvidenceKind.THREE_D_SECURE.value,),
            description="IP / device data consistent with the cardholder, or 3-D Secure.",
            how_to_obtain="Pull the checkout IP, device fingerprint, and geolocation from your payment log.",
        ),
        EvidenceReq(
            kind=EvidenceKind.AVS_CVC.value,
            weight=0.15,
            description="AVS and CVC/CVV match results from authorization.",
            how_to_obtain="Copy AVS and CVC results from the authorization response.",
        ),
        EvidenceReq(
            kind=EvidenceKind.THREE_D_SECURE.value,
            weight=0.15,
            description="3-D Secure / SCA authentication record if the issuer challenged.",
            how_to_obtain="Export the 3DS authentication log (ECI, CAVV, transStatus) from the gateway.",
        ),
        EvidenceReq(
            kind=EvidenceKind.ACCESS_ACTIVITY_LOG.value,
            weight=0.15,
            alternatives=(EvidenceKind.USAGE_LOGS.value,),
            description="Proof the cardholder used the account, download, or service after purchase.",
            how_to_obtain="Export login, download, or streaming logs with timestamps and IP.",
        ),
        EvidenceReq(
            kind=EvidenceKind.CUSTOMER_COMMUNICATION.value,
            weight=0.10,
            description="Emails or chat where the cardholder acknowledged the order.",
            how_to_obtain="Attach support threads from before the dispute was filed.",
        ),
        EvidenceReq(
            kind=EvidenceKind.PRIOR_TRANSACTIONS.value,
            weight=0.10,
            description="Earlier undisputed purchases on the same card or account.",
            how_to_obtain="List prior settled orders for this customer with dates and amounts.",
        ),
    ),
    source=(
        "Visa 10.4 / Mastercard 4837 / Amex F29: card-absent fraud. Stripe "
        "defense examples list AVS/CVV, device and IP, order history, and "
        "customer communications (docs.stripe.com/disputes/reason-codes-defense-requirements)."
    ),
    strongest_order=(
        EvidenceKind.THREE_D_SECURE.value,
        EvidenceKind.AVS_CVC.value,
        EvidenceKind.CUSTOMER_PURCHASE_IP.value,
        EvidenceKind.ACCESS_ACTIVITY_LOG.value,
        EvidenceKind.PRIOR_TRANSACTIONS.value,
        EvidenceKind.RECEIPT.value,
    ),
)


# Visa 13.1 Merchandise or Services Not Received.
# Mastercard 4855 Goods or Services Not Provided. Amex C08.
# Proof of shipment/delivery, digital access, or service completion.
PRODUCT_NOT_RECEIVED = ReasonSpec(
    category=ReasonCode.PRODUCT_NOT_RECEIVED.value,
    label="Product not received",
    description=(
        "Cardholder claims goods or services were not received by the "
        "expected date, or digital access was never granted."
    ),
    network_codes=("13.1", "4855", "C08"),
    aliases=(
        "product_not_received",
        "merchandise_not_received",
        "goods_not_received",
        "services_not_provided",
        "goods_or_services_not_provided",
        "not_received",
        "13_1",
        "4855",
        "c08",
    ),
    required=(
        EvidenceReq(
            kind=EvidenceKind.SHIPPING_DOCUMENTATION.value,
            weight=0.30,
            critical=True,
            alternatives=(
                EvidenceKind.ACCESS_ACTIVITY_LOG.value,
                EvidenceKind.SERVICE_DOCUMENTATION.value,
            ),
            description="Carrier proof of shipment/delivery, digital access log, or service completion.",
            how_to_obtain="Attach the carrier POD, tracking screenshot, login/download log, or signed work order.",
        ),
        EvidenceReq(
            kind=EvidenceKind.SHIPPING_TRACKING_NUMBER.value,
            weight=0.15,
            alternatives=(
                EvidenceKind.ACCESS_ACTIVITY_LOG.value,
                EvidenceKind.SERVICE_DOCUMENTATION.value,
            ),
            description="Tracking number that the issuer can look up.",
            how_to_obtain="Copy the tracking number and carrier from the fulfillment record.",
        ),
        EvidenceReq(
            kind=EvidenceKind.SHIPPING_ADDRESS.value,
            weight=0.10,
            description="Ship-to address, ideally matching the billing address.",
            how_to_obtain="Export the shipping address captured at checkout.",
        ),
        EvidenceReq(
            kind=EvidenceKind.SHIPPING_DATE.value,
            weight=0.10,
            description="Date the goods left the warehouse or the service was rendered.",
            how_to_obtain="Export the ship date or appointment date from fulfillment.",
        ),
        EvidenceReq(
            kind=EvidenceKind.RECEIPT.value,
            weight=0.15,
            critical=True,
            description="Order confirmation showing what was purchased and when.",
            how_to_obtain="Attach the invoice or checkout receipt.",
        ),
        EvidenceReq(
            kind=EvidenceKind.CUSTOMER_COMMUNICATION.value,
            weight=0.15,
            description="Messages confirming receipt, a delivery inquiry, or a troubleshooting request.",
            how_to_obtain="Attach emails or chat from the customer about delivery or access.",
        ),
        EvidenceReq(
            kind=EvidenceKind.TERMS_AND_CONDITIONS.value,
            weight=0.05,
            description="Fulfillment and delivery terms agreed at checkout.",
            how_to_obtain="Attach the checkout terms page the customer accepted.",
        ),
    ),
    source=(
        "Visa 13.1 / Mastercard 4855 / Amex C08: merchandise or services not "
        "received. Stripe lists tracking, carrier confirmation, digital access "
        "logs, service records, and checkout terms."
    ),
    strongest_order=(
        EvidenceKind.SHIPPING_DOCUMENTATION.value,
        EvidenceKind.SHIPPING_TRACKING_NUMBER.value,
        EvidenceKind.ACCESS_ACTIVITY_LOG.value,
        EvidenceKind.SERVICE_DOCUMENTATION.value,
        EvidenceKind.CUSTOMER_COMMUNICATION.value,
        EvidenceKind.RECEIPT.value,
    ),
)


# Visa 13.3 Not as Described or Defective. Mastercard 4853.
# Listing vs delivered goods, return policy, customer contact before the chargeback.
PRODUCT_UNACCEPTABLE = ReasonSpec(
    category=ReasonCode.PRODUCT_UNACCEPTABLE.value,
    label="Product unacceptable",
    description=(
        "Cardholder claims the goods or services were defective, damaged, "
        "or materially different from the merchant description."
    ),
    network_codes=("13.3", "13.4", "13.5", "4853"),
    aliases=(
        "product_unacceptable",
        "not_as_described",
        "defective",
        "counterfeit",
        "misrepresentation",
        "13_3",
        "13_4",
        "13_5",
        "4853",
    ),
    required=(
        EvidenceReq(
            kind=EvidenceKind.PRODUCT_DESCRIPTION.value,
            weight=0.25,
            critical=True,
            description="Listing or marketing copy as it stood at purchase time.",
            how_to_obtain="Archive the product page or service description from the order date.",
        ),
        EvidenceReq(
            kind=EvidenceKind.SHIPPING_DOCUMENTATION.value,
            weight=0.15,
            alternatives=(
                EvidenceKind.SERVICE_DOCUMENTATION.value,
                EvidenceKind.ACCESS_ACTIVITY_LOG.value,
            ),
            description="Proof the described item or service was delivered or accessed.",
            how_to_obtain="Attach POD, a service completion record, or usage logs.",
        ),
        EvidenceReq(
            kind=EvidenceKind.CUSTOMER_COMMUNICATION.value,
            weight=0.20,
            critical=True,
            description="Contact before the chargeback: complaint, troubleshooting, or return offer.",
            how_to_obtain="Attach the support thread. Note if the customer never contacted you first.",
        ),
        EvidenceReq(
            kind=EvidenceKind.REFUND_POLICY.value,
            weight=0.15,
            description="Return / refund terms shown at checkout.",
            how_to_obtain="Attach the return policy the customer accepted.",
        ),
        EvidenceReq(
            kind=EvidenceKind.TERMS_AND_CONDITIONS.value,
            weight=0.10,
            description="Sales terms covering quality, digital goods, or 'as described' clauses.",
            how_to_obtain="Attach checkout terms.",
        ),
        EvidenceReq(
            kind=EvidenceKind.USAGE_LOGS.value,
            weight=0.15,
            alternatives=(EvidenceKind.ACCESS_ACTIVITY_LOG.value,),
            description="For digital goods: logins or downloads after delivery.",
            how_to_obtain="Export access timestamps and IPs after the purchase.",
        ),
    ),
    source=(
        "Visa 13.3 / Mastercard 4853: not as described or defective. Stripe "
        "asks for listings, fulfillment records, usage logs, return policy, "
        "and proof the customer was offered a remedy."
    ),
    strongest_order=(
        EvidenceKind.PRODUCT_DESCRIPTION.value,
        EvidenceKind.CUSTOMER_COMMUNICATION.value,
        EvidenceKind.REFUND_POLICY.value,
        EvidenceKind.USAGE_LOGS.value,
        EvidenceKind.SHIPPING_DOCUMENTATION.value,
    ),
)


# Visa 12.6.1 Duplicate Processing. Mastercard 4834. Amex P08.
# Show the two charges are different orders, or that one was voided/refunded.
DUPLICATE = ReasonSpec(
    category=ReasonCode.DUPLICATE.value,
    label="Duplicate processing",
    description=(
        "Cardholder claims the same purchase was charged more than once, "
        "or that they already paid by other means."
    ),
    network_codes=("12.6.1", "12.6.2", "12.6", "4834", "P08", "C14"),
    aliases=(
        "duplicate",
        "duplicate_processing",
        "duplicate_charge",
        "paid_by_other_means",
        "12_6_1",
        "12_6_2",
        "12_6",
        "4834",
        "p08",
        "c14",
    ),
    required=(
        EvidenceReq(
            kind=EvidenceKind.DUPLICATE_CHARGE_DOCUMENTATION.value,
            weight=0.30,
            critical=True,
            description="Logs showing one charge, two distinct orders, or a voided duplicate.",
            how_to_obtain="Export both authorization/settlement records with timestamps and ARNs.",
        ),
        EvidenceReq(
            kind=EvidenceKind.DUPLICATE_CHARGE_EXPLANATION.value,
            weight=0.25,
            critical=True,
            description="Plain-language explanation of why the charges are not duplicates.",
            how_to_obtain="Write the two order ids, dates, and SKUs side by side.",
        ),
        EvidenceReq(
            kind=EvidenceKind.DUPLICATE_CHARGE_ID.value,
            weight=0.20,
            description="The other payment id the cardholder is comparing against.",
            how_to_obtain="Identify the alleged duplicate payment id from the claim or your ledger.",
        ),
        EvidenceReq(
            kind=EvidenceKind.RECEIPT.value,
            weight=0.15,
            description="Itemized receipts for each charge.",
            how_to_obtain="Attach both invoices.",
        ),
        EvidenceReq(
            kind=EvidenceKind.CUSTOMER_COMMUNICATION.value,
            weight=0.10,
            description="Any pre-dispute inquiry about the second charge.",
            how_to_obtain="Attach the support thread that explained the two orders.",
        ),
    ),
    source=(
        "Visa 12.6.1 / Mastercard 4834 / Amex P08: duplicate processing. "
        "Stripe asks for system logs, the other charge id, receipts, and an "
        "explanation that the charges are distinct or that one was reversed."
    ),
    strongest_order=(
        EvidenceKind.DUPLICATE_CHARGE_DOCUMENTATION.value,
        EvidenceKind.DUPLICATE_CHARGE_ID.value,
        EvidenceKind.DUPLICATE_CHARGE_EXPLANATION.value,
        EvidenceKind.RECEIPT.value,
    ),
)


# Visa 13.2 Canceled Recurring. Mastercard 4841. Amex C05 for canceled services.
# Policy agreed at signup, cancellation log, usage after the alleged cancel.
SUBSCRIPTION_CANCELED = ReasonSpec(
    category=ReasonCode.SUBSCRIPTION_CANCELED.value,
    label="Subscription canceled",
    description=(
        "Cardholder claims they were billed for a recurring service after "
        "they canceled, or that they never agreed to auto-renewal."
    ),
    network_codes=("13.2", "4841", "C05"),
    aliases=(
        "subscription_canceled",
        "subscription_cancelled",
        "canceled_recurring",
        "cancelled_recurring",
        "canceled_merchandise",
        "13_2",
        "4841",
        "c05",
    ),
    required=(
        EvidenceReq(
            kind=EvidenceKind.CANCELLATION_POLICY.value,
            weight=0.25,
            critical=True,
            description="Signup terms covering how and when to cancel to avoid the next bill.",
            how_to_obtain="Attach the cancellation policy accepted at signup, with timestamp.",
        ),
        EvidenceReq(
            kind=EvidenceKind.CANCELLATION_REBUTTAL.value,
            weight=0.25,
            critical=True,
            description="System log: no cancel request, or cancel arrived after this billing cycle.",
            how_to_obtain="Export the subscription event log (signup, renew, cancel request, cancel effective).",
        ),
        EvidenceReq(
            kind=EvidenceKind.USAGE_LOGS.value,
            weight=0.20,
            alternatives=(EvidenceKind.ACCESS_ACTIVITY_LOG.value,),
            description="Access after the alleged cancellation date.",
            how_to_obtain="Export logins or feature use after the date the customer says they canceled.",
        ),
        EvidenceReq(
            kind=EvidenceKind.CUSTOMER_COMMUNICATION.value,
            weight=0.15,
            description="Notices of renewal, or a cancel request that was incomplete.",
            how_to_obtain="Attach renewal emails and any cancel-flow screenshots.",
        ),
        EvidenceReq(
            kind=EvidenceKind.TERMS_AND_CONDITIONS.value,
            weight=0.10,
            description="Recurring-billing agreement (trial length, auto-renew, notice).",
            how_to_obtain="Attach the checkout / signup terms.",
        ),
        EvidenceReq(
            kind=EvidenceKind.REFUND_CONFIRMATION.value,
            weight=0.05,
            description="If a refund already went out, proof of that credit.",
            how_to_obtain="Attach the refund transaction id and timestamp.",
        ),
    ),
    source=(
        "Visa 13.2 / Mastercard 4841: canceled recurring. Stripe lists the "
        "cancellation policy, request logs, usage after cancel, and refund "
        "records when a credit was already issued."
    ),
    strongest_order=(
        EvidenceKind.CANCELLATION_REBUTTAL.value,
        EvidenceKind.USAGE_LOGS.value,
        EvidenceKind.CANCELLATION_POLICY.value,
        EvidenceKind.REFUND_CONFIRMATION.value,
        EvidenceKind.CUSTOMER_COMMUNICATION.value,
    ),
)


# Visa 13.6 Credit Not Processed. Mastercard 4860. Amex C02.
# Show the refund already issued, or that the return/policy conditions were not met.
CREDIT_NOT_PROCESSED = ReasonSpec(
    category=ReasonCode.CREDIT_NOT_PROCESSED.value,
    label="Credit not processed",
    description=(
        "Cardholder claims they were due a refund or credit that was never "
        "issued, or that a return was not credited."
    ),
    network_codes=("13.6", "13.7", "4860", "C02", "C04"),
    aliases=(
        "credit_not_processed",
        "refund_not_processed",
        "credit_not_issued",
        "goods_returned",
        "13_6",
        "13_7",
        "4860",
        "c02",
        "c04",
    ),
    required=(
        EvidenceReq(
            kind=EvidenceKind.REFUND_POLICY.value,
            weight=0.25,
            critical=True,
            description="Refund and return terms the cardholder agreed to.",
            how_to_obtain="Attach the refund policy shown at checkout.",
        ),
        EvidenceReq(
            kind=EvidenceKind.REFUND_REFUSAL_EXPLANATION.value,
            weight=0.20,
            alternatives=(EvidenceKind.REFUND_CONFIRMATION.value,),
            description="Why no credit is due, or proof a credit already posted.",
            how_to_obtain="Write the policy clause that applies, or attach the refund ARN.",
        ),
        EvidenceReq(
            kind=EvidenceKind.REFUND_CONFIRMATION.value,
            weight=0.20,
            description="Refund transaction if you already credited the card.",
            how_to_obtain="Export the refund id, amount, and timestamp from the gateway.",
        ),
        EvidenceReq(
            kind=EvidenceKind.CUSTOMER_COMMUNICATION.value,
            weight=0.15,
            description="Return request, RMA, or messages about the refund timeline.",
            how_to_obtain="Attach the return request and your reply.",
        ),
        EvidenceReq(
            kind=EvidenceKind.RECEIPT.value,
            weight=0.15,
            critical=True,
            description="Original purchase receipt.",
            how_to_obtain="Attach the invoice.",
        ),
        EvidenceReq(
            kind=EvidenceKind.TERMS_AND_CONDITIONS.value,
            weight=0.05,
            description="Non-refundable clauses, restocking fees, or digital-goods terms.",
            how_to_obtain="Attach checkout terms.",
        ),
    ),
    source=(
        "Visa 13.6 / Mastercard 4860 / Amex C02: credit not processed. Stripe "
        "lists refund logs, refund policy, return tracking, and customer "
        "messages about the credit."
    ),
    strongest_order=(
        EvidenceKind.REFUND_CONFIRMATION.value,
        EvidenceKind.REFUND_REFUSAL_EXPLANATION.value,
        EvidenceKind.REFUND_POLICY.value,
        EvidenceKind.CUSTOMER_COMMUNICATION.value,
        EvidenceKind.RECEIPT.value,
    ),
)


# Catch-all when the gateway reason does not map. Conservative evidence set.
# Stripe "General" table (Visa 12.5 Incorrect Amount and similar).
GENERAL = ReasonSpec(
    category=ReasonCode.GENERAL.value,
    label="General / other",
    description=(
        "Dispute reason is unspecified or does not map to a more specific "
        "category. Ask for a receipt, communications, and a written explanation."
    ),
    network_codes=("12.5", "12.2", "4831", "4999"),
    aliases=(
        "general",
        "other",
        "chargeback",
        "customer_initiated",
        "incorrect_amount",
        "12_5",
        "12_2",
        "4831",
        "4999",
    ),
    required=(
        EvidenceReq(
            kind=EvidenceKind.RECEIPT.value,
            weight=0.40,
            critical=True,
            description="Itemized receipt showing the agreed amount.",
            how_to_obtain="Attach the invoice or POS receipt.",
        ),
        EvidenceReq(
            kind=EvidenceKind.CUSTOMER_COMMUNICATION.value,
            weight=0.30,
            description="Any pre-dispute contact.",
            how_to_obtain="Attach support email or chat.",
        ),
        EvidenceReq(
            kind=EvidenceKind.EXPLANATION_LETTER.value,
            weight=0.20,
            description="Merchant letter addressing the specific claim.",
            how_to_obtain="Write a short factual account of the transaction.",
        ),
        EvidenceReq(
            kind=EvidenceKind.TERMS_AND_CONDITIONS.value,
            weight=0.10,
            description="Checkout terms covering price, fees, or currency.",
            how_to_obtain="Attach checkout terms.",
        ),
    ),
    source=(
        "Stripe General category (Visa 12.5 incorrect amount and related). "
        "Used here only as a fallback when the reason string does not map."
    ),
    strongest_order=(
        EvidenceKind.RECEIPT.value,
        EvidenceKind.EXPLANATION_LETTER.value,
        EvidenceKind.CUSTOMER_COMMUNICATION.value,
    ),
)


SPECS: tuple[ReasonSpec, ...] = (
    FRAUDULENT,
    PRODUCT_NOT_RECEIVED,
    PRODUCT_UNACCEPTABLE,
    DUPLICATE,
    SUBSCRIPTION_CANCELED,
    CREDIT_NOT_PROCESSED,
    GENERAL,
)

CORE_CATEGORIES: tuple[str, ...] = (
    ReasonCode.FRAUDULENT.value,
    ReasonCode.PRODUCT_NOT_RECEIVED.value,
    ReasonCode.PRODUCT_UNACCEPTABLE.value,
    ReasonCode.DUPLICATE.value,
    ReasonCode.SUBSCRIPTION_CANCELED.value,
    ReasonCode.CREDIT_NOT_PROCESSED.value,
)

_SPEC_BY_CATEGORY: dict[str, ReasonSpec] = {spec.category: spec for spec in SPECS}

_ALIAS_INDEX: dict[str, str] = {}
for _spec in SPECS:
    _ALIAS_INDEX[_slug(_spec.category)] = _spec.category
    for _alias in _spec.aliases:
        _ALIAS_INDEX[_slug(_alias)] = _spec.category
    for _code in _spec.network_codes:
        _ALIAS_INDEX[_slug(_code)] = _spec.category


def spec_for(category: str | ReasonCode) -> ReasonSpec:
    """Return the evidence spec for a canonical category name."""
    key = category.value if isinstance(category, ReasonCode) else _slug(category)
    if key in _SPEC_BY_CATEGORY:
        return _SPEC_BY_CATEGORY[key]
    mapped = _ALIAS_INDEX.get(key)
    if mapped and mapped in _SPEC_BY_CATEGORY:
        return _SPEC_BY_CATEGORY[mapped]
    return GENERAL


def normalize_reason(reason: str, network_reason_code: str = "") -> ReasonCode:
    """Map a gateway reason or a network code onto a canonical category."""
    for raw in (network_reason_code, reason):
        key = _slug(raw)
        if not key:
            continue
        mapped = _ALIAS_INDEX.get(key)
        if mapped:
            return ReasonCode(mapped)
    return ReasonCode.GENERAL


def required_evidence(reason: str, network_reason_code: str = "") -> tuple[EvidenceReq, ...]:
    """Required evidence kinds for this reason, in spec order."""
    category = normalize_reason(reason, network_reason_code)
    return spec_for(category).required


def adjust_requirements(
    spec: ReasonSpec,
    *,
    is_digital: bool = False,
    is_subscription: bool = False,
) -> tuple[EvidenceReq, ...]:
    """Shift critical flags when the transaction is digital or a subscription.

    Product-not-received on a digital good: access logs become critical,
    shipping paper does not. Subscription-canceled is unchanged.
    """
    reqs = spec.required
    if spec.category == ReasonCode.PRODUCT_NOT_RECEIVED.value and is_digital:
        adjusted = []
        has_access = False
        for req in reqs:
            if req.kind == EvidenceKind.SHIPPING_DOCUMENTATION.value:
                adjusted.append(replace(req, critical=False))
            elif req.kind == EvidenceKind.ACCESS_ACTIVITY_LOG.value:
                adjusted.append(replace(req, critical=True))
                has_access = True
            else:
                adjusted.append(req)
        if not has_access:
            adjusted.append(
                EvidenceReq(
                    kind=EvidenceKind.ACCESS_ACTIVITY_LOG.value,
                    weight=0.0,
                    critical=True,
                    alternatives=(EvidenceKind.USAGE_LOGS.value,),
                    description="Login or download log proving digital delivery.",
                    how_to_obtain="Export access timestamps and IPs after purchase.",
                )
            )
        return tuple(adjusted)
    if spec.category == ReasonCode.FRAUDULENT.value and is_digital:
        adjusted = []
        for req in reqs:
            if req.kind == EvidenceKind.ACCESS_ACTIVITY_LOG.value:
                adjusted.append(replace(req, critical=True))
            else:
                adjusted.append(req)
        return tuple(adjusted)
    if is_subscription and spec.category == ReasonCode.SUBSCRIPTION_CANCELED.value:
        return reqs
    return reqs


def all_aliases() -> dict[str, str]:
    """Copy of the alias index (slug -> canonical category)."""
    return dict(_ALIAS_INDEX)


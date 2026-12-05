"""Domain objects for chargeback triage and representment drafts.

v0 scores evidence, lists gaps, and drafts a response package. It never
submits a dispute to a card network or a payment gateway.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, is_dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any

ZERO_DECIMAL = frozenset(
    {
        "BIF",
        "CLP",
        "DJF",
        "GNF",
        "JPY",
        "KMF",
        "KRW",
        "MGA",
        "PYG",
        "RWF",
        "UGX",
        "VND",
        "VUV",
        "XAF",
        "XOF",
        "XPF",
    }
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _is_finite_number(value: float) -> bool:
    return value == value and value not in (float("inf"), float("-inf"))


def parse_dt(value: Any, *, default: datetime | None = None) -> datetime:
    """Parse an ISO timestamp or unix seconds. Naive values are UTC."""
    if value is None:
        return default if default is not None else utcnow()
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise TypeError(
            f"timestamp must be ISO text, unix seconds, or datetime, not {type(value).__name__}"
        )
    if isinstance(value, float) and not _is_finite_number(value):
        raise ValueError("timestamp is not a finite number")
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(int(value), tz=timezone.utc)
        except (OverflowError, OSError, ValueError) as exc:
            raise ValueError(f"unix timestamp out of range: {value}") from exc
    text = value.strip().replace("Z", "+00:00")
    if not text:
        raise ValueError("empty timestamp")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"invalid timestamp: {value!r}") from exc
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def parse_optional_dt(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    return parse_dt(value)


def format_money(amount: int, currency: str) -> str:
    """Format a minor-unit amount (paise, cents) for display."""
    if isinstance(amount, bool) or not isinstance(amount, (int, float)):
        raise ValueError(f"amount must be an integer minor-unit value, not {amount!r}")
    if isinstance(amount, float) and not _is_finite_number(amount):
        raise ValueError("amount is not a finite number")
    if currency is None or currency == "":
        code = "USD"
    elif not isinstance(currency, str):
        raise ValueError(f"currency must be a string, not {type(currency).__name__}")
    else:
        code = currency.strip().upper() or "USD"
    if code in ZERO_DECIMAL:
        return f"{code} {int(amount)}"
    return f"{code} {int(amount) / 100:.2f}"


def to_dict(obj: Any) -> Any:
    """JSON-friendly dict, including ISO timestamps and enums."""
    if is_dataclass(obj) and not isinstance(obj, type):
        return {k: to_dict(v) for k, v in asdict(obj).items()}
    if isinstance(obj, Enum):
        return obj.value
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, dict):
        return {str(k): to_dict(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_dict(v) for v in obj]
    return obj


def _first(*values: Any) -> Any:
    """Return the first value that is not None or an empty string."""
    for value in values:
        if value is not None and value != "":
            return value
    return None


def _parse_int(value: Any, *, default: int = 0, field: str = "amount") -> int:
    """Parse a minor-unit integer. None and empty become ``default``."""
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        raise ValueError(f"{field} must be an integer, not bool")
    if isinstance(value, int):
        return int(value)
    if isinstance(value, float):
        if not _is_finite_number(value):
            raise ValueError(f"{field} is not a finite number")
        if not value.is_integer():
            raise ValueError(f"{field} must be a whole number, not {value!r}")
        return int(value)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return default
        try:
            return int(text, 10)
        except ValueError as exc:
            raise ValueError(f"{field} must be an integer, not {value!r}") from exc
    raise ValueError(f"{field} must be an integer, not {type(value).__name__}")


def _currency(value: Any) -> str:
    if value is None or value == "":
        return "USD"
    if not isinstance(value, str):
        raise ValueError(f"currency must be a string, not {type(value).__name__}")
    return value.strip().upper() or "USD"


def _as_mapping(value: Any, *, field: str) -> dict[str, Any]:
    if value is None or value == "":
        return {}
    if not isinstance(value, dict):
        raise TypeError(f"{field} must be an object")
    return dict(value)


def _opt_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _opt_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    return _parse_int(value, field="integer")


class ReasonCode(str, Enum):
    """Canonical dispute categories used by the case engine."""

    FRAUDULENT = "fraudulent"
    PRODUCT_NOT_RECEIVED = "product_not_received"
    PRODUCT_UNACCEPTABLE = "product_unacceptable"
    DUPLICATE = "duplicate"
    SUBSCRIPTION_CANCELED = "subscription_canceled"
    CREDIT_NOT_PROCESSED = "credit_not_processed"
    GENERAL = "general"


class EvidenceKind(str, Enum):
    """Canonical evidence kinds. Gateway field names map onto these."""

    RECEIPT = "receipt"
    CUSTOMER_COMMUNICATION = "customer_communication"
    CUSTOMER_PURCHASE_IP = "customer_purchase_ip"
    AVS_CVC = "avs_cvc"
    ACCESS_ACTIVITY_LOG = "access_activity_log"
    SHIPPING_DOCUMENTATION = "shipping_documentation"
    SHIPPING_TRACKING_NUMBER = "shipping_tracking_number"
    SHIPPING_ADDRESS = "shipping_address"
    SHIPPING_CARRIER = "shipping_carrier"
    SHIPPING_DATE = "shipping_date"
    CUSTOMER_SIGNATURE = "customer_signature"
    SERVICE_DOCUMENTATION = "service_documentation"
    PRODUCT_DESCRIPTION = "product_description"
    CANCELLATION_POLICY = "cancellation_policy"
    CANCELLATION_REBUTTAL = "cancellation_rebuttal"
    REFUND_POLICY = "refund_policy"
    REFUND_REFUSAL_EXPLANATION = "refund_refusal_explanation"
    REFUND_CONFIRMATION = "refund_confirmation"
    DUPLICATE_CHARGE_DOCUMENTATION = "duplicate_charge_documentation"
    DUPLICATE_CHARGE_EXPLANATION = "duplicate_charge_explanation"
    DUPLICATE_CHARGE_ID = "duplicate_charge_id"
    TERMS_AND_CONDITIONS = "terms_and_conditions"
    THREE_D_SECURE = "three_d_secure"
    PRIOR_TRANSACTIONS = "prior_transactions"
    USAGE_LOGS = "usage_logs"
    BILLING_ADDRESS = "billing_address"
    CUSTOMER_NAME = "customer_name"
    CUSTOMER_EMAIL = "customer_email"
    EXPLANATION_LETTER = "explanation_letter"
    UNCATEGORIZED = "uncategorized"


KNOWN_EVIDENCE_KINDS = frozenset(item.value for item in EvidenceKind)


@dataclass
class Transaction:
    """The original payment the cardholder is disputing."""

    id: str
    amount: int
    currency: str
    occurred_at: datetime
    payment_method: str = "card"
    merchant_descriptor: str = ""
    customer_id: str | None = None
    customer_email: str | None = None
    customer_name: str | None = None
    order_id: str | None = None
    product_description: str | None = None
    is_subscription: bool = False
    is_digital: bool = False
    shipping_country: str | None = None
    ip_address: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> Transaction | None:
        if not data:
            return None
        if not isinstance(data, dict):
            raise TypeError(f"transaction must be an object, not {type(data).__name__}")
        payload = dict(data)
        occurred = parse_dt(_first(payload.pop("occurred_at", None), payload.pop("created", None)))
        return cls(
            id=str(payload.pop("id", "") or "txn_unknown"),
            amount=_parse_int(payload.pop("amount", None), field="amount"),
            currency=_currency(payload.pop("currency", None)),
            occurred_at=occurred,
            payment_method=str(payload.pop("payment_method", "card") or "card"),
            merchant_descriptor=str(payload.pop("merchant_descriptor", "") or ""),
            customer_id=_opt_str(payload.pop("customer_id", None)),
            customer_email=_opt_str(payload.pop("customer_email", None)),
            customer_name=_opt_str(payload.pop("customer_name", None)),
            order_id=_opt_str(payload.pop("order_id", None)),
            product_description=_opt_str(payload.pop("product_description", None)),
            is_subscription=bool(payload.pop("is_subscription", False)),
            is_digital=bool(payload.pop("is_digital", False)),
            shipping_country=_opt_str(payload.pop("shipping_country", None)),
            ip_address=_opt_str(payload.pop("ip_address", None)),
            metadata=_as_mapping(payload.pop("metadata", None), field="metadata"),
        )


@dataclass
class Evidence:
    """One piece of representment evidence. Presence is what the engine scores."""

    kind: str
    content: str = ""
    filename: str | None = None
    present: bool = True

    def has_content(self) -> bool:
        if not self.present:
            return False
        if (self.content or "").strip():
            return True
        return bool(self.filename)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | str) -> Evidence:
        if isinstance(data, str):
            return cls(kind=str(data), present=True)
        if not isinstance(data, dict):
            raise TypeError(f"evidence item must be a dict or kind string, not {type(data).__name__}")
        kind = str(data.get("kind") or data.get("type") or "uncategorized")
        present = data.get("present")
        content = str(data.get("content") or data.get("text") or data.get("value") or "")
        filename = _opt_str(data.get("filename") or data.get("file") or data.get("document_id"))
        if present is None:
            present = bool(content.strip() or filename)
        return cls(
            kind=kind,
            content=content,
            filename=filename,
            present=bool(present),
        )


@dataclass
class Dispute:
    """A card-network dispute / chargeback awaiting a merchant response."""

    id: str
    reason_code: str
    amount: int
    currency: str
    status: str = "needs_response"
    network: str = ""
    network_reason_code: str = ""
    gateway: str = "generic"
    due_by: datetime | None = None
    created_at: datetime | None = None
    transaction: Transaction | None = None
    evidence: list[Evidence] = field(default_factory=list)
    cardholder_claim: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def category(self) -> ReasonCode:
        from dispute_agent.reasons import normalize_reason

        return normalize_reason(self.reason_code, self.network_reason_code)

    def present_kinds(self) -> set[str]:
        return {item.kind for item in self.evidence if item.has_content()}

    def to_dict(self) -> dict[str, Any]:
        return to_dict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Dispute:
        if not isinstance(data, dict):
            raise TypeError(f"dispute object must be a JSON object, not {type(data).__name__}")
        payload = dict(data)
        evidence_raw = payload.pop("evidence", None)
        if evidence_raw is None or evidence_raw == "":
            evidence_raw = []
        if isinstance(evidence_raw, dict):
            # Stripe-style hash: kind -> value. Empty/null means absent.
            items = []
            for kind, value in evidence_raw.items():
                if value is None or value == "" or value is False:
                    continue
                if isinstance(value, list):
                    if not value:
                        continue
                    content = ", ".join(str(v) for v in value)
                    items.append(Evidence(kind=str(kind), content=content, present=True))
                elif isinstance(value, dict):
                    merged = {"kind": kind, **value}
                    items.append(Evidence.from_dict(merged))
                else:
                    items.append(Evidence(kind=str(kind), content=str(value), present=True))
            evidence = items
        elif isinstance(evidence_raw, str):
            raise TypeError("evidence must be a list or object, not a string")
        elif isinstance(evidence_raw, (list, tuple)):
            evidence = [Evidence.from_dict(item) for item in evidence_raw]
        else:
            raise TypeError(f"evidence must be a list or object, not {type(evidence_raw).__name__}")
        txn_raw = _first(payload.pop("transaction", None), payload.pop("charge", None))
        if isinstance(txn_raw, Transaction):
            transaction = txn_raw
        elif txn_raw is None:
            transaction = None
        elif isinstance(txn_raw, dict):
            transaction = Transaction.from_dict(txn_raw)
        else:
            raise TypeError(f"transaction must be an object, not {type(txn_raw).__name__}")
        amount = payload.pop("amount", None)
        if amount is None and transaction is not None:
            amount = transaction.amount
        currency = payload.pop("currency", None)
        if not currency and transaction is not None:
            currency = transaction.currency
        return cls(
            id=str(payload.pop("id", "") or "disp_unknown"),
            reason_code=str(_first(payload.pop("reason_code", None), payload.pop("reason", None)) or "general"),
            amount=_parse_int(amount, field="amount"),
            currency=_currency(currency),
            status=str(payload.pop("status", "needs_response") or "needs_response"),
            network=str(payload.pop("network", "") or ""),
            network_reason_code=str(
                _first(payload.pop("network_reason_code", None), payload.pop("reason_code_network", None)) or ""
            ),
            gateway=str(payload.pop("gateway", "generic") or "generic"),
            due_by=parse_optional_dt(_first(payload.pop("due_by", None), payload.pop("respond_by", None))),
            created_at=parse_optional_dt(_first(payload.pop("created_at", None), payload.pop("created", None))),
            transaction=transaction,
            evidence=evidence,
            cardholder_claim=str(
                _first(payload.pop("cardholder_claim", None), payload.pop("reason_description", None)) or ""
            ),
            metadata=_as_mapping(payload.pop("metadata", None), field="metadata"),
        )


@dataclass
class EvidenceGap:
    """A required or useful evidence kind that is not on the case yet."""

    kind: str
    description: str
    critical: bool
    weight: float
    how_to_obtain: str

    def to_dict(self) -> dict[str, Any]:
        return to_dict(self)


@dataclass
class CasePlan:
    """Deterministic output of the case engine. No model involved."""

    dispute_id: str
    recommendation: str
    score: float
    strength: str
    category: str
    network_codes: tuple[str, ...]
    gaps: list[EvidenceGap]
    present: list[str]
    strongest_argument: str
    rationale: str
    required_kinds: list[str] = field(default_factory=list)
    missing_critical: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return to_dict(self)


@dataclass
class ResponsePackage:
    """A submission-ready draft. ``submitted`` is always False in v0."""

    dispute_id: str
    recommendation: str
    score: float
    strength: str
    reason_code: str
    category: str
    gaps: list[EvidenceGap]
    present_kinds: list[str]
    narrative: str
    argument: str
    evidence_index: list[str]
    used_model: bool = False
    submitted: bool = False
    rationale: str = ""
    plan: CasePlan | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = to_dict(self)
        payload["submitted"] = False
        return payload


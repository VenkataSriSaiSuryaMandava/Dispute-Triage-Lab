"""Loaders for generic, Razorpay, Stripe, and simulated dispute JSON."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from dispute_agent.models import Dispute
from dispute_agent.sources.generic import LoadError, load_generic, read_json_object
from dispute_agent.sources.razorpay import from_razorpay_object, load_razorpay, looks_like_razorpay
from dispute_agent.sources.simulated import generate_cases, generate_demo
from dispute_agent.sources.stripe import from_stripe_object, load_stripe, looks_like_stripe

CaseFormat = Literal["auto", "generic", "razorpay", "stripe"]


def load_case(
    source: Path | str | dict[str, Any],
    fmt: CaseFormat = "auto",
) -> Dispute:
    """Load one dispute. ``fmt='auto'`` peeks at ``object`` / ``entity`` / id prefix."""
    payload, origin = _read(source)
    resolved = fmt if fmt != "auto" else detect_format(payload, origin)
    if resolved == "razorpay":
        return load_razorpay(payload)
    if resolved == "stripe":
        return load_stripe(payload)
    if resolved == "generic":
        return load_generic(payload)
    raise LoadError(f"unknown dispute format {resolved!r}")


def detect_format(payload: dict[str, Any], origin: str | None = None) -> CaseFormat:
    if not isinstance(payload, dict):
        return "generic"
    if looks_like_stripe(payload):
        return "stripe"
    if looks_like_razorpay(payload):
        return "razorpay"
    if origin and origin.endswith(".json"):
        name = Path(origin).name.lower()
        if "stripe" in name:
            return "stripe"
        if "razorpay" in name:
            return "razorpay"
    return "generic"


def _read(source: Path | str | dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    return read_json_object(source)


__all__ = [
    "LoadError",
    "detect_format",
    "from_razorpay_object",
    "from_stripe_object",
    "generate_cases",
    "generate_demo",
    "load_case",
    "load_generic",
    "load_razorpay",
    "load_stripe",
    "looks_like_razorpay",
    "looks_like_stripe",
]


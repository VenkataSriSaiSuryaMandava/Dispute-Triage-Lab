"""Load a gateway-agnostic dispute JSON object."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from dispute_agent.models import Dispute


class LoadError(ValueError):
    """The file is not a dispute JSON object this loader understands."""


def load_generic(data: dict[str, Any] | str | Path) -> Dispute:
    """Parse the project's native dispute shape."""
    payload = _as_dict(data)
    if "dispute" in payload and isinstance(payload["dispute"], dict):
        payload = payload["dispute"]
    try:
        return Dispute.from_dict(payload)
    except (KeyError, TypeError, ValueError) as exc:
        raise LoadError(f"invalid generic dispute object: {exc}") from exc


def _as_dict(data: dict[str, Any] | str | Path) -> dict[str, Any]:
    payload, _origin = read_json_object(data)
    return payload


def read_json_object(source: Path | str | dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    """Load a JSON object from a dict, a file, or a JSON string."""
    if isinstance(source, dict):
        return source, None
    if not isinstance(source, (str, Path)):
        raise LoadError(f"unsupported source type {type(source).__name__}")

    path = Path(source)
    if path.is_file():
        try:
            text = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError as exc:
            raise LoadError(f"file is not valid UTF-8: {path}") from exc
        except OSError as exc:
            raise LoadError(f"could not read {path}: {exc}") from exc
        return _parse_object(text, origin=str(path)), str(path)

    if path.exists():
        raise LoadError(f"expected a JSON file, not a directory: {path}")

    if isinstance(source, Path):
        raise LoadError(f"file not found: {source}")

    text = source
    if not str(text).strip():
        raise LoadError("empty JSON input")
    try:
        return _parse_object(text, origin=None), None
    except LoadError:
        if "/" in text or text.endswith(".json") or "\\" in text:
            raise LoadError(f"file not found and string is not JSON: {text}") from None
        raise


def _parse_object(text: str, *, origin: str | None) -> dict[str, Any]:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        where = f" in {origin}" if origin else ""
        raise LoadError(f"invalid JSON{where}: {exc}") from exc
    if not isinstance(payload, dict):
        where = f" in {origin}" if origin else ""
        raise LoadError(f"expected a JSON object{where}")
    return payload


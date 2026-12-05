"""Optional model layer on top of the deterministic case engine.

The case engine always runs. When a provider key is set, or ``LLM_MODEL``
points at a local server (Ollama, vLLM), a short tool-use loop can read
the case, pick the strongest argument for that reason code, and write a
factual rebuttal narrative. LiteLLM routes the call from one model
string. When the key is missing, the SDK is missing, the model refuses,
or the loop fails, the templated narrative is used.

v0 never submits the package to a network or a gateway.
"""

from __future__ import annotations

import json
import os
from typing import Any

from dispute_agent.caseengine import CaseEngine, EngineConfig
from dispute_agent.models import CasePlan, Dispute, ResponsePackage, to_dict
from dispute_agent.reasons import spec_for
from dispute_agent.templates import build_package, draft_narrative

DEFAULT_MODEL = "gpt-4o-mini"
MAX_TOOL_STEPS = 8
DISABLE_ENV = "DISPUTE_AGENT_DISABLE_AGENT"
MODEL_ENV = "LLM_MODEL"

# LiteLLM reads the matching provider key from the environment.
PROVIDER_KEY_ENVS: tuple[str, ...] = (
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "AZURE_API_KEY",
    "AZURE_OPENAI_API_KEY",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "OPENROUTER_API_KEY",
    "MISTRAL_API_KEY",
    "GROQ_API_KEY",
    "TOGETHER_API_KEY",
    "XAI_API_KEY",
    "COHERE_API_KEY",
    "DEEPSEEK_API_KEY",
    "FIREWORKS_API_KEY",
    "PERPLEXITY_API_KEY",
)

_LOCAL_PREFIXES: tuple[str, ...] = (
    "ollama/",
    "ollama_chat/",
    "hosted_vllm/",
    "vllm/",
)

SYSTEM = (
    "You help a merchant respond to a card-network dispute (chargeback). "
    "You read the case, pick the strongest argument for that reason code, "
    "and write a rebuttal narrative in a clear, factual tone. "
    "You never claim that a dispute was submitted. "
    "Always call score_case before you decide. "
    "If critical evidence is missing, recommend accept. "
    "Do not invent tracking numbers, 3-D Secure results, refunds, or logs. "
    "Finish by calling submit_package."
)

TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_case",
            "description": "Return the dispute, transaction, and attached evidence as JSON.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_reason_spec",
            "description": "Return the required-evidence map for this reason code, including network codes.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "score_case",
            "description": (
                "Run the deterministic case engine. Returns recommendation "
                "(fight or accept), score, gaps, and the strongest argument."
            ),
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_gaps",
            "description": "List missing evidence kinds with how-to-obtain notes.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "submit_package",
            "description": (
                "Submit the drafted representment package for the operator to review. "
                "This does not send anything to a card network. Call this once and then stop."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "recommendation": {
                        "type": "string",
                        "enum": ["fight", "accept"],
                    },
                    "argument": {"type": "string"},
                    "narrative": {"type": "string"},
                    "rationale": {"type": "string"},
                    "override_engine": {"type": "boolean"},
                },
                "required": ["recommendation", "narrative"],
            },
        },
    },
]


def _block_get(block: Any, key: str, default: Any = None) -> Any:
    if block is None:
        return default
    if isinstance(block, dict):
        return block.get(key, default)
    return getattr(block, key, default)


def _dumps(payload: Any) -> str:
    return json.dumps(to_dict(payload), default=str, allow_nan=False)


def _is_local_model(model: str) -> bool:
    lowered = (model or "").strip().lower()
    return any(lowered.startswith(prefix) for prefix in _LOCAL_PREFIXES)


def _env_has_provider_key() -> bool:
    return any(os.environ.get(name, "").strip() for name in PROVIDER_KEY_ENVS)


def _import_completion() -> Any:
    import logging

    os.environ.setdefault("LITELLM_LOG", "ERROR")
    import litellm
    from litellm import completion

    litellm.suppress_debug_info = True
    logging.getLogger("LiteLLM").setLevel(logging.ERROR)
    logging.getLogger("litellm").setLevel(logging.ERROR)
    return completion


def _parse_args(raw: Any) -> dict[str, Any]:
    if raw is None or raw == "":
        return {}
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _tool_calls_as_dicts(tool_calls: Any) -> list[dict[str, Any]]:
    if not isinstance(tool_calls, (list, tuple)):
        return []
    serialized: list[dict[str, Any]] = []
    for item in tool_calls:
        fn = _block_get(item, "function") or {}
        args = _block_get(fn, "arguments")
        if not isinstance(args, str):
            args = json.dumps(args or {})
        serialized.append(
            {
                "id": str(_block_get(item, "id") or ""),
                "type": "function",
                "function": {
                    "name": str(_block_get(fn, "name") or ""),
                    "arguments": args,
                },
            }
        )
    return serialized


def _unpack_response(response: Any) -> tuple[Any, str, list[dict[str, Any]]]:
    """Return (message, finish_reason, tool_calls) from a litellm/OpenAI payload."""
    if response is None:
        return None, "", []
    choices = _block_get(response, "choices")
    if not isinstance(choices, (list, tuple)) or not choices:
        finish = str(_block_get(response, "finish_reason") or _block_get(response, "stop_reason") or "")
        return response, finish, []
    choice = choices[0]
    finish = str(_block_get(choice, "finish_reason") or "")
    message = _block_get(choice, "message")
    if _block_get(message, "refusal"):
        finish = "refusal"
    tool_calls = _tool_calls_as_dicts(_block_get(message, "tool_calls"))
    return message, finish, tool_calls


class DisputeAgent:
    """Case engine plus an optional LiteLLM tool-use loop."""

    def __init__(
        self,
        api_key: str | None = None,
        *,
        model: str | None = None,
        config: EngineConfig | None = None,
        force_templates: bool = False,
        max_steps: int = MAX_TOOL_STEPS,
        client: Any = None,
    ) -> None:
        self.api_key = (api_key or "").strip()
        env_model = os.environ.get(MODEL_ENV, "").strip()
        chosen = (model or "").strip() or env_model or DEFAULT_MODEL
        self.model = chosen
        self.engine = CaseEngine(config)
        self.force_templates = force_templates
        try:
            self.max_steps = max(0, int(max_steps))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"max_steps must be an integer, not {max_steps!r}") from exc
        self._client = client

    def _should_call_model(self) -> bool:
        if self.force_templates:
            return False
        if os.environ.get(DISABLE_ENV, "").strip().lower() in {"1", "true", "yes"}:
            return False
        if self._client is not None:
            return True
        if self.api_key:
            return True
        if _env_has_provider_key():
            return True
        return _is_local_model(self.model)

    def triage(self, dispute: Dispute) -> ResponsePackage:
        """Score the case and draft a package. Never submits."""
        plan = self.engine.plan(dispute)
        if not self._should_call_model():
            return build_package(dispute, plan, used_model=False)
        try:
            override = self._run_loop(dispute, plan)
        except Exception:
            override = None
        if override is None:
            return build_package(dispute, plan, used_model=False)
        return override

    def _user_prompt(self, dispute: Dispute, plan: CasePlan) -> str:
        return (
            "Triage this dispute. Use get_case and get_reason_spec for context, "
            "score_case for the default plan, then submit_package with a factual "
            "rebuttal narrative.\n\n"
            f"dispute_id: {dispute.id}\n"
            f"reason_code: {dispute.reason_code}\n"
            f"network_reason_code: {dispute.network_reason_code}\n"
            f"amount: {dispute.amount} {dispute.currency}\n"
            f"engine_recommendation: {plan.recommendation}\n"
            f"engine_score: {plan.score}\n"
        )

    def _resolve_completion(self) -> Any:
        if self._client is not None:
            if callable(self._client):
                return self._client
            complete = getattr(self._client, "completion", None)
            if callable(complete):
                return complete
            raise RuntimeError("client has no completion")
        try:
            return _import_completion()
        except ImportError:
            return None

    def _complete(self, messages: list[dict[str, Any]]) -> Any:
        complete = self._resolve_completion()
        if complete is None:
            return None
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "tools": TOOLS,
            "max_tokens": 4096,
            "drop_params": True,
        }
        if self.api_key:
            kwargs["api_key"] = self.api_key
        return complete(**kwargs)

    def _run_loop(self, dispute: Dispute, plan: CasePlan) -> ResponsePackage | None:
        complete = self._resolve_completion()
        if complete is None:
            return None
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": self._user_prompt(dispute, plan)},
        ]
        submitted: ResponsePackage | None = None
        for _ in range(self.max_steps):
            response = self._complete(messages)
            message, finish, tool_calls = _unpack_response(response)
            if finish in {"refusal", "content_filter"}:
                # Safety classifier declined. Stay on the deterministic path.
                return None
            if tool_calls or finish in {"tool_calls", "tool_use"}:
                messages.append(
                    {
                        "role": "assistant",
                        "content": _block_get(message, "content"),
                        "tool_calls": tool_calls,
                    }
                )
                for call in tool_calls:
                    name = str(call["function"]["name"] or "")
                    payload = _parse_args(call["function"]["arguments"])
                    output, maybe = self._exec_tool(name, payload, dispute, plan)
                    if maybe is not None:
                        submitted = maybe
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call["id"],
                            "name": name,
                            "content": output,
                        }
                    )
                if submitted is not None:
                    return submitted
                continue
            break
        return submitted

    def _exec_tool(
        self,
        name: str,
        payload: dict[str, Any],
        dispute: Dispute,
        plan: CasePlan,
    ) -> tuple[str, ResponsePackage | None]:
        if name == "get_case":
            return _dumps(dispute), None
        if name == "get_reason_spec":
            spec = spec_for(plan.category)
            return _dumps(spec), None
        if name == "score_case":
            return _dumps(plan), None
        if name == "list_gaps":
            return _dumps(plan.gaps), None
        if name == "submit_package":
            result = self._from_submit(payload, dispute, plan)
            return json.dumps({"ok": True, "dispute_id": dispute.id, "submitted": False}), result
        return json.dumps({"error": f"unknown tool: {name}"}), None

    def _from_submit(
        self,
        payload: dict[str, Any],
        dispute: Dispute,
        plan: CasePlan,
    ) -> ResponsePackage:
        recommendation = str(payload.get("recommendation") or plan.recommendation)
        if recommendation not in {"fight", "accept"}:
            recommendation = plan.recommendation
        override = bool(payload.get("override_engine"))
        argument = str(payload.get("argument") or plan.strongest_argument)
        rationale = str(payload.get("rationale") or plan.rationale)
        if override:
            rationale = f"model override: {rationale}"
        new_plan = CasePlan(
            dispute_id=plan.dispute_id,
            recommendation=recommendation,
            score=plan.score,
            strength=plan.strength,
            category=plan.category,
            network_codes=plan.network_codes,
            gaps=list(plan.gaps),
            present=list(plan.present),
            strongest_argument=argument,
            rationale=rationale,
            required_kinds=list(plan.required_kinds),
            missing_critical=list(plan.missing_critical),
        )
        narrative = str(payload.get("narrative") or "")
        if not narrative.strip():
            narrative = draft_narrative(dispute, new_plan)
        package = build_package(
            dispute,
            new_plan,
            narrative=narrative,
            used_model=True,
        )
        package.submitted = False
        return package


def triage(dispute: Dispute, *, force_templates: bool = False) -> ResponsePackage:
    """Convenience wrapper. Never submits."""
    return DisputeAgent(force_templates=force_templates).triage(dispute)


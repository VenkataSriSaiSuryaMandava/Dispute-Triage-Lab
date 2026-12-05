"""Command line for dispute triage.

``dispute-agent triage <case.json>`` prints the plan, gaps, and draft.
``dispute-agent demo`` runs on generated cases.

Neither command submits a dispute. They print a package. Wire submission
in your own integration if you need it.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from dispute_agent import __version__
from dispute_agent.agent import DisputeAgent
from dispute_agent.models import ResponsePackage
from dispute_agent.sources import LoadError, generate_demo, load_case


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dispute-agent",
        description=(
            "Triage a payment dispute, list evidence gaps, and draft a "
            "representment package. Does not submit to a network or gateway."
        ),
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="print machine-readable JSON instead of text",
    )
    parser.add_argument(
        "--no-agent",
        action="store_true",
        help="use the case engine and templates only; skip the model even if a key is set",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"dispute-agent {__version__}",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    triage = sub.add_parser(
        "triage",
        help="score one dispute JSON file and draft the response package",
    )
    triage.add_argument("file", help="path to a dispute JSON object")
    triage.add_argument(
        "--format",
        choices=("auto", "generic", "razorpay", "stripe"),
        default="auto",
        help="input shape (default: auto-detect)",
    )

    demo = sub.add_parser(
        "demo",
        help="run triage on generated cases (no live gateway)",
    )
    demo.add_argument("--seed", type=int, default=42, help="id seed for generated cases")
    return parser


def _print_text(package: ResponsePackage, *, stream=None) -> None:
    if stream is None:
        stream = sys.stdout
    source = "model" if package.used_model else "template"
    plan = package.plan
    print(f"=== {package.dispute_id} ===", file=stream)
    print(f"reason:         {package.reason_code}  (category {package.category})", file=stream)
    if plan is not None and plan.network_codes:
        print(f"network_codes:  {', '.join(plan.network_codes)}", file=stream)
    print(
        f"recommendation: {package.recommendation}  score={package.score:.2f}  "
        f"strength={package.strength}",
        file=stream,
    )
    print(f"submitted:      {package.submitted}  (v0 never submits)", file=stream)
    print(f"rationale:      {package.rationale}", file=stream)
    print("present:", file=stream)
    if package.present_kinds:
        for kind in package.present_kinds:
            print(f"  - {kind}", file=stream)
    else:
        print("  (none)", file=stream)
    print("gaps:", file=stream)
    if package.gaps:
        for gap in package.gaps:
            flag = "critical" if gap.critical else "useful"
            print(f"  - {gap.kind} ({flag}): {gap.description}", file=stream)
    else:
        print("  (none)", file=stream)
    print(f"argument:       {package.argument}", file=stream)
    print(f"draft ({source}):", file=stream)
    for line in package.narrative.splitlines() or [""]:
        print(f"  {line}", file=stream)
    print(file=stream)


def _print_json(packages: list[ResponsePackage], *, stream=None) -> None:
    if stream is None:
        stream = sys.stdout
    payload = [item.to_dict() for item in packages]
    json.dump(payload if len(payload) != 1 else payload[0], stream, indent=2, allow_nan=False)
    stream.write("\n")


def _run(disputes, *, force_templates: bool, as_json: bool) -> int:
    agent = DisputeAgent(force_templates=force_templates)
    packages = [agent.triage(item) for item in disputes]
    if as_json:
        _print_json(packages)
        return 0
    if not packages:
        print("no disputes to triage", file=sys.stderr)
        return 1
    for package in packages:
        _print_text(package)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    force = bool(args.no_agent)
    as_json = bool(args.json)
    try:
        if args.cmd == "demo":
            cases = generate_demo(seed=args.seed)
            return _run(cases, force_templates=force, as_json=as_json)
        path = Path(args.file)
        if not path.exists():
            print(f"dispute-agent: file not found: {path}", file=sys.stderr)
            return 1
        case = load_case(path, fmt=args.format)
        return _run([case], force_templates=force, as_json=as_json)
    except LoadError as exc:
        print(f"dispute-agent: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as exc:
        print(f"dispute-agent: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())


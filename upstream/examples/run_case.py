#!/usr/bin/env python3
"""Triage examples/case.json and print the decision and draft.

No API key: rule-based templates.
With LLM_MODEL and a provider key: the model writes the narrative.
"""

from __future__ import annotations

from pathlib import Path

from dispute_agent import DisputeAgent, load_case


def main() -> None:
    path = Path(__file__).resolve().parent / "case.json"
    package = DisputeAgent().triage(load_case(path))
    mode = "model" if package.used_model else "template"
    print(f"dispute:        {package.dispute_id}")
    print(f"reason:         {package.reason_code}")
    print(f"recommendation: {package.recommendation}")
    print(f"score:          {package.score:.2f}  strength={package.strength}")
    print(f"submitted:      {package.submitted}")
    if package.gaps:
        print("gaps:")
        for gap in package.gaps:
            flag = "critical" if gap.critical else "useful"
            print(f"  - {gap.kind} ({flag}): {gap.description}")
    else:
        print("gaps:           (none)")
    print(f"argument:       {package.argument}")
    print(f"draft ({mode}):")
    print(package.narrative)
    print()
    if package.used_model:
        print("Narrative came from the model layer.")
    else:
        print("Rule-based draft. Set LLM_MODEL and a provider key to use a model.")


if __name__ == "__main__":
    main()


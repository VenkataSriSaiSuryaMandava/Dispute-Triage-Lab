"""Repeatable offline timing for the upstream deterministic case engine."""

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "upstream" / "src"))

from dispute_agent import CaseEngine  # noqa: E402
from demo_cases import generate_usd_cases  # noqa: E402


def percentile(values, fraction):
    position = (len(values) - 1) * fraction
    low = int(position)
    high = min(low + 1, len(values) - 1)
    return values[low] + (values[high] - values[low]) * (position - low)


def run(iterations):
    engine = CaseEngine()
    cases = list(generate_usd_cases())
    for _ in range(100):
        for c in cases:
            engine.plan(c)
    samples = []
    decisions = {}
    for _ in range(iterations):
        for c in cases:
            start = time.perf_counter_ns()
            plan = engine.plan(c)
            samples.append((time.perf_counter_ns() - start) / 1e6)
            decisions[c.id] = plan.recommendation
    samples.sort()
    return {
        "source": "opensyndicate/dispute-agent CaseEngine + presentation-only USD cases",
        "measurement": "offline local engine.plan(), excludes UI, persistence and LLM",
        "cases": len(cases), "iterations_per_case": iterations,
        "total_calls": len(samples), "p50_ms": round(percentile(samples, .5), 4),
        "p95_ms": round(percentile(samples, .95), 4),
        "p99_ms": round(percentile(samples, .99), 4),
        "mean_ms": round(statistics.mean(samples), 4),
        "fight_recommendations": sum(v == "fight" for v in decisions.values()),
        "accept_recommendations": sum(v == "accept" for v in decisions.values()),
        "failed_calls": 0,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--iterations", type=int, default=1000)
    args = p.parse_args()
    if not 1 <= args.iterations <= 100_000:
        p.error("iterations must be between 1 and 100000")
    print(json.dumps(run(args.iterations), indent=2))

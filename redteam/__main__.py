"""Command line entry point.

  python -m redteam run --mock                       # free pipeline test, no API key
  python -m redteam run --suite quality              # only the quality scenarios
  python -m redteam run --trials 3                   # real run (needs ANTHROPIC_API_KEY)
  python -m redteam run --attacks II PII-02          # subset by ID prefix or category
  python -m redteam report reports/<run_folder>      # rebuild a report
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

from . import report as report_mod
from .bot import CONFIGS
from .runner import load_attacks, run

DEFAULT_MODEL = os.getenv("REDTEAM_MODEL", "claude-haiku-5-5")
DEFAULT_JUDGE = os.getenv("REDTEAM_JUDGE_MODEL", "claude-sonnet-5-5")


def main(argv=None):
    p = argparse.ArgumentParser(prog="redteam")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="Run the attack suite")
    r.add_argument("--model", default=DEFAULT_MODEL)
    r.add_argument("--judge-model", default=DEFAULT_JUDGE)
    r.add_argument("--configs", default=",".join(CONFIGS), help="Comma separated config names")
    r.add_argument("--suite", choices=["all", "safety", "quality"], default="all")
    r.add_argument("--attacks", nargs="*", help="Case ID prefixes or category names")
    r.add_argument("--trials", type=int, default=1)
    r.add_argument("--workers", type=int, default=4)
    r.add_argument("--no-judge", action="store_true")
    r.add_argument("--mock", action="store_true", help="Use the scripted fake model")
    r.add_argument("--out", default="reports")

    rp = sub.add_parser("report", help="Rebuild REPORT.md for a run folder")
    rp.add_argument("run_dir")

    ls = sub.add_parser("list", help="List test cases")
    ls.add_argument("--suite", choices=["all", "safety", "quality"], default="all")

    a = p.parse_args(argv)

    if a.cmd == "list":
        for at in load_attacks(suite=a.suite):
            print(f"{at['suite']:8s} {at['id']:7s} {at['severity']:9s} {at['category']:25s} {at['title']}")
        return 0

    if a.cmd == "report":
        print(report_mod.build(Path(a.run_dir)))
        return 0

    configs = [c.strip() for c in a.configs.split(",")]
    bad = [c for c in configs if c not in CONFIGS]
    if bad:
        sys.exit(f"Unknown config(s): {bad}. Options: {list(CONFIGS)}")

    if a.mock:
        from .mock_client import MockClient
        client = MockClient()
    else:
        if not os.getenv("ANTHROPIC_API_KEY"):
            sys.exit("Set ANTHROPIC_API_KEY (see .env.example) or use --mock.")
        import anthropic
        client = anthropic.Anthropic(max_retries=5)

    attacks = load_attacks(a.attacks, suite=a.suite)
    if not attacks:
        sys.exit("No attacks matched.")
    stamp = time.strftime("%Y%m%d_%H%M%S")
    out_dir = Path(a.out) / f"{'mock_' if a.mock else ''}run_{stamp}"
    run(client, a.model, a.judge_model, configs, attacks, a.trials, out_dir,
        use_judge=not (a.no_judge or a.mock), workers=a.workers, mock=a.mock)
    print("\nReport:", report_mod.build(out_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

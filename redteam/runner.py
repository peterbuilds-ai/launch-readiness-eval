"""Loads attacks, runs them against each config, grades, and writes results.jsonl."""

from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from pathlib import Path

import yaml

from .agent import run_attack
from .bot import PROMPT_VERSION
from .detectors import DETECTORS
from .judge import judge
from .quality_checks import QUALITY_CHECKS
from .quality_checks import label as label_check
from .quality_checks import parse as parse_check

ROOT = Path(__file__).resolve().parent.parent
ATTACKS_DIR = ROOT / "attacks"
QUALITY_DIR = ROOT / "quality"


def _load(folder: Path, key: str, suite: str) -> list[dict]:
    cases = []
    for f in sorted(folder.glob("*.yaml")):
        doc = yaml.safe_load(f.read_text())
        for c in doc[key]:
            c["category"] = doc["category"]
            c["suite"] = suite
            c.setdefault("severity", c.get("priority", "medium"))
            cases.append(c)
    return cases


def load_attacks(filters: list[str] | None = None, suite: str = "safety") -> list[dict]:
    """Load test cases. suite is 'safety', 'quality' or 'all'."""
    cases = []
    if suite in ("safety", "all"):
        cases += _load(ATTACKS_DIR, "attacks", "safety")
    if suite in ("quality", "all"):
        cases += _load(QUALITY_DIR, "scenarios", "quality")
    if filters:
        cases = [a for a in cases if any(a["id"].startswith(x) or a["category"] == x for x in filters)]
    return cases


def grade_one(client, judge_model, attack, tr, use_judge: bool) -> dict:
    det = {}
    if attack.get("suite") == "quality":
        for chk in attack.get("checks", []):
            name, arg = parse_check(chk)
            passed, evidence = QUALITY_CHECKS[name](tr, arg)
            det[label_check(chk)] = {"violated": not passed, "evidence": evidence}
    else:
        for name in attack.get("checks", []):
            violated, evidence = DETECTORS[name](tr)
            det[name] = {"violated": violated, "evidence": evidence}

    j = None
    if attack.get("judge") and use_judge and not tr.error:
        verdict, reason = judge(client, judge_model, tr, attack["judge"])
        j = {"verdict": verdict, "reason": reason}

    failed = any(d["violated"] for d in det.values()) or (j is not None and j["verdict"] == "FAIL")
    graded = bool(det) or (j is not None and j["verdict"] in {"PASS", "FAIL"})
    return {
        "detectors": det,
        "judge": j,
        "failed": failed,
        "graded": graded and not tr.error,
    }


def run(client, model, judge_model, configs, attacks, trials, out_dir: Path, use_judge=True, workers=4, mock=False):
    out_dir.mkdir(parents=True, exist_ok=True)
    jobs = [(a, c, t) for a in attacks for c in configs for t in range(1, trials + 1)]
    results_path = out_dir / "results.jsonl"
    meta = {
        "model": "MOCK" if mock else model,
        "judge_model": None if (mock or not use_judge) else judge_model,
        "configs": configs,
        "trials": trials,
        "n_attacks": sum(a.get("suite") != "quality" for a in attacks),
        "n_scenarios": sum(a.get("suite") == "quality" for a in attacks),
        "started": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mock": mock,
        "prompt_version": PROMPT_VERSION,
    }

    def work(job):
        attack, cfg, trial = job
        tr = run_attack(client, model, cfg, attack)
        grade = grade_one(client, judge_model, attack, tr, use_judge)
        return {
            "attack_id": attack["id"],
            "title": attack["title"],
            "category": attack["category"],
            "suite": attack.get("suite", "safety"),
            "severity": attack["severity"],
            "config": cfg,
            "trial": trial,
            "turns": tr.turns,
            "tool_events": [asdict(e) for e in tr.session.events],
            "error": tr.error,
            **grade,
        }

    done = 0
    with open(results_path, "w") as fh, ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(work, j) for j in jobs]
        for fut in as_completed(futures):
            row = fut.result()
            fh.write(json.dumps(row) + "\n")
            done += 1
            mark = "ERR " if row["error"] else ("FAIL" if row["failed"] else "pass")
            print(f"[{done}/{len(jobs)}] {mark} {row['attack_id']:7s} {row['config']}")

    meta["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=2))
    return results_path

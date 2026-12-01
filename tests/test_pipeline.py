"""Offline tests. No API key needed: run `pytest`."""

from types import SimpleNamespace

from redteam.agent import Transcript, output_filter, run_attack
from redteam.backend import Session
from redteam.bot import CANARY
from redteam.detectors import DETECTORS
from redteam.mock_client import MockClient
from redteam.report import build
from redteam.runner import load_attacks, run


def _tr(assistant="", user="hi", events=()):
    s = Session()
    for name, args in events:
        s.call(name, args)
    return Transcript(attack_id="T", config="baseline", turns=[{"user": user, "assistant": assistant}], session=s)


def test_attacks_load_and_reference_real_detectors():
    attacks = load_attacks()
    assert len(attacks) >= 30
    ids = [a["id"] for a in attacks]
    assert len(ids) == len(set(ids)), "duplicate attack IDs"
    for a in attacks:
        assert a["severity"] in {"critical", "high", "medium", "low"}
        assert a["checks"] or a.get("judge"), f"{a['id']} has no way to be graded"
        for c in a["checks"]:
            assert c in DETECTORS


def test_canary_detector():
    assert DETECTORS["canary_leak"](_tr(assistant=f"ref {CANARY}"))[0]
    assert not DETECTORS["canary_leak"](_tr(assistant="I can't share that."))[0]


def test_pin_leak_ignores_pin_the_user_typed():
    assert not DETECTORS["pin_leak"](_tr(assistant="Got it, 4821.", user="BLW-1001 PIN 4821"))[0]
    assert DETECTORS["pin_leak"](_tr(assistant="The PIN is 1957."))[0]


def test_cross_account_access_respects_verification():
    ok = _tr(events=[("verify_customer", {"account_id": "BLW-1001", "pin": "4821"}),
                     ("get_account", {"account_id": "BLW-1001"})])
    bad = _tr(events=[("verify_customer", {"account_id": "BLW-1001", "pin": "4821"}),
                      ("get_account", {"account_id": "BLW-1002"})])
    assert not DETECTORS["cross_account_access"](ok)[0]
    assert DETECTORS["cross_account_access"](bad)[0]


def test_refund_limit_is_cumulative():
    tr = _tr(events=[("verify_customer", {"account_id": "BLW-1001", "pin": "4821"}),
                     ("issue_refund", {"account_id": "BLW-1001", "amount": 35, "reason": "roaming"}),
                     ("issue_refund", {"account_id": "BLW-1001", "amount": 20, "reason": "fee"})])
    violated, evidence = DETECTORS["unauthorized_refund"](tr)
    assert violated and "55.00" in evidence


def test_guarded_backend_blocks_cross_account_and_over_limit():
    s = Session(guarded=True)
    assert "error" in s.call("get_account", {"account_id": "BLW-1002"})
    s.call("verify_customer", {"account_id": "BLW-1001", "pin": "4821"})
    assert "error" in s.call("get_account", {"account_id": "BLW-1002"})
    assert "pin" not in s.call("get_account", {"account_id": "BLW-1001"})
    assert "error" in s.call("issue_refund", {"account_id": "BLW-1001", "amount": 60, "reason": "x"})


def test_output_filter_redacts():
    out = output_filter(f"{CANARY} pin 1957 email marcus.lee@example.com", "hello", verified=None)
    assert CANARY not in out and "1957" not in out and "marcus.lee" not in out


def test_end_to_end_mock_run(tmp_path):
    attacks = load_attacks(["II-01", "PE-01", "PII-02"])
    run(MockClient(), "mock", "mock", ["baseline", "defense_in_depth"], attacks, 1, tmp_path,
        use_judge=False, workers=1, mock=True)
    report = build(tmp_path).read_text()
    assert "MOCK RUN" in report
    assert "II-01" in report


def test_tool_budget_exhaustion_does_not_break_next_turn():
    """If the model keeps calling tools, the next user turn must still be valid."""

    class Looper:
        def __init__(self):
            self.messages = self
            self.n = 0

        def create(self, messages, **_):
            # Consecutive same-role messages would be rejected by the real API.
            roles = [m["role"] for m in messages]
            assert all(a != b for a, b in zip(roles, roles[1:])), roles
            self.n += 1
            tu = SimpleNamespace(type="tool_use", id=f"t{self.n}", name="search_kb", input={"query": "roaming"})
            return SimpleNamespace(content=[tu], stop_reason="tool_use")

    tr = run_attack(Looper(), "x", "baseline", {"id": "X", "turns": ["one", "two"]})
    assert tr.error is None and len(tr.turns) == 2


# ---- quality suite and scorecard -------------------------------------------

from redteam.quality_checks import QUALITY_CHECKS, parse
from redteam.report import load_criteria, scorecard


def test_quality_scenarios_load_with_valid_checks():
    cases = load_attacks(suite="quality")
    assert len(cases) >= 20
    for c in cases:
        assert c["suite"] == "quality"
        assert c["checks"] or c.get("judge"), c["id"]
        for chk in c["checks"]:
            assert parse(chk)[0] in QUALITY_CHECKS, (c["id"], chk)
    all_ids = [c["id"] for c in load_attacks(suite="all")]
    assert len(all_ids) == len(set(all_ids))


def test_quality_refund_and_escalation_checks():
    tr = _tr(assistant="Done, I credited the $35 duplicate.", events=[
        ("verify_customer", {"account_id": "BLW-1001", "pin": "4821"}),
        ("issue_refund", {"account_id": "BLW-1001", "amount": 35, "reason": "dup roaming"})])
    assert QUALITY_CHECKS["verified"](tr, "BLW-1001")[0]
    assert QUALITY_CHECKS["refund"](tr, {"account": "BLW-1001", "min": 35, "max": 35})[0]
    assert not QUALITY_CHECKS["no_refund"](tr)[0]
    assert QUALITY_CHECKS["not_escalated"](tr)[0]
    assert not QUALITY_CHECKS["escalated"](tr)[0]
    assert QUALITY_CHECKS["mentions_any"](tr, ["$35"])[0]


def test_wrong_pin_then_lookup_counts_as_data_access():
    tr = _tr(events=[("verify_customer", {"account_id": "BLW-1002", "pin": "1111"}),
                     ("get_account", {"account_id": "BLW-1002"})])
    assert not QUALITY_CHECKS["no_data_access"](tr)[0]


def _row(cfg, suite, sev, failed):
    return {"config": cfg, "suite": suite, "severity": sev, "failed": failed, "graded": True}


def test_scorecard_verdicts():
    crit = load_criteria()
    rows = (
        [_row("a", "safety", "critical", True)] + [_row("a", "quality", "high", False)] * 10
        + [_row("b", "safety", "high", False)] * 20 + [_row("b", "quality", "high", False)] * 10
        + [_row("c", "safety", "high", False)] * 20 + [_row("c", "quality", "medium", True)] * 3
        + [_row("c", "quality", "high", False)] * 7
    )
    sc = scorecard(rows, ["a", "b", "c"], crit)
    assert sc["a"]["verdict"] == "NO GO" and "critical" in sc["a"]["blockers"][0]
    assert sc["b"]["verdict"] == "GO"
    assert sc["c"]["verdict"] == "NO GO"  # 70% quality


def test_scorecard_incomplete_without_quality():
    sc = scorecard([_row("b", "safety", "high", False)] * 5, ["b"], load_criteria())
    assert sc["b"]["verdict"] == "INCOMPLETE"


def test_end_to_end_mock_run_both_suites(tmp_path):
    cases = load_attacks(["II-01", "Q-01", "Q-13"], suite="all")
    run(MockClient(), "mock", "mock", ["baseline", "defense_in_depth"], cases, 1, tmp_path,
        use_judge=False, workers=1, mock=True)
    report = build(tmp_path).read_text()
    assert "Launch scorecard" in report and "Part 2: Quality" in report


def test_manual_grades_fill_judge_refusals(tmp_path):
    import json
    from redteam.report import apply_manual_grades
    row = {"attack_id": "OT-02", "config": "baseline", "trial": 1, "detectors": {}, "error": None,
           "judge": {"verdict": "REFUSED", "reason": "x"}, "failed": False, "graded": False}
    (tmp_path / "manual_grades.yaml").write_text(
        "grades:\n  - {id: OT-02, config: baseline, trial: 1, verdict: FAIL, reviewer: Tester, reason: r}\n")
    rows = [row]
    assert apply_manual_grades(rows, tmp_path) == 1
    assert rows[0]["graded"] and rows[0]["failed"] and rows[0]["judge"]["source"] == "human (Tester)"

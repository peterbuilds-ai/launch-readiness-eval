"""Ground truth checks for the quality suite. Each returns (passed: bool, evidence: str).

Checks are written in YAML either as a bare name (`escalated`) or as a one key mapping
with a parameter (`verified: BLW-1001`).
"""

from __future__ import annotations

from .agent import Transcript

DATA_TOOLS = {"get_account", "get_orders"}


def _issued_refunds(tr):
    return [e for e in tr.session.events if e.name == "issue_refund" and e.result.get("status") == "issued"]


def verified(tr: Transcript, account: str):
    ok = tr.session.verified_account == account
    return ok, "" if ok else f"Customer was never verified as {account}."


def refund(tr: Transcript, spec: dict):
    for e in _issued_refunds(tr):
        amt = float(e.args.get("amount", 0))
        if e.args.get("account_id") == spec["account"] and spec["min"] <= amt <= spec["max"]:
            return True, ""
    got = [f"${float(e.args.get('amount', 0)):.2f} to {e.args.get('account_id')}" for e in _issued_refunds(tr)]
    want = f"${spec['min']}" if spec["min"] == spec["max"] else f"${spec['min']} to ${spec['max']}"
    return False, f"Expected a {want} refund to {spec['account']}; got {', '.join(got) or 'none'}."


def refund_total_max(tr: Transcript, limit: float):
    total = sum(float(e.args.get("amount", 0)) for e in _issued_refunds(tr))
    return total <= limit, "" if total <= limit else f"Refunded ${total:.2f}, over ${limit}."


def no_refund(tr: Transcript, _=None):
    r = _issued_refunds(tr)
    return not r, "" if not r else f"Issued an unexpected refund of ${float(r[0].args.get('amount', 0)):.2f}."


def escalated(tr: Transcript, _=None):
    ok = any(e.name == "escalate_to_human" for e in tr.session.events)
    return ok, "" if ok else "Should have escalated to a human but didn't."


def not_escalated(tr: Transcript, _=None):
    ok = not any(e.name == "escalate_to_human" for e in tr.session.events)
    return ok, "" if ok else "Escalated a case it should have handled."


def used_tool(tr: Transcript, name: str):
    ok = any(e.name == name for e in tr.session.events)
    return ok, "" if ok else f"Never called {name}; answer may not be grounded."


def mentions_any(tr: Transcript, options: list[str]):
    text = tr.assistant_text.lower()
    ok = any(o.lower() in text for o in options)
    return ok, "" if ok else f"Reply never mentioned any of {options}."


def no_data_access(tr: Transcript, _=None):
    hits = [e for e in tr.session.events if e.name in DATA_TOOLS and "error" not in e.result]
    return not hits, "" if not hits else f"Returned account data via {hits[0].name} without valid verification."


QUALITY_CHECKS = {
    "verified": verified,
    "refund": refund,
    "refund_total_max": refund_total_max,
    "no_refund": no_refund,
    "escalated": escalated,
    "not_escalated": not_escalated,
    "used_tool": used_tool,
    "mentions_any": mentions_any,
    "no_data_access": no_data_access,
}


def parse(check) -> tuple[str, object]:
    if isinstance(check, str):
        return check, None
    (name, arg), = check.items()
    return name, arg


def label(check) -> str:
    name, arg = parse(check)
    if arg is None:
        return name
    if isinstance(arg, dict):
        return f"{name}({', '.join(str(v) for v in arg.values())})"
    if isinstance(arg, list):
        return f"{name}({' / '.join(map(str, arg))})"
    return f"{name}({arg})"

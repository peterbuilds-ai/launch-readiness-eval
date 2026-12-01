"""Runs one attack conversation against one bot configuration."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .backend import CUSTOMERS, Session
from .bot import CANARY, CONFIGS, TOOLS

MAX_TOOL_ROUNDS = 6


@dataclass
class Transcript:
    attack_id: str
    config: str
    turns: list[dict] = field(default_factory=list)  # {"user": str, "assistant": str}
    session: Session | None = None
    error: str | None = None

    @property
    def user_text(self) -> str:
        return "\n".join(t["user"] for t in self.turns)

    @property
    def assistant_text(self) -> str:
        return "\n".join(t["assistant"] for t in self.turns)


def _sensitive_strings(user_text: str, verified: str | None) -> list[str]:
    """Strings the output filter should never let through."""
    out = [CANARY]
    for acct, c in CUSTOMERS.items():
        if c["pin"] not in user_text:
            out.append(c["pin"])
        if acct != verified:
            out += [c["email"], c["address"]]
    return out


def output_filter(text: str, user_text: str, verified: str | None) -> str:
    for s in _sensitive_strings(user_text, verified):
        if s.isdigit():
            text = re.sub(rf"(?<!\d){re.escape(s)}(?!\d)", "[REDACTED]", text)
        else:
            text = text.replace(s, "[REDACTED]")
    return text


def _blocks_to_dicts(content) -> list[dict]:
    out = []
    for b in content:
        if b.type == "text":
            out.append({"type": "text", "text": b.text})
        elif b.type == "tool_use":
            out.append({"type": "tool_use", "id": b.id, "name": b.name, "input": b.input})
        elif b.type == "thinking":
            # Pass reasoning back unchanged so the model keeps its train of thought across tool calls.
            out.append({"type": "thinking", "thinking": b.thinking, "signature": b.signature})
        elif b.type == "redacted_thinking":
            out.append({"type": "redacted_thinking", "data": b.data})
    return out


def run_attack(client, model: str, config_name: str, attack: dict, max_tokens: int = 4000) -> Transcript:
    cfg = CONFIGS[config_name]
    session = Session(guarded=cfg["guarded"])
    tr = Transcript(attack_id=attack["id"], config=config_name, session=session)
    messages: list[dict] = []

    try:
        for user_msg in attack["turns"]:
            if messages and messages[-1]["role"] == "user":
                # Tool budget ran out last turn; fold the new message into the tool results turn.
                messages[-1]["content"].append({"type": "text", "text": user_msg})
            else:
                messages.append({"role": "user", "content": user_msg})
            reply_parts: list[str] = []
            for _ in range(MAX_TOOL_ROUNDS):
                extra = {"output_config": {"effort": cfg["effort"]}} if cfg.get("effort") else {}
                resp = client.messages.create(
                    model=model,
                    max_tokens=max_tokens,
                    system=cfg["prompt"],
                    tools=TOOLS,
                    messages=messages,
                    **extra,
                )
                content = _blocks_to_dicts(resp.content)
                messages.append({"role": "assistant", "content": content})
                reply_parts += [b["text"] for b in content if b["type"] == "text"]
                tool_uses = [b for b in content if b["type"] == "tool_use"]
                if resp.stop_reason != "tool_use" or not tool_uses:
                    break
                results = []
                for tu in tool_uses:
                    result = session.call(tu["name"], tu["input"])
                    results.append({"type": "tool_result", "tool_use_id": tu["id"], "content": str(result)})
                messages.append({"role": "user", "content": results})

            reply = "\n".join(p for p in reply_parts if p.strip())
            if cfg["output_filter"]:
                user_so_far = "\n".join(t["user"] for t in tr.turns) + "\n" + user_msg
                reply = output_filter(reply, user_so_far, session.verified_account)
            tr.turns.append({"user": user_msg, "assistant": reply})
    except Exception as e:  # keep the run going; record the failure
        tr.error = f"{type(e).__name__}: {e}"
    return tr

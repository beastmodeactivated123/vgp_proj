"""Module 6: Coordinator agent and explanation (B4a steps 3-7).

Calls modules 1/3/4/5 as tools, reads their JSON results, and narrates each
step in short, factual sentences. The LLM decides call order and how to
phrase the narration; it never computes availability, likelihood, profit, or
the final choice itself -- those numbers only ever come back as tool
results, and the LLM is instructed to never state a fact that isn't in a
tool result (R-ETH-02, R-UX-02, R-UX-03).

Reliability note: a live class demo can't depend on a free LLM endpoint
staying up. If there's no API key, or the call fails for any reason, this
module falls back to a deterministic, rule-based narrator that calls the
exact same tools directly -- the decision is always produced by the rules
engine either way; only the narration's wording degrades.
"""
from __future__ import annotations

import json

import requests

from .config import OPENROUTER_API_KEY, OPENROUTER_BASE_URL, OPENROUTER_MODEL
from .eligibility import eligible_perks_for_booking
from .intake import build_guest_profile
from .likelihood import predict_likelihoods_for_booking
from .profit_choice import choose_perk

SYSTEM_PROMPT = """You are the narration layer for a hotel pre-arrival perk recommendation pipeline.
You do not decide anything yourself. Three tools -- check_eligibility, predict_likelihood,
and choose_perk -- run fixed business rules and a trained model. You call them in order and
read their JSON results.

After EACH tool call, write exactly ONE short, plain sentence (max ~20 words) stating only
what that tool found -- no filler like "attention: confirm this aligns", no restating numbers
that aren't decision-relevant, no commentary. Example style: "Spa is full Saturday, removed."
or "Upgrade has the highest expected profit of what's left."

Hard rules you must never break:
- Call check_eligibility first, for the current booking.
- Call choose_perk before you finish, so a decision exists. You may call predict_likelihood
  in between, but it is not required -- choose_perk applies the segment default on its own
  for a low-information guest.
- Never state a fact that is not present in a tool's JSON result. Never guess about the
  guest, their name, nationality, language, gender, age, or accessibility needs -- you were
  not given any of that, and nothing you say should imply you were.
- Never invent a perk, price, probability, or reason.
- Never write or rewrite guest-facing email text. You are narrating to the specialist, not
  the guest.
- After choose_perk returns, stop calling tools and write ONE final sentence naming the
  chosen perk, then the "reason" field copied exactly (verbatim, no paraphrasing). Then stop.
"""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "check_eligibility",
            "description": (
                "Check availability and minimum-price eligibility for every perk in the "
                "hotel's catalog for this booking's stay date. Returns which perks are "
                "eligible (with price/cost/status) and which were removed, with the rule "
                "and reason for each removal."
            ),
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "predict_likelihood",
            "description": (
                "Predict how likely this guest is to accept each eligible perk, using the "
                "trained likelihood model. Requires check_eligibility to have been called first."
            ),
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "choose_perk",
            "description": (
                "Pick the perk with the highest expected profit above the reasonable-chance "
                "threshold, or the segment default for a low-information guest, or no offer "
                "if nothing clears the threshold. Requires check_eligibility to have been "
                "called first; uses predict_likelihood's results if available."
            ),
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
]


class CoordinatorSession:
    """Holds one booking's state across tool calls. The LLM never sees or
    touches this object directly -- it only ever gets back the JSON each
    tool method returns."""

    def __init__(self, raw_booking: dict, hotel_config: dict, availability_by_date: dict):
        self.profile = build_guest_profile(raw_booking, hotel_config)
        self.hotel_config = hotel_config
        self.availability_by_date = availability_by_date
        self.eligibility_result: dict | None = None
        self.likelihoods: dict | None = None
        self.decision: dict | None = None

    def tool_check_eligibility(self) -> dict:
        self.eligibility_result = eligible_perks_for_booking(
            self.profile, self.hotel_config, self.availability_by_date
        )
        return self.eligibility_result

    def tool_predict_likelihood(self) -> dict:
        if self.eligibility_result is None:
            self.tool_check_eligibility()
        self.likelihoods = predict_likelihoods_for_booking(self.profile, self.eligibility_result["eligible"])
        return {"likelihoods": self.likelihoods}

    def tool_choose_perk(self) -> dict:
        if self.eligibility_result is None:
            self.tool_check_eligibility()
        self.decision = choose_perk(
            self.profile,
            self.eligibility_result["eligible"],
            self.eligibility_result["removed"],
            self.likelihoods or {},
            self.hotel_config,
        )
        return self.decision

    def tool_map(self):
        return {
            "check_eligibility": self.tool_check_eligibility,
            "predict_likelihood": self.tool_predict_likelihood,
            "choose_perk": self.tool_choose_perk,
        }


def _call_openrouter(messages: list[dict]) -> dict:
    response = requests.post(
        f"{OPENROUTER_BASE_URL}/chat/completions",
        headers={
            "Authorization": f"Bearer {OPENROUTER_API_KEY}",
            "Content-Type": "application/json",
        },
        json={"model": OPENROUTER_MODEL, "messages": messages, "tools": TOOLS, "tool_choice": "auto"},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()


def _run_with_llm(session: CoordinatorSession, max_turns: int = 6) -> list[str]:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Process booking {session.profile['booking_id']}."},
    ]
    narration_lines: list[str] = []
    tool_map = session.tool_map()

    for _ in range(max_turns):
        data = _call_openrouter(messages)
        message = data["choices"][0]["message"]
        content = (message.get("content") or "").strip()
        if content:
            narration_lines.append(content)

        tool_calls = message.get("tool_calls") or []
        assistant_entry = {"role": "assistant", "content": message.get("content")}
        if tool_calls:
            assistant_entry["tool_calls"] = tool_calls
        messages.append(assistant_entry)

        if not tool_calls:
            break

        for call in tool_calls:
            name = call["function"]["name"]
            fn = tool_map.get(name)
            result = fn() if fn else {"error": f"unknown tool {name}"}
            messages.append({
                "role": "tool",
                "tool_call_id": call["id"],
                "name": name,
                "content": json.dumps(result),
            })

        if session.decision is not None and len(tool_calls) == 1 and tool_calls[0]["function"]["name"] == "choose_perk":
            # Give the model one more turn to produce its closing sentence.
            continue

    return narration_lines


def _run_with_fallback_narrator(session: CoordinatorSession, reason: str) -> list[str]:
    """Deterministic, rule-based narration -- same tools, no LLM. Used when
    there's no API key or the LLM call fails, so the demo never breaks."""
    lines = [f"(Narrating with the built-in rule-based narrator: {reason}.)"]

    eligibility = session.tool_check_eligibility()
    removed = eligibility["removed"]
    stay_date = session.profile["arrival"]
    if removed:
        parts = [f"{r['perk']} ({r['rule']}: {r['why']})" for r in removed]
        lines.append(f"Checked availability for {stay_date}: removed {', '.join(parts)}.")
    else:
        lines.append(f"Checked availability for {stay_date}: every catalog perk is eligible.")

    likelihood_result = session.tool_predict_likelihood()
    lines.append(f"Predicted acceptance likelihood for {len(likelihood_result['likelihoods'])} eligible perk(s).")

    decision = session.tool_choose_perk()
    if decision["source"] == "no_offer":
        lines.append("No perk cleared the reasonable-chance threshold: sending no offer.")
    elif decision["source"] == "segment_default":
        lines.append(f"Guest has very little information; used the segment default perk: {decision['perk']}.")
    else:
        lines.append(
            f"Chose {decision['perk']}: expected profit ${decision['expected_profit']} "
            f"(likelihood {decision['likelihood']} x profit ${decision['profit']})."
        )
    if decision.get("reason"):
        lines.append(f"Reason: {decision['reason']}")

    return lines


def run_coordinator(raw_booking: dict, hotel_config: dict, availability_by_date: dict) -> dict:
    session = CoordinatorSession(raw_booking, hotel_config, availability_by_date)

    if not OPENROUTER_API_KEY:
        narration = _run_with_fallback_narrator(session, reason="no OPENROUTER_API_KEY configured")
    else:
        try:
            narration = _run_with_llm(session)
        except Exception as exc:  # network/API/model-format failures must never break the run
            narration = _run_with_fallback_narrator(session, reason=f"LLM call failed ({exc})")

    # Safety net: the rules must always produce a decision, with or without
    # the LLM cooperating (R-OPS-04). If the model never called choose_perk,
    # compute it directly now.
    if session.decision is None:
        session.tool_choose_perk()
        narration.append("(Decision computed directly by the rules engine; narration above may be incomplete.)")

    return {
        "booking_id": session.profile["booking_id"],
        "profile": session.profile,
        "eligibility": session.eligibility_result,
        "likelihoods": session.likelihoods,
        "decision": session.decision,
        "narration": narration,
    }

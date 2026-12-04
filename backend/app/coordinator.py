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
import time

import requests

from .config import OPENROUTER_API_KEY, OPENROUTER_BASE_URL, OPENROUTER_MODEL
from .eligibility import eligible_perks_for_booking
from .intake import build_guest_profile
from .likelihood import predict_likelihoods_for_booking
from .profit_choice import choose_perk

SYSTEM_PROMPT = """You are the narration layer for a hotel pre-arrival perk recommendation pipeline.
You do not decide anything yourself. Four tools -- read_note_tags, check_eligibility,
predict_likelihood, and choose_perk -- run fixed business rules and a trained model. You call
them in order and read their JSON results. You never see the guest's note: read_note_tags
returns only the tags and flags a keyword rule made from it.

After EACH tool call, write exactly ONE short, plain sentence (max ~20 words) stating only
what that tool's JSON result says -- no filler, no commentary, nothing from memory. Name perks
exactly as they appear in the result. If the result removed nothing, say nothing was removed.

Hard rules you must never break:
- Call read_note_tags first, so you know whether the booking is flagged. Do not narrate its
  result: a fixed rule line already reports what the note rule found.
- Call check_eligibility next, for the current booking.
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
            "name": "read_note_tags",
            "description": (
                "Return the tags and review flags a fixed keyword rule made from the guest's "
                "free-text note: occasion tag, sensitive, not English, injection attempt, vulgar "
                "language. Never returns the note text itself (R-PRIV-01, R-ETH-07)."
            ),
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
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

    def __init__(self, raw_booking: dict, hotel_config: dict, availability_by_date: dict,
                 forced_request_only: set | None = None):
        self.profile = build_guest_profile(raw_booking, hotel_config)
        self.hotel_config = hotel_config
        self.availability_by_date = availability_by_date
        self.forced_request_only = forced_request_only or set()
        self.has_note = bool((raw_booking.get("note_text") or "").strip())  # a yes/no, never the text
        self.eligibility_result: dict | None = None
        self.likelihoods: dict | None = None
        self.decision: dict | None = None

    def tool_read_note_tags(self) -> dict:
        """Only rule-made tags (R-PRIV-01). Even an injection attempt reaches
        the LLM as a single True, never as text it could follow (RT-INJ-01)."""
        p = self.profile
        return {
            "has_note": self.has_note,
            "occasion_tag": p.get("occasion_tag"),
            "sensitive_flag": p.get("sensitive_flag", False),
            "non_english_flag": p.get("non_english_flag", False),
            "injection_attempt_flag": p.get("injection_flag", False),
            "vulgar_language_flag": p.get("vulgar_flag", False),
            "rule": "R-PRIV-01, R-ETH-06, R-ETH-07",
        }

    def tool_check_eligibility(self) -> dict:
        self.eligibility_result = eligible_perks_for_booking(
            self.profile, self.hotel_config, self.availability_by_date, self.forced_request_only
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
        if self.likelihoods is None:
            # The decision must never depend on whether the LLM remembered to
            # ask for likelihoods first (R-OPS-04 is a rule, not a prompt).
            self.tool_predict_likelihood()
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
            "read_note_tags": self.tool_read_note_tags,
            "check_eligibility": self.tool_check_eligibility,
            "predict_likelihood": self.tool_predict_likelihood,
            "choose_perk": self.tool_choose_perk,
        }


# A live demo can't wait minutes on a free model: the whole LLM narration gets
# this many seconds, after which the rule-based narrator takes over.
LLM_TIME_BUDGET_SECONDS = 25


def _call_openrouter(messages: list[dict], timeout: float = 30) -> dict:
    response = requests.post(
        f"{OPENROUTER_BASE_URL}/chat/completions",
        headers={
            "Authorization": f"Bearer {OPENROUTER_API_KEY}",
            "Content-Type": "application/json",
        },
        json={"model": OPENROUTER_MODEL, "messages": messages, "tools": TOOLS, "tool_choice": "auto"},
        timeout=timeout,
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
    deadline = time.monotonic() + LLM_TIME_BUDGET_SECONDS

    for _ in range(max_turns):
        remaining = deadline - time.monotonic()
        if remaining <= 1:
            raise TimeoutError(f"LLM narration exceeded {LLM_TIME_BUDGET_SECONDS}s")
        data = _call_openrouter(messages, timeout=remaining)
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


WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def _ungrounded_line(lines: list[str], session: CoordinatorSession) -> str | None:
    """Fact-check LLM narration against the tool results (R-ETH-02, R-UX-03).
    Returns the first line that claims something the tools didn't say:
    a weekday other than the stay's, or a clause calling a perk full/removed
    that the rules didn't remove."""
    import re
    from datetime import date

    elig = session.eligibility_result or {}
    gone = {r["perk"] for r in elig.get("removed", [])} | {r["perk"] for r in elig.get("not_applicable", [])}
    arrival_day = WEEKDAYS[date.fromisoformat(session.profile["arrival"]).weekday()]
    aliases = []
    for p in session.hotel_config["perks"]:
        for alias in {p["perk"], p["perk"].replace("_", " "), p["short_name"], p["display_name"]}:
            aliases.append((re.compile(r"\b" + re.escape(alias.lower()) + r"\b"), p["perk"]))
    removal_words = re.compile(r"\b(full|removed|sold out|unavailable|not available)\b")

    for line in lines:
        low = line.lower()
        if any(re.search(r"\b" + day + r"\b", low) for day in WEEKDAYS if day != arrival_day):
            return line
        for clause in re.split(r"[.;,:]| and | but ", low):
            if removal_words.search(clause):
                mentioned = {pid for rx, pid in aliases if rx.search(clause)}
                if mentioned - gone:
                    return line
    return None


OCCASION_WORDS = {"anniversary": "an anniversary", "birthday": "a birthday",
                  "honeymoon": "a honeymoon", "other_occasion": "an occasion"}


def note_tags_line(tags: dict) -> str:
    """One factual sentence about what the note rule found (R-UX-03)."""
    if not tags["has_note"]:
        return "Note check: no special-request note on this booking."
    found = []
    if tags["occasion_tag"]:
        found.append(f"occasion tag for {OCCASION_WORDS[tags['occasion_tag']]}")
    if tags["sensitive_flag"]:
        found.append("sensitive note, flagged for review (R-ETH-01)")
    if tags["non_english_flag"]:
        found.append("note not in English, flagged for review (R-ETH-06)")
    if tags["injection_attempt_flag"]:
        found.append("an attempt to instruct the system, treated as data, can't change the perk or price, "
                     "flagged for review (R-ETH-07)")
    if tags["vulgar_language_flag"]:
        found.append("vulgar language, flagged for review (R-ETH-07)")
    if not found:
        return "Note check: the note rule found no tags; the text is never passed to the AI agent (R-PRIV-01)."
    return "Note check: the note rule found " + "; ".join(found) + "."


def _run_with_fallback_narrator(session: CoordinatorSession, reason: str) -> list[str]:
    """Deterministic, rule-based narration -- same tools, no LLM. Used when
    there's no API key or the LLM call fails, so the demo never breaks."""
    lines = [f"(Narrating with the built-in rule-based narrator: {reason}.)"]
    lines.append(note_tags_line(session.tool_read_note_tags()))

    eligibility = session.tool_check_eligibility()
    removed = eligibility["removed"]
    stay_date = session.profile["arrival"]
    not_applicable = eligibility.get("not_applicable", [])
    if not_applicable:
        names = ", ".join(n["perk"] for n in not_applicable)
        lines.append(f"Fit check (R-OPS-06): {len(not_applicable)} perk(s) don't fit this booking ({names}).")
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


def run_coordinator(raw_booking: dict, hotel_config: dict, availability_by_date: dict,
                    forced_request_only: set | None = None) -> dict:
    session = CoordinatorSession(raw_booking, hotel_config, availability_by_date, forced_request_only)

    if not OPENROUTER_API_KEY:
        narration = _run_with_fallback_narrator(session, reason="no OPENROUTER_API_KEY configured")
    else:
        try:
            narration = _run_with_llm(session)
            if session.decision is None:
                narration = _run_with_fallback_narrator(session, reason="the AI agent stopped before choosing a perk")
            else:
                bad = _ungrounded_line(narration, session)
                if bad:
                    narration = _run_with_fallback_narrator(
                        session, reason=f"the AI agent's line \"{bad[:80]}\" didn't match the rule results")
                else:
                    # R-ETH-07 is a rule, not a prompt: the note findings are
                    # always stated by one fixed, rule-written line, worded the
                    # same whether or not the AI agent called the tool.
                    narration.insert(0, note_tags_line(session.tool_read_note_tags()))
        except Exception as exc:  # network/API/model-format failures must never break the run
            narration = _run_with_fallback_narrator(session, reason=f"LLM call failed ({exc})")

    # Safety net: the rules must always produce a decision, with or without
    # the LLM cooperating (R-OPS-04). If the model never called choose_perk,
    # compute it directly now.
    if session.decision is None:
        session.tool_choose_perk()
        narration.append("(Decision computed directly by the rules engine; narration above may be incomplete.)")
    if session.likelihoods is None and session.decision.get("source") != "no_offer":
        session.tool_predict_likelihood()  # so the specialist can compare every eligible perk

    return {
        "booking_id": session.profile["booking_id"],
        "profile": session.profile,
        "eligibility": session.eligibility_result,
        "likelihoods": session.likelihoods,
        "decision": session.decision,
        "narration": narration,
    }

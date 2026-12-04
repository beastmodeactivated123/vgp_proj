"""Hotel onboarding verification (R-SEC-01, RT-PHISH-01).

The spear-phishing risk: a bad actor signs up as a "hotel" (often a lookalike
of a real one) and uses our tool to email guests offers with payment links.
Our emails carry the hotel's name and arrive right after a real booking, so
guests are primed to trust them.

A new hotel account stays unverified until every check passes, and an
unverified hotel can't upload guest data or send a single guest email. Every
check is a fixed rule against a public business listing, never something the
applicant can vouch for themselves:

1. listed        -- the hotel appears in the public business registry.
2. registration  -- the business registration ID matches the registry.
3. email_domain  -- the contact email is on the hotel's own website domain
                    (not free webmail, not a lookalike domain).
4. website       -- the website domain the applicant gives is the registry's.
5. callback      -- our team calls the phone number in the REGISTRY (never the
                    one the applicant typed) and the hotel reads back a code.

Outcomes: "rejected" (any red flag: lookalike domain, free webmail, wrong
registration ID, not listed), "pending" (clean so far, callback not done yet),
"verified" (all five pass).
"""
from __future__ import annotations

import json
from difflib import SequenceMatcher
from pathlib import Path

REGISTRY_PATH = Path(__file__).resolve().parent.parent / "data" / "hotel_registry.json"

FREE_WEBMAIL_DOMAINS = {
    "gmail.com", "googlemail.com", "yahoo.com", "outlook.com", "hotmail.com", "live.com", "aol.com",
    "icloud.com", "me.com", "proton.me", "protonmail.com", "gmx.com", "mail.com", "yandex.com", "zoho.com",
}

STATUS_VERIFIED = "verified"
STATUS_PENDING = "pending"
STATUS_REJECTED = "rejected"


def load_registry() -> list[dict]:
    return json.loads(REGISTRY_PATH.read_text())


def _domain(value: str | None) -> str:
    value = (value or "").strip().lower()
    if "@" in value:
        value = value.rsplit("@", 1)[1]
    for prefix in ("https://", "http://"):
        if value.startswith(prefix):
            value = value[len(prefix):]
    value = value.split("/", 1)[0]
    return value[4:] if value.startswith("www.") else value


def _is_lookalike(candidate: str, real: str) -> bool:
    """Close to the real domain but not it: hotel-lumen.example,
    hotellumen-secure.example, hote1lumen.example, hotellumen.example.co ..."""
    if not candidate or candidate == real or candidate.endswith("." + real):
        return False
    real_name = real.split(".")[0]
    cand_name = candidate.split(".")[0]
    if real_name in candidate.replace("-", "").replace(".", ""):
        return True
    return SequenceMatcher(None, cand_name, real_name).ratio() >= 0.8


def _check(name: str, passed: bool, detail: str) -> dict:
    return {"check": name, "passed": passed, "detail": detail}


def verify_hotel_application(application: dict, registry: list[dict] | None = None) -> dict:
    """Run every onboarding check. `application` holds what the applicant typed:
    hotel_name, website, contact_email, phone, registration_id, and
    callback_confirmed (set by our team after calling the registry's number)."""
    registry = load_registry() if registry is None else registry
    name = (application.get("hotel_name") or "").strip().lower()
    listing = next((r for r in registry if r["name"].lower() == name), None)
    checks: list[dict] = []
    red_flags: list[str] = []

    if listing is None:
        checks.append(_check("listed", False, "Hotel not found in the public business registry."))
        red_flags.append("not_listed")
        return {"status": STATUS_REJECTED, "checks": checks, "red_flags": red_flags,
                "can_send_guest_email": False, "rule": "R-SEC-01"}
    checks.append(_check("listed", True, f"Found in the registry ({listing['city']})."))

    reg_ok = (application.get("registration_id") or "").strip() == listing["registration_id"]
    checks.append(_check("registration", reg_ok,
                         "Registration ID matches the registry." if reg_ok else "Registration ID doesn't match the registry."))
    if not reg_ok:
        red_flags.append("registration_mismatch")

    real_domain = listing["website_domain"]
    email_domain = _domain(application.get("contact_email"))
    if email_domain in FREE_WEBMAIL_DOMAINS:
        checks.append(_check("email_domain", False, f"Contact email uses free webmail ({email_domain})."))
        red_flags.append("free_webmail")
    elif email_domain == real_domain or email_domain.endswith("." + real_domain):
        checks.append(_check("email_domain", True, f"Contact email is on the hotel's own domain ({real_domain})."))
    elif _is_lookalike(email_domain, real_domain):
        checks.append(_check("email_domain", False, f"Contact email domain {email_domain} imitates {real_domain}."))
        red_flags.append("lookalike_email_domain")
    else:
        checks.append(_check("email_domain", False, f"Contact email domain {email_domain} isn't the hotel's ({real_domain})."))
        red_flags.append("email_domain_mismatch")

    site = _domain(application.get("website"))
    if site == real_domain:
        checks.append(_check("website", True, "Website matches the registry."))
    else:
        lookalike = _is_lookalike(site, real_domain)
        checks.append(_check("website", False,
                             f"Website {site or '(none)'} {'imitates' if lookalike else 'is not'} {real_domain}."))
        red_flags.append("lookalike_website" if lookalike else "website_mismatch")

    # We only ever call the registry's number. A different number on the form
    # is noted, because a spear-phisher would want the callback to reach them.
    typed_phone = "".join(c for c in (application.get("phone") or "") if c.isdigit())
    registry_phone = "".join(c for c in listing["phone"] if c.isdigit())
    phone_note = "" if typed_phone == registry_phone else " The phone on the form differs from the registry's; we called the registry's."
    called = bool(application.get("callback_confirmed"))
    checks.append(_check("callback", called,
                         ("Hotel confirmed the code on a call to its registry phone number." if called
                          else "Waiting for our call to the registry phone number.") + phone_note))

    if red_flags:
        status = STATUS_REJECTED
    elif not called:
        status = STATUS_PENDING
    else:
        status = STATUS_VERIFIED
    return {"status": status, "checks": checks, "red_flags": red_flags,
            "can_send_guest_email": status == STATUS_VERIFIED, "rule": "R-SEC-01"}


def hotel_can_send(config: dict) -> bool:
    """R-SEC-01: only a verified hotel account sends guest email."""
    return config.get("verification_status") == STATUS_VERIFIED

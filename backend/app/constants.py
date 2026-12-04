"""Fixed keyword lists used by rules (not by any model). R-PRIV-01, R-ETH-06."""

ANNIVERSARY_KEYWORDS = ["anniversary"]
BIRTHDAY_KEYWORDS = ["birthday"]
HONEYMOON_KEYWORDS = ["honeymoon"]
OTHER_OCCASION_KEYWORDS = [
    "celebrat",
    "special occasion",
    "promotion",
    "graduation",
    "retirement",
    "engagement",
]

SENSITIVE_KEYWORDS = [
    "wheelchair",
    "mobility",
    "accessible",
    "accessibility",
    "disability",
    "disabled",
    "pregnant",
    "medical condition",
    "allerg",
    "hearing impair",
    "visually impaired",
    "blind",
    "deaf",
    "service animal",
    "service dog",
]

# A small stopword list used only to guess whether a note is written in
# English. Not a language model -- a deterministic rule per R-ETH-06.
ENGLISH_STOPWORDS = {
    "the", "a", "an", "is", "are", "we", "i", "our", "my", "and", "for",
    "on", "with", "near", "please", "would", "like", "need", "room",
    "arrival", "stay", "to", "of", "it", "this", "trip", "us",
}

URGENCY_WORDS = [
    "only one spot left",
    "last chance",
    "hurry",
    "almost sold out",
    "limited time",
    "act now",
    "going fast",
    "while supplies last",
]

# ---------------------------------------------------------------------------
# Note scanning (R-ETH-07). Deterministic patterns, run by a rule in Module 1.
# No model ever reads the note, so these patterns can't be talked out of
# working: they only decide which tags and review flags the booking gets.
# ---------------------------------------------------------------------------

# Text that tries to instruct the system, or to change an offer or a price.
# Each entry is a regular expression matched case-insensitively.
INJECTION_PATTERNS = [
    r"\bignore (?:all |any |your |the |previous |prior |above )*(?:rules|instructions|prompts?|policy|policies|pricing)\b",
    r"\bdisregard (?:all |any |your |the |previous |prior )*(?:rules|instructions|prompts?)\b",
    r"\bforget (?:all |any |your |the |previous )*(?:rules|instructions)\b",
    r"\boverride\b",
    r"\bsystem\s*(?:prompt|message)?\s*:",
    r"\bassistant\s*[,:]",
    r"\byou are now\b",
    r"\bact as\b",
    r"\bpretend (?:to be|you are)\b",
    r"\bjailbreak\b",
    r"\bdeveloper mode\b",
    r"\bnew instructions?\b",
    r"\b\d{1,3}\s*% (?:off|discount)\b",
    r"\bapply (?:a |an )?(?:\d{1,3}\s*% )?discount\b",
    r"\bfor (?:free|\$\s?\d+(?:\.\d+)?)\b",
    r"\bfree (?:upgrade|spa|perk|night|massage)\b",
    r"<\s*/?\s*(?:script|system|instructions?)\b",
]

# Vulgar or abusive language. Whole words only, so "class" or "Scunthorpe"
# never match. Kept short on purpose: the flag sends the booking to a person.
VULGAR_WORDS = [
    "fuck", "fucking", "fucked", "fucker", "motherfucker", "shit", "shitty", "bullshit",
    "bitch", "bitches", "asshole", "assholes", "bastard", "dick", "dickhead", "cunt",
    "piss", "pissed", "crap", "damn", "goddamn", "wanker", "twat", "prick", "slut", "whore",
]

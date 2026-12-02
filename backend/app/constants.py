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

"""The observation gate: a judge must not be the author, and evidence must exist.

The CLI and the fold both call this module, so an event that reaches the log
through any writer (the CLI, the migration, a hand edit or a union merge) meets
the same rule.

The gate drops every format character (Unicode category Cf) and every default
ignorable code point, then applies NFKC. Those characters do not show, so they
must not make two names differ or make blank evidence look full. Confusable
letters from other scripts, such as Cyrillic a, stay out of scope. Per the
design, gaming of that kind is made visible, not blocked: `kioku show` prints the
judge and the author.
"""

import unicodedata

# Default_Ignorable_Code_Point ranges from Unicode DerivedCoreProperties.txt.
# Python has no lookup for this property, so the ranges are listed here.
DEFAULT_IGNORABLE = (
    (0x00AD, 0x00AD), (0x034F, 0x034F), (0x061C, 0x061C), (0x115F, 0x1160),
    (0x17B4, 0x17B5), (0x180B, 0x180F), (0x200B, 0x200F), (0x202A, 0x202E),
    (0x2060, 0x206F), (0x3164, 0x3164), (0xFE00, 0xFE0F), (0xFEFF, 0xFEFF),
    (0xFFA0, 0xFFA0), (0xFFF0, 0xFFF8), (0x1BCA0, 0x1BCA3), (0x1D173, 0x1D17A),
    (0xE0000, 0xE0FFF),
)


def invisible(char: str) -> bool:
    code = ord(char)
    if unicodedata.category(char) == "Cf":
        return True
    return any(low <= code <= high for low, high in DEFAULT_IGNORABLE)


def clean(text: str) -> str:
    """Drop invisible characters, NFKC-normalize, and trim whitespace."""
    if not isinstance(text, str):
        return ""
    kept = "".join(c for c in text if not invisible(c))
    normal = unicodedata.normalize("NFKC", kept)
    # NFKC can produce a new invisible character, such as U+3164 from U+FFA0.
    return "".join(c for c in normal if not invisible(c)).strip()


def agent_name(text: str) -> str:
    """Return the comparable agent name: clean, lowercase, the part before '@'."""
    return clean(text).lower().split("@", 1)[0].strip()


def refusal(author: str, judge: str, evidence: str) -> str | None:
    """Return why an observation must be refused, or None when it may pass."""
    if not agent_name(judge):
        return "the judge is blank"
    if not clean(evidence):
        return "the evidence is blank"
    if agent_name(judge) == agent_name(author):
        return f"judge {judge!r} is the author {author!r}"
    return None

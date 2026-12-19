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


AXIS_LABELS = {
    "A": "premise",
    "B": "approach",
    "C": "scope",
    "D": "tool",
    "E": "order",
    "F": "source_of_truth",
}

_AXIS_ALIASES = {
    "a": "A",
    "premise": "A",
    "a premise": "A",
    "b": "B",
    "approach": "B",
    "architecture": "B",
    "b approach": "B",
    "b architecture": "B",
    "c": "C",
    "scope": "C",
    "c scope": "C",
    "d": "D",
    "tool": "D",
    "model": "D",
    "tool or model": "D",
    "d tool": "D",
    "d tool or model": "D",
    "e": "E",
    "order": "E",
    "order of work": "E",
    "e order": "E",
    "e order of work": "E",
    "f": "F",
    "source_of_truth": "F",
    "source of truth": "F",
    "f source_of_truth": "F",
    "f source of truth": "F",
}


def normalize_axis(raw: str | None) -> str:
    """Normalize a Circle/Sirke axis letter or name to A..F or empty string."""
    if raw is None:
        return ""
    cleaned = clean(str(raw)).lower()
    if not cleaned:
        return ""
    # Normalize punctuation separators (e.g. "A: premise", "B - approach") to spaces.
    normalized = " ".join(cleaned.replace(":", " ").replace("-", " ").split())
    if normalized in _AXIS_ALIASES:
        return _AXIS_ALIASES[normalized]
    raise ValueError(f"unknown axis {raw!r}; expected A..F or premise/approach/scope/tool/order/source_of_truth")


def axis_label(axis: str) -> str:
    """Return the human-readable axis label for A..F, or empty string."""
    return AXIS_LABELS.get(axis, "")


def sirke_evidence_refusal(evidence: list[str] | None) -> str | None:
    """Require at least one non-blank evidence entry after cleaning invisible chars."""
    if not isinstance(evidence, list) or not any(clean(item) for item in evidence):
        return "evidence must contain at least one non-blank item"
    return None


def sirke_scores_refusal(scores: dict | None) -> str | None:
    """Require a non-empty scores object on comparisons."""
    if not isinstance(scores, dict) or not scores:
        return "scores must be a non-empty object"
    return None


def sirke_axis_refusal(kind: str, depth: int, axis: str, sibling_axes: list[str] | set[str]) -> str | None:
    """Enforce distinct orthogonal axes per depth level under the same parent."""
    if kind not in ("spoke", "idea"):
        return None
    if depth >= 1 and not axis:
        return f"{kind} at depth {depth} requires an axis (A-F)"
    if axis and axis in sibling_axes:
        return f"axis {axis!r} ({axis_label(axis)}) is already used at depth {depth} under this parent"
    return None


def sirke_verdict_refusal(
    reviewer: str,
    evidence: list[str] | None,
    attempt_author: str | None = None,
) -> str | None:
    """Validate a Sirke verdict: non-blank reviewer, non-empty evidence, and judge != author."""
    if not agent_name(reviewer):
        return "the reviewer author is blank"
    ev_err = sirke_evidence_refusal(evidence)
    if ev_err:
        return ev_err
    if attempt_author is not None and agent_name(reviewer) == agent_name(attempt_author):
        return f"judge {reviewer!r} is the author {attempt_author!r}"
    return None


def fact_link_refusal(from_id: str, to_id: str) -> str | None:
    """Refuse self-links after alias resolution."""
    if from_id == to_id:
        return f"cannot link {from_id} to itself"
    return None

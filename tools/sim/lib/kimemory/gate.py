"""The observation gate: a judge must not be the author, and evidence must exist.

The CLI and the fold both call this module, so an event that reaches the log
through any writer (the CLI, the migration, a hand edit or a union merge) meets
the same rule.
"""

import unicodedata


def clean(text: str) -> str:
    """Drop format characters (Unicode category Cf), NFKC-normalize, trim."""
    if not isinstance(text, str):
        return ""
    kept = "".join(c for c in text if unicodedata.category(c) != "Cf")
    return unicodedata.normalize("NFKC", kept).strip()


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

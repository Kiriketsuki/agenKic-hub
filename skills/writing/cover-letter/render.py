#!/usr/bin/env python3
"""Render a cover letter markdown file to PDF via the LaTeX template.

Usage:
    python3 render.py "<letter.md>" [output.pdf] [--signoff TEXT] [--min-words N]

The script reads the markdown letter. The body runs from the "Dear ...," greeting
to the last body paragraph. The script strips any trailing sign-off block, because
the template supplies its own sign-off and name. It rejects raw markdown and short
bodies, fills template.tex, compiles with tectonic in a temp dir, and writes the PDF
next to the markdown file (or to the given output path).

The sign-off comes from --signoff, then frontmatter `signoff:`, then the
`Sign-off:` line in VOICE.md, then the default "Best regards,".
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent
DEFAULT_SIGNOFF = "Best regards,"
DEFAULT_MIN_WORDS = 150
TARGET_WORDS = (350, 450)

# One pass over the text, so an escape that this map inserts is never escaped
# again. The braces of \textbackslash{} therefore stay intact.
_ESCAPES = {
    "\\": r"\textbackslash{}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
}
_ESCAPE_RE = re.compile("|".join(re.escape(k) for k in _ESCAPES))
_QUOTE_RE = re.compile(r'"([^"\n]*)"')

# The greeting is one line. The name stops at the first comma or line end.
GREETING_RE = re.compile(r"^Dear[ \t]+([^\n,]+?)[ \t]*,?[ \t]*$", re.M)

_KNOWN_CLOSERS = re.compile(
    r"^(warm(est)?\s+regards|thank\s+you|thanks|best|best\s+regards|best\s+wishes|"
    r"kind\s+regards|regards|sincerely|yours\s+sincerely|yours\s+faithfully|"
    r"yours\s+truly|cheers|respectfully)\s*,?$",
    re.I,
)
_SENTENCE_END = (".", "!", "?")

_MARKDOWN_CHECKS = [
    ("bold", re.compile(r"\*\*[^*\n]+\*\*|__[^_\n]+__")),
    ("italic", re.compile(r"(?<![\w*])\*[^*\s][^*\n]*\*(?![\w*])")),
    ("link", re.compile(r"\[[^\]\n]+\]\([^)\n]*\)")),
    ("bullet list", re.compile(r"^[ \t]*(?:[-*+]|\d{1,2}[.)])[ \t]+\S", re.M)),
    ("heading", re.compile(r"^\s{0,3}#{1,6}\s", re.M)),
    ("blockquote", re.compile(r"^\s*>", re.M)),
    ("inline code", re.compile(r"`[^`\n]+`")),
]

_PLACEHOLDER_RE = re.compile(r"\{\{(DATE|RECIPIENT|ROLE|SIGNOFF|BODY)\}\}")
_SIGNOFF_LINE_RE = re.compile(r"^\s*(?:[-*]\s+)?\**Sign-off:\**\s*(.+?)\s*$", re.M | re.I)


class LetterError(ValueError):
    """A letter that the script must not render."""


@dataclass(frozen=True)
class Letter:
    meta: dict
    name: str
    body: str


def latex_escape(text: str) -> str:
    """Escape LaTeX specials in one pass, then turn straight double quotes into TeX quotes."""
    text = _ESCAPE_RE.sub(lambda m: _ESCAPES[m.group(0)], text)
    return _QUOTE_RE.sub(r"``\1''", text)


def format_date(day: date) -> str:
    """Format a date as "7 March 2026". The day comes from the int, because Windows strftime has no unpadded day code."""
    return f"{day.day} {day:%B %Y}"


def split_frontmatter(md: str) -> tuple[dict, str]:
    """Split a leading YAML-style frontmatter block into flat key/value pairs and the rest."""
    md = md.lstrip("\ufeff")
    m = re.match(r"^---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)", md, re.S)
    if not m:
        return {}, md
    meta = {}
    for line in m.group(1).splitlines():
        km = re.match(r"^([A-Za-z_][\w-]*):\s*(.*?)\s*$", line)
        if km:
            value = km.group(2)
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            meta[km.group(1).lower()] = value
    return meta, md[m.end():]


def _is_signature_line(line: str) -> bool:
    s = line.strip()
    return 0 < len(s) <= 60 and len(s.split()) <= 6 and not s.endswith(_SENTENCE_END)


def _is_closer(line: str) -> bool:
    s = line.strip()
    if _KNOWN_CLOSERS.match(s):
        return True
    # A generic short closing such as "With thanks," or "All the best,".
    return s.endswith(",") and len(s) <= 30 and len(s.split()) <= 4


def strip_signoff(body: str) -> str:
    """Drop a trailing closing line and up to two short name or email lines.

    A closing line is a known closer or a short line that ends in a comma. A body
    sentence that ends in ".", "!" or "?" always stays.
    """
    lines = body.rstrip().split("\n")
    content = [i for i, line in enumerate(lines) if line.strip()]
    for count in range(0, 3):
        if len(content) <= count:
            break
        idx = content[-1 - count]
        tail = content[len(content) - count:]
        if _is_closer(lines[idx]) and all(_is_signature_line(lines[i]) for i in tail):
            return "\n".join(lines[:idx]).rstrip()
    return "\n".join(lines).rstrip()


def find_markdown(body: str) -> list[str]:
    """Return one message per kind of raw markdown found in the letter body."""
    found = []
    for kind, pattern in _MARKDOWN_CHECKS:
        m = pattern.search(body)
        if m:
            line_no = body.count("\n", 0, m.start()) + 1
            found.append(f"{kind} on body line {line_no}: {m.group(0).strip()!r}")
    return found


def word_count(text: str) -> int:
    return len(text.split())


def parse_letter(md: str) -> Letter:
    """Split frontmatter, find the greeting, and return the body without its sign-off."""
    meta, rest = split_frontmatter(md)
    m = GREETING_RE.search(rest)
    if not m:
        raise LetterError("Could not find a 'Dear ...,' greeting line")
    body = strip_signoff(rest[m.end():].strip("\n"))
    return Letter(meta=meta, name=m.group(1).strip(), body=body.strip())


def validate_body(body: str, min_words: int) -> int:
    """Reject raw markdown and short bodies. Return the body word count."""
    problems = find_markdown(body)
    if problems:
        raise LetterError("Raw markdown in the letter body. Write plain text:\n  " + "\n  ".join(problems))
    words = word_count(body)
    if words < min_words:
        raise LetterError(f"The body has {words} words, under the minimum of {min_words}")
    return words


def voice_signoff(voice_text: str) -> str | None:
    m = _SIGNOFF_LINE_RE.search(voice_text)
    if not m:
        return None
    value = m.group(1).strip().strip("*`\"'").strip()
    return value or None


def resolve_signoff(cli: str | None, meta: dict, voice_text: str) -> str:
    for candidate in (cli, meta.get("signoff"), voice_signoff(voice_text)):
        if candidate and candidate.strip():
            return candidate.strip()
    return DEFAULT_SIGNOFF


def resolve_recipient(meta: dict, greeting_name: str) -> str:
    """Return the recipient line only when frontmatter names one that the greeting does not."""
    recipient = (meta.get("recipient") or "").strip()
    if not recipient or recipient.casefold() == greeting_name.strip().casefold():
        return ""
    return recipient


def build_tex(template: str, letter: Letter, role: str, signoff: str, today: date) -> str:
    """Fill the template in one pass, so no value can hold another placeholder."""
    recipient = resolve_recipient(letter.meta, letter.name)
    body = latex_escape(f"Dear {letter.name},\n\n{letter.body}")
    values = {
        "DATE": format_date(today),
        "RECIPIENT": latex_escape(recipient) + "\\\\" if recipient else "",
        "ROLE": latex_escape(role),
        "SIGNOFF": latex_escape(signoff),
        "BODY": body,
    }
    return _PLACEHOLDER_RE.sub(lambda m: values[m.group(1)], template)


def missing_glyphs(*texts: str) -> list[str]:
    """Return the lines that report a glyph the font does not hold."""
    return [line.strip() for text in texts for line in text.splitlines() if "Missing character" in line]


def compile_pdf(tex: str, out_pdf: Path) -> None:
    with tempfile.TemporaryDirectory() as td:
        tex_file = Path(td) / "letter.tex"
        tex_file.write_text(tex, encoding="utf-8")
        try:
            r = subprocess.run(
                ["tectonic", "--keep-logs", str(tex_file)],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
        except FileNotFoundError as exc:
            raise LetterError("tectonic is not on PATH. Install it to render the PDF") from exc
        if r.returncode != 0:
            raise LetterError(f"tectonic failed with exit {r.returncode}:\n{r.stderr[-2000:]}")
        log_file = Path(td) / "letter.log"
        log = log_file.read_text(encoding="utf-8", errors="replace") if log_file.exists() else ""
        missing = missing_glyphs(r.stdout, r.stderr, log)
        if missing:
            raise LetterError("The font lacks a glyph in the letter:\n  " + "\n  ".join(dict.fromkeys(missing)))
        out_pdf.write_bytes((Path(td) / "letter.pdf").read_bytes())


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Render a cover letter markdown file to PDF.")
    p.add_argument("markdown", type=Path)
    p.add_argument("output", type=Path, nargs="?")
    p.add_argument("--signoff", help="closing line, for example 'Best regards,'")
    p.add_argument("--min-words", type=int, default=DEFAULT_MIN_WORDS,
                   help=f"reject a body under this word count (default {DEFAULT_MIN_WORDS})")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = parse_args(sys.argv[1:] if argv is None else argv)
    md_path: Path = args.markdown
    try:
        letter = parse_letter(md_path.read_text(encoding="utf-8"))
        words = validate_body(letter.body, args.min_words)
        print(f"Body: {words} words")
        low, high = TARGET_WORDS
        if not low <= words <= high:
            print(f"warning: the body has {words} words, outside {low} to {high}", file=sys.stderr)
        voice_path = SKILL_DIR / "VOICE.md"
        voice = voice_path.read_text(encoding="utf-8") if voice_path.exists() else ""
        signoff = resolve_signoff(args.signoff, letter.meta, voice)
        role = letter.meta.get("target") or md_path.stem
        template = (SKILL_DIR / "template.tex").read_text(encoding="utf-8")
        tex = build_tex(template, letter, role, signoff, date.today())
        out_pdf = args.output or md_path.with_suffix(".pdf")
        compile_pdf(tex, out_pdf)
    except LetterError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(out_pdf)
    return 0


if __name__ == "__main__":
    sys.exit(main())

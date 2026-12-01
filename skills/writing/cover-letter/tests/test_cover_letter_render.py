"""Tests for the cover-letter render.py script.

Run from the repository root with either command:

    PYTHONDONTWRITEBYTECODE=1 python -m unittest skills/writing/cover-letter/tests/test_cover_letter_render.py
    pytest skills/writing/cover-letter/tests

The live tests compile a PDF. They run only when tectonic and pdftotext are on PATH.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parent.parent
_SPEC = importlib.util.spec_from_file_location("cover_letter_render", SKILL_DIR / "render.py")
render = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = render
_SPEC.loader.exec_module(render)

TEMPLATE = (SKILL_DIR / "template.tex").read_text(encoding="utf-8")

PARAGRAPH = (
    "I am applying for the backend role on your platform team, and I love building "
    "things that other engineers rely on every day without thinking about them. "
    "My last project moved a batch pipeline to an event queue and cut the nightly "
    "run from hours to minutes, and I learned a lot about failure modes on the way."
)
LAST_PARAGRAPH = "Happy to talk anytime, and thank you for reading."


def body_of(paragraphs: int = 6) -> str:
    return "\n\n".join([PARAGRAPH] * paragraphs + [LAST_PARAGRAPH])


def letter_md(body: str, front: str = "target: Example Co Backend Engineer\n", greeting: str = "Dear Hiring Manager,") -> str:
    return f"---\ntags: [career, application]\n{front}---\n\n# Draft heading\n\n{greeting}\n\n{body}\n"


class LatexEscapeTest(unittest.TestCase):
    """Bug 2: the old loop skipped backslashes, missed ~ and ^, and escaped in many passes."""

    def test_each_special_escapes_once(self) -> None:
        cases = {
            "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_",
            "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
        }
        for raw, escaped in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(render.latex_escape(raw), escaped)

    def test_backslash_braces_stay_intact(self) -> None:
        self.assertEqual(render.latex_escape("a\\b"), r"a\textbackslash{}b")
        self.assertNotIn(r"\{\}", render.latex_escape("\\"))

    def test_command_injection_renders_as_text(self) -> None:
        self.assertEqual(render.latex_escape(r"\input{x}"), r"\textbackslash{}input\{x\}")

    def test_mixed_text(self) -> None:
        got = render.latex_escape("R&D at 100% for $5 #1 under_score {x}")
        self.assertEqual(got, r"R\&D at 100\% for \$5 \#1 under\_score \{x\}")

    def test_straight_double_quotes_become_tex_quotes(self) -> None:
        self.assertEqual(render.latex_escape('a "quoted" word'), "a ``quoted'' word")

    def test_quotes_do_not_span_lines(self) -> None:
        self.assertEqual(render.latex_escape('one "\ntwo"'), 'one "\ntwo"')

    def test_unicode_passes_through(self) -> None:
        self.assertEqual(render.latex_escape("Café “q” – —"), "Café “q” – —")


class TemplateTest(unittest.TestCase):
    """Bug 1: the T1 and inputenc stack dropped glyphs under tectonic."""

    def test_template_uses_fontspec_only(self) -> None:
        self.assertIn(r"\usepackage{fontspec}", TEMPLATE)
        for old in (r"\usepackage[T1]{fontenc}", r"\usepackage[utf8]{inputenc}", r"\usepackage{lmodern}"):
            self.assertNotIn(old, TEMPLATE)

    def test_template_has_no_fixed_signoff(self) -> None:
        self.assertNotIn("Best Regards", TEMPLATE)
        self.assertIn("{{SIGNOFF}}", TEMPLATE)

    def test_template_placeholders(self) -> None:
        found = set(re.findall(r"\{\{([A-Z]+)\}\}", TEMPLATE))
        self.assertEqual(found, {"DATE", "RECIPIENT", "ROLE", "SIGNOFF", "BODY"})


class DateTest(unittest.TestCase):
    """Bug 2: %-d raised ValueError on Windows."""

    def test_single_digit_day_has_no_padding(self) -> None:
        self.assertEqual(render.format_date(date(2026, 3, 7)), "7 March 2026")

    def test_double_digit_day(self) -> None:
        self.assertEqual(render.format_date(date(2026, 12, 25)), "25 December 2026")

    def test_source_has_no_platform_specific_format(self) -> None:
        source = (SKILL_DIR / "render.py").read_text(encoding="utf-8")
        self.assertFalse("%-d" in source or "%#d" in source)


class GreetingTest(unittest.TestCase):
    """Bug 3: the greeting regex ran across lines with re.S."""

    def test_greeting_stays_on_one_line(self) -> None:
        letter = render.parse_letter(letter_md(body_of()))
        self.assertEqual(letter.name, "Hiring Manager")
        self.assertTrue(letter.body.startswith("I am applying"))

    def test_greeting_without_comma(self) -> None:
        letter = render.parse_letter(letter_md(body_of(), greeting="Dear Ms Rivera"))
        self.assertEqual(letter.name, "Ms Rivera")
        self.assertTrue(letter.body.startswith("I am applying"))
        self.assertTrue(letter.body.endswith(LAST_PARAGRAPH))

    def test_greeting_does_not_reach_next_line(self) -> None:
        md = "Dear\nHiring Manager, this is not a greeting.\n\nMore text."
        with self.assertRaises(render.LetterError):
            render.parse_letter(md)

    def test_missing_greeting(self) -> None:
        with self.assertRaises(render.LetterError):
            render.parse_letter("No greeting here.\n")

    def test_frontmatter_is_parsed(self) -> None:
        meta, rest = render.split_frontmatter('---\ntarget: "Acme Role"\nsignoff: Thanks,\n---\nDear X,\n')
        self.assertEqual(meta, {"target": "Acme Role", "signoff": "Thanks,"})
        self.assertEqual(rest, "Dear X,\n")


class SignoffStripTest(unittest.TestCase):
    """Bug 4: only a fixed list of sign-offs was stripped."""

    def assert_stripped(self, tail: str) -> None:
        body = f"{PARAGRAPH}\n\n{LAST_PARAGRAPH}\n\n{tail}"
        self.assertEqual(render.strip_signoff(body), f"{PARAGRAPH}\n\n{LAST_PARAGRAPH}")

    def test_known_closers(self) -> None:
        for closer in ("Warm regards,", "Thank you,", "Best,", "Best regards,", "Best Regards,",
                       "Kind regards,", "Sincerely,", "Regards"):
            with self.subTest(closer=closer):
                self.assert_stripped(f"{closer}\nAlex Doe\nalex.doe@example.com")

    def test_closer_with_blank_line_before_name(self) -> None:
        self.assert_stripped("Kind regards,\n\nAlex Doe")

    def test_closer_alone(self) -> None:
        self.assert_stripped("Sincerely,")

    def test_generic_short_closing(self) -> None:
        self.assert_stripped("With thanks,\nAlex Doe")

    def test_body_sentence_stays(self) -> None:
        body = f"{PARAGRAPH}\n\n{LAST_PARAGRAPH}"
        self.assertEqual(render.strip_signoff(body), body)

    def test_short_sentences_stay(self) -> None:
        for last in ("Thank you for reading.", "Thanks!", "Shall we talk?"):
            with self.subTest(last=last):
                body = f"{PARAGRAPH}\n\n{last}"
                self.assertEqual(render.strip_signoff(body), body)

    def test_closer_followed_by_long_line_stays(self) -> None:
        body = f"{PARAGRAPH}\n\nBest,\n{PARAGRAPH}"
        self.assertEqual(render.strip_signoff(body), body)

    def test_three_signature_lines_stay(self) -> None:
        body = f"{PARAGRAPH}\n\nBest,\nAlex Doe\nalex@example.com\n+1 555 0100"
        self.assertEqual(render.strip_signoff(body), body)


class MarkdownTest(unittest.TestCase):
    """Bug 5: markdown in the body passed into LaTeX verbatim."""

    def test_each_kind_is_rejected(self) -> None:
        cases = {
            "bold": "This is **bold** text.",
            "italic": "This is *italic* text.",
            "link": "See [my site](https://example.com).",
            "bullet list": "Points:\n- one\n- two",
            "heading": "## Why you",
            "blockquote": "> quoted",
            "inline code": "I wrote `render.py` last week.",
        }
        for kind, text in cases.items():
            with self.subTest(kind=kind):
                found = render.find_markdown(text)
                self.assertTrue(any(f.startswith(kind) for f in found), found)

    def test_plain_text_passes(self) -> None:
        text = "Prices rose 5 * 3 times. Under_scores and 3 - 2 = 1 are fine. Dates like 2026. too."
        text += "\n2024. Then I moved teams.\n100) is a count, not a list."
        self.assertEqual(render.find_markdown(text), [])

    def test_validate_rejects_markdown(self) -> None:
        with self.assertRaises(render.LetterError):
            render.validate_body(body_of() + "\n\n**bold**", 10)

    def test_heading_before_greeting_is_allowed(self) -> None:
        letter = render.parse_letter(letter_md(body_of()))
        self.assertEqual(render.find_markdown(letter.body), [])


class WordCountTest(unittest.TestCase):
    def test_short_body_is_rejected(self) -> None:
        with self.assertRaises(render.LetterError):
            render.validate_body("Too short.", render.DEFAULT_MIN_WORDS)

    def test_body_at_minimum_passes(self) -> None:
        body = " ".join(["word"] * 150)
        self.assertEqual(render.validate_body(body, 150), 150)

    def test_main_prints_count_and_warns_outside_range(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            md = Path(td) / "letter.md"
            md.write_text(letter_md(body_of(3)), encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            with mock.patch.object(render, "compile_pdf") as compile_pdf, \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = render.main([str(md)])
            self.assertEqual(code, 0)
            compile_pdf.assert_called_once()
            words = render.word_count(body_of(3))
            self.assertIn(f"Body: {words} words", out.getvalue())
            self.assertIn("outside 350 to 450", err.getvalue())

    def test_main_rejects_short_body(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            md = Path(td) / "letter.md"
            md.write_text(letter_md("Too short to send."), encoding="utf-8")
            err = io.StringIO()
            with mock.patch.object(render, "compile_pdf") as compile_pdf, contextlib.redirect_stderr(err):
                code = render.main([str(md)])
            self.assertEqual(code, 1)
            compile_pdf.assert_not_called()
            self.assertIn("under the minimum", err.getvalue())


class SignoffTest(unittest.TestCase):
    def test_cli_wins(self) -> None:
        self.assertEqual(render.resolve_signoff("Cheers,", {"signoff": "Thanks,"}, "Sign-off: Best,"), "Cheers,")

    def test_frontmatter_next(self) -> None:
        self.assertEqual(render.resolve_signoff(None, {"signoff": "Thanks,"}, "Sign-off: Best,"), "Thanks,")

    def test_voice_card_next(self) -> None:
        self.assertEqual(render.resolve_signoff(None, {}, "- Sign-off: `Kind regards,`"), "Kind regards,")

    def test_default(self) -> None:
        self.assertEqual(render.resolve_signoff(None, {}, ""), "Best regards,")

    def test_shipped_voice_card(self) -> None:
        voice = (SKILL_DIR / "VOICE.md").read_text(encoding="utf-8")
        self.assertEqual(render.voice_signoff(voice), "Best regards,")
        self.assertNotIn("Best Regards", voice)


class BuildTexTest(unittest.TestCase):
    """Bug 4: the template hardcoded the sign-off and repeated the greeting as the recipient."""

    def build(self, front: str = "", signoff: str = "Best regards,") -> str:
        letter = render.parse_letter(letter_md(body_of(), front=front))
        return render.build_tex(TEMPLATE, letter, "Role & Co", signoff, date(2026, 3, 7))

    def test_all_placeholders_filled(self) -> None:
        tex = self.build()
        self.assertNotRegex(tex, r"\{\{[A-Z]+\}\}")
        self.assertIn("7 March 2026", tex)
        self.assertIn(r"Re: Role \& Co", tex)
        self.assertIn("Best regards,\\\\[2pt]", tex)

    def test_recipient_empty_by_default(self) -> None:
        tex = self.build()
        self.assertEqual(tex.count("Hiring Manager"), 1)
        self.assertIn("Dear Hiring Manager,", tex)

    def test_recipient_same_as_greeting_is_dropped(self) -> None:
        tex = self.build(front="recipient: hiring manager\n")
        self.assertEqual(tex.lower().count("hiring manager"), 1)

    def test_distinct_recipient_is_printed(self) -> None:
        tex = self.build(front="recipient: Jane Rivera, Example Co\n")
        self.assertIn("Jane Rivera, Example Co\\\\\nRe:", tex)

    def test_signoff_is_escaped(self) -> None:
        tex = self.build(signoff=r"\input{x}")
        self.assertIn(r"\textbackslash{}input\{x\}\\[2pt]", tex)

    def test_value_cannot_inject_placeholder(self) -> None:
        letter = render.parse_letter(letter_md(body_of()))
        tex = render.build_tex(TEMPLATE, letter, "{{BODY}}", "Best,", date(2026, 3, 7))
        self.assertIn(r"Re: \{\{BODY\}\}", tex)


class MissingGlyphTest(unittest.TestCase):
    """Bug 1: tectonic exited 0 when a glyph dropped."""

    def test_detects_missing_character(self) -> None:
        stderr = "warning: x.tex:4: Missing character: There is no \ufffd (U+65E5) in font lm!"
        self.assertEqual(len(render.missing_glyphs("", stderr, "")), 1)

    def test_clean_output(self) -> None:
        self.assertEqual(render.missing_glyphs("note: Running TeX ...", "", ""), [])

    def test_compile_fails_on_missing_character(self) -> None:
        fake = subprocess.CompletedProcess([], 0, stdout="", stderr="Missing character: There is no x")
        with tempfile.TemporaryDirectory() as td, mock.patch.object(render.subprocess, "run", return_value=fake):
            out = Path(td) / "out.pdf"
            with self.assertRaises(render.LetterError):
                render.compile_pdf("tex", out)
            self.assertFalse(out.exists())


class EncodingTest(unittest.TestCase):
    def test_every_text_io_names_utf8(self) -> None:
        source = (SKILL_DIR / "render.py").read_text(encoding="utf-8")
        calls = re.findall(r"\.(?:read_text|write_text)\(([^)]*)\)", source)
        self.assertTrue(calls)
        for args in calls:
            self.assertIn('encoding="utf-8"', args)


def _have_tools() -> bool:
    return shutil.which("tectonic") is not None and shutil.which("pdftotext") is not None


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text)).strip()


@unittest.skipUnless(_have_tools(), "tectonic and pdftotext are not on PATH")
class LiveRenderTest(unittest.TestCase):
    """Compile real PDFs and read the text back."""

    def render_pdf(self, body: str, front: str = "target: Example Co Backend Engineer\n") -> tuple[int, str, str]:
        with tempfile.TemporaryDirectory() as td:
            md = Path(td) / "letter.md"
            md.write_text(letter_md(body, front=front), encoding="utf-8")
            pdf = Path(td) / "letter.pdf"
            err = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                code = render.main([str(md), str(pdf)])
            if code != 0:
                return code, "", err.getvalue()
            raw = subprocess.run(["pdftotext", "-enc", "UTF-8", str(pdf), "-"], capture_output=True, check=True).stdout
            return code, _normalize(raw.decode("utf-8")), err.getvalue()

    def test_glyphs_survive(self) -> None:
        body = body_of() + '\n\nThe café work used "plain quotes", “curly quotes”, a dash — here, R&D at 100% and $5.'
        code, text, err = self.render_pdf(body)
        self.assertEqual(code, 0, err)
        for expected in ("café", "“plain quotes”", "“curly quotes”", "—", "R&D at 100% and $5"):
            self.assertIn(_normalize(expected), text)
        self.assertNotIn("Missing character", err)
        self.assertIn("Best regards,", text)
        self.assertEqual(text.count("Hiring Manager"), 1)

    def test_backslash_and_braces_render(self) -> None:
        code, text, err = self.render_pdf(body_of() + "\n\nA path like C:\\temp and {braces} and a~b and 2^3.")
        self.assertEqual(code, 0, err)
        self.assertIn("C:\\temp and {braces} and a~b and 2^3", text)

    def test_missing_glyph_fails(self) -> None:
        code, _, err = self.render_pdf(body_of() + "\n\n日本")
        self.assertEqual(code, 1)
        self.assertIn("Missing character", err)

    def test_distinct_recipient_renders(self) -> None:
        code, text, err = self.render_pdf(body_of(), front="recipient: Jane Rivera\n")
        self.assertEqual(code, 0, err)
        self.assertIn("Jane Rivera Re:", text)


if __name__ == "__main__":
    unittest.main()

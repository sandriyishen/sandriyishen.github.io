"""Tests for sync_head.py. Run: python -m unittest discover -s scripts"""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import sync_head as sh

RESUME = """<!--
  # Not A Name — inside a comment
-->

# Jane *Doe*

Staff Engineer · Boston, MA

[GitHub](https://github.com/x) · [Email](mailto:x@example.com)

Summary paragraph.

- Chip one

## Experience

### Principal Engineer — Acme & Co
May 2024 – Present · Remote, USA

- Did things

### Staff Engineer | Old Corp
2020 – 2024 · Boston, MA

## Education

### B.S. — Some University
2010
"""

INDEX = """<head>
  <meta charset="utf-8">
  <!-- RESUME-HEAD:START -->
  <!-- RESUME-HEAD:END -->
  <link rel="stylesheet" href="css/style.css">
</head>"""


class ParseResumeTests(unittest.TestCase):
    def test_extracts_name_tagline_and_latest_job(self):
        p = sh.parse_resume(RESUME)
        self.assertEqual(p.name, "Jane Doe")
        self.assertEqual(p.tagline_role, "Staff Engineer")
        self.assertEqual(p.tagline_location, "Boston, MA")
        self.assertEqual(p.latest_title, "Principal Engineer")
        self.assertEqual(p.latest_location, "USA")  # leading "Remote," dropped

    def test_role_and_location_prefer_latest_job(self):
        p = sh.parse_resume(RESUME)
        self.assertEqual(p.role, "Principal Engineer")
        self.assertEqual(p.location, "USA")

    def test_remote_only_location_falls_back_to_tagline(self):
        p = sh.parse_resume(RESUME.replace("Present · Remote, USA", "Present · Remote"))
        self.assertEqual(p.latest_location, "")
        self.assertEqual(p.location, "Boston, MA")

    def test_drift_warnings_cover_role_and_location(self):
        warnings = sh.parse_resume(RESUME).drift_warnings()
        self.assertEqual(len(warnings), 2)
        self.assertIn("role 'Staff Engineer'", warnings[0])
        self.assertIn("location 'Boston, MA'", warnings[1])
        aligned = RESUME.replace("Staff Engineer · Boston, MA", "Principal Engineer · USA")
        self.assertEqual(sh.parse_resume(aligned).drift_warnings(), [])

    def test_only_the_main_experience_section_counts(self):
        p = sh.parse_resume("# Jane\n\n## Volunteer Experience\n\n### Mentor — Club\n2024 · Oslo\n\n"
                            "## Work Experience\n\n### Analyst — Co\n2021 · Paris\n")
        self.assertEqual(p.role, "Analyst")
        self.assertEqual(p.location, "Paris")

    def test_summary_paragraph_is_not_a_tagline(self):
        summary = "Hands-on engineer with many years of experience building things that " \
                  "are reliable enough for other people to use every day."
        p = sh.parse_resume(f"# Jane\n\n{summary}\n\nWriter · Rome\n")
        self.assertEqual(p.tagline_role, "")
        self.assertEqual(p.drift_warnings(), [])

    def test_falls_back_when_tagline_or_experience_missing(self):
        p = sh.parse_resume("# Jane\n\n[GitHub](https://x)\n\n## Experience\n\n"
                            "### Analyst — Co\n2021 · Paris, France\n")
        self.assertEqual(p.role, "Analyst")
        self.assertEqual(p.location, "Paris, France")

        p = sh.parse_resume("# Jane\n\nWriter · Rome\n\n## Projects\n\n### Thing\n")
        self.assertEqual(p.role, "Writer")
        self.assertEqual(p.location, "Rome")

    def test_section_text_is_not_mistaken_for_tagline(self):
        p = sh.parse_resume("# Jane\n\n## Experience\n\nIntro text · here\n\n"
                            "### Analyst — Co\n2021 · Paris\n")
        self.assertEqual(p.tagline_role, "")
        self.assertEqual(p.location, "Paris")

    def test_missing_name_raises(self):
        with self.assertRaises(ValueError):
            sh.parse_resume("Just text\n")


class SyncTests(unittest.TestCase):
    def test_writes_escaped_block_and_is_idempotent(self):
        p = sh.parse_resume(RESUME.replace("Principal Engineer", "R&D \"Lead\""))
        out = sh.sync(INDEX, p)
        self.assertIn('<title>Jane Doe · R&amp;D "Lead"</title>', out)
        self.assertIn('content="Portfolio and resume of Jane Doe, R&amp;D &quot;Lead&quot; '
                      'in USA."', out)
        self.assertIn('<link rel="stylesheet"', out)  # surrounding markup kept
        self.assertEqual(sh.sync(out, p), out)

    def test_missing_markers_raise(self):
        with self.assertRaises(ValueError):
            sh.sync("<head></head>", sh.parse_resume(RESUME))


class MainExitCodeTests(unittest.TestCase):
    def run_main(self, index_text, *args):
        with tempfile.TemporaryDirectory() as tmp:
            resume, index = Path(tmp, "resume.md"), Path(tmp, "index.html")
            resume.write_text(RESUME, encoding="utf-8")
            index.write_text(index_text, encoding="utf-8")
            with mock.patch.object(sh, "RESUME", resume), mock.patch.object(sh, "INDEX", index), \
                    contextlib.redirect_stdout(io.StringIO()):
                rc = sh.main(list(args))
            return rc, index.read_text(encoding="utf-8")

    def test_check_returns_distinct_code_when_out_of_date(self):
        rc, text = self.run_main(INDEX, "--check")
        self.assertEqual(rc, sh.EXIT_OUT_OF_DATE)
        self.assertEqual(text, INDEX)  # --check never writes

    def test_write_then_check_passes(self):
        rc, text = self.run_main(INDEX)
        self.assertEqual(rc, 0)
        self.assertEqual(self.run_main(text, "--check")[0], 0)

    def test_broken_markers_raise_instead_of_reporting_out_of_date(self):
        with self.assertRaises(ValueError):
            self.run_main("<head></head>", "--check")


if __name__ == "__main__":
    unittest.main()

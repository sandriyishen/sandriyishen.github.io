"""Tests for sync_head.py. Run: python -m unittest discover -s scripts"""

import unittest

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
        self.assertEqual(p.latest_location, "Remote, USA")

    def test_role_prefers_latest_job_and_location_prefers_tagline(self):
        p = sh.parse_resume(RESUME)
        self.assertEqual(p.role, "Principal Engineer")
        self.assertEqual(p.location, "Boston, MA")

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
                      'in Boston, MA."', out)
        self.assertIn('<link rel="stylesheet"', out)  # surrounding markup kept
        self.assertEqual(sh.sync(out, p), out)

    def test_missing_markers_raise(self):
        with self.assertRaises(ValueError):
            sh.sync("<head></head>", sh.parse_resume(RESUME))


if __name__ == "__main__":
    unittest.main()

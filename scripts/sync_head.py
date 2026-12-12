"""Regenerate the <head> metadata in index.html from resume.md.

Search engines and link previews (LinkedIn, Slack, iMessage, ...) read the
static HTML and never run js/site.js, so the page title and description must
be written into index.html itself. This script keeps them in step with the
resume:

- name      -> the `# Name` heading
- role      -> the title of the most recent entry under `## Experience`
               (falls back to the role part of the tagline)
- location  -> the location part of the tagline (`Role · City, State`)
               (falls back to the location in the latest entry's meta line)

Only the block between the RESUME-HEAD markers in index.html is rewritten.

Usage:
    python scripts/sync_head.py          # rewrite index.html if out of date
    python scripts/sync_head.py --check  # exit 1 if index.html is out of date

Standard library only; runs on Python 3.9+.
"""

from __future__ import annotations

import argparse
import html
import re
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESUME = ROOT / "resume.md"
INDEX = ROOT / "index.html"
SITE_URL = "https://sandriyishen.github.io/"
IMAGE_PATH = "images/me.jpg"

START = "<!-- RESUME-HEAD:START"
END = "<!-- RESUME-HEAD:END -->"
BLOCK_RE = re.compile(
    r"(?P<indent>[ \t]*)" + re.escape(START) + r".*?" + re.escape(END), re.S
)

# Same separators js/site.js uses to split "### Title — Organization".
TITLE_ORG_SEP = re.compile(r"\s+—\s+|\s+\|\s+")
LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")


@dataclass
class Profile:
    name: str
    tagline_role: str
    tagline_location: str
    latest_title: str
    latest_location: str

    @property
    def role(self) -> str:
        return self.latest_title or self.tagline_role

    @property
    def location(self) -> str:
        return self.tagline_location or self.latest_location


def plain(text: str) -> str:
    """Strip inline markdown (links, emphasis, code) to plain text."""
    return re.sub(r"[*_`]", "", LINK_RE.sub(r"\1", text)).strip()


def is_link_line(line: str) -> bool:
    if not LINK_RE.search(line):
        return False
    return re.sub(r"[·•|,/\s]", "", LINK_RE.sub("", line)) == ""


def split_dot(text: str) -> list[str]:
    return [part.strip() for part in text.split("·") if part.strip()]


def parse_resume(md: str) -> Profile:
    lines = [ln.strip() for ln in re.sub(r"<!--.*?-->", "", md, flags=re.S).splitlines()]

    name = tagline = latest_heading = latest_meta = ""
    in_intro = True  # before the first '##', like the hero in js/site.js
    in_experience = False
    awaiting_meta = False

    for line in lines:
        if not line:
            continue
        if line.startswith("### "):
            if in_experience and not latest_heading:
                latest_heading = line[4:].strip()
                awaiting_meta = True
            continue
        if line.startswith("## "):
            in_intro = False
            in_experience = "experience" in line[3:].lower()
            awaiting_meta = False
            continue
        if line.startswith("# "):
            name = name or line[2:].strip()
            continue
        if line.startswith(("- ", "* ")):
            awaiting_meta = False
            continue
        # Plain text line.
        if in_intro and name and not tagline and not is_link_line(line):
            tagline = line
        if awaiting_meta:
            latest_meta = line
            awaiting_meta = False

    if not name:
        raise ValueError("resume.md has no '# Name' heading")

    tagline_parts = split_dot(plain(tagline))
    latest_title = plain(TITLE_ORG_SEP.split(latest_heading)[0]) if latest_heading else ""
    meta_parts = split_dot(plain(latest_meta))

    return Profile(
        name=plain(name),
        tagline_role=tagline_parts[0] if tagline_parts else "",
        tagline_location=tagline_parts[-1] if len(tagline_parts) > 1 else "",
        latest_title=latest_title,
        latest_location=meta_parts[-1] if len(meta_parts) > 1 else "",
    )


def render_head(p: Profile, indent: str = "  ") -> str:
    title = p.name + (f" · {p.role}" if p.role else "")
    desc = f"Portfolio and resume of {p.name}"
    if p.role:
        desc += f", {p.role}"
    if p.location:
        desc += f" in {p.location}"
    desc += "."

    def attr(s: str) -> str:
        return html.escape(s, quote=True)

    lines = [
        f"{START} generated from resume.md by scripts/sync_head.py; do not edit by hand -->",
        f"<title>{html.escape(title, quote=False)}</title>",
        f'<meta name="description" content="{attr(desc)}">',
        '<meta property="og:type" content="profile">',
        f'<meta property="og:title" content="{attr(title)}">',
        f'<meta property="og:description" content="{attr(desc)}">',
        f'<meta property="og:url" content="{SITE_URL}">',
        f'<meta property="og:image" content="{SITE_URL}{IMAGE_PATH}">',
        '<meta name="twitter:card" content="summary">',
        END,
    ]
    return "\n".join(indent + ln for ln in lines)


def sync(index_html: str, profile: Profile) -> str:
    match = BLOCK_RE.search(index_html)
    if not match:
        raise ValueError("index.html is missing the RESUME-HEAD marker block")
    block = render_head(profile, match.group("indent"))
    return index_html[: match.start()] + block + index_html[match.end():]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if index.html is out of date")
    args = parser.parse_args(argv)

    profile = parse_resume(RESUME.read_text(encoding="utf-8"))
    if profile.tagline_role and profile.latest_title and profile.tagline_role != profile.latest_title:
        print(
            f"::warning file=resume.md::Tagline role '{profile.tagline_role}' differs from the "
            f"latest Experience title '{profile.latest_title}'; the page title uses the latter."
        )

    current = INDEX.read_text(encoding="utf-8")
    updated = sync(current, profile)
    if updated == current:
        print("index.html head is up to date.")
        return 0
    if args.check:
        print("index.html head is out of date; run: python scripts/sync_head.py")
        return 1
    INDEX.write_text(updated, encoding="utf-8", newline="\n")
    print("index.html head updated.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

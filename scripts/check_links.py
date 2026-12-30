#!/usr/bin/env python3
"""Check the links in this repository's Markdown files.

By default this checks relative links and heading anchors, which needs no network:

    python3 scripts/check_links.py

Add --external to check http(s) links as well:

    python3 scripts/check_links.py --external
"""

from __future__ import annotations

import argparse
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import unquote, urldefrag

ROOT = Path(__file__).resolve().parent.parent
# "public" holds the copies that website/scripts/sync-assets.mjs generates.
SKIP_DIRS = {".git", ".venv", "node_modules", "public"}
# Example addresses, and pages that need a sign-in or refuse automated requests.
SKIP_EXTERNAL = (
    "https://github.com/<",
    "https://github.com/dileepadev/deploying-agentic-ai-apps-workshop/fork",
)

FENCE = re.compile(r"^\s*(```+|~~~+)")
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
INLINE_CODE = re.compile(r"`[^`\n]*`")
LINK = re.compile(
    r"\[(?:[^\[\]]|\[[^\]]*\])*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)"
)
REFERENCE = re.compile(r"^\s*\[[^\]]+\]:\s*<?(\S+?)>?\s*$", re.MULTILINE)
HEADING = re.compile(r"^#{1,6}\s+(.*?)\s*#*\s*$")


def without_code(text: str) -> str:
    """Blank out fenced code blocks and comments, keeping line numbers the same."""
    text = COMMENT.sub(lambda m: "\n" * m.group().count("\n"), text)
    lines, fence = [], None
    for line in text.splitlines():
        match = FENCE.match(line)
        if fence is None and match:
            fence = match.group(1)
            lines.append("")
        elif fence is not None:
            if match and match.group(1).startswith(fence):
                fence = None
            lines.append("")
        else:
            lines.append(line)
    return "\n".join(lines)


def anchors(path: Path) -> set[str]:
    """Return the heading anchors GitHub generates for a Markdown file."""
    found: set[str] = set()
    counts: dict[str, int] = {}
    for line in without_code(path.read_text(encoding="utf-8")).splitlines():
        match = HEADING.match(line)
        if not match:
            continue
        title = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", match.group(1))
        slug = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
        seen = counts.get(slug, 0)
        counts[slug] = seen + 1
        found.add(f"{slug}-{seen}" if seen else slug)
    return found


def markdown_files() -> list[Path]:
    return sorted(
        path
        for path in ROOT.rglob("*.md")
        if not SKIP_DIRS & set(path.relative_to(ROOT).parts)
    )


def links(path: Path) -> list[tuple[int, str]]:
    text = without_code(path.read_text(encoding="utf-8"))
    text = INLINE_CODE.sub(lambda m: " " * len(m.group()), text)
    matches = [*LINK.finditer(text), *REFERENCE.finditer(text)]
    return [(text.count("\n", 0, m.start(1)) + 1, m.group(1)) for m in matches]


def check_relative(source: Path, target: str) -> str | None:
    raw_path, fragment = urldefrag(target)
    path = (source.parent / unquote(raw_path)).resolve() if raw_path else source
    if not path.is_relative_to(ROOT):
        return "points outside the repository"
    if not path.exists():
        return "file not found"
    if fragment and path.suffix == ".md" and unquote(fragment) not in anchors(path):
        return "heading not found"
    return None


def check_external(url: str) -> str | None:
    """Return a problem, or None if the page answers. Retries a slow or busy site."""
    problem = ""
    for attempt in range(3):
        request = urllib.request.Request(
            urldefrag(url)[0], headers={"User-Agent": "Mozilla/5.0 (link check)"}
        )
        try:
            with urllib.request.urlopen(request, timeout=20):
                return None
        except urllib.error.HTTPError as error:
            problem = f"HTTP {error.code}"
            if error.code in (404, 410):
                return problem
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            problem = str(getattr(error, "reason", error)) or type(error).__name__
        time.sleep(2 * (attempt + 1))
    return problem


def main() -> int:
    parser = argparse.ArgumentParser(description="Check links in Markdown files.")
    parser.add_argument(
        "--external", action="store_true", help="also check http(s) links"
    )
    args = parser.parse_args()

    problems: list[str] = []
    external: dict[str, list[str]] = {}
    files = markdown_files()
    checked = 0
    for path in files:
        for line, target in links(path):
            where = f"{path.relative_to(ROOT)}:{line}"
            if target.startswith(("http://", "https://")):
                if not target.startswith(SKIP_EXTERNAL):
                    external.setdefault(target, []).append(where)
                continue
            if re.match(r"[a-z][a-z0-9+.-]*:", target):
                continue  # mailto: and similar
            checked += 1
            if problem := check_relative(path, target):
                problems.append(f"{where}: {target} ({problem})")

    if args.external:
        with ThreadPoolExecutor(max_workers=8) as pool:
            for (url, places), problem in zip(
                external.items(), pool.map(check_external, external), strict=True
            ):
                if problem:
                    problems.append(f"{', '.join(places)}: {url} ({problem})")

    for problem in problems:
        print(problem)
    summary = f"{len(files)} files, {checked} relative links"
    if args.external:
        summary += f", {len(external)} external links"
    print(f"{summary}, {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

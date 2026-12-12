"""No dead links: the repository's Markdown and the built site.

    python3 scripts/check_links.py                  # links between the repository's files (Markdown)
    python3 scripts/check_links.py --site site      # also every link to the published site, and inside it

A relative link in a Markdown file must name a file or folder of the repository; a link to the published site
(build_site.SITE_URL) must name a page or file the built site holds; and every relative href and src in the built
site's pages must too. Links to other hosts are not fetched. Standard library only. Exit status 1 on a dead link.
"""

import argparse
import html
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_site import SITE_URL  # noqa: E402

MD_LINK = re.compile(r"\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
ATTR = re.compile(r"""(?:href|src)\s*=\s*["']([^"']+)["']""")
SKIP = ("http:", "https:", "mailto:", "data:", "javascript:", "#", "tel:")
# packaged copies whose relative links resolve where they are installed, not in the repository: the Hermes plugin's
# examples (their README without the pictures) and the skill as the Hermes host and submission install it
PACKAGED = ("hermes/construct/examples/", "hosts/hermes/construct/skills/", "scripts/hermes_submission/")


def _target(base, link):
    path = unquote(urlsplit(link).path)
    if not path:
        return None
    return (base / path).resolve() if not path.startswith("/") else (ROOT / path.lstrip("/")).resolve()


def _in_site(site, path):
    p = site / unquote(path)
    return p.is_file() or (p / "index.html").is_file()


def check_repo(site=None):
    dead = []
    files = subprocess.run(["git", "ls-files", "*.md"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    for rel in files:
        f = ROOT / rel
        if not f.is_file() or rel.startswith(PACKAGED):
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        text = re.sub(r"```.*?```", "", text, flags=re.S)   # code blocks hold examples, not links
        for link in MD_LINK.findall(text) + ATTR.findall(text):
            link = html.unescape(link)
            if link.startswith(SITE_URL):
                if site is not None and not _in_site(site, urlsplit(link[len(SITE_URL):]).path):
                    dead.append((rel, link))
            elif not link.startswith(SKIP) and ("/" in link or "." in link):   # (a bare word is not a path)
                t = _target(f.parent, link)
                if t is not None and not t.exists():
                    dead.append((rel, link))
    return dead


def check_site(site):
    dead = []
    for page in sorted(site.rglob("*.html")):
        text = page.read_text(encoding="utf-8", errors="replace")
        if len(text) > 2_000_000:   # a live construct's page: its code, not links
            continue
        for link in ATTR.findall(text):
            link = html.unescape(link)
            if link.startswith(SITE_URL):
                link_ok = _in_site(site, urlsplit(link[len(SITE_URL):]).path)
            elif link.startswith(SKIP) or "%" in link and "%s" in link:
                continue
            else:
                path = unquote(urlsplit(link).path)
                if not path:
                    continue
                t = (page.parent / path).resolve()
                link_ok = t.is_file() or (t / "index.html").is_file()
            if not link_ok:
                dead.append((str(page.relative_to(site)), link))
    return dead


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--site", help="the built site (scripts/build_site.py --out): check links to it and inside it")
    args = ap.parse_args(argv)
    site = Path(args.site).resolve() if args.site else None
    dead = check_repo(site) + (check_site(site) if site else [])
    for where, link in dead:
        print("%s: %s" % (where, link))
    print("%d dead link%s" % (len(dead), "" if len(dead) == 1 else "s"))
    return 1 if dead else 0


if __name__ == "__main__":
    sys.exit(main())

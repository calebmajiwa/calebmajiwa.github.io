"""Refresh the Writing list on index.html from Medium and Substack RSS feeds.

Runs daily from .github/workflows/update-writing.yml. Uses only Python's
standard library. If every feed fails, the page is left unchanged.
"""
import html
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

FEEDS = [
    ("Medium", "https://medium.com/feed/@calebmajiwa"),
    ("Substack", "https://calebmajiwa.substack.com/feed"),
]
MAX_ITEMS = 20
# When the same article is on several platforms, show it once, from the first
# platform in this list.
PREFERRED = ["Substack", "Medium"]
PAGE = "index.html"
START, END = "<!-- WRITING:START -->", "<!-- WRITING:END -->"


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (site-updater)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def items(source, url):
    root = ET.fromstring(fetch(url))
    out = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip().split("?")[0]
        date = it.findtext("pubDate")
        if not title or not link:
            continue
        try:
            when = parsedate_to_datetime(date) if date else None
        except Exception:
            when = None
        out.append({"title": title, "link": link, "source": source, "when": when})
    return out


def norm(title):
    return re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()


def dedupe(posts):
    best = {}
    for p in posts:
        key = norm(p["title"])
        cur = best.get(key)
        if cur is None:
            best[key] = p
            continue
        rank = lambda x: PREFERRED.index(x["source"]) if x["source"] in PREFERRED else len(PREFERRED)
        keep = p if rank(p) < rank(cur) else cur
        other = cur if keep is p else p
        if keep["when"] is None:
            keep["when"] = other["when"]
        best[key] = keep
    return list(best.values())


def main():
    posts, ok = [], 0
    for source, url in FEEDS:
        try:
            got = items(source, url)
            posts += got
            ok += 1
            print(f"{source}: {len(got)} posts")
        except Exception as e:
            print(f"{source}: feed failed ({e})", file=sys.stderr)
    if ok == 0:
        print("No feed could be read; leaving the page unchanged.")
        return

    page = open(PAGE, encoding="utf-8").read()
    s, e = page.index(START) + len(START), page.index(END)
    existing = page[s:e]

    # Keep any hand-added links that the feeds don't return.
    seen = {p["link"] for p in posts}
    for m in re.finditer(r'<li><a href="([^"]+)">(.*?)</a> \(([^)]+)\)</li>', existing):
        link = html.unescape(m.group(1)).split("?")[0]
        if link not in seen:
            posts.append({"title": html.unescape(m.group(2)), "link": link,
                          "source": m.group(3), "when": None})
            seen.add(link)

    posts = dedupe(posts)
    posts.sort(key=lambda p: p["when"].timestamp() if p["when"] else 0, reverse=True)
    lines = [
        f'      <li><a href="{html.escape(p["link"], quote=True)}">{html.escape(p["title"])}</a> ({html.escape(p["source"])})</li>'
        for p in posts[:MAX_ITEMS]
    ]
    new_page = page[:s] + "\n" + "\n".join(lines) + "\n" + page[e:]
    if new_page != page:
        open(PAGE, "w", encoding="utf-8").write(new_page)
        print("Writing list updated.")
    else:
        print("No new posts.")


if __name__ == "__main__":
    main()

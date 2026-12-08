"""The landing page (index.html), rendered from the bytes of the feed.xml a publish writes.

Page and feed cannot disagree: the page reads nothing but that XML. One self-contained file: inline CSS, no
JavaScript, no external requests; every text and URL value is escaped."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import timezone
from email.utils import parsedate_to_datetime
from html import escape
from urllib.parse import quote

from .feed import ATOM, ITUNES

INDEX_FILE = "index.html"

CSS = """\
:root{color-scheme:light dark;--bg:#fff;--fg:#1c1c1e;--mute:#6b6b70;--line:#e2e2e6;--link:#0b5fd6}
@media(prefers-color-scheme:dark){:root{--bg:#141416;--fg:#ececf0;--mute:#9a9aa3;--line:#2c2c31;--link:#7cb0ff}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:42rem;margin:0 auto;padding:1.5rem 1rem 3rem}
a{color:var(--link)}
header{display:flex;gap:1rem;align-items:flex-start;flex-wrap:wrap}
header img{width:9rem;height:9rem;border-radius:.75rem;object-fit:cover;max-width:40%}
header div{flex:1;min-width:12rem}
h1{margin:0 0 .25rem;font-size:1.6rem;line-height:1.2}
h2{font-size:1.1rem;margin:2rem 0 .5rem}
.by,.meta{color:var(--mute);margin:.25rem 0}
.subscribe a.btn{display:inline-block;margin:.25rem .5rem .25rem 0;padding:.5rem .9rem;border:1px solid var(--line);\
border-radius:.5rem;text-decoration:none}
.feed{word-break:break-all}
article{border-top:1px solid var(--line);padding:1rem 0}
article h3{margin:0;font-size:1.05rem}
article p{margin:.5rem 0;white-space:pre-line}
audio{width:100%;margin-top:.25rem}
"""


def _url_without_scheme(url: str) -> str:
    return url.split("://", 1)[1] if "://" in url else url


def _date(text: str | None) -> str:
    try:
        return parsedate_to_datetime(text or "").astimezone(timezone.utc).strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return ""


def render(feed_xml: bytes) -> bytes:
    """index.html for the given feed.xml bytes; episodes in feed order (newest first)."""
    ch = ET.fromstring(feed_xml).find("channel")
    assert ch is not None
    e = escape  # quote=True: safe in text and in attribute values
    title = ch.findtext("title") or ""
    lang = ch.findtext("language") or "en"
    desc = ch.findtext("description") or ""
    author = ch.findtext(f"{{{ITUNES}}}author") or ""
    cover = (ch.find(f"{{{ITUNES}}}image") if ch.find(f"{{{ITUNES}}}image") is not None else ET.Element("x")).get("href")
    self_link = ch.find(f"{{{ATOM}}}link")
    feed_url = self_link.get("href", "") if self_link is not None else ""
    bare = _url_without_scheme(feed_url)

    out = ["<!DOCTYPE html>", f'<html lang="{e(lang)}">', "<head>", '<meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width, initial-scale=1">',
           '<meta name="robots" content="noindex">', f"<title>{e(title)}</title>", f"<style>\n{CSS}</style>",
           "</head>", "<body>", "<main>", "<header>"]
    if cover:
        out.append(f'<img src="{e(cover)}" alt="">')
    out.append("<div>")
    out.append(f"<h1>{e(title)}</h1>")
    if author:
        out.append(f'<p class="by">{e(author)}</p>')
    out += [f"<p>{e(desc)}</p>", "</div>", "</header>", '<section class="subscribe">', "<h2>Subscribe</h2>",
            f'<p class="feed">Feed: <a href="{e(feed_url)}">{e(feed_url)}</a></p>', "<p>",
            f'<a class="btn" href="{e("pktc://subscribe/" + bare)}">Pocket Casts</a>',
            f'<a class="btn" href="{e("podcast://" + bare)}">Apple Podcasts</a>',
            f'<a class="btn" href="{e("overcast://x-callback-url/add?url=" + quote(feed_url, safe=""))}">Overcast</a>',
            "</p>", "</section>", '<section class="episodes">', "<h2>Episodes</h2>"]
    for item in ch.findall("item"):
        enc = item.find("enclosure")
        meta = " · ".join(p for p in (_date(item.findtext("pubDate")), item.findtext(f"{{{ITUNES}}}duration")) if p)
        out += ["<article>", f"<h3>{e(item.findtext('title') or '')}</h3>"]
        if meta:
            out.append(f'<p class="meta">{e(meta)}</p>')
        out.append(f"<p>{e(item.findtext('description') or '')}</p>")
        if enc is not None and enc.get("url"):
            out.append(f'<audio controls preload="none" src="{e(enc.get("url"))}"></audio>')
        out.append("</article>")
    out += ["</section>", "</main>", "</body>", "</html>", ""]
    return "\n".join(out).encode()

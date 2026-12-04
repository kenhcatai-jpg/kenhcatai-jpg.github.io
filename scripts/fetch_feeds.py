#!/usr/bin/env python3
"""
Legal RSS News Aggregator for US-Style News Briefing Site.
Fetches ONLY public RSS metadata (headline, short excerpt <= 180 chars,
publication date, and direct attribution link back to the original publisher).
Never scrapes full article bodies.
"""
import json
import html
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"

FEEDS = [
    {"category": "US & World", "source": "NPR News", "url": "https://feeds.npr.org/1001/rss.xml"},
    {"category": "US & World", "source": "BBC World", "url": "https://feeds.bbci.co.uk/news/world/rss.xml"},
    {"category": "Tech & AI", "source": "TechCrunch", "url": "https://techcrunch.com/feed/"},
    {"category": "Tech & AI", "source": "The Verge", "url": "https://www.theverge.com/rss/index.xml"},
    {"category": "Business", "source": "BBC Business", "url": "https://feeds.bbci.co.uk/news/business/rss.xml"},
    {"category": "Science", "source": "NPR Science", "url": "https://feeds.npr.org/1007/rss.xml"},
]

def clean_text(raw: str, max_len: int = 180) -> str:
    if not raw:
        return ""
    text = html.unescape(re.sub(r"<[^>]+>", " ", raw))
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > max_len:
        text = text[: max_len - 1].rsplit(" ", 1)[0] + "…"
    return text

def parse_date(raw: str) -> str:
    if not raw:
        return datetime.now(timezone.utc).isoformat()
    try:
        return parsedate_to_datetime(raw).astimezone(timezone.utc).isoformat()
    except Exception:
        try:
            return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(timezone.utc).isoformat()
        except Exception:
            return datetime.now(timezone.utc).isoformat()

def fetch_feed(feed: dict) -> list[dict]:
    req = urllib.request.Request(feed["url"], headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=15) as resp:
        xml_bytes = resp.read()
    root = ET.fromstring(xml_bytes)
    items = []

    # RSS 2.0
    for item in root.findall(".//item")[:10]:
        title = clean_text(item.findtext("title") or "", 140)
        link = (item.findtext("link") or "").strip()
        desc = clean_text(item.findtext("description") or "", 180)
        pub = parse_date(item.findtext("pubDate") or "")
        if title and link.startswith("http"):
            items.append({
                "title": title,
                "url": link,
                "summary": desc,
                "source": feed["source"],
                "category": feed["category"],
                "published_at": pub,
            })

    # Atom fallback
    if not items:
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        for entry in root.findall(".//atom:entry", ns)[:10]:
            title = clean_text(entry.findtext("atom:title", "", ns), 140)
            link_el = entry.find("atom:link[@rel='alternate']", ns) or entry.find("atom:link", ns)
            link = (link_el.attrib.get("href", "") if link_el is not None else "").strip()
            desc = clean_text(entry.findtext("atom:summary", "", ns) or entry.findtext("atom:content", "", ns), 180)
            pub = parse_date(entry.findtext("atom:published", "", ns) or entry.findtext("atom:updated", "", ns))
            if title and link.startswith("http"):
                items.append({
                    "title": title,
                    "url": link,
                    "summary": desc,
                    "source": feed["source"],
                    "category": feed["category"],
                    "published_at": pub,
                })
    return items

def main():
    all_items = []
    seen_urls = set()
    for feed in FEEDS:
        try:
            fetched = fetch_feed(feed)
            print(f"[OK] {feed['source']}: {len(fetched)} items")
            for it in fetched:
                if it["url"] not in seen_urls:
                    seen_urls.add(it["url"])
                    all_items.append(it)
        except Exception as e:
            print(f"[WARN] {feed['source']} failed: {e}")

    all_items.sort(key=lambda x: x["published_at"], reverse=True)
    out = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "total": len(all_items),
        "articles": all_items[:48],
    }
    out_path = Path("data/news.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(out['articles'])} articles to {out_path}")

if __name__ == "__main__":
    main()

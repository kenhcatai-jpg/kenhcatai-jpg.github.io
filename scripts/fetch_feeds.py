#!/usr/bin/env python3
"""
Legal RSS News Aggregator for The Meridian Wire.
Pulls ONLY public RSS metadata (headline, short excerpt <= 180 chars,
publication date, source name, and direct link to original publisher).
"""
import json, html, re, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"

FEEDS = [
    {"category": "U.S. & Politics", "source": "NPR National", "url": "https://feeds.npr.org/1003/rss.xml"},
    {"category": "U.S. & Politics", "source": "NPR Politics", "url": "https://feeds.npr.org/1014/rss.xml"},
    {"category": "World & Security", "source": "BBC World", "url": "https://feeds.bbci.co.uk/news/world/rss.xml"},
    {"category": "World & Security", "source": "NPR World", "url": "https://feeds.npr.org/1004/rss.xml"},
    {"category": "Economy", "source": "BBC Business", "url": "https://feeds.bbci.co.uk/news/business/rss.xml"},
    {"category": "Economy", "source": "NPR Economy", "url": "https://feeds.npr.org/1006/rss.xml"},
    {"category": "Tech & AI", "source": "TechCrunch", "url": "https://techcrunch.com/feed/"},
    {"category": "Tech & AI", "source": "The Verge", "url": "https://www.theverge.com/rss/index.xml"},
    {"category": "Science & Weather", "source": "NPR Science", "url": "https://feeds.npr.org/1007/rss.xml"},
    {"category": "Science & Weather", "source": "BBC Science", "url": "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml"},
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
    for item in root.findall(".//item")[:8]:
        title = clean_text(item.findtext("title") or "", 140)
        link = (item.findtext("link") or "").strip()
        desc = clean_text(item.findtext("description") or "", 180)
        pub = parse_date(item.findtext("pubDate") or "")
        if title and link.startswith("http"):
            items.append({
                "title": title, "url": link, "summary": desc,
                "source": feed["source"], "category": feed["category"], "published_at": pub,
            })
    if not items:
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        for entry in root.findall(".//atom:entry", ns)[:8]:
            title = clean_text(entry.findtext("atom:title", "", ns), 140)
            link_el = entry.find("atom:link[@rel='alternate']", ns) or entry.find("atom:link", ns)
            link = (link_el.attrib.get("href", "") if link_el is not None else "").strip()
            desc = clean_text(entry.findtext("atom:summary", "", ns) or entry.findtext("atom:content", "", ns), 180)
            pub = parse_date(entry.findtext("atom:published", "", ns) or entry.findtext("atom:updated", "", ns))
            if title and link.startswith("http"):
                items.append({
                    "title": title, "url": link, "summary": desc,
                    "source": feed["source"], "category": feed["category"], "published_at": pub,
                })
    return items

def main():
    all_items, seen = [], set()
    for feed in FEEDS:
        try:
            fetched = fetch_feed(feed)
            print(f"[OK] {feed['source']}: {len(fetched)}")
            for it in fetched:
                if it["url"] not in seen:
                    seen.add(it["url"])
                    all_items.append(it)
        except Exception as e:
            print(f"[WARN] {feed['source']}: {e}")
    all_items.sort(key=lambda x: x["published_at"], reverse=True)
    out = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "total": len(all_items),
        "articles": all_items[:72],
    }
    p = Path("data/news.json")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {len(out['articles'])} articles.")

if __name__ == "__main__":
    main()

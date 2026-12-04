#!/usr/bin/env python3
"""
Legal RSS News Aggregator with Official Publisher Thumbnails.
Extracts ONLY public RSS metadata (headline, short excerpt <= 165 chars,
official RSS media thumbnail, date, source, and direct link to original publisher).
"""
import json, html, re, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"

FEEDS = [
    {"category": "U.S. & Politics", "source": "The New York Times", "url": "https://rss.nytimes.com/services/xml/rss/nyt/HomePage.xml"},
    {"category": "U.S. & Politics", "source": "CBS News", "url": "https://www.cbsnews.com/latest/rss/main"},
    {"category": "U.S. & Politics", "source": "NPR National", "url": "https://feeds.npr.org/1003/rss.xml"},
    {"category": "World & Security", "source": "The Guardian", "url": "https://www.theguardian.com/world/rss"},
    {"category": "World & Security", "source": "BBC World", "url": "https://feeds.bbci.co.uk/news/world/rss.xml"},
    {"category": "Economy", "source": "BBC Business", "url": "https://feeds.bbci.co.uk/news/business/rss.xml"},
    {"category": "Economy", "source": "NYT Business", "url": "https://rss.nytimes.com/services/xml/rss/nyt/Business.xml"},
    {"category": "Tech & AI", "source": "The Verge", "url": "https://www.theverge.com/rss/index.xml"},
    {"category": "Tech & AI", "source": "NYT Technology", "url": "https://rss.nytimes.com/services/xml/rss/nyt/Technology.xml"},
    {"category": "Science & Weather", "source": "BBC Science", "url": "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml"},
    {"category": "Science & Weather", "source": "NPR Science", "url": "https://feeds.npr.org/1007/rss.xml"},
]

def clean_text(raw: str, max_len: int = 165) -> str:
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

def upgrade_image_url(url: str) -> str:
    if not url:
        return ""
    url = html.unescape(url.strip())
    url = url.replace("/ace/standard/240/", "/ace/standard/800/")
    return url

def extract_image(el) -> str:
    best = ""
    best_w = 0
    for child in el.iter():
        tag = child.tag.lower()
        if tag.endswith("content") or tag.endswith("thumbnail") or tag.endswith("enclosure"):
            u = child.attrib.get("url") or child.attrib.get("href") or ""
            if u.startswith("http"):
                w = int(child.attrib.get("width", "0") or 0) if str(child.attrib.get("width", "")).isdigit() else 0
                if not best or w > best_w:
                    best = u
                    best_w = w
    if not best:
        raw = ET.tostring(el, encoding="unicode")
        m = re.search(r'https?://[^\s"\'<>]+?\.(?:jpg|jpeg|png|webp)(?:\?[^\s"\'<>]*)?', raw, re.I)
        if m:
            best = m.group(0)
    return upgrade_image_url(best)

def fetch_feed(feed: dict) -> list[dict]:
    req = urllib.request.Request(feed["url"], headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=15) as resp:
        xml_bytes = resp.read()
    root = ET.fromstring(xml_bytes)
    items = []
    for item in root.findall(".//item")[:10]:
        title = clean_text(item.findtext("title") or "", 140)
        link = (item.findtext("link") or "").strip()
        desc = clean_text(item.findtext("description") or "", 165)
        pub = parse_date(item.findtext("pubDate") or "")
        img = extract_image(item)
        if title and link.startswith("http"):
            items.append({
                "title": title, "url": link, "summary": desc, "image": img,
                "source": feed["source"], "category": feed["category"], "published_at": pub,
            })
    if not items:
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        for entry in root.findall(".//atom:entry", ns)[:10]:
            title = clean_text(entry.findtext("atom:title", "", ns), 140)
            link_el = entry.find("atom:link[@rel='alternate']", ns) or entry.find("atom:link", ns)
            link = (link_el.attrib.get("href", "") if link_el is not None else "").strip()
            desc = clean_text(entry.findtext("atom:summary", "", ns) or entry.findtext("atom:content", "", ns), 165)
            pub = parse_date(entry.findtext("atom:published", "", ns) or entry.findtext("atom:updated", "", ns))
            img = extract_image(entry)
            if title and link.startswith("http"):
                items.append({
                    "title": title, "url": link, "summary": desc, "image": img,
                    "source": feed["source"], "category": feed["category"], "published_at": pub,
                })
    return items

def main():
    all_items, seen = [], set()
    for feed in FEEDS:
        try:
            fetched = fetch_feed(feed)
            with_img = sum(1 for x in fetched if x["image"])
            print(f"[OK] {feed['source']}: {len(fetched)} items ({with_img} with images)")
            for it in fetched:
                if it["url"] not in seen:
                    seen.add(it["url"])
                    all_items.append(it)
        except Exception as e:
            print(f"[WARN] {feed['source']}: {e}")
    all_items.sort(key=lambda x: (1 if x["image"] else 0, x["published_at"]), reverse=True)
    out = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "total": len(all_items),
        "articles": all_items[:80],
    }
    p = Path("data/news.json")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {len(out['articles'])} articles ({sum(1 for a in out['articles'] if a['image'])} with images).")

if __name__ == "__main__":
    main()

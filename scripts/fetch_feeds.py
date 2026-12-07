#!/usr/bin/env python3
"""
Multi-desk Official RSS Wire Aggregator (BBC-style dense newsroom layout).
Fetches ONLY public RSS metadata (headline, brief excerpt <= 155 chars,
official RSS photojournalism thumbnail, timestamp, source, direct link).
"""
import json, html, re, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"

STUB_TITLE_RE = re.compile(
    r"^(?:"
    r"here['’]?s\s+the\s+latest\.?|"
    r"the\s+latest\.?|"
    r"live\s+updates?:?|"
    r"what\s+to\s+know\.?|"
    r"(?:morning|evening)\s+briefing\.?|"
    r"(?:watch|listen|video|audio|podcast|photos?|in\s+pictures|gallery)\s*:.*|"
    r"\[(?:watch|listen|video|audio|podcast|photos?|gallery)\]\s*.*"
    r")$",
    re.I,
)


def is_stub_title(title: str) -> bool:
    t = re.sub(r"\s+", " ", (title or "").replace("’", "'")).strip()
    if not t:
        return True
    if STUB_TITLE_RE.match(t):
        return True
    words = re.findall(r"[A-Za-z0-9']+", t)
    if len(words) < 4 and len(t) < 22:
        return True
    return False

FEEDS = [
    {"category": "US & Canada", "source": "The New York Times", "url": "https://rss.nytimes.com/services/xml/rss/nyt/US.xml"},
    {"category": "US & Canada", "source": "CBS News", "url": "https://www.cbsnews.com/latest/rss/us"},
    {"category": "US & Canada", "source": "NPR National", "url": "https://feeds.npr.org/1003/rss.xml"},
    {"category": "World", "source": "BBC World", "url": "https://feeds.bbci.co.uk/news/world/rss.xml"},
    {"category": "World", "source": "The Guardian", "url": "https://www.theguardian.com/world/rss"},
    {"category": "Business", "source": "BBC Business", "url": "https://feeds.bbci.co.uk/news/business/rss.xml"},
    {"category": "Business", "source": "NYT Business", "url": "https://rss.nytimes.com/services/xml/rss/nyt/Business.xml"},
    {"category": "Innovation", "source": "The Verge", "url": "https://www.theverge.com/rss/index.xml"},
    {"category": "Innovation", "source": "NYT Tech", "url": "https://rss.nytimes.com/services/xml/rss/nyt/Technology.xml"},
    {"category": "Innovation", "source": "Ars Technica", "url": "https://feeds.arstechnica.com/arstechnica/technology-lab"},
    {"category": "Innovation", "source": "TechCrunch AI", "url": "https://techcrunch.com/category/artificial-intelligence/feed/"},
    {"category": "Innovation", "source": "The Register", "url": "https://www.theregister.com/headlines.atom"},
    {"category": "Earth", "source": "BBC Science", "url": "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml"},
    {"category": "Earth", "source": "NPR Science", "url": "https://feeds.npr.org/1007/rss.xml"},
    {"category": "Earth", "source": "Utility Dive", "url": "https://www.utilitydive.com/feeds/news/"},
    {"category": "Earth", "source": "EIA Today in Energy", "url": "https://www.eia.gov/rss/todayinenergy.xml"},
    {"category": "Earth", "source": "NOAA News", "url": "https://www.noaa.gov/rss.xml"},
    {"category": "Earth", "source": "NYT Climate", "url": "https://rss.nytimes.com/services/xml/rss/nyt/Climate.xml"},
    {"category": "Earth", "source": "Guardian US Environment", "url": "https://www.theguardian.com/us/environment/rss"},
    {"category": "Culture", "source": "BBC Entertainment", "url": "https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml"},
    {"category": "Culture", "source": "The Guardian Culture", "url": "https://www.theguardian.com/culture/rss"},
    {"category": "Sport", "source": "BBC Sport", "url": "https://feeds.bbci.co.uk/sport/rss.xml"},
]

RSS_BOILERPLATE_RE = re.compile(
    r"\s*(?:"
    r"Get our breaking news email|"
    r"Sign up (?:for|to)\b|"
    r"Continue reading\b|"
    r"Read more\s*:|"
    r"Subscribe (?:to|for|now)\b|"
    r"Follow our\b|"
    r"Download (?:the|our) (?:free )?app\b"
    r").*$",
    re.I,
)


def clean_text(raw: str, max_len: int = 155) -> str:
    if not raw:
        return ""
    text = html.unescape(re.sub(r"<[^>]+>", " ", raw))
    text = re.sub(r"\s+", " ", text).strip()
    text = RSS_BOILERPLATE_RE.sub("", text).rstrip(" ,;|-–—")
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

def upgrade_img(url: str) -> str:
    if not url:
        return ""
    url = html.unescape(url.strip())
    url = url.replace("/ace/standard/240/", "/ace/standard/800/")
    return url

def extract_image(el) -> str:
    best, best_w = "", 0
    for child in el.iter():
        tag = child.tag.lower()
        if tag.endswith("content") or tag.endswith("thumbnail") or tag.endswith("enclosure"):
            u = child.attrib.get("url") or child.attrib.get("href") or ""
            if u.startswith("http"):
                w_raw = str(child.attrib.get("width", "0") or "0")
                w = int(w_raw) if w_raw.isdigit() else 0
                if not best or w > best_w:
                    best, best_w = u, w
    if not best:
        raw = ET.tostring(el, encoding="unicode")
        m = re.search(r'https?://[^\s"\'<>]+?\.(?:jpg|jpeg|png|webp)(?:\?[^\s"\'<>]*)?', raw, re.I)
        if m:
            best = m.group(0)
    return upgrade_img(best)

def _is_low_quality_headline(title: str) -> bool:
    t = re.sub(r"[\u2018\u2019`]", "'", (title or "").strip()).lower().rstrip(".!?")
    if len(t) < 15 or len(t.split()) < 3:
        return True
    return t in {
        "here's the latest",
        "live updates",
        "latest updates",
        "what to know",
        "what we know",
        "breaking news",
    }


def fetch_feed(feed: dict) -> list[dict]:
    req = urllib.request.Request(feed["url"], headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=15) as resp:
        root = ET.fromstring(resp.read())
    items = []
    for item in root.findall(".//item")[:10]:
        title = clean_text(item.findtext("title") or "", 135)
        if _is_low_quality_headline(title):
            continue
        link = (item.findtext("link") or "").strip()
        desc = clean_text(item.findtext("description") or "", 155)
        pub = parse_date(item.findtext("pubDate") or "")
        img = extract_image(item)
        if title and not is_stub_title(title) and link.startswith("http"):
            items.append({
                "title": title, "url": link, "summary": desc, "image": img,
                "source": feed["source"], "category": feed["category"], "published_at": pub,
            })
    if not items:
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        for entry in root.findall(".//atom:entry", ns)[:10]:
            title = clean_text(entry.findtext("atom:title", "", ns), 135)
            if _is_low_quality_headline(title):
                continue
            link_el = entry.find("atom:link[@rel='alternate']", ns) or entry.find("atom:link", ns)
            link = (link_el.attrib.get("href", "") if link_el is not None else "").strip()
            desc = clean_text(entry.findtext("atom:summary", "", ns) or entry.findtext("atom:content", "", ns), 155)
            pub = parse_date(entry.findtext("atom:published", "", ns) or entry.findtext("atom:updated", "", ns))
            img = extract_image(entry)
            if title and not is_stub_title(title) and link.startswith("http"):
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
            ok = sum(1 for x in fetched if x["image"])
            print(f"[OK] {feed['source']:22s} | {len(fetched):2d} items ({ok:2d} imgs)")
            for it in fetched:
                if it["url"] not in seen:
                    seen.add(it["url"])
                    all_items.append(it)
        except Exception as e:
            print(f"[WARN] {feed['source']}: {e}")
    # Permanently preserve every published article whose URL is in data/articles.json
    p = Path("data/news.json")
    art_path = Path("data/articles.json")
    draft_path = Path("data/draft_articles.json")
    held_urls = set()
    if draft_path.exists():
        try:
            drafts = json.loads(draft_path.read_text(encoding="utf-8"))
            if isinstance(drafts, dict):
                held_urls = {
                    d.get("item", {}).get("url")
                    for d in drafts.values()
                    if isinstance(d, dict) and isinstance(d.get("item"), dict) and d["item"].get("url")
                }
        except Exception:
            held_urls = set()
    all_items = [it for it in all_items if it.get("url") not in held_urls]
    seen = {it.get("url") for it in all_items if it.get("url")}
    written_urls = set(json.loads(art_path.read_text(encoding="utf-8")).keys()) if art_path.exists() else set()
    prev_articles = json.loads(p.read_text(encoding="utf-8")).get("articles", []) if p.exists() else []
    prev_by_url = {old_it.get("url"): old_it for old_it in prev_articles if old_it.get("url")}
    # Never hotlink external publisher images: preserve clean local assets/images for published articles, clear external hotlinks on fresh wire
    for it in all_items:
        u = it.get("url")
        prev = prev_by_url.get(u)
        if prev and str(prev.get("image", "")).startswith("https://mwnwire.live/"):
            it["image"] = prev["image"]
            for k in ("image_credit", "image_source_url", "image_license_name", "image_license_url"):
                if prev.get(k):
                    it[k] = prev[k]
        elif not str(it.get("image", "")).startswith("https://mwnwire.live/"):
            it["image"] = ""
    for old_it in prev_articles:
        u = old_it.get("url")
        if u in written_urls and u not in seen and u not in held_urls:
            seen.add(u)
            all_items.append(old_it)

    written_items = [x for x in all_items if x["url"] in written_urls]
    fresh_items = [x for x in all_items if x["url"] not in written_urls]
    written_items.sort(key=lambda x: x["published_at"], reverse=True)
    fresh_items.sort(key=lambda x: (1 if x["image"] else 0, x["published_at"]), reverse=True)
    merged = written_items + fresh_items[:180]

    out = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "total": len(merged),
        "articles": merged,
    }
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {len(merged)} items ({len(written_items)} permanent published articles + {min(len(fresh_items), 180)} fresh wire items).")

if __name__ == "__main__":
    main()

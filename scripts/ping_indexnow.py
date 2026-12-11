#!/usr/bin/env python3
"""
Ping IndexNow (Bing / Yahoo / DuckDuckGo) with newly published MWN URLs.
Reads news-sitemap.xml (fallback sitemap.xml), prioritizes articles from the
last 24 hours plus /alerts.html and /, and submits up to 30 URLs.
Never raises or exits non-zero on API/network errors so CI workflows stay green.
"""
import json
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

HOST = "mwnwire.live"
SITE_URL = "https://mwnwire.live"
INDEXNOW_ENDPOINT = "https://api.indexnow.org/indexnow"
INDEXNOW_KEY = "03a98e146fd572566a0defa16b06c231"
MAX_URLS = 30

SM_NS = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9", "news": "http://www.google.com/schemas/sitemap-news/0.9"}


def _parse_iso_utc(raw: str | None) -> datetime | None:
    if not raw:
        return None
    s = raw.strip()
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def _read_sitemap_entries(xml_path: Path) -> list[tuple[str, datetime | None]]:
    if not xml_path.exists():
        return []
    try:
        root = ET.fromstring(xml_path.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"[WARN] Failed to parse {xml_path.name}: {e}")
        return []

    entries: list[tuple[str, datetime | None]] = []
    for url_el in root.findall("sm:url", SM_NS):
        loc_el = url_el.find("sm:loc", SM_NS)
        if loc_el is None or not (loc_el.text or "").strip():
            continue
        loc = loc_el.text.strip()
        pub_el = url_el.find("news:news/news:publication_date", SM_NS)
        if pub_el is None:
            pub_el = url_el.find("sm:lastmod", SM_NS)
        pub_dt = _parse_iso_utc(pub_el.text if pub_el is not None else None)
        entries.append((loc, pub_dt))
    return entries


def collect_urls(repo_root: Path, max_urls: int = MAX_URLS) -> list[str]:
    now_utc = datetime.now(timezone.utc)
    cutoff_24h = now_utc - timedelta(hours=24)

    entries = _read_sitemap_entries(repo_root / "news-sitemap.xml")
    if not entries:
        entries = _read_sitemap_entries(repo_root / "sitemap.xml")

    recent: list[tuple[datetime, str]] = []
    older: list[tuple[datetime, str]] = []
    min_dt = datetime.min.replace(tzinfo=timezone.utc)

    for loc, pub_dt in entries:
        if not loc.startswith(f"{SITE_URL}/"):
            continue
        dt_sort = pub_dt or min_dt
        if pub_dt and pub_dt >= cutoff_24h:
            recent.append((dt_sort, loc))
        else:
            older.append((dt_sort, loc))

    recent.sort(key=lambda x: x[0], reverse=True)
    older.sort(key=lambda x: x[0], reverse=True)

    ordered: list[str] = [
        f"{SITE_URL}/alerts.html",
        f"{SITE_URL}/",
    ]
    ordered.extend(loc for _, loc in recent)
    if len(recent) < 10:
        ordered.extend(loc for _, loc in older)

    deduped: list[str] = []
    seen: set[str] = set()
    for u in ordered:
        if u not in seen and u.startswith(f"{SITE_URL}/"):
            seen.add(u)
            deduped.append(u)
        if len(deduped) >= max_urls:
            break
    return deduped


def ping_indexnow(urls: list[str], key: str = INDEXNOW_KEY) -> int | None:
    if not urls:
        print("[WARN] IndexNow skipped: no URLs collected.")
        return None
    payload = json.dumps({
        "host": HOST,
        "key": key,
        "keyLocation": f"{SITE_URL}/{key}.txt",
        "urlList": urls,
    }).encode("utf-8")
    req = urllib.request.Request(
        INDEXNOW_ENDPOINT,
        data=payload,
        method="POST",
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "MWN-IndexNow/1.0",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            code = resp.status
            if code in (200, 202):
                print(f"[IndexNow] OK HTTP {code} — submitted {len(urls)} URLs")
            else:
                print(f"[WARN] IndexNow unexpected HTTP {code}")
            return code
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode("utf-8", errors="ignore")[:200]
        except Exception:
            body = str(e)
        print(f"[WARN] IndexNow ping failed: HTTP {e.code} {body}")
        return None
    except Exception as e:
        print(f"[WARN] IndexNow ping failed: {e}")
        return None


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    urls = collect_urls(repo_root, max_urls=MAX_URLS)
    print(f"[IndexNow] Collected {len(urls)} URLs for {HOST}")
    ping_indexnow(urls)
    return 0


if __name__ == "__main__":
    sys.exit(main())

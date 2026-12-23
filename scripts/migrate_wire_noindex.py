#!/usr/bin/env python3
"""
One-time & repeatable retroactive SEO noindex migration for MWN automated wire articles.

- Builds data/seo_index_whitelist.json from GSC 28d active /articles/*.html URLs
  (impressions > 0, excluding already-pruned legacy rep['noindex'] pages).
- Marks routine automated wire-summary articles in data/articles.json as
  article_origin="wire_auto" / seo_indexable=False (without setting legacy rep['noindex']=True,
  so they stay live on-site and reachable for Bluesky, Telegram, and homepage readers).
- Rebuilds static HTML, sitemap.xml, and news-sitemap.xml via build_seo.main().
- Ensures any remaining disk-only articles/*.html not in sitemap.xml or GSC whitelist
  also render <meta name="robots" content="noindex, follow" />.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import build_seo  # noqa: E402
import editorial_guard as eg  # noqa: E402

DEFAULT_GSC_METRICS_PATH = Path("../mwn-reels-studio/data/gsc_metrics.json")
WHITELIST_PATH = Path("data/seo_index_whitelist.json")
_ROBOTS_META_RE = re.compile(r'<meta\s+name="robots"\s+content="[^"]*"\s*/?>', re.IGNORECASE)


def build_whitelist_from_gsc(
    gsc_path: Path,
    articles_map: dict,
    slugs_map: dict,
) -> list[str]:
    """Extract active /articles/*.html paths with 28d impressions > 0 (excluding legacy noindex)."""
    if not gsc_path.exists():
        return []
    gsc_data = json.loads(gsc_path.read_text(encoding="utf-8-sig"))
    win28 = (gsc_data.get("windows") or {}).get("28d") or {}
    rows = win28.get("top_pages") or win28.get("pages") or []
    rev_slugs = {
        eg.normalize_article_path(str(v)): str(k)
        for k, v in (slugs_map or {}).items()
        if isinstance(v, str) and v
    }
    kept: list[str] = []
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        if int(row.get("impressions") or 0) <= 0:
            continue
        norm = eg.normalize_article_path(str(row.get("path") or row.get("page") or ""))
        if not (norm.startswith("/articles/") and norm.endswith(".html")):
            continue
        if norm in seen:
            continue
        url = rev_slugs.get(norm, "")
        rep = articles_map.get(url) if url else None
        if isinstance(rep, dict) and rep.get("noindex"):
            continue
        seen.add(norm)
        kept.append(norm)
    return sorted(kept)


def set_html_robots_noindex(html_text: str) -> tuple[str, bool]:
    """Replace or insert <meta name='robots' content='noindex, follow' /> in HTML head."""
    target = '<meta name="robots" content="noindex, follow" />'
    if _ROBOTS_META_RE.search(html_text):
        new_txt = _ROBOTS_META_RE.sub(target, html_text, count=1)
        return new_txt, new_txt != html_text
    if "</head>" in html_text:
        new_txt = html_text.replace("</head>", f"  {target}\n</head>", 1)
        return new_txt, True
    return html_text, False


def main() -> int:
    parser = argparse.ArgumentParser(description="Retroactively prune wire-summary articles from sitemap/indexing.")
    parser.add_argument("--gsc-metrics", default=str(DEFAULT_GSC_METRICS_PATH), help="Path to gsc_metrics.json")
    parser.add_argument("--dry-run", action="store_true", help="Report counts without mutating files")
    args = parser.parse_args()

    art_path = Path("data/articles.json")
    news_path = Path("data/news.json")
    slugs_path = Path("data/slugs.json")

    articles_map = json.loads(art_path.read_text(encoding="utf-8")) if art_path.exists() else {}
    news_obj = json.loads(news_path.read_text(encoding="utf-8")) if news_path.exists() else {"articles": []}
    slugs_map = json.loads(slugs_path.read_text(encoding="utf-8")) if slugs_path.exists() else {}
    news_by_url = {str(a.get("url") or ""): a for a in news_obj.get("articles") or [] if isinstance(a, dict)}

    gsc_path = Path(args.gsc_metrics)
    if gsc_path.exists():
        whitelist_list = build_whitelist_from_gsc(gsc_path, articles_map, slugs_map)
        whitelist_payload = {
            "schema_version": "1.0.0",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "source": "mwn-reels-studio/data/gsc_metrics.json (windows.28d.top_pages, impressions > 0, non-noindex)",
            "count": len(whitelist_list),
            "paths": whitelist_list,
        }
        if not args.dry_run:
            WHITELIST_PATH.write_text(
                json.dumps(whitelist_payload, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
        whitelist_paths = set(whitelist_list)
    else:
        whitelist_paths = eg.load_seo_index_whitelist(WHITELIST_PATH)

    marked_wire = 0
    preserved_pillar = 0
    preserved_gsc = 0
    legacy_noindex = 0
    for url, rep in articles_map.items():
        if not isinstance(rep, dict):
            continue
        rel = str(slugs_map.get(url) or "")
        art = news_by_url.get(url) or {"url": url}
        is_idx, reason = eg.classify_article_indexability(
            art, rep, rel, whitelist_paths=whitelist_paths
        )
        if reason == "legacy_noindex":
            legacy_noindex += 1
        elif is_idx:
            if reason == "gsc_whitelist":
                preserved_gsc += 1
            else:
                preserved_pillar += 1
        else:
            if rep.get("article_origin") != "wire_auto" or rep.get("seo_indexable") is not False:
                rep["article_origin"] = rep.get("article_origin") or "wire_auto"
                rep["seo_indexable"] = False
                marked_wire += 1

    print(
        f"[MIGRATE] whitelist={len(whitelist_paths)} | preserved_pillar={preserved_pillar} "
        f"| preserved_gsc={preserved_gsc} | legacy_noindex={legacy_noindex} | marked_wire={marked_wire}"
    )
    if args.dry_run:
        return 0

    if marked_wire > 0:
        art_path.write_text(json.dumps(articles_map, indent=2, ensure_ascii=False), encoding="utf-8")

    build_seo.main()

    sitemap_txt = Path("sitemap.xml").read_text(encoding="utf-8")
    sitemap_articles = {
        eg.normalize_article_path(u)
        for u in re.findall(r"<loc>(https://mwnwire\.live/articles/[^<]+)</loc>", sitemap_txt)
    }
    keep_index_paths = sitemap_articles | whitelist_paths
    disk_updated = 0
    for html_file in sorted(Path("articles").glob("*.html")):
        norm_p = f"/articles/{html_file.name}"
        if norm_p in keep_index_paths:
            continue
        raw_html = html_file.read_text(encoding="utf-8", errors="ignore")
        new_html, changed = set_html_robots_noindex(raw_html)
        if changed:
            html_file.write_text(new_html, encoding="utf-8")
            disk_updated += 1
    print(f"[MIGRATE] Disk-only/non-sitemap articles updated to noindex, follow: {disk_updated}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

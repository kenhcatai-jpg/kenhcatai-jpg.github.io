#!/usr/bin/env python3
"""
GSC Striking-Distance (Position 4-45) Content & Internal-Link Optimizer for mwnwire.live.

Local-only (Antigravity scheduler): never invoked from GitHub Actions workflows.
Reads paired GSC data (`gsc_striking_distance.json`), scores Tier A (4-15),
Tier B (15.1-30), and Tier C (30.1-45) articles outside 35d deep / 21d CTR cooldowns,
emits structured candidate payloads (`--candidates`), and applies validated
content/metadata/FAQ/internal-link updates (`--apply-json <file>`).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import build_guides  # noqa: E402
import build_keyword_plan  # noqa: E402
import build_seo as bs  # noqa: E402
import build_state_pages  # noqa: E402
import editorial_guard as eg  # noqa: E402
import ga4_learning  # noqa: E402
import refresh_ctr_from_gsc as ctr_mod  # noqa: E402

ARTICLES_PATH = Path("data/articles.json")
NEWS_PATH = Path("data/news.json")
SLUGS_PATH = Path("data/slugs.json")
STRIKING_LOG_PATH = Path("data/striking_distance_log.json")
STRIKING_LINKS_PATH = Path("data/striking_links.json")
CTR_LOG_PATH = Path("data/ctr_refresh_log.json")

POS_MIN = 4.0
POS_MAX = 45.0
TIER_A_MAX = 15.0
TIER_B_MAX = 30.0
DEFAULT_MIN_IMPR_28D = 10
DEFAULT_MIN_IMPR_90D = 25
DEEP_COOLDOWN_DAYS = 35
CTR_COOLDOWN_DAYS = 21
DEFAULT_LIMIT = 5
MAX_SEO_TITLE_LEN = 60
MAX_META_DESC_LEN = 155

_LEAK_RE = re.compile(r"rel\s*=\s*[\"']sponsored|</?code>|<script\b|<iframe\b", re.I)


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _classify_tier(pos: float) -> str:
    if pos <= TIER_A_MAX:
        return "A"
    if pos <= TIER_B_MAX:
        return "B"
    return "C"


def _load_recent_deep_slugs(
    log_path: Path = STRIKING_LOG_PATH,
    now_dt: datetime | None = None,
    cooldown_days: int = DEEP_COOLDOWN_DAYS,
) -> set[str]:
    """Return slugs optimized within `cooldown_days`."""
    raw = _read_json(log_path, [])
    entries = raw.get("entries", []) if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
    now = now_dt or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=cooldown_days)
    recent: set[str] = set()
    for item in entries:
        if not isinstance(item, dict):
            continue
        slug = str(item.get("slug") or "").strip()
        ts = eg.parse_iso_ts(str(item.get("applied_at") or ""))
        if slug and ts is not None and datetime.fromtimestamp(ts, tz=timezone.utc) >= cutoff:
            recent.add(slug)
    return recent


def _count_structure(paragraphs: list[str], faqs: list[dict]) -> tuple[int, int, int]:
    h2 = sum(1 for p in paragraphs if isinstance(p, str) and p.lstrip().startswith("## "))
    h3 = sum(1 for p in paragraphs if isinstance(p, str) and p.lstrip().startswith("### "))
    return h2, h3, len(faqs)


def _count_inbound_links(
    target_rel_path: str,
    articles_map: dict[str, dict],
    striking_links: dict,
) -> int:
    norm = "/" + target_rel_path.lstrip("/")
    count = 0
    for rep in articles_map.values():
        if not isinstance(rep, dict):
            continue
        blob = " ".join(str(p) for p in (rep.get("paragraphs") or []))
        if norm in blob:
            count += 1
    for section in ("guides", "alerts"):
        sec_map = striking_links.get(section) if isinstance(striking_links, dict) else {}
        if isinstance(sec_map, dict):
            for items in sec_map.values():
                if isinstance(items, list) and any(
                    ("/" + str(it.get("href") if isinstance(it, dict) else it).lstrip("/")) == norm
                    for it in items
                ):
                    count += 1
    return count


def _recommend_sources(
    slug: str,
    headline: str,
    paragraphs: list[str],
    slugs_map: dict[str, str],
    news_by_url: dict[str, dict],
    articles_map: dict[str, dict],
) -> tuple[str, list[str], list[dict[str, str]]]:
    """Recommend best guide, state alert slugs, and sibling articles for internal linking."""
    text = f"{headline} {' '.join(str(p) for p in paragraphs[:3])}"
    guide_match = ga4_learning.select_internal_link({"category": "Readiness", "title": text}, [])
    rec_guide = (
        Path(str(guide_match.get("href") or "")).stem
        if guide_match and guide_match.get("kind") == "guide"
        else build_guides.GUIDES[0]["slug"]
    )
    rec_states = build_keyword_plan._detect_states(text, ["texas", "florida"])[:3]

    target_tokens = ctr_mod._tokenize_meaningful(f"{slug.replace('-', ' ')} {headline}")
    siblings: list[tuple[int, dict[str, str]]] = []
    for url, rel in slugs_map.items():
        if not isinstance(rel, str) or not rel.startswith("articles/"):
            continue
        s_slug = Path(rel).stem
        if s_slug == slug:
            continue
        rep = articles_map.get(url)
        if not isinstance(rep, dict) or rep.get("noindex"):
            continue
        n_item = news_by_url.get(url) or {}
        s_title = str(n_item.get("title") or "").strip()
        if not s_title:
            continue
        overlap = len(target_tokens & ctr_mod._tokenize_meaningful(s_title))
        if overlap > 0:
            siblings.append((overlap, {"slug": s_slug, "href": "/" + rel.lstrip("/"), "title": s_title}))
    siblings.sort(key=lambda x: -x[0])
    return rec_guide, rec_states, [row for _, row in siblings[:5]]


def _aggregate_page_metrics(striking_data: dict) -> dict[str, dict[str, Any]]:
    windows = striking_data.get("windows") if isinstance(striking_data.get("windows"), dict) else {}
    by_path: dict[str, dict[str, Any]] = {}
    for win_name in ("28d", "90d"):
        win_obj = windows.get(win_name) or {}
        for row in win_obj.get("pages") or []:
            if not isinstance(row, dict):
                continue
            raw_p = str(row.get("path") or urllib.parse.urlparse(str(row.get("page") or "")).path or "").strip()
            slug = ctr_mod.extract_slug_from_path(raw_p)
            if not slug:
                continue
            norm = f"/articles/{slug}.html"
            rec = by_path.setdefault(norm, {
                "slug": slug,
                "path": norm,
                "impr_28d": 0,
                "impr_90d": 0,
                "clicks_28d": 0,
                "clicks_90d": 0,
                "ctr_28d": 0.0,
                "position": None,
            })
            impr = int(row.get("impressions") or 0)
            clicks = int(row.get("clicks") or 0)
            pos = float(row.get("position") or 0.0)
            if win_name == "28d":
                rec["impr_28d"] = impr
                rec["clicks_28d"] = clicks
                rec["ctr_28d"] = float(row.get("ctr") or 0.0)
                if pos > 0:
                    rec["position"] = pos
            else:
                rec["impr_90d"] = impr
                rec["clicks_90d"] = clicks
                if rec["position"] is None and pos > 0:
                    rec["position"] = pos
    return by_path


def select_striking_candidates(
    striking_data: dict | None,
    slugs_map: dict[str, str],
    articles_map: dict[str, dict],
    news_by_url: dict[str, dict],
    deep_recent: set[str],
    ctr_recent: set[str],
    striking_links: dict,
    limit: int = DEFAULT_LIMIT,
    min_impr_28d: int = DEFAULT_MIN_IMPR_28D,
    min_impr_90d: int = DEFAULT_MIN_IMPR_90D,
    tier_a_only: bool = False,
) -> list[dict[str, Any]]:
    """Score and return top striking-distance (pos 4-45) article candidates."""
    if not isinstance(striking_data, dict) or not striking_data.get("has_data"):
        return []

    rev_slugs = {str(v).strip(): str(k).strip() for k, v in slugs_map.items() if isinstance(v, str)}
    page_metrics = _aggregate_page_metrics(striking_data)
    candidates: list[dict[str, Any]] = []

    for norm_path, m in page_metrics.items():
        slug = m["slug"]
        if slug in deep_recent or slug in ctr_recent:
            continue
        pos = m["position"]
        if pos is None or not (POS_MIN <= pos <= POS_MAX):
            continue
        if m["impr_28d"] < min_impr_28d and m["impr_90d"] < min_impr_90d:
            continue
        tier = _classify_tier(pos)
        if tier_a_only and tier != "A":
            continue

        rel = norm_path.lstrip("/")
        url = rev_slugs.get(rel)
        if not url:
            continue
        rep = articles_map.get(url)
        if not isinstance(rep, dict) or rep.get("noindex"):
            continue
        news_item = news_by_url.get(url) or {}
        headline = str(news_item.get("title") or "").strip()
        if not headline:
            continue

        paras = [str(p) for p in (rep.get("paragraphs") or [])]
        faqs = [f for f in (rep.get("faqs") or []) if isinstance(f, dict)]
        h2_cnt, h3_cnt, faq_cnt = _count_structure(paras, faqs)
        inbound_cnt = _count_inbound_links(norm_path, articles_map, striking_links)
        paired_qs = ctr_mod.extract_paired_queries_for_path(striking_data, norm_path, top_k=8)
        rec_guide, rec_states, rec_siblings = _recommend_sources(
            slug, headline, paras, slugs_map, news_by_url, articles_map,
        )

        tier_mult = 2.0 if tier == "A" else (1.4 if tier == "B" else 1.0)
        score = round((m["impr_28d"] * 2.0 + m["impr_90d"] * 0.6 + max(0.0, 46.0 - pos)) * tier_mult, 2)
        candidates.append({
            "slug": slug,
            "path": norm_path,
            "url": url,
            "tier": tier,
            "position": round(pos, 2),
            "impr_28d": m["impr_28d"],
            "impr_90d": m["impr_90d"],
            "clicks_28d": m["clicks_28d"],
            "clicks_90d": m["clicks_90d"],
            "ctr_28d": round(m["ctr_28d"], 2),
            "score": score,
            "headline": headline,
            "current_seo_title": str(rep.get("seo_title") or news_item.get("seo_title") or headline).strip(),
            "current_meta_description": str(rep.get("meta_description") or rep.get("card_summary") or news_item.get("summary") or "").strip(),
            "paired_queries": paired_qs,
            "existing_h2_count": h2_cnt,
            "existing_h3_count": h3_cnt,
            "existing_faq_count": faq_cnt,
            "inbound_link_count": inbound_cnt,
            "recommended_guide": rec_guide,
            "recommended_alert_states": rec_states,
            "recommended_siblings": rec_siblings,
            "paragraphs_excerpt": paras[:4],
        })

    candidates.sort(key=lambda c: (-c["score"], c["position"], -c["impr_28d"]))
    return candidates[: max(1, limit)]


def _normalize_apply_payload(raw: Any) -> dict[str, dict[str, Any]]:
    if isinstance(raw, dict) and isinstance(raw.get("updates"), dict):
        return {str(k): v for k, v in raw["updates"].items() if isinstance(v, dict)}
    if isinstance(raw, dict) and isinstance(raw.get("updates"), list):
        return {str(it["slug"]): it for it in raw["updates"] if isinstance(it, dict) and it.get("slug")}
    if isinstance(raw, dict) and "slug" in raw:
        return {str(raw["slug"]): raw}
    if isinstance(raw, dict):
        return {str(k): v for k, v in raw.items() if isinstance(v, dict)}
    if isinstance(raw, list):
        return {str(it["slug"]): it for it in raw if isinstance(it, dict) and it.get("slug")}
    return {}


def _validate_clean_text(text: str, field_name: str) -> str:
    clean = re.sub(r"\s+", " ", str(text or "").strip())
    if _LEAK_RE.search(clean):
        raise ValueError(f"{field_name} contains disallowed HTML/script content")
    return clean


def _apply_sections_and_faqs(rep: dict, spec: dict) -> list[str]:
    changes: list[str] = []
    paras = list(rep.get("paragraphs") or [])
    existing_headings = {p.strip().lower() for p in paras if isinstance(p, str) and p.lstrip().startswith("#")}

    for sec in spec.get("append_sections") or []:
        if isinstance(sec, str):
            blocks = [b.strip() for b in re.split(r"\n{2,}", sec.strip()) if b.strip()]
            if not blocks:
                continue
            head = blocks[0] if blocks[0].startswith("##") else f"## {blocks[0]}"
            body = blocks[1:]
        elif isinstance(sec, dict):
            raw_h = str(sec.get("heading") or sec.get("h2") or "").strip()
            if not raw_h:
                continue
            head = raw_h if raw_h.startswith("##") else f"## {raw_h}"
            body = [str(p).strip() for p in (sec.get("paragraphs") or []) if str(p).strip()]
        else:
            continue
        if head.lower() in existing_headings or not body:
            continue
        _validate_clean_text(head, "section_heading")
        for p in body:
            _validate_clean_text(p, "section_paragraph")
        paras.append(head)
        paras.extend(body)
        existing_headings.add(head.lower())
        changes.append(f"section:{head}")

    for link in spec.get("outbound_links") or []:
        if isinstance(link, dict):
            href = str(link.get("href") or "").strip()
            anchor = str(link.get("anchor") or link.get("title") or href).strip()
        else:
            href = str(link or "").strip()
            anchor = href
        if not href or not anchor or href in " ".join(str(p) for p in paras):
            continue
        paras.append(f'Related MWN resource: <a href="{href}">{anchor}</a>.')
        changes.append(f"outbound:{href}")

    rep["paragraphs"] = paras

    faqs = list(rep.get("faqs") or [])
    existing_qs = {str(f.get("q") or f.get("question") or "").strip().lower() for f in faqs if isinstance(f, dict)}
    for faq in spec.get("add_faqs") or []:
        if not isinstance(faq, dict):
            continue
        q = _validate_clean_text(faq.get("q") or faq.get("question") or "", "faq_q")
        a = _validate_clean_text(faq.get("a") or faq.get("answer") or "", "faq_a")
        if q and a and q.lower() not in existing_qs:
            faqs.append({"q": q, "a": a})
            existing_qs.add(q.lower())
            changes.append(f"faq:{q[:40]}")
    if faqs:
        rep["faqs"] = faqs
    return changes


def apply_striking_updates(
    apply_path: Path,
    articles_path: Path = ARTICLES_PATH,
    news_path: Path = NEWS_PATH,
    slugs_path: Path = SLUGS_PATH,
    log_path: Path = STRIKING_LOG_PATH,
    links_path: Path = STRIKING_LINKS_PATH,
    striking_path: Path | None = None,
    dry_run: bool = False,
    skip_build: bool = False,
    fetch_remote: bool = True,
    now_dt: datetime | None = None,
) -> dict[str, Any]:
    """Validate and apply striking-distance updates from JSON file."""
    raw_payload = _read_json(apply_path, None)
    updates = _normalize_apply_payload(raw_payload)
    if not updates:
        return {"status": "error_empty_payload", "applied_count": 0, "applied": []}

    articles_map = _read_json(articles_path, {})
    news_obj = _read_json(news_path, {})
    slugs_map = _read_json(slugs_path, {})
    striking_links = _read_json(links_path, {"guides": {}, "alerts": {}})
    if not isinstance(striking_links, dict):
        striking_links = {"guides": {}, "alerts": {}}
    striking_links.setdefault("guides", {})
    striking_links.setdefault("alerts", {})

    rev_slugs = {str(v).strip(): str(k).strip() for k, v in slugs_map.items() if isinstance(v, str)}
    news_by_url = {str(a.get("url") or ""): a for a in (news_obj.get("articles") or []) if isinstance(a, dict)}
    striking_data = ctr_mod.load_gsc_striking_distance(striking_path=striking_path, fetch_remote=fetch_remote)
    page_metrics = _aggregate_page_metrics(striking_data) if isinstance(striking_data, dict) else {}

    now = now_dt or datetime.now(timezone.utc)
    now_iso = now.isoformat()
    applied_records: list[dict[str, Any]] = []

    for slug, spec in updates.items():
        rel = f"articles/{slug}.html"
        target_href = f"/{rel}"
        url = rev_slugs.get(rel)
        if not url or url not in articles_map:
            continue
        rep = articles_map[url]
        news_item = news_by_url.get(url) or {}
        headline = str(news_item.get("title") or "").strip()
        changes: list[str] = []

        if spec.get("seo_title"):
            clean_t = _validate_clean_text(spec["seo_title"], "seo_title")
            fitted_t = bs.fit_seo_title(clean_t, max_len=MAX_SEO_TITLE_LEN) or clean_t[:MAX_SEO_TITLE_LEN]
            rep["seo_title"] = fitted_t
            if news_item:
                news_item["seo_title"] = fitted_t
            changes.append("seo_title")

        if spec.get("meta_description"):
            clean_m = _validate_clean_text(spec["meta_description"], "meta_description")
            fitted_m = eg.fit_meta_description(clean_m, rep.get("paragraphs") or [], headline, min_len=120, max_len=MAX_META_DESC_LEN)
            rep["meta_description"] = fitted_m
            changes.append("meta_description")

        changes.extend(_apply_sections_and_faqs(rep, spec))

        for src in spec.get("inbound_from_articles") or []:
            src_slug = str(src.get("slug") if isinstance(src, dict) else src).strip()
            anchor = str(src.get("anchor") if isinstance(src, dict) else (headline or slug.replace("-", " ").title())).strip()
            src_url = rev_slugs.get(f"articles/{src_slug}.html")
            src_rep = articles_map.get(src_url) if src_url else None
            if isinstance(src_rep, dict):
                src_paras = list(src_rep.get("paragraphs") or [])
                if target_href not in " ".join(str(p) for p in src_paras):
                    src_paras.append(f'Related coverage: <a href="{target_href}">{anchor}</a>.')
                    src_rep["paragraphs"] = src_paras
                    changes.append(f"inbound:{src_slug}")

        for g_slug in spec.get("boost_from_guides") or []:
            gs = str(g_slug).strip()
            if not gs:
                continue
            lst = striking_links["guides"].setdefault(gs, [])
            if not any(("/" + str(it.get("href") if isinstance(it, dict) else it).lstrip("/")) == target_href for it in lst):
                lst.append({"href": target_href, "title": headline or slug.replace("-", " ").title()})
                changes.append(f"boost_guide:{gs}")

        for st_slug in spec.get("boost_from_alerts") or []:
            ss = str(st_slug).strip().lower()
            if not ss:
                continue
            lst = striking_links["alerts"].setdefault(ss, [])
            if not any(("/" + str(it.get("href") if isinstance(it, dict) else it).lstrip("/")) == target_href for it in lst):
                lst.append({"href": target_href, "title": headline or slug.replace("-", " ").title()})
                changes.append(f"boost_alert:{ss}")

        if changes:
            baseline = page_metrics.get(target_href) or {}
            pos_val = baseline.get("position")
            applied_records.append({
                "slug": slug,
                "path": target_href,
                "url": url,
                "applied_at": now_iso,
                "tier": _classify_tier(float(pos_val)) if pos_val else "unknown",
                "baseline": {
                    "position": pos_val,
                    "impr_28d": baseline.get("impr_28d", 0),
                    "impr_90d": baseline.get("impr_90d", 0),
                    "ctr_28d": baseline.get("ctr_28d", 0.0),
                },
                "changes": changes,
            })

    if not dry_run and applied_records:
        _write_json(articles_path, articles_map)
        _write_json(news_path, news_obj)
        _write_json(links_path, striking_links)
        existing_log = _read_json(log_path, [])
        log_entries = existing_log if isinstance(existing_log, list) else (existing_log.get("entries") or [])
        log_entries.extend(applied_records)
        _write_json(log_path, log_entries)
        if not skip_build:
            bs.main()
            build_guides.main()
            build_state_pages.main(offline=True)

    return {
        "status": "dry_run" if dry_run else ("applied" if applied_records else "no_changes"),
        "applied_count": len(applied_records),
        "applied": applied_records,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="MWN GSC Striking-Distance (Pos 4-45) Optimizer")
    parser.add_argument("--candidates", action="store_true", help="List top striking-distance candidates as JSON")
    parser.add_argument("--tier-a-only", action="store_true", help="Restrict candidates to Tier A (pos 4-15)")
    parser.add_argument("--apply-json", default="", help="Path to JSON payload of striking-distance updates to apply")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="Max candidates to return")
    parser.add_argument("--min-impressions-28d", type=int, default=DEFAULT_MIN_IMPR_28D)
    parser.add_argument("--min-impressions-90d", type=int, default=DEFAULT_MIN_IMPR_90D)
    parser.add_argument("--striking-path", default="", help="Optional path to local gsc_striking_distance.json")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--skip-build", action="store_true")
    args = parser.parse_args()

    s_path = Path(args.striking_path) if args.striking_path else None

    if args.apply_json:
        res = apply_striking_updates(
            apply_path=Path(args.apply_json),
            striking_path=s_path,
            dry_run=bool(args.dry_run),
            skip_build=bool(args.skip_build),
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    striking_data = ctr_mod.load_gsc_striking_distance(striking_path=s_path, fetch_remote=True)
    if not striking_data or not striking_data.get("has_data"):
        print(json.dumps({"status": "skipped_no_gsc_data", "candidate_count": 0, "candidates": []}, indent=2))
        return 0

    articles_map = _read_json(ARTICLES_PATH, {})
    news_obj = _read_json(NEWS_PATH, {})
    slugs_map = _read_json(SLUGS_PATH, {})
    striking_links = _read_json(STRIKING_LINKS_PATH, {})
    news_by_url = {str(a.get("url") or ""): a for a in (news_obj.get("articles") or []) if isinstance(a, dict)}

    deep_recent = _load_recent_deep_slugs()
    ctr_recent = ctr_mod.load_recent_refreshed_slugs(log_path=CTR_LOG_PATH, cooldown_days=CTR_COOLDOWN_DAYS)
    cands = select_striking_candidates(
        striking_data=striking_data,
        slugs_map=slugs_map,
        articles_map=articles_map,
        news_by_url=news_by_url,
        deep_recent=deep_recent,
        ctr_recent=ctr_recent,
        striking_links=striking_links,
        limit=args.limit,
        min_impr_28d=args.min_impressions_28d,
        min_impr_90d=args.min_impressions_90d,
        tier_a_only=bool(args.tier_a_only),
    )
    out = {
        "status": "candidates_ready" if cands else "idle_no_candidates",
        "tier_a_only": bool(args.tier_a_only),
        "candidate_count": len(cands),
        "candidates": cands,
    }
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

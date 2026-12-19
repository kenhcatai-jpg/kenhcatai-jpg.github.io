#!/usr/bin/env python3
"""
Antigravity-driven U.S. Event/News-Jacking Readiness Publisher (1 article per UTC day, NewsArticle).

Role separation:
  - publish_niche_seo.py ONLY publishes event/news-jacking Readiness tied to specific breaking
    U.S. incidents, states, or power grids (schema_type="NewsArticle").
  - Do NOT pull generic evergreen head-terms from data/keyword_plan.json (owned exclusively by
    write_evergreen_seo.py).
  - Enforces a cross-branch same-day UTC cluster lock against data/evergreen_seo_state.json.
"""
import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import build_keyword_plan
import build_seo
import editorial_guard as eg
import media_engine

NICHE_WEIGHTS = {
    "blackout": 6, "outage": 6, "power grid": 6, "grid": 5, "electric": 4,
    "winter storm": 6, "storm": 5, "hurricane": 6, "wildfire": 6, "flood": 5,
    "el niño": 5, "el nino": 5, "heat wave": 5, "drought": 4, "freeze": 5,
    "energy": 4, "data center": 5, "utility": 5, "oil": 4, "gas": 4,
    "tariff": 5, "shortage": 5, "supply chain": 5, "inflation": 4, "grocery": 5,
    "water": 4, "evacuation": 6, "emergency": 5, "cyberattack": 5, "strike": 3,
    "war": 3, "sanction": 3, "earthquake": 6, "infrastructure": 5,
}


def score_story(item: dict) -> int:
    blob = f"{item.get('title', '')} {item.get('summary', '')} {item.get('category', '')}".lower()
    score = sum(w for kw, w in NICHE_WEIGHTS.items() if kw in blob)
    if item.get("image"):
        score += 3
    if item.get("category") in ("Earth", "US & Canada", "Business", "Innovation"):
        score += 2
    return score


def _load_log(log_path: Path) -> list[dict]:
    if not log_path.exists():
        return []
    try:
        data = json.loads(log_path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _recent_readiness_topics(log: list[dict]) -> list[tuple[str, float | None]]:
    topics: list[tuple[str, float | None]] = []
    for x in log:
        ts = eg.parse_iso_ts(f"{x.get('date', '')}T12:00:00+00:00") if x.get("date") else None
        for t in (x.get("primary_keyword", ""), x.get("event_title", ""), x.get("headline", "")):
            if t:
                topics.append((t, ts))
    eg_path = Path("data/evergreen_seo_state.json")
    if eg_path.exists():
        try:
            eg_state = json.loads(eg_path.read_text(encoding="utf-8"))
            for p in eg_state.get("published") or []:
                ts = eg.parse_iso_ts(str(p.get("published_at") or ""))
                for t in (p.get("keyword", ""), p.get("headline", "")):
                    if t:
                        topics.append((str(t), ts))
        except Exception:
            pass
    return topics


def _used_seo_slugs(log: list[dict]) -> set[str]:
    slugs: set[str] = set()
    for x in log:
        for k in (x.get("target_slug", ""), x.get("primary_keyword", "")):
            if k:
                slugs.add(build_keyword_plan.keyword_slug(str(k)))
    eg_path = Path("data/evergreen_seo_state.json")
    if eg_path.exists():
        try:
            eg_state = json.loads(eg_path.read_text(encoding="utf-8"))
            for p in eg_state.get("published") or []:
                for k in (p.get("target_slug", ""), p.get("keyword", "")):
                    if k:
                        slugs.add(build_keyword_plan.keyword_slug(str(k)))
        except Exception:
            pass
    return slugs


def _find_cluster_siblings(cluster_id: str, limit: int = 2) -> list[tuple[str, str]]:
    news_path = Path("data/news.json")
    arts_path = Path("data/articles.json")
    slugs_path = Path("data/slugs.json")
    if not news_path.exists() or not slugs_path.exists():
        return []
    try:
        news = json.loads(news_path.read_text(encoding="utf-8"))
        arts = json.loads(arts_path.read_text(encoding="utf-8")) if arts_path.exists() else {}
        slugs_map = json.loads(slugs_path.read_text(encoding="utf-8"))
    except Exception:
        return []
    out: list[tuple[str, str]] = []
    for a in news.get("articles") or []:
        if (a.get("category") or "").strip().lower() != "readiness":
            continue
        u = str(a.get("url") or "")
        rel = str(slugs_map.get(u) or "").strip()
        if not (rel.startswith("articles/") and rel.endswith(".html")):
            continue
        rep = arts.get(u) if isinstance(arts, dict) else None
        if build_seo.infer_readiness_cluster(a.get("title", ""), a.get("summary", ""), rep) == cluster_id:
            out.append((str(a.get("title") or ""), "/" + rel.lstrip("/")))
            if len(out) >= limit:
                break
    return out


def _is_reserved_evergreen_keyword(primary_kw: str, target_slug: str) -> bool:
    plan = build_keyword_plan.load_keyword_plan()
    kw_low = (primary_kw or "").strip().lower()
    for item in plan.get("keywords") or []:
        if not isinstance(item, dict):
            continue
        p_kw = str(item.get("primary_keyword") or "").strip().lower()
        p_slug = str(item.get("target_slug") or "").strip()
        if (target_slug and p_slug and target_slug == p_slug) or (kw_low and p_kw and kw_low == p_kw):
            return True
    return False


def cmd_status() -> int:
    today_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    log = _load_log(Path("data/niche_seo_log.json"))
    for entry in log:
        if entry.get("date") == today_utc:
            print(f"ALREADY_PUBLISHED {today_utc} | {entry.get('headline', '')} | {entry.get('url', '')}")
            return 0

    news_path = Path("data/news.json")
    if not news_path.exists():
        print("ERROR data/news.json not found", file=sys.stderr)
        return 1

    news = json.loads(news_path.read_text(encoding="utf-8"))
    used_sources = {x.get("source_url") for x in log if x.get("source_url")}
    recent_topics = _recent_readiness_topics(log)

    same_day = build_keyword_plan.get_same_day_branch_activity(today_utc)
    locked_clusters = {x["cluster"] for x in same_day.get("evergreen", []) if x.get("cluster")}

    candidates = []
    for a in news.get("articles", []):
        url = a.get("url", "")
        title = a.get("title", "")
        low_url = url.lower()
        if (
            not url
            or url in used_sources
            or "mwnwire.live" in low_url
            or "/spons/" in low_url
            or "/sponsored/" in low_url
            or a.get("category") == "Readiness"
        ):
            continue
        if eg.is_stub_title(title):
            continue
        is_dup, _ = eg.is_duplicate_topic(title, eg.parse_iso_ts(a.get("published_at", "")), recent_topics, window_hours=72.0)
        if is_dup:
            continue
        cand_cluster = build_keyword_plan.infer_cluster(f"{title} {a.get('summary', '')}")
        if cand_cluster in locked_clusters:
            continue
        candidates.append((score_story(a), cand_cluster, a))

    candidates.sort(key=lambda x: x[0], reverse=True)
    print(f"NEEDS_ARTICLE {today_utc}")
    if locked_clusters:
        print(f"TODAY_EVERGREEN_LOCKED_CLUSTERS: {sorted(locked_clusters)}")
    print("ROLE: Breaking U.S. incident/state/grid Readiness NewsArticle only (do NOT pull evergreen head-terms from keyword_plan.json).")
    for idx, (sc, cand_cluster, a) in enumerate(candidates[:8], start=1):
        print(f"{idx}. [score={sc} cluster={cand_cluster}] ({a.get('category', '')}) [{a.get('source', '')}] {a.get('title', '')}")
        print(f"   url: {a.get('url', '')}")
        print(f"   summary: {a.get('summary', '')}")
    return 0


def cmd_publish(args: argparse.Namespace) -> int:
    today_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    log_path = Path("data/niche_seo_log.json")
    log = _load_log(log_path)

    if not args.force and any(x.get("date") == today_utc for x in log):
        print(f"[NICHE SEO SKIP] Already published for {today_utc}. Pass --force to override.", file=sys.stderr)
        return 1

    credit = (args.credit or "").strip()
    low_credit = credit.lower()
    if not credit or low_credit.startswith("illustration:") or "graphic:" in low_credit or "mwn editorial desk" in low_credit:
        print("[NICHE SEO REJECT] Readiness SEO articles require a 100% real photograph credit (no AI illustration/graphic).", file=sys.stderr)
        return 1

    in_path = Path(args.input)
    img_in_path = Path(args.image)
    if not in_path.exists():
        print(f"[NICHE SEO ERR] Input JSON not found: {in_path}", file=sys.stderr)
        return 1
    if not img_in_path.exists():
        print(f"[NICHE SEO ERR] Image file not found: {img_in_path}", file=sys.stderr)
        return 1

    payload = json.loads(in_path.read_text(encoding="utf-8"))
    headline = str(payload.get("headline", "")).strip()
    summary = str(payload.get("summary", "")).strip()
    byline = str(payload.get("byline", "Daniel Mercer · MWN U.S. Readiness Desk")).strip() or "Daniel Mercer · MWN U.S. Readiness Desk"
    source_url = str(payload.get("source_url", "")).strip()
    event_title = str(payload.get("event_title", "")).strip()
    wire_source = str(payload.get("source", "MWN Wire")).strip() or "MWN Wire"
    raw_paras = payload.get("paragraphs") or []

    if not headline or not source_url:
        print("[NICHE SEO ERR] JSON must include non-empty 'headline' and 'source_url'.", file=sys.stderr)
        return 1

    if eg.re.search(r"rel\s*=\s*[\"']sponsored|</?code>|<a\s+href=|<script\b", summary, eg.re.I):
        print("[NICHE SEO REJECT] Summary contains raw HTML code/attribute leak.", file=sys.stderr)
        return 1

    primary_kw = str(payload.get("primary_keyword") or payload.get("keyword") or "").strip()
    secondary_kws = [str(x).strip() for x in (payload.get("secondary_keywords") or []) if str(x).strip()][:5]
    cluster_id = build_keyword_plan.infer_cluster(
        f"{headline} {event_title} {primary_kw}",
        explicit_cluster=str(payload.get("cluster") or ""),
    )
    pillar_guide = str(payload.get("pillar_guide") or build_keyword_plan.CLUSTERS[cluster_id]["pillar_guide"]).strip()
    target_slug = str(payload.get("target_slug") or (build_keyword_plan.keyword_slug(primary_kw) if primary_kw else "")).strip()
    seo_title_raw = str(payload.get("seo_title") or "").strip()
    seo_title = build_seo.fit_seo_title(seo_title_raw, max_len=60) if seo_title_raw else ""

    if primary_kw and build_keyword_plan.is_commercial_keyword(primary_kw):
        print("[NICHE SEO REJECT] Commercial/product-review keyword blocked (reserved for elesurvivor.com).", file=sys.stderr)
        return 1
    if not args.force and _is_reserved_evergreen_keyword(primary_kw, target_slug):
        print(
            f"[NICHE SEO REJECT] Keyword/slug '{primary_kw or target_slug}' is reserved in keyword_plan.json for write_evergreen_seo.py.",
            file=sys.stderr,
        )
        return 1
    same_day = build_keyword_plan.get_same_day_branch_activity(today_utc)
    for eg_item in same_day.get("evergreen", []):
        if not args.force and eg_item.get("cluster") == cluster_id:
            print(
                f"[NICHE SEO REJECT] Same-day UTC cluster lock: write_evergreen_seo.py already published cluster '{cluster_id}' today ({eg_item.get('headline', '')}).",
                file=sys.stderr,
            )
            return 1
    if not args.force and target_slug and target_slug in _used_seo_slugs(log):
        print(f"[NICHE SEO REJECT] Duplicate SEO slug across pipelines: {target_slug}", file=sys.stderr)
        return 1

    paras = [eg.strip_markdown(p) for p in raw_paras if isinstance(p, str) and len(p.strip()) > 10]
    failures = eg.check_article_quality(paras, min_words=800, min_paragraphs=6)
    if failures:
        print(f"[NICHE SEO REJECT] Quality gate failed: {'; '.join(failures)}", file=sys.stderr)
        return 1

    sibs = _find_cluster_siblings(cluster_id, limit=2)
    paras, _ = build_seo.inject_readiness_cluster_links(paras, headline, cluster_id, sibs)

    uid = hashlib.md5(f"{today_utc}:{source_url}".encode("utf-8")).hexdigest()[:8]
    article_slug = build_seo.slugify(str(target_slug or headline), f"niche:{today_utc}:{uid}")
    synthetic_url = f"https://mwnwire.live/articles/{article_slug}.html"
    img_id = hashlib.md5(synthetic_url.encode("utf-8")).hexdigest()[:10]
    out_img_path = Path(f"assets/images/{img_id}.webp")

    raw_bytes = img_in_path.read_bytes()
    if not args.force and media_engine._is_duplicate_media(
        args.source_url or "",
        raw_bytes,
        media_engine._load_used_history(),
        media_engine._load_used_urls(),
    ):
        print(f"[NICHE SEO REJECT] Duplicate image detected in 7-day history: {img_in_path}", file=sys.stderr)
        return 1
    if not media_engine._process_and_save(raw_bytes, out_img_path, is_portrait_bias=False, apply_grade=True):
        print(f"[NICHE SEO ERR] Failed to process image: {img_in_path}", file=sys.stderr)
        return 1

    saved_bytes = out_img_path.read_bytes()
    media_engine._record_used_media(
        args.source_url or f"antigravity://{img_id}",
        raw_bytes,
        img_id,
        out_raw=saved_bytes,
    )

    now_iso = datetime.now(timezone.utc).isoformat()
    img_ver = hashlib.md5(saved_bytes).hexdigest()[:8]
    pub_img = f"https://mwnwire.live/assets/images/{img_id}.webp?v={img_ver}"
    word_cnt = sum(len(p.split()) for p in paras)

    new_entry = {
        "title": headline[:110],
        "summary": eg.make_meta_description(summary, paras, headline, max_len=155),
        "url": synthetic_url,
        "source": wire_source,
        "category": "Readiness",
        "published_at": now_iso,
        "image": pub_img,
        "image_credit": credit,
    }
    if target_slug:
        new_entry["seo_slug"] = target_slug
    if seo_title:
        new_entry["seo_title"] = seo_title
    report_obj = {
        "byline": byline,
        "read_time": f"{max(2, round(word_cnt / 200))} min read",
        "paragraphs": paras[:24],
        "schema_type": "NewsArticle",
        "written_at": now_iso,
        "image": pub_img,
        "image_credit": credit,
        "niche_source_url": source_url,
        "niche_seo": {
            "primary_keyword": primary_kw,
            "secondary_keywords": secondary_kws,
            "cluster": cluster_id,
            "pillar_guide": pillar_guide,
            "target_slug": target_slug,
            "seo_title": seo_title,
        },
    }
    if seo_title:
        report_obj["seo_title"] = seo_title
    tasl = {
        "image_source_url": (args.source_url or "").strip(),
        "image_license_name": (args.license_name or "").strip(),
        "image_license_url": (args.license_url or "").strip(),
    }
    for k, v in tasl.items():
        if v:
            new_entry[k] = v
            report_obj[k] = v

    news_path = Path("data/news.json")
    arts_path = Path("data/articles.json")
    news = json.loads(news_path.read_text(encoding="utf-8"))
    articles_map = json.loads(arts_path.read_text(encoding="utf-8"))

    arr = news.get("articles", [])
    arr.insert(min(3, len(arr)), new_entry)
    news["articles"] = arr
    news_path.write_text(json.dumps(news, indent=2, ensure_ascii=False), encoding="utf-8")

    articles_map[synthetic_url] = report_obj
    arts_path.write_text(json.dumps(articles_map, indent=2, ensure_ascii=False), encoding="utf-8")

    log_entry = {
        "date": today_utc,
        "url": synthetic_url,
        "source_url": source_url,
        "headline": headline[:110],
        "event_title": event_title,
        "primary_keyword": primary_kw,
        "target_slug": target_slug,
        "cluster": cluster_id,
    }
    log.append(log_entry)
    log_path.write_text(json.dumps(log[-365:], indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"[NICHE SEO OK] Published {synthetic_url} | cluster={cluster_id} | words={word_cnt} | img={pub_img}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Antigravity U.S. Readiness SEO Publisher")
    parser.add_argument("--status", action="store_true", help="Check today's UTC status and list candidates")
    parser.add_argument("--publish", action="store_true", help="Validate and publish an article JSON + real photo")
    parser.add_argument("--input", default="", help="Path to article JSON file")
    parser.add_argument("--image", default="", help="Path to downloaded real photograph")
    parser.add_argument("--credit", default="", help="Verified photo credit string")
    parser.add_argument("--source-url", default="", help="Original photo source URL (TASL)")
    parser.add_argument("--license-name", default="", help="License short name (TASL)")
    parser.add_argument("--license-url", default="", help="License URL (TASL)")
    parser.add_argument("--force", action="store_true", help="Allow publishing even if today_utc already exists")
    args = parser.parse_args()

    if args.status:
        return cmd_status()
    if args.publish:
        return cmd_publish(args)
    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

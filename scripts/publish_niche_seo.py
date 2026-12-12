#!/usr/bin/env python3
"""
Antigravity-driven U.S. Readiness Niche SEO Publisher (1 article per UTC day).

Modes:
  --status
      Check if today's UTC Readiness SEO article is already published.
      If not, print top 8 eligible non-sponsored breaking events from data/news.json.

  --publish --input <article.json> --image <photo_file> --credit <credit_str>
            [--source-url <url>] [--license-name <name>] [--license-url <url>] [--force]
      Validate article quality via editorial_guard, process & grade real photo (1200x675),
      record 7-day dHash, and insert into data/news.json, data/articles.json, data/niche_seo_log.json.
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
        candidates.append((score_story(a), a))

    candidates.sort(key=lambda x: x[0], reverse=True)
    plan = build_keyword_plan.load_keyword_plan()
    queued_kws = [k for k in (plan.get("keywords") or []) if k.get("status") == "queued"]
    print(f"NEEDS_ARTICLE {today_utc}")
    for idx, (sc, a) in enumerate(candidates[:8], start=1):
        print(f"{idx}. [score={sc}] ({a.get('category', '')}) [{a.get('source', '')}] {a.get('title', '')}")
        print(f"   url: {a.get('url', '')}")
        print(f"   summary: {a.get('summary', '')}")
    if queued_kws:
        print("\nTOP_KEYWORD_PLAN_TARGETS:")
        for idx, k in enumerate(queued_kws[:5], start=1):
            print(f"  {idx}. {k.get('primary_keyword')} | slug={k.get('target_slug')} | pillar={k.get('pillar_guide')}")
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
    byline = str(payload.get("byline", "MWN U.S. Readiness Desk")).strip() or "MWN U.S. Readiness Desk"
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
    cluster_id = str(payload.get("cluster") or "").strip()
    pillar_guide = str(payload.get("pillar_guide") or "").strip()
    target_slug = str(payload.get("target_slug") or (build_keyword_plan.keyword_slug(primary_kw) if primary_kw else "")).strip()

    if primary_kw and build_keyword_plan.is_commercial_keyword(primary_kw):
        print("[NICHE SEO REJECT] Commercial/product-review keyword blocked (reserved for elesurvivor.com).", file=sys.stderr)
        return 1
    if not args.force and target_slug and target_slug in _used_seo_slugs(log):
        print(f"[NICHE SEO REJECT] Duplicate SEO slug across pipelines: {target_slug}", file=sys.stderr)
        return 1

    paras = [eg.strip_markdown(p) for p in raw_paras if isinstance(p, str) and len(p.strip()) > 10]
    failures = eg.check_article_quality(paras, min_words=800, min_paragraphs=6)
    if failures:
        print(f"[NICHE SEO REJECT] Quality gate failed: {'; '.join(failures)}", file=sys.stderr)
        return 1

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
    report_obj = {
        "byline": byline,
        "read_time": f"{max(2, round(word_cnt / 200))} min read",
        "paragraphs": paras[:24],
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
        },
    }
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
    }
    log.append(log_entry)
    log_path.write_text(json.dumps(log[-365:], indent=2, ensure_ascii=False), encoding="utf-8")
    if primary_kw:
        build_keyword_plan.mark_keyword_published(primary_kw, synthetic_url)

    print(f"[NICHE SEO OK] Published {synthetic_url} | words={word_cnt} | img={pub_img}")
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

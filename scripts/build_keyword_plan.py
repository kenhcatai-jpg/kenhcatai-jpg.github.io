#!/usr/bin/env python3
"""
Google-Data-Driven Keyword Planner for MWN Readiness SEO.

Collects real U.S. search demand from:
1. Google Search Console (GSC) striking-distance queries (pos 5-30, impressions >= 2)
2. Google Trends US RSS (weather, blackout, grid, disaster, emergency spikes)
3. Google Autocomplete (Suggest) US across 5 U.S. Readiness Topic Clusters

Strictly filters OUT commercial/product-review/buying keywords to avoid
cannibalizing elesurvivor.com, keeping only Informational / Problem-Aware
and State/Season Readiness keywords.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

import editorial_guard as eg
import ga4_learning

PLAN_PATH = Path("data/keyword_plan.json")
STATE_PATH = Path("data/evergreen_seo_state.json")
NICHE_LOG_PATH = Path("data/niche_seo_log.json")
NEWS_PATH = Path("data/news.json")
SLUGS_PATH = Path("data/slugs.json")

GSC_METRICS_URL = "https://raw.githubusercontent.com/kenhcatai-jpg/mwn-reels-studio/main/data/gsc_metrics.json"
LOCAL_GSC_PATH = Path("../mwn-reels-studio/data/gsc_metrics.json")
TOPIC_WEIGHTS_URL = "https://raw.githubusercontent.com/kenhcatai-jpg/mwn-reels-studio/main/data/topic_weights.json"

GSC_POS_MIN = 5.0
GSC_POS_MAX = 30.0
GSC_MIN_IMPRESSIONS = int(os.environ.get("GSC_MIN_IMPRESSIONS", "2"))

_UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
_BRAND_QUERY_RE = re.compile(r"\b(?:mwn|mwnwire|meridian\s+world\s+news|dashboard|alerts\.html)\b", re.I)

_COMMERCIAL_RE = re.compile(
    r"\b(?:"
    r"best|top\s*\d+|reviews?|vs\.?|versus|compare|comparison|buy|buying|"
    r"cheap|cheapest|budget|prices?|cost|deals?|discounts?|coupons?|for\s+sale|"
    r"amazon|walmart|home\s+depot|costco|rei|target|shop|store|order|"
    r"brands?|rated|worth\s+it|kit\s+for\s+sale|"
    r"jackery|bluetti|ecoflow|anker\s+solix|goal\s+zero|generac|lifestraw|sawyer|berkey"
    r")\b",
    re.I,
)

_INFORMATIONAL_RE = re.compile(
    r"\b(?:"
    r"how\s+to|how\s+long|how\s+much|how\s+many|how\s+far|how\s+deep|"
    r"what\s+to|when\s+to|why|can\s+you|should\s+you|"
    r"checklist|tips|guide|plan|rules?|steps?|prepare|prep|survive|"
    r"without\s+power|power\s+outage|blackout|boil\s+water|evacuation|"
    r"winter\s+storm|ice\s+storm|freeze|hurricane|flood|wildfire|tornado|"
    r"safety|emergency|rolling\s+blackout|grid\s+outage|outage"
    r")\b",
    re.I,
)

_TREND_READINESS_RE = re.compile(
    r"\b(?:"
    r"storm|hurricane|tornado|blizzard|freeze|ice\s+storm|blackout|power\s+outage|"
    r"outage|wildfire|flood|heat\s+wave|earthquake|evacuation|boil\s+water|"
    r"fema|nws|ercot|grid|winter\s+weather|drought|cyberattack"
    r")\b",
    re.I,
)

CLUSTERS: dict[str, dict] = {
    "blackout_72h": {
        "pillar_guide": "/guides/best-72-hour-blackout-power-outage-kit.html",
        "default_states": ["texas", "california"],
        "photo_query": "home power outage flashlight emergency preparedness",
        "official_refs": "FEMA 72-hour readiness baseline, CDC carbon monoxide 20-foot generator rule, USDA 4-hour fridge rule",
        "seeds": [
            "how long does food last without power",
            "how to prepare for a power outage",
            "home backup power checklist",
            "rolling blackout preparation tips",
            "72 hour blackout kit for apartment",
            "how to keep insulin cold during power outage",
            "how to open electric garage door during power outage",
            "storm outage tips by state",
        ],
    },
    "winter_freeze": {
        "pillar_guide": "/guides/winter-freeze-ice-storm-home-survival-kit.html",
        "default_states": ["texas", "minnesota"],
        "photo_query": "winter storm snow power lines neighborhood",
        "official_refs": "FEMA single warm-room insulation, Red Cross faucet drip guidance, NWS winter storm safety",
        "seeds": [
            "how to prepare for winter blackout",
            "how to keep pipes from freezing without power",
            "how to heat a house during a winter power outage",
            "texas winter blackout preparation",
            "what to keep in car for winter blizzard",
            "how to thaw frozen pipes safely",
        ],
    },
    "hurricane_gobag": {
        "pillar_guide": "/guides/hurricane-severe-storm-evacuation-go-bag-checklist.html",
        "default_states": ["florida", "louisiana"],
        "photo_query": "emergency evacuation go bag backpack flashlight",
        "official_refs": "FEMA 72-hour go-bag checklist, NWS Turn Around Don't Drown 6-inch & 12-inch flood rules",
        "seeds": [
            "florida hurricane power outage checklist",
            "hurricane evacuation go bag checklist",
            "california wildfire evacuation checklist",
            "how deep is too deep to drive through flood water",
            "what to pack for emergency evacuation",
        ],
    },
    "water_filtration": {
        "pillar_guide": "/guides/emergency-water-filtration-storage-guide.html",
        "default_states": ["louisiana", "arizona"],
        "photo_query": "emergency drinking water storage bottles",
        "official_refs": "FEMA 1 gallon per person per day baseline, CDC 1-minute rolling boil advisory rule",
        "seeds": [
            "how to boil water during power outage",
            "how much emergency water to store per person",
            "how to prepare baby formula during power outage",
            "how to purify water in an emergency without power",
        ],
    },
    "solar_power_bank": {
        "pillar_guide": "/guides/solar-power-bank-emergency-charging-guide.html",
        "default_states": ["california", "texas"],
        "photo_query": "portable solar panel charging power bank outdoor",
        "official_refs": "Peak sun-hours derating, DC vs AC inverter efficiency, NWS offline alert caching",
        "seeds": [
            "how to run cpap during power outage",
            "how many watts solar panel to charge power bank",
            "how to make cell phone battery last during power outage",
            "ercot rolling blackout tips",
        ],
    },
}


def keyword_slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return re.sub(r"-+", "-", s)[:64].strip("-")


def is_commercial_keyword(kw: str) -> bool:
    return bool(_COMMERCIAL_RE.search(kw or ""))


def _detect_states(text: str, default_states: list[str]) -> list[str]:
    found: list[str] = []
    for _, href, pat in ga4_learning.US_STATE_ALERTS:
        if pat.search(text or ""):
            slug = href.removeprefix("/alerts/").removesuffix(".html")
            if slug not in found:
                found.append(slug)
            if len(found) >= 2:
                break
    return found or list(default_states[:2])


def classify_intent(kw: str) -> str | None:
    q = re.sub(r"\s+", " ", (kw or "").strip())
    if len(q) < 8 or _BRAND_QUERY_RE.search(q) or is_commercial_keyword(q):
        return None
    has_state = any(pat.search(q) for _, _, pat in ga4_learning.US_STATE_ALERTS) or bool(
        re.search(r"\b(?:by\s+state|ercot|caiso|pjm|winter|summer|hurricane\s+season|blizzard)\b", q, re.I)
    )
    if has_state and _INFORMATIONAL_RE.search(q):
        return "state_season_readiness"
    if _INFORMATIONAL_RE.search(q):
        return "informational_problem_aware"
    if has_state and _TREND_READINESS_RE.search(q):
        return "state_season_readiness"
    return None


def _match_cluster(text: str, fallback: str = "blackout_72h") -> str:
    low = (text or "").lower()
    if any(k in low for k in ("pipe", "freeze", "frozen", "winter", "blizzard", "snow", "heat a house", "ice storm")):
        return "winter_freeze"
    if any(k in low for k in ("hurricane", "evacuat", "wildfire", "flood", "go bag", "tornado")):
        return "hurricane_gobag"
    if any(k in low for k in ("water", "boil", "formula", "purify", "filtration")):
        return "water_filtration"
    if any(k in low for k in ("solar", "watt", "cpap", "phone battery", "charging", "ercot")):
        return "solar_power_bank"
    return fallback


def _fetch_json_safe(url: str, timeout: int = 8) -> dict | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": _UA})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def fetch_google_suggest_us(query: str, timeout: int = 8) -> list[str]:
    url = "https://suggestqueries.google.com/complete/search?client=firefox&hl=en&gl=us&q=" + urllib.parse.quote(query)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": _UA})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        if isinstance(payload, list) and len(payload) > 1 and isinstance(payload[1], list):
            return [re.sub(r"\s+", " ", str(x).strip()) for x in payload[1] if str(x).strip()]
    except Exception:
        pass
    return []


def fetch_google_trends_us(timeout: int = 8) -> list[dict]:
    url = "https://trends.google.com/trending/rss?geo=US"
    items: list[dict] = []
    try:
        req = urllib.request.Request(url, headers={"User-Agent": _UA})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
        root = ET.fromstring(raw)
        ns = {"ht": "https://trends.google.com/trending/rss"}
        for item in root.findall("./channel/item"):
            title = (item.findtext("title") or "").strip()
            traffic = (item.findtext("ht:approx_traffic", namespaces=ns) or "").strip()
            news_title = (item.findtext("ht:news_item/ht:news_item_title", namespaces=ns) or "").strip()
            blob = f"{title} {news_title}"
            if title and _TREND_READINESS_RE.search(blob):
                items.append({"title": title, "traffic": traffic, "news_title": news_title})
    except Exception:
        pass
    return items


def _load_existing_published() -> tuple[set[str], list[tuple[str, float | None]]]:
    used_slugs: set[str] = set()
    titles: list[tuple[str, float | None]] = []

    if SLUGS_PATH.exists():
        try:
            slugs_map = json.loads(SLUGS_PATH.read_text(encoding="utf-8"))
            if isinstance(slugs_map, dict):
                for rel in slugs_map.values():
                    stem = Path(str(rel)).stem
                    stem = re.sub(r"-[0-9a-f]{6}$", "", stem, flags=re.I)
                    if stem:
                        used_slugs.add(stem.lower())
        except Exception:
            pass

    if STATE_PATH.exists():
        try:
            st = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            for p in st.get("published") or []:
                ts = eg.parse_iso_ts(str(p.get("published_at") or ""))
                for k in (p.get("keyword", ""), p.get("headline", ""), p.get("target_slug", "")):
                    if k:
                        used_slugs.add(keyword_slug(str(k)))
                        titles.append((str(k), ts))
        except Exception:
            pass

    if NICHE_LOG_PATH.exists():
        try:
            log = json.loads(NICHE_LOG_PATH.read_text(encoding="utf-8"))
            if isinstance(log, list):
                for entry in log:
                    ts = eg.parse_iso_ts(f"{entry.get('date', '')}T12:00:00+00:00") if entry.get("date") else None
                    for k in (entry.get("primary_keyword", ""), entry.get("headline", ""), entry.get("event_title", "")):
                        if k:
                            used_slugs.add(keyword_slug(str(k)))
                            titles.append((str(k), ts))
        except Exception:
            pass

    if NEWS_PATH.exists():
        try:
            news = json.loads(NEWS_PATH.read_text(encoding="utf-8"))
            for a in news.get("articles") or []:
                if a.get("category") == "Readiness" and a.get("title"):
                    used_slugs.add(keyword_slug(str(a["title"])))
                    titles.append((str(a["title"]), eg.parse_iso_ts(str(a.get("published_at") or ""))))
        except Exception:
            pass

    return used_slugs, titles


def _make_title(kw: str) -> str:
    clean = re.sub(r"\s+", " ", kw.strip()).rstrip("?.!")
    title = clean.title()
    if clean.lower().startswith(("how ", "what ", "when ", "why ", "can ", "should ")):
        return (title + "?")[:100]
    return f"{title}: Practical U.S. Household Guide"[:100]


def _build_entry(
    primary_kw: str,
    secondary_kws: list[str],
    intent: str,
    source: str,
    cluster_id: str,
    priority_score: float,
    used_slugs: set[str],
    existing_titles: list[tuple[str, float | None]],
    extra: dict | None = None,
) -> dict:
    cfg = CLUSTERS[cluster_id]
    slug = keyword_slug(primary_kw)
    now_ts = time.time()
    is_dup, _ = eg.is_duplicate_topic(primary_kw, now_ts, existing_titles, window_hours=24.0 * 45.0)
    status = "published" if (slug in used_slugs or is_dup) else "queued"
    entry = {
        "id": slug,
        "target_slug": slug,
        "primary_keyword": primary_kw,
        "secondary_keywords": secondary_kws[:5],
        "intent": intent,
        "source": source,
        "cluster": cluster_id,
        "pillar_guide": cfg["pillar_guide"],
        "target_alert_states": _detect_states(primary_kw, cfg["default_states"]),
        "suggested_title": _make_title(primary_kw),
        "photo_query": f"{primary_kw} {cfg['photo_query']}".strip()[:90],
        "official_refs": cfg["official_refs"],
        "priority_score": round(priority_score, 2),
        "status": status,
    }
    if extra:
        entry.update(extra)
    return entry


def load_keyword_plan(path: Path = PLAN_PATH) -> dict:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def mark_keyword_published(keyword_or_slug: str, url: str = "", path: Path = PLAN_PATH) -> bool:
    plan = load_keyword_plan(path)
    items = plan.get("keywords") or []
    target_slug = keyword_slug(keyword_or_slug)
    changed = False
    for item in items:
        if item.get("target_slug") == target_slug or item.get("primary_keyword", "").lower() == keyword_or_slug.lower():
            item["status"] = "published"
            if url:
                item["published_url"] = url
            item["published_at"] = datetime.now(timezone.utc).isoformat()
            changed = True
    if changed:
        plan["updated_at"] = datetime.now(timezone.utc).isoformat()
        path.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
    return changed


def refresh_keyword_plan(
    max_age_hours: float = 0.0,
    max_keywords: int = 60,
    dry_run: bool = False,
    path: Path = PLAN_PATH,
) -> dict:
    existing = load_keyword_plan(path)
    if max_age_hours > 0 and existing.get("updated_at"):
        ts = eg.parse_iso_ts(str(existing["updated_at"]))
        if ts is not None and (time.time() - ts) < max_age_hours * 3600.0 and existing.get("keywords"):
            return existing

    used_slugs, existing_titles = _load_existing_published()
    gsc_data = _fetch_json_safe(GSC_METRICS_URL)
    if not gsc_data and LOCAL_GSC_PATH.exists():
        try:
            gsc_data = json.loads(LOCAL_GSC_PATH.read_text(encoding="utf-8"))
        except Exception:
            gsc_data = None
    tw_data = _fetch_json_safe(TOPIC_WEIGHTS_URL)
    cat_weights = (tw_data or {}).get("category_weights") or {}
    readiness_boost = max(0.85, min(1.35, float(cat_weights.get("Readiness", 1.0) or 1.0)))

    entries_by_slug: dict[str, dict] = {}
    excluded_commercial = 0

    # 1. GSC striking-distance opportunities (pos 5-30, impressions >= 2)
    if isinstance(gsc_data, dict) and gsc_data.get("has_data"):
        windows = gsc_data.get("windows") or {}
        for win_name in ("28d", "7d"):
            for row in (windows.get(win_name) or {}).get("top_queries") or []:
                q = re.sub(r"\s+", " ", str(row.get("query") or "").strip())
                if is_commercial_keyword(q):
                    excluded_commercial += 1
                    continue
                intent = classify_intent(q)
                if not intent:
                    continue
                impr = int(row.get("impressions") or 0)
                pos = float(row.get("position") or 0.0)
                if impr < GSC_MIN_IMPRESSIONS or not (GSC_POS_MIN <= pos <= GSC_POS_MAX):
                    continue
                slug = keyword_slug(q)
                if slug in entries_by_slug:
                    continue
                sug = [s for s in fetch_google_suggest_us(q) if s.lower() != q.lower() and classify_intent(s)]
                time.sleep(0.15)
                score = (100.0 + impr * 2.0 + max(0.0, 31.0 - pos)) * readiness_boost
                entries_by_slug[slug] = _build_entry(
                    q, sug, intent, "gsc_opportunity", _match_cluster(q), score,
                    used_slugs, existing_titles,
                    extra={"gsc_position": round(pos, 2), "gsc_impressions": impr},
                )

    # 2. Google Trends US (readiness/weather/grid spikes)
    for tr in fetch_google_trends_us():
        q = tr["title"]
        if is_commercial_keyword(q):
            excluded_commercial += 1
            continue
        sug_raw = fetch_google_suggest_us(f"{q} how to prepare")
        time.sleep(0.15)
        sug = [s for s in sug_raw if classify_intent(s)]
        primary = sug[0] if sug else f"how to prepare for {q.lower()}"
        intent = classify_intent(primary) or "state_season_readiness"
        slug = keyword_slug(primary)
        if slug not in entries_by_slug:
            entries_by_slug[slug] = _build_entry(
                primary, [s for s in sug[1:] if s.lower() != primary.lower()],
                intent, "google_trends_us", _match_cluster(primary), 85.0 * readiness_boost,
                used_slugs, existing_titles,
                extra={"trend_topic": q, "trend_traffic": tr.get("traffic", "")},
            )

    # 3. Google Suggest US across all 5 Readiness Clusters
    cluster_pools: dict[str, list[str]] = {cid: [] for cid in CLUSTERS}
    for cid, cfg in CLUSTERS.items():
        for seed in cfg["seeds"]:
            raw_list = fetch_google_suggest_us(seed)
            time.sleep(0.15)
            valid_list: list[str] = []
            for s in raw_list:
                if is_commercial_keyword(s):
                    excluded_commercial += 1
                    continue
                if classify_intent(s):
                    valid_list.append(s)
                    if s not in cluster_pools[cid]:
                        cluster_pools[cid].append(s)

            primary = valid_list[0] if valid_list else seed
            intent = classify_intent(primary) or "informational_problem_aware"
            slug = keyword_slug(primary)
            if slug in entries_by_slug:
                continue
            secondaries = [s for s in valid_list[1:] if s.lower() != primary.lower()]
            state_bonus = 8.0 if intent == "state_season_readiness" else 0.0
            score = (60.0 + len(valid_list) * 1.5 + state_bonus) * readiness_boost
            entries_by_slug[slug] = _build_entry(
                primary, secondaries, intent, "google_suggest_us", cid, score,
                used_slugs, existing_titles,
            )

    # Ensure every entry has 3-5 secondary keywords from its cluster pool
    for item in entries_by_slug.values():
        secs = list(dict.fromkeys(item.get("secondary_keywords") or []))
        p_low = item["primary_keyword"].lower()
        for cand in cluster_pools.get(item["cluster"], []):
            if len(secs) >= 5:
                break
            if cand.lower() != p_low and cand not in secs:
                secs.append(cand)
        item["secondary_keywords"] = secs[:5]

    ranked = sorted(
        entries_by_slug.values(),
        key=lambda x: (0 if x["status"] == "queued" else 1, -float(x["priority_score"])),
    )[:max_keywords]

    if not ranked and existing.get("keywords"):
        return existing

    plan = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "policy": {
            "mwn_intent": ["informational_problem_aware", "state_season_readiness"],
            "excluded_commercial_for": "elesurvivor.com",
            "gsc_thresholds": {"pos_min": GSC_POS_MIN, "pos_max": GSC_POS_MAX, "min_impressions": GSC_MIN_IMPRESSIONS},
        },
        "stats": {
            "total": len(ranked),
            "queued": sum(1 for x in ranked if x["status"] == "queued"),
            "published": sum(1 for x in ranked if x["status"] == "published"),
            "excluded_commercial": excluded_commercial,
        },
        "keywords": ranked,
    }
    if not dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
    return plan


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Google-data-driven MWN Readiness Keyword Plan")
    parser.add_argument("--refresh-if-stale", type=float, default=0.0, help="Only refresh if older than N hours")
    parser.add_argument("--max-keywords", type=int, default=60, help="Max keywords to keep in plan")
    parser.add_argument("--top", type=int, default=15, help="Print top N queued keywords")
    parser.add_argument("--dry-run", action="store_true", help="Do not write data/keyword_plan.json")
    args = parser.parse_args()

    plan = refresh_keyword_plan(
        max_age_hours=args.refresh_if_stale,
        max_keywords=args.max_keywords,
        dry_run=args.dry_run,
    )
    stats = plan.get("stats") or {}
    print(
        f"[KEYWORD PLAN] total={stats.get('total', 0)} queued={stats.get('queued', 0)} "
        f"published={stats.get('published', 0)} excluded_commercial={stats.get('excluded_commercial', 0)}"
    )
    queued = [k for k in (plan.get("keywords") or []) if k.get("status") == "queued"]
    for idx, k in enumerate(queued[: args.top], start=1):
        print(
            f"{idx:2d}. [{k['source']}] ({k['cluster']} -> {k['pillar_guide']}) "
            f"{k['primary_keyword']} | slug={k['target_slug']} | sec={len(k['secondary_keywords'])}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

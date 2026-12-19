#!/usr/bin/env python3
"""
Evergreen Long-tail Keyword SEO Writer for MWN Readiness (2-3 articles/week).

Modes:
  python3 scripts/write_evergreen_seo.py               # Scheduled run (respects 2-3/week cadence gate)
  python3 scripts/write_evergreen_seo.py --dry-run     # Check cadence, GSC & backlog selection without writing
  python3 scripts/write_evergreen_seo.py --status      # Print weekly count & GSC position 8-25 candidates
  python3 scripts/write_evergreen_seo.py --force       # Bypass cadence gate (or set FORCE_EVERGREEN=true)
  python3 scripts/write_evergreen_seo.py --topic "..." # Force specific keyword/question
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import build_keyword_plan
import build_seo
import editorial_guard as eg
import ga4_learning
import media_engine

GSC_METRICS_URL = "https://raw.githubusercontent.com/kenhcatai-jpg/mwn-reels-studio/main/data/gsc_metrics.json"
TOPIC_WEIGHTS_URL = "https://raw.githubusercontent.com/kenhcatai-jpg/mwn-reels-studio/main/data/topic_weights.json"

STATE_PATH = Path("data/evergreen_seo_state.json")
NEWS_PATH = Path("data/news.json")
ARTICLES_PATH = Path("data/articles.json")
NICHE_LOG_PATH = Path("data/niche_seo_log.json")
DRAFT_PATH = Path("data/draft_articles.json")

MAX_PER_WEEK = 3
MIN_INTERVAL_HOURS = 44.0
CATCHUP_INTERVAL_HOURS = 60.0
PREFERRED_WEEKDAYS_UTC = (1, 3, 5)  # Tue, Thu, Sat

GSC_POS_MIN = 5.0
GSC_POS_MAX = 30.0
GSC_MIN_IMPRESSIONS = int(os.environ.get("GSC_MIN_IMPRESSIONS", "2"))

RAW_KEYS = os.environ.get("GEMINI_API_KEYS", "") or os.environ.get("GEMINI_API_KEY", "")
API_KEYS = list(dict.fromkeys(k.strip() for k in RAW_KEYS.split(",") if k.strip()))
MODEL = os.environ.get("GEMINI_MODEL", "gemini-4-hydrogen")
MODEL_CHAIN = eg.build_model_chain(MODEL)

_UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
_BRAND_QUERY_RE = re.compile(r"\b(?:mwn|mwnwire|meridian\s+world\s+news|dashboard|alerts\.html)\b", re.I)

EVERGREEN_BACKLOG: list[dict] = [
    {
        "id": "food-safety-power-outage-4-hour-rule",
        "pillar": "food_safety",
        "keyword": "how long does food last in fridge without power",
        "question_title": "How Long Does Food Last in the Fridge Without Power? USDA 4-Hour & Freezer Rules",
        "default_guide": "/guides/best-72-hour-blackout-power-outage-kit.html",
        "example_states": ["Texas", "Florida"],
        "photo_query": "open refrigerator kitchen power outage food safety",
        "official_refs": "USDA FSIS and FEMA 4-hour refrigerator rule, 48-hour full freezer rule, 40°F threshold",
    },
    {
        "id": "prevent-pipes-freezing-winter-blackout",
        "pillar": "winter_pipes",
        "keyword": "how to keep pipes from freezing when power is out",
        "question_title": "How to Keep Pipes From Freezing When Power Is Out: Step-by-Step Winter Plan",
        "default_guide": "/guides/winter-freeze-ice-storm-home-survival-kit.html",
        "example_states": ["Texas", "Minnesota"],
        "photo_query": "frozen winter water pipe faucet snow house",
        "official_refs": "Red Cross and FEMA faucet drip guidance, main water shut-off valve, cabinet doors",
    },
    {
        "id": "cpap-backup-power-blackout-sizing",
        "pillar": "medical_power",
        "keyword": "how to run a cpap machine during a power outage",
        "question_title": "How to Run a CPAP Machine During a Power Outage: Battery Size & Watt-Hour Math",
        "default_guide": "/guides/solar-power-bank-emergency-charging-guide.html",
        "example_states": ["California", "Texas"],
        "photo_query": "portable power station battery backup home",
        "official_refs": "DC vs AC inverter efficiency, humidifier wattage impact, utility medical baseline programs",
    },
    {
        "id": "solar-power-bank-wattage-calculation",
        "pillar": "solar_sizing",
        "keyword": "how many watts solar panel to charge power bank",
        "question_title": "How Many Watts Does a Portable Solar Panel Need for a Blackout? Real Sizing Math",
        "default_guide": "/guides/solar-power-bank-emergency-charging-guide.html",
        "example_states": ["Arizona", "California"],
        "photo_query": "portable folding solar panel outdoor sunlight",
        "official_refs": "Peak sun-hours, winter cloud derating, Wh vs mAh conversion, LiFePO4 battery sizing",
    },
    {
        "id": "flash-flood-driving-safety-rules",
        "pillar": "flood_driving",
        "keyword": "how deep is too deep to drive through flood water",
        "question_title": "How Deep Is Too Deep to Drive Through Flood Water? NWS 6-Inch & 12-Inch Rules",
        "default_guide": "/guides/hurricane-severe-storm-evacuation-go-bag-checklist.html",
        "example_states": ["Arizona", "Texas", "Florida"],
        "photo_query": "car driving flooded street heavy rain storm",
        "official_refs": "NWS Turn Around Don't Drown, 6 inches loss of control, 12 inches floating cars",
    },
    {
        "id": "blizzard-single-warm-room-grid-outage",
        "pillar": "winter_grid",
        "keyword": "how to heat a house during a winter power outage safely",
        "question_title": "How to Heat a House Safely During a Winter Power Outage Without Carbon Monoxide Risk",
        "default_guide": "/guides/winter-freeze-ice-storm-home-survival-kit.html",
        "example_states": ["New York", "Michigan"],
        "photo_query": "snowy winter storm neighborhood power lines",
        "official_refs": "FEMA single warm-room insulation, CDC carbon monoxide 20-foot generator rule",
    },
    {
        "id": "boil-water-advisory-blackout-steps",
        "pillar": "water_safety",
        "keyword": "how to boil water during a power outage",
        "question_title": "How to Boil Water During a Power Outage: CDC 1-Minute Rule & Safe Off-Grid Options",
        "default_guide": "/guides/emergency-water-filtration-storage-guide.html",
        "example_states": ["Louisiana", "North Carolina"],
        "photo_query": "camp stove boiling water pot outdoor",
        "official_refs": "CDC 1-minute rolling boil (3 minutes above 6,500 ft), outdoor-only stove safety",
    },
    {
        "id": "insulin-refrigeration-without-electricity",
        "pillar": "medical_power",
        "keyword": "how to keep insulin cold during a power outage",
        "question_title": "How to Keep Insulin Cold During a Power Outage: FDA & CDC Storage Timelines",
        "default_guide": "/guides/best-72-hour-blackout-power-outage-kit.html",
        "example_states": ["Florida", "Arizona"],
        "photo_query": "medical cooler insulin vial ice pack",
        "official_refs": "FDA 28-day room-temp rule vs never freezing insulin, cooler ice-pack separation",
    },
    {
        "id": "generator-carbon-monoxide-safe-distance",
        "pillar": "grid_safety",
        "keyword": "how far should a portable generator be from a house",
        "question_title": "How Far Should a Portable Generator Be From Your House? CDC 20-Foot Safety Rule",
        "default_guide": "/guides/best-72-hour-blackout-power-outage-kit.html",
        "example_states": ["Texas", "Florida"],
        "photo_query": "portable gas generator outdoor yard",
        "official_refs": "CDC & CPSC 20-foot minimum clearance, exhaust direction, battery CO alarms",
    },
    {
        "id": "apartment-72-hour-blackout-kit",
        "pillar": "urban_prep",
        "keyword": "72 hour blackout kit for apartment dwellers",
        "question_title": "72-Hour Blackout Kit for Apartment Dwellers: Safe Power, Water & Heat Without a Generator",
        "default_guide": "/guides/best-72-hour-blackout-power-outage-kit.html",
        "example_states": ["New York", "Illinois"],
        "photo_query": "apartment building city blackout night",
        "official_refs": "No fuel generators indoors/balconies, bathtub water liner, indoor-safe LiFePO4 battery",
    },
    {
        "id": "thaw-frozen-pipes-safely-no-burst",
        "pillar": "winter_pipes",
        "keyword": "how to thaw frozen pipes safely without bursting",
        "question_title": "How to Thaw Frozen Pipes Safely Without Bursting: What Works and What Causes Cracks",
        "default_guide": "/guides/winter-freeze-ice-storm-home-survival-kit.html",
        "example_states": ["Minnesota", "Ohio"],
        "photo_query": "plumber inspecting copper water pipes basement",
        "official_refs": "Open faucet first, never use open flame/torch, shut-off valve readiness",
    },
    {
        "id": "winter-car-emergency-kit-stranded",
        "pillar": "winter_grid",
        "keyword": "what to keep in car for winter blizzard emergency",
        "question_title": "What to Keep in Your Car for a Winter Blizzard: Stranded Highway Survival Checklist",
        "default_guide": "/guides/winter-freeze-ice-storm-home-survival-kit.html",
        "example_states": ["Michigan", "Colorado"],
        "photo_query": "car snowstorm winter highway traffic",
        "official_refs": "NWS tailpipe snow-clearing rule, 10-min/hr heater run, jump starter & traction",
    },
    {
        "id": "emergency-water-storage-per-person",
        "pillar": "water_safety",
        "keyword": "how much emergency water to store per person",
        "question_title": "How Much Emergency Water to Store Per Person: FEMA 1-Gallon Baseline vs Real Heat Demand",
        "default_guide": "/guides/emergency-water-filtration-storage-guide.html",
        "example_states": ["Arizona", "California"],
        "photo_query": "bottled water jugs emergency storage shelf",
        "official_refs": "FEMA 1 gallon/person/day for 3-14 days, extra for heat, infants, and pets",
    },
    {
        "id": "rolling-blackout-ercot-pjm-prep",
        "pillar": "grid_safety",
        "keyword": "how to prepare for rolling blackouts in summer or winter",
        "question_title": "How to Prepare Your Home for Rolling Blackouts: ERCOT, PJM & CAISO Grid Alert Steps",
        "default_guide": "/guides/best-72-hour-blackout-power-outage-kit.html",
        "example_states": ["Texas", "California"],
        "photo_query": "electrical power grid substation transmission lines",
        "official_refs": "Pre-cooling/pre-heating home, surge protectors for compressor appliances, 80% phone charge",
    },
    {
        "id": "hurricane-evacuation-15-minute-go-bag",
        "pillar": "hurricane_prep",
        "keyword": "hurricane evacuation go bag checklist 72 hours",
        "question_title": "Hurricane Evacuation Go-Bag Checklist: What to Pack for a 15-Minute Departure",
        "default_guide": "/guides/hurricane-severe-storm-evacuation-go-bag-checklist.html",
        "example_states": ["Florida", "South Carolina"],
        "photo_query": "emergency backpack go bag flashlight supplies",
        "official_refs": "FEMA 72-hour go-bag, waterproof documents, small-bill cash, half-tank fuel rule",
    },
    {
        "id": "cell-phone-battery-blackout-settings",
        "pillar": "comms_power",
        "keyword": "how to make cell phone battery last during power outage",
        "question_title": "How to Make Your Cell Phone Battery Last 3+ Days During a Power Outage",
        "default_guide": "/guides/solar-power-bank-emergency-charging-guide.html",
        "example_states": ["North Carolina", "Texas"],
        "photo_query": "smartphone charging portable power bank cable",
        "official_refs": "Low Power Mode, airplane mode between check-ins, offline NWS alert caching, NOAA radio",
    },
    {
        "id": "infant-formula-water-power-outage",
        "pillar": "food_safety",
        "keyword": "how to prepare baby formula during a power outage",
        "question_title": "How to Prepare Baby Formula Safely During a Power Outage or Boil-Water Advisory",
        "default_guide": "/guides/emergency-water-filtration-storage-guide.html",
        "example_states": ["Louisiana", "Florida"],
        "photo_query": "baby bottle feeding kitchen counter",
        "official_refs": "CDC ready-to-feed liquid formula, boiled-and-cooled water, 2-hour room-temp limit",
    },
    {
        "id": "garage-door-manual-release-blackout",
        "pillar": "grid_safety",
        "keyword": "how to open electric garage door during power outage",
        "question_title": "How to Open an Electric Garage Door Safely During a Power Outage Without Damaging It",
        "default_guide": "/guides/best-72-hour-blackout-power-outage-kit.html",
        "example_states": ["Texas", "Ohio"],
        "photo_query": "residential house garage door driveway",
        "official_refs": "Red emergency release cord, closed-door-only rule, re-latching after power returns",
    },
]


def _load_json(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def load_state(path: Path = STATE_PATH) -> dict:
    data = _load_json(path, {})
    if not isinstance(data, dict):
        data = {}
    return {
        "updated_at": str(data.get("updated_at") or ""),
        "last_published_at": str(data.get("last_published_at") or ""),
        "used_backlog_ids": list(data.get("used_backlog_ids") or []),
        "published": list(data.get("published") or []),
        "last_check": dict(data.get("last_check") or {}),
    }


def save_state(state: dict, path: Path = STATE_PATH) -> None:
    state["updated_at"] = datetime.now(timezone.utc).isoformat()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def _fetch_json_safe(url: str, timeout: int = 10) -> tuple[dict | None, str | None]:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": _UA})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return (data, None) if isinstance(data, dict) else (None, "invalid_json_root")
    except Exception as exc:
        return None, str(exc)[:160]


def check_cadence(state: dict, now_dt: datetime | None = None, force: bool = False) -> tuple[bool, str]:
    """Enforce 2-3 Evergreen SEO articles per 7-day rolling window."""
    if force:
        return True, "forced"
    now_dt = now_dt or datetime.now(timezone.utc)
    now_ts = now_dt.timestamp()
    today_utc = now_dt.strftime("%Y-%m-%d")

    recent_7d = 0
    for item in state.get("published") or []:
        ts = eg.parse_iso_ts(str(item.get("published_at") or ""))
        if ts is not None and (now_ts - ts) <= 7 * 86400:
            recent_7d += 1
    if recent_7d >= MAX_PER_WEEK:
        return False, f"weekly_cap_reached ({recent_7d}/{MAX_PER_WEEK} in last 7d)"

    last_iso = str(state.get("last_published_at") or "").strip()
    if last_iso:
        last_ts = eg.parse_iso_ts(last_iso)
        if last_ts is not None:
            last_date = datetime.fromtimestamp(last_ts, tz=timezone.utc).strftime("%Y-%m-%d")
            if last_date == today_utc:
                return False, f"already_published_today ({today_utc})"
            age_h = (now_ts - last_ts) / 3600.0
            if age_h < MIN_INTERVAL_HOURS:
                return False, f"cooldown_active ({age_h:.1f}h < {MIN_INTERVAL_HOURS:.0f}h)"
            if now_dt.weekday() in PREFERRED_WEEKDAYS_UTC or age_h >= CATCHUP_INTERVAL_HOURS:
                return True, f"scheduled_slot (age={age_h:.1f}h, week_count={recent_7d}/{MAX_PER_WEEK})"
            return False, f"non_publish_weekday (utc_weekday={now_dt.weekday()}, age={age_h:.1f}h)"

    return True, f"initial_slot (week_count={recent_7d}/{MAX_PER_WEEK})"


def _collect_existing_titles(state: dict) -> list[tuple[str, float | None]]:
    records: list[tuple[str, float | None]] = []
    for entry in state.get("published") or []:
        ts = eg.parse_iso_ts(str(entry.get("published_at") or ""))
        for t in (entry.get("headline", ""), entry.get("keyword", "")):
            if t:
                records.append((str(t), ts))
    niche_log = _load_json(NICHE_LOG_PATH, [])
    if isinstance(niche_log, list):
        for entry in niche_log:
            if not isinstance(entry, dict):
                continue
            ts = eg.parse_iso_ts(f"{entry.get('date', '')}T12:00:00+00:00") if entry.get("date") else None
            for t in (entry.get("headline", ""), entry.get("event_title", "")):
                if t:
                    records.append((str(t), ts))
    news = _load_json(NEWS_PATH, {})
    for a in (news.get("articles") or []) if isinstance(news, dict) else []:
        if isinstance(a, dict) and a.get("category") == "Readiness" and a.get("title"):
            records.append((str(a["title"]), eg.parse_iso_ts(str(a.get("published_at") or ""))))
    return records


def _topic_weight_boost(text: str, topic_weights: dict | None) -> float:
    if not isinstance(topic_weights, dict):
        return 1.0
    cats = topic_weights.get("category_weights") or {}
    try:
        readiness_w = float(cats.get("Readiness", 1.0))
        earth_w = float(cats.get("Earth", 1.0))
    except (TypeError, ValueError):
        return 1.0
    low = (text or "").lower()
    if any(k in low for k in ("storm", "flood", "freeze", "blizzard", "hurricane", "weather")):
        return max(0.8, min(1.5, (readiness_w + earth_w) / 2.0))
    return max(0.8, min(1.5, readiness_w))


def _niche_locked_clusters(today_utc: str | None = None) -> set[str]:
    day = today_utc or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    activity = build_keyword_plan.get_same_day_branch_activity(day, niche_log_path=NICHE_LOG_PATH, state_path=STATE_PATH)
    return {str(x.get("cluster") or "") for x in activity.get("niche", []) if x.get("cluster")}


def _find_cluster_siblings(cluster_id: str, exclude_url: str = "", limit: int = 2) -> list[tuple[str, str]]:
    news = _load_json(NEWS_PATH, {})
    slugs_map = _load_json(getattr(build_keyword_plan, "SLUGS_PATH", Path("data/slugs.json")), {})
    if not isinstance(slugs_map, dict):
        slugs_map = {}
    arts = _load_json(ARTICLES_PATH, {})
    if not isinstance(arts, dict):
        arts = {}
    out: list[tuple[str, str]] = []
    for a in (news.get("articles") or []) if isinstance(news, dict) else []:
        if not isinstance(a, dict) or (a.get("category") or "").strip().lower() != "readiness":
            continue
        u = str(a.get("url") or "")
        if not u or u == exclude_url:
            continue
        rel = str(slugs_map.get(u) or "").strip()
        if not (rel.startswith("articles/") and rel.endswith(".html")):
            continue
        rep = arts.get(u)
        if build_seo.infer_readiness_cluster(a.get("title", ""), a.get("summary", ""), rep) == cluster_id:
            out.append((str(a.get("title") or ""), "/" + rel.lstrip("/")))
            if len(out) >= limit:
                break
    return out


def select_gsc_opportunity(
    gsc_data: dict | None,
    topic_weights: dict | None,
    existing_titles: list[tuple[str, float | None]],
    state: dict,
    locked_clusters: set[str] | None = None,
) -> dict | None:
    """Pick highest-potential GSC query with good impressions at position 4-45."""
    if not isinstance(gsc_data, dict) or not gsc_data.get("has_data"):
        return None
    windows = gsc_data.get("windows") or {}
    merged: dict[str, dict] = {}
    for win_name in ("90d", "28d", "7d"):
        win_obj = windows.get(win_name) or {}
        pairs = win_obj.get("pairs") or []
        if pairs:
            for row in pairs:
                if not isinstance(row, dict):
                    continue
                q = re.sub(r"\s+", " ", str(row.get("query") or "").strip())
                if not q or len(q) < 6 or _BRAND_QUERY_RE.search(q) or build_keyword_plan.is_commercial_keyword(q):
                    continue
                if not build_keyword_plan.classify_intent(q):
                    continue
                key = q.lower()
                impr = int(row.get("impressions") or 0)
                pos = float(row.get("position") or 0.0)
                clicks = int(row.get("clicks") or 0)
                raw_path = str(row.get("path") or urllib.parse.urlparse(str(row.get("page") or "")).path or "/")
                if not raw_path.startswith("/"):
                    raw_path = "/" + raw_path
                rec = merged.setdefault(key, {
                    "query": q,
                    "impressions": 0,
                    "position": pos,
                    "clicks": 0,
                    "window": win_name,
                    "paths": set(),
                })
                if win_name == "28d" or rec["window"] == win_name:
                    rec["impressions"] += impr
                    rec["clicks"] += clicks
                elif impr > rec["impressions"]:
                    rec["impressions"] = impr
                    rec["clicks"] = clicks
                if pos > 0 and (rec["position"] <= 0 or pos < rec["position"]):
                    rec["position"] = pos
                rec["paths"].add(raw_path)
            continue

        rows = win_obj.get("top_queries") or []
        for row in rows:
            if not isinstance(row, dict):
                continue
            q = re.sub(r"\s+", " ", str(row.get("query") or "").strip())
            if not q or len(q) < 6 or _BRAND_QUERY_RE.search(q) or build_keyword_plan.is_commercial_keyword(q):
                continue
            if not build_keyword_plan.classify_intent(q):
                continue
            key = q.lower()
            impr = int(row.get("impressions") or 0)
            pos = float(row.get("position") or 0.0)
            clicks = int(row.get("clicks") or 0)
            if key not in merged or impr > merged[key]["impressions"]:
                merged[key] = {
                    "query": q,
                    "impressions": impr,
                    "position": pos,
                    "clicks": clicks,
                    "window": win_name,
                    "paths": set(),
                }

    published_kws = {str(p.get("keyword") or "").strip().lower() for p in (state.get("published") or [])}
    pos_min = getattr(build_keyword_plan, "GSC_POS_MIN", GSC_POS_MIN)
    pos_max = getattr(build_keyword_plan, "GSC_POS_MAX", GSC_POS_MAX)
    candidates: list[tuple[float, dict]] = []
    for key, row in merged.items():
        if key in published_kws:
            continue
        if not (pos_min <= row["position"] <= pos_max):
            continue
        if row["impressions"] < GSC_MIN_IMPRESSIONS:
            continue
        q_slug = build_keyword_plan.keyword_slug(row["query"])
        has_dedicated = False
        for rp in row.get("paths") or ():
            if build_keyword_plan._is_weak_ranking_path(rp):
                continue
            if "/articles/" in rp or "/guides/" in rp:
                stem = Path(rp).stem
                if build_keyword_plan._is_same_readiness_topic(
                    row["query"], stem.replace("-", " "), query_slug=q_slug, existing_slug=stem
                ):
                    has_dedicated = True
                    break
        if has_dedicated:
            continue
        if any(build_keyword_plan._is_same_readiness_topic(row["query"], t, query_slug=q_slug) for t, _ in existing_titles):
            continue
        cid = build_keyword_plan.infer_cluster(row["query"])
        if locked_clusters and cid in locked_clusters:
            continue
        boost = _topic_weight_boost(row["query"], topic_weights)
        score = row["impressions"] * (1.0 + max(0.0, 46.0 - row["position"]) / 45.0) * boost
        candidates.append((score, row))

    if not candidates:
        return None
    candidates.sort(key=lambda x: x[0], reverse=True)
    best_score, best = candidates[0]
    guide_match = ga4_learning.select_internal_link({"category": "Readiness", "title": best["query"]}, [])
    default_guide = guide_match["href"] if guide_match and guide_match.get("kind") == "guide" else "/guides/best-72-hour-blackout-power-outage-kit.html"
    return {
        "mode": "gsc_opportunity",
        "backlog_id": "",
        "pillar": "gsc_striking_distance",
        "keyword": best["query"],
        "question_title": best["query"].title(),
        "position": round(best["position"], 2),
        "impressions": best["impressions"],
        "clicks": best["clicks"],
        "score": round(best_score, 2),
        "default_guide": default_guide,
        "example_states": ["Texas", "Florida"],
        "photo_query": f"{best['query']} emergency preparedness home",
        "official_refs": "FEMA, NWS, USDA, or CDC U.S. household preparedness baselines",
    }


def select_backlog_topic(
    state: dict,
    topic_weights: dict | None,
    existing_titles: list[tuple[str, float | None]],
    locked_clusters: set[str] | None = None,
) -> dict | None:
    """Pick next unused, non-duplicate U.S. household preparedness question from backlog."""
    used_ids = set(state.get("used_backlog_ids") or [])
    published_kws = {str(p.get("keyword") or "").strip().lower() for p in (state.get("published") or [])}
    last_pillar = ""
    if state.get("published"):
        last_pillar = str(state["published"][-1].get("pillar") or "")

    now_ts = time.time()
    eligible: list[tuple[float, dict]] = []
    for item in EVERGREEN_BACKLOG:
        if item["id"] in used_ids or item["keyword"].lower() in published_kws:
            continue
        cid = build_keyword_plan.infer_cluster(item["keyword"], pillar=item.get("pillar", ""))
        if locked_clusters and cid in locked_clusters:
            continue
        if any(build_keyword_plan._is_same_readiness_topic(item["question_title"], t) for t, _ in existing_titles):
            continue
        score = _topic_weight_boost(item["question_title"], topic_weights)
        if last_pillar and item["pillar"] != last_pillar:
            score += 0.25
        eligible.append((score, item))

    if not eligible:
        return None
    eligible.sort(key=lambda x: x[0], reverse=True)
    chosen = dict(eligible[0][1])
    chosen["mode"] = "evergreen_backlog"
    chosen["backlog_id"] = chosen["id"]
    return chosen


def select_topic(
    state: dict,
    gsc_data: dict | None,
    topic_weights: dict | None,
    topic_override: str = "",
    gsc_only: bool = False,
) -> dict | None:
    if topic_override.strip():
        kw = topic_override.strip()
        return {
            "mode": "manual_override",
            "backlog_id": "",
            "pillar": "manual_override",
            "keyword": kw,
            "question_title": kw,
            "default_guide": "/guides/best-72-hour-blackout-power-outage-kit.html",
            "example_states": ["Texas", "California"],
            "photo_query": f"{kw} emergency preparedness",
            "official_refs": "FEMA, NWS, USDA, or CDC U.S. household preparedness baselines",
        }
    existing_titles = _collect_existing_titles(state)
    locked_clusters = _niche_locked_clusters()
    last_cluster = ""
    if state.get("published"):
        last_pub = state["published"][-1]
        last_cluster = build_keyword_plan.infer_cluster(
            str(last_pub.get("keyword") or ""),
            explicit_cluster=str(last_pub.get("cluster") or ""),
            pillar=str(last_pub.get("pillar") or ""),
        )
    plan = build_keyword_plan.load_keyword_plan()
    if not plan.get("keywords"):
        plan = build_keyword_plan.refresh_keyword_plan(max_age_hours=24.0)
    used_kws = {str(p.get("keyword") or "").strip().lower() for p in (state.get("published") or [])}
    used_slugs = {build_keyword_plan.keyword_slug(k) for k in used_kws if k}
    eligible_items: list[dict] = []
    for item in plan.get("keywords") or []:
        if item.get("status") != "queued":
            continue
        if gsc_only and item.get("source") not in ("gsc_gap", "gsc_opportunity"):
            continue
        kw = str(item.get("primary_keyword") or "").strip()
        slug = str(item.get("target_slug") or build_keyword_plan.keyword_slug(kw))
        cid = build_keyword_plan.infer_cluster(kw, explicit_cluster=str(item.get("cluster") or ""))
        if cid in locked_clusters:
            continue
        if not kw or kw.lower() in used_kws or slug in used_slugs:
            continue
        if build_keyword_plan.is_commercial_keyword(kw):
            continue
        if any(build_keyword_plan._is_same_readiness_topic(kw, t, query_slug=slug) for t, _ in existing_titles):
            continue
        eligible_items.append(item)

    if eligible_items:
        rotated = [it for it in eligible_items if it.get("cluster") != last_cluster]
        chosen_item = rotated[0] if rotated else eligible_items[0]
        kw = str(chosen_item.get("primary_keyword") or "").strip()
        slug = str(chosen_item.get("target_slug") or build_keyword_plan.keyword_slug(kw))
        cid = build_keyword_plan.infer_cluster(kw, explicit_cluster=str(chosen_item.get("cluster") or ""))
        return {
            "mode": f"keyword_plan_{chosen_item.get('source', 'google')}",
            "backlog_id": "",
            "pillar": cid,
            "cluster": cid,
            "keyword": kw,
            "target_slug": slug,
            "seo_title": str(chosen_item.get("seo_title") or build_keyword_plan.make_seo_title(kw, max_len=60)),
            "secondary_keywords": list(chosen_item.get("secondary_keywords") or [])[:5],
            "question_title": chosen_item.get("suggested_title") or kw.title(),
            "default_guide": chosen_item.get("pillar_guide") or "/guides/best-72-hour-blackout-power-outage-kit.html",
            "example_states": [s.replace("-", " ").title() for s in (chosen_item.get("target_alert_states") or ["texas", "florida"])],
            "photo_query": chosen_item.get("photo_query") or f"{kw} emergency preparedness",
            "official_refs": chosen_item.get("official_refs") or "FEMA, NWS, USDA, or CDC U.S. household preparedness baselines",
            "position": chosen_item.get("gsc_position"),
            "impressions": chosen_item.get("gsc_impressions"),
        }

    gsc_pick = select_gsc_opportunity(gsc_data, topic_weights, existing_titles, state, locked_clusters=locked_clusters)
    if gsc_pick or gsc_only:
        return gsc_pick
    return select_backlog_topic(state, topic_weights, existing_titles, locked_clusters=locked_clusters)


def _build_evergreen_prompt(topic: dict) -> str:
    states_hint = ", ".join(topic.get("example_states") or ["Texas", "Florida"])
    sec_kws = ", ".join(topic.get("secondary_keywords") or []) or "none"
    return f"""You are a senior U.S. consumer readiness & emergency preparedness editor at Meridian World News (MWN).
Write an original, deeply practical evergreen SEO guide in American English targeting the primary search query:
"{topic['keyword']}"
Secondary Google Suggest Keywords (weave 3-5 naturally into H2/H3/body): {sec_kws}

Target Word Count: 800 to 1,200 words total across "paragraphs".
Official Baselines to Ground In: {topic.get('official_refs', 'FEMA, NWS, USDA, CDC')} (never invent fake statistics, polls, or quotes).
ANTI-CANNIBALIZATION RULE: Keep strictly Informational / Problem-Aware / State-Readiness. NEVER write product reviews, brand rankings, prices, or shopping/buying guides.

STRICT STRUCTURE & SEO RULES:
1. "headline": Natural U.S. question-style or search-intent H1 (<= 105 characters) that includes "{topic['keyword']}" naturally.
2. "seo_title": Tight search-result <title> strictly <= 60 characters with "{topic['keyword']}" upfront.
3. "meta_description": Strictly 140 to 155 characters, including "{topic['keyword']}" naturally, complete sentence(s), zero truncation.
4. "paragraphs": Array of 11 to 16 strings formatted for our static HTML renderer:
   - Paragraph 0 (Featured Snippet Lead): Answer "{topic['keyword']}" directly in 2-3 crisp sentences (45-65 words total). Zero throat-clearing.
   - Include 4 to 5 clear H2 sections using "## Section Title" and at least 2 H3 subsections using "### Subsection Title".
   - Include 1 concise Markdown pipe table (3-5 rows using "| Column | Column |" + "| --- | --- |" separator) summarizing thresholds, timelines, or action steps.
   - Include practical checklist bullet points using "- Bullet item".
   - Naturally mention 1-2 applicable U.S. states (such as {states_hint}) so readers can check state-level alerts.
   - Zero raw markdown bold (**), zero HTML tags, zero banned AI clichés ("delve", "tapestry", "landscape", "crucial", "moreover", "furthermore", "paramount", "in conclusion", "it is worth noting").
5. "faqs": Array of 3 to 4 objects {{"q": "...", "a": "..."}} answering closely related follow-up questions Americans ask (40-75 words per answer).
6. Return ONLY valid JSON with keys: "headline", "seo_title", "meta_description", "byline" (use "MWN U.S. Readiness Desk"), "paragraphs", "faqs".
"""


def _validate_evergreen_payload(parsed: dict) -> tuple[list[str], list[str], list[dict]]:
    raw_paras = parsed.get("paragraphs") or []
    paras = [eg.strip_markdown(str(p)) for p in raw_paras if str(p).strip()]
    failures = eg.check_article_quality(paras, min_words=800, min_paragraphs=8)

    h2_count = sum(1 for p in paras if p.startswith("## "))
    h3_count = sum(1 for p in paras if p.startswith("### "))
    if h2_count < 3:
        failures.append(f"need at least 3 '## ' H2 headings (got {h2_count})")
    if h3_count < 1:
        failures.append(f"need at least 1 '### ' H3 heading (got {h3_count})")
    has_table = any(
        ln.strip().startswith("|") and ln.strip().endswith("|")
        for p in paras
        for ln in p.splitlines()
    )
    if not has_table:
        failures.append("need at least 1 Markdown pipe table ('| ... |')")

    clean_faqs: list[dict] = []
    for f in parsed.get("faqs") or []:
        if isinstance(f, dict):
            q = eg.strip_markdown(str(f.get("q") or f.get("question") or "")).strip()
            a = eg.strip_markdown(str(f.get("a") or f.get("answer") or "")).strip()
            if len(q) >= 12 and len(a) >= 30:
                clean_faqs.append({"q": q, "a": a})
    if len(clean_faqs) < 3:
        failures.append(f"need at least 3 valid FAQs (got {len(clean_faqs)})")

    return failures, paras, clean_faqs[:4]


def _inject_guide_link(paragraphs: list[str], guide_href: str, full_text: str) -> tuple[list[str], bool]:
    joined = " ".join(paragraphs)
    if "/guides/" in joined:
        return paragraphs, False
    chosen_href = guide_href or "/guides/best-72-hour-blackout-power-outage-kit.html"
    chosen_anchor = "72-hour blackout and power outage kit guide"
    for _, href, anchor, pat in ga4_learning.GUIDE_TARGETS:
        if href == chosen_href or pat.search(full_text):
            chosen_href = href
            chosen_anchor = anchor
            break
    sentence = f"For step-by-step equipment sizing, see our [{chosen_anchor}]({chosen_href})."
    updated = list(paragraphs)
    target_idx = len(updated) - 1
    for idx in range(len(updated) - 1, -1, -1):
        if not updated[idx].startswith(("## ", "### ", "- ", "* ", "|")) and "\n|" not in updated[idx]:
            target_idx = idx
            break
    updated[target_idx] = updated[target_idx].rstrip() + " " + sentence
    return updated, True


def generate_evergreen_article(topic: dict, key_idx: list[int]) -> dict | None:
    sys_prompt = _build_evergreen_prompt(topic)
    base_user = (
        f"Target Query: {topic['keyword']}\n"
        f"Suggested Angle: {topic['question_title']}\n"
        f"Mode: {topic['mode']}\n"
    )
    retry_feedback = ""
    for attempt in range(2):
        user_text = base_user if not retry_feedback else (
            base_user + f"\nREVISION REQUIRED — fix these issues from your previous draft: {retry_feedback}\n"
        )
        payload = json.dumps({
            "systemInstruction": {"parts": [{"text": sys_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_text}]}],
            "generationConfig": {"temperature": 0.65, "maxOutputTokens": 16384, "responseMimeType": "application/json"},
        }).encode("utf-8")

        parsed = eg.call_gemini_json(payload, API_KEYS, MODEL_CHAIN, key_idx, timeout=50, log_prefix="EVERGREEN")
        if not parsed or not isinstance(parsed.get("paragraphs"), list):
            return None

        failures, paras, clean_faqs = _validate_evergreen_payload(parsed)
        if not failures:
            headline = str(parsed.get("headline") or topic["question_title"]).strip()[:110]
            raw_seo_title = str(parsed.get("seo_title") or topic.get("seo_title") or topic["keyword"]).strip()
            seo_title = build_seo.fit_seo_title(raw_seo_title, max_len=60) or build_keyword_plan.make_seo_title(topic["keyword"], max_len=60)
            meta_desc = eg.fit_meta_description(
                str(parsed.get("meta_description") or ""),
                paras,
                headline,
                min_len=140,
                max_len=155,
            )
            return {
                "headline": headline,
                "seo_title": seo_title,
                "meta_description": meta_desc,
                "byline": str(parsed.get("byline") or "MWN U.S. Readiness Desk").strip() or "MWN U.S. Readiness Desk",
                "paragraphs": paras[:24],
                "faqs": clean_faqs,
            }
        if attempt == 0:
            retry_feedback = "; ".join(failures)
            print(f"[EVERGREEN RETRY] {topic['keyword']} | {retry_feedback}")
        else:
            print(f"[EVERGREEN REJECT] {topic['keyword']} | {'; '.join(failures)}")
            return None
    return None


def _used_seo_slugs(state: dict) -> set[str]:
    slugs: set[str] = set()
    for p in state.get("published") or []:
        for k in (p.get("target_slug", ""), p.get("keyword", "")):
            if k:
                slugs.add(build_keyword_plan.keyword_slug(str(k)))
    if NICHE_LOG_PATH.exists():
        try:
            niche_log = json.loads(NICHE_LOG_PATH.read_text(encoding="utf-8"))
            if isinstance(niche_log, list):
                for x in niche_log:
                    if isinstance(x, dict):
                        for k in (x.get("target_slug", ""), x.get("primary_keyword", "")):
                            if k:
                                slugs.add(build_keyword_plan.keyword_slug(str(k)))
        except Exception:
            pass
    return slugs


def cmd_publish_local(
    args: argparse.Namespace,
    state: dict,
    now_dt: datetime,
    allowed: bool,
    reason: str,
) -> int:
    if not allowed and not args.force:
        print(f"[EVERGREEN SKIP] {reason}", file=sys.stderr)
        return 1

    credit = (args.credit or "").strip()
    low_credit = credit.lower()
    if not credit or low_credit.startswith("illustration:") or "graphic:" in low_credit or "mwn editorial desk" in low_credit:
        print("[EVERGREEN REJECT] Evergreen SEO requires a 100% real photograph credit (no AI illustration/graphic).", file=sys.stderr)
        return 1

    in_path = Path(args.input)
    img_in_path = Path(args.image)
    if not in_path.exists():
        print(f"[EVERGREEN ERR] Input JSON not found: {in_path}", file=sys.stderr)
        return 1
    if not img_in_path.exists():
        print(f"[EVERGREEN ERR] Image file not found: {img_in_path}", file=sys.stderr)
        return 1

    parsed = json.loads(in_path.read_text(encoding="utf-8"))
    failures, paras, clean_faqs = _validate_evergreen_payload(parsed)
    if failures:
        print(f"[EVERGREEN REJECT] Quality gate failed: {'; '.join(failures)}", file=sys.stderr)
        return 1

    headline = str(parsed.get("headline") or "").strip()[:110]
    if not headline:
        print("[EVERGREEN ERR] JSON must include non-empty 'headline'.", file=sys.stderr)
        return 1

    raw_meta = str(parsed.get("meta_description") or parsed.get("summary") or "").strip()
    if eg.re.search(r"rel\s*=\s*[\"']sponsored|</?code>|<a\s+href=|<script\b", raw_meta, eg.re.I):
        print("[EVERGREEN REJECT] meta_description contains raw HTML code/attribute leak.", file=sys.stderr)
        return 1

    meta_desc = eg.fit_meta_description(raw_meta, paras, headline, min_len=140, max_len=155)
    keyword = str(parsed.get("keyword") or args.topic or headline).strip()
    if not args.force and build_keyword_plan.is_commercial_keyword(keyword):
        print("[EVERGREEN REJECT] Commercial/product-review keyword blocked (reserved for elesurvivor.com).", file=sys.stderr)
        return 1
    secondary_kws = [str(x).strip() for x in (parsed.get("secondary_keywords") or []) if str(x).strip()][:5]
    target_slug = str(parsed.get("target_slug") or build_keyword_plan.keyword_slug(keyword)).strip()
    if not args.force and target_slug and target_slug in _used_seo_slugs(state):
        print(f"[EVERGREEN REJECT] Duplicate SEO slug across pipelines: {target_slug}", file=sys.stderr)
        return 1
    mode = str(parsed.get("mode") or "antigravity_evergreen").strip()
    pillar = str(parsed.get("pillar") or "").strip()
    cluster_id = build_keyword_plan.infer_cluster(
        f"{keyword} {headline}",
        explicit_cluster=str(parsed.get("cluster") or ""),
        pillar=pillar,
    )
    default_byline = (
        "Claire Vance · MWN Personal Finance & Economy Desk"
        if cluster_id == "personal_finance"
        else "Daniel Mercer · MWN U.S. Readiness Desk"
    )
    byline = str(parsed.get("byline") or default_byline).strip() or default_byline
    if not args.force and cluster_id in _niche_locked_clusters(now_dt.strftime("%Y-%m-%d")):
        print(
            f"[EVERGREEN REJECT] Same-day UTC cluster lock: publish_niche_seo.py already published cluster '{cluster_id}' today.",
            file=sys.stderr,
        )
        return 1
    backlog_id = str(parsed.get("backlog_id") or "").strip()
    default_guide = str(parsed.get("default_guide") or build_keyword_plan.CLUSTERS[cluster_id]["pillar_guide"]).strip()
    seo_title = build_seo.fit_seo_title(str(parsed.get("seo_title") or keyword), max_len=60) or build_keyword_plan.make_seo_title(keyword, max_len=60)

    full_text = f"{headline} " + " ".join(paras)
    if "/alerts/" not in full_text:
        mentioned_states = build_seo.detect_mentioned_states(headline, paras, max_states=1)
        if mentioned_states:
            st_name, st_slug = mentioned_states[0]
            paras, _ = ga4_learning.inject_internal_link(
                paras,
                {
                    "kind": "state_alert",
                    "matched": st_name,
                    "href": f"/alerts/{st_slug}.html",
                    "anchor": f"live {st_name} weather alerts and 72-hour blackout checklist",
                },
            )
    paras, _ = _inject_guide_link(paras, default_guide, full_text)
    sibs = _find_cluster_siblings(cluster_id, limit=2)
    paras, _ = build_seo.inject_readiness_cluster_links(paras, headline, cluster_id, sibs)

    today_utc = now_dt.strftime("%Y-%m-%d")
    uid = hashlib.md5(f"evergreen:{today_utc}:{keyword}".encode("utf-8")).hexdigest()[:8]
    article_slug = build_seo.slugify(str(target_slug or headline), f"evergreen:{today_utc}:{uid}")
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
        print(f"[EVERGREEN REJECT] Duplicate image detected in 7-day history: {img_in_path}", file=sys.stderr)
        return 1
    if not media_engine._process_and_save(raw_bytes, out_img_path, is_portrait_bias=False, apply_grade=True):
        print(f"[EVERGREEN ERR] Failed to process image: {img_in_path}", file=sys.stderr)
        return 1

    saved_bytes = out_img_path.read_bytes()
    media_engine._record_used_media(
        args.source_url or f"antigravity://{img_id}",
        raw_bytes,
        img_id,
        out_raw=saved_bytes,
    )

    img_ver = hashlib.md5(saved_bytes).hexdigest()[:8]
    pub_img = f"https://mwnwire.live/assets/images/{img_id}.webp?v={img_ver}"
    word_cnt = sum(len(p.split()) for p in paras)

    cluster_meta = build_keyword_plan.CLUSTERS.get(cluster_id, {})
    target_category = str(parsed.get("category") or cluster_meta.get("category") or "Readiness").strip()
    target_source = "MWN Personal Finance Desk" if target_category == "Personal Finance" else "MWN Readiness Desk"
    item = {
        "title": headline,
        "seo_title": seo_title,
        "summary": meta_desc,
        "card_summary": meta_desc,
        "url": synthetic_url,
        "seo_slug": target_slug,
        "source": target_source,
        "category": target_category,
        "published_at": now_dt.isoformat(),
        "image": pub_img,
        "image_credit": credit,
    }
    report_obj = {
        "byline": byline,
        "read_time": f"{max(3, round(word_cnt / 200))} min read",
        "paragraphs": paras[:24],
        "faqs": clean_faqs,
        "schema_type": "Article",
        "seo_title": seo_title,
        "card_summary": meta_desc,
        "written_at": now_dt.isoformat(),
        "image": pub_img,
        "image_credit": credit,
        "evergreen_seo": {
            "mode": mode,
            "keyword": keyword,
            "secondary_keywords": secondary_kws,
            "target_slug": target_slug,
            "seo_title": seo_title,
            "cluster": cluster_id,
            "pillar": pillar,
            "pillar_guide": default_guide,
            "gsc_position": parsed.get("gsc_position"),
            "gsc_impressions": parsed.get("gsc_impressions"),
        },
    }
    tasl = {
        "image_source_url": (args.source_url or "").strip(),
        "image_license_name": (args.license_name or "").strip(),
        "image_license_url": (args.license_url or "").strip(),
    }
    for k, v in tasl.items():
        if v:
            item[k] = v
            report_obj[k] = v

    news = _load_json(NEWS_PATH, {"articles": []})
    articles_map = _load_json(ARTICLES_PATH, {})
    arr = news.get("articles") or []
    arr.insert(min(3, len(arr)), item)
    news["articles"] = arr
    NEWS_PATH.write_text(json.dumps(news, indent=2, ensure_ascii=False), encoding="utf-8")

    articles_map[synthetic_url] = report_obj
    ARTICLES_PATH.write_text(json.dumps(articles_map, indent=2, ensure_ascii=False), encoding="utf-8")

    if backlog_id and backlog_id not in state["used_backlog_ids"]:
        state["used_backlog_ids"].append(backlog_id)
    state["last_published_at"] = now_dt.isoformat()
    state["published"].append({
        "published_at": now_dt.isoformat(),
        "url": synthetic_url,
        "headline": headline,
        "keyword": keyword,
        "target_slug": target_slug,
        "seo_title": seo_title,
        "secondary_keywords": secondary_kws,
        "mode": mode,
        "cluster": cluster_id,
        "pillar": pillar,
        "word_count": word_cnt,
        "meta_len": len(meta_desc),
    })
    save_state(state)
    build_keyword_plan.mark_keyword_published(keyword, synthetic_url)
    print(f"[EVERGREEN OK] Published {synthetic_url} | mode={mode} | words={word_cnt} | meta={len(meta_desc)}c")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="MWN Evergreen Long-tail Keyword SEO Writer")
    parser.add_argument("--dry-run", action="store_true", help="Check cadence, GSC & backlog without writing")
    parser.add_argument("--status", action="store_true", help="Print weekly status and GSC candidates")
    parser.add_argument("--publish", action="store_true", help="Validate and publish an Antigravity-authored Evergreen SEO JSON + real photo")
    parser.add_argument("--input", default="", help="Path to Evergreen article JSON file")
    parser.add_argument("--image", default="", help="Path to downloaded real photograph")
    parser.add_argument("--credit", default="", help="Verified photo credit string")
    parser.add_argument("--source-url", default="", help="Original photo source URL (TASL)")
    parser.add_argument("--license-name", default="", help="License short name (TASL)")
    parser.add_argument("--license-url", default="", help="License URL (TASL)")
    parser.add_argument("--force", action="store_true", help="Bypass 2-3/week cadence gate")
    parser.add_argument("--topic", default="", help="Manually force a specific target keyword/question")
    parser.add_argument("--gsc-only", action="store_true", help="Only select GSC-backed gap/opportunity topics (no Suggest/Trends/Backlog fallback)")
    args = parser.parse_args()

    force = args.force or os.environ.get("FORCE_EVERGREEN", "").strip().lower() in ("1", "true", "yes")
    topic_override = args.topic.strip() or os.environ.get("EVERGREEN_TOPIC_OVERRIDE", "").strip()

    state = load_state()
    now_dt = datetime.now(timezone.utc)
    allowed, reason = check_cadence(state, now_dt=now_dt, force=force or bool(topic_override))

    if args.publish:
        return cmd_publish_local(args, state, now_dt, allowed, reason)

    gsc_data, gsc_err = _fetch_json_safe(GSC_METRICS_URL)
    striking_data = build_keyword_plan._load_best_gsc_striking_data()
    tw_data, tw_err = _fetch_json_safe(TOPIC_WEIGHTS_URL)
    topic = select_topic(
        state,
        striking_data if isinstance(striking_data, dict) and striking_data.get("has_data") else gsc_data,
        tw_data,
        topic_override=topic_override,
        gsc_only=bool(args.gsc_only),
    )

    if args.status or args.dry_run:
        summary = {
            "cadence_allowed": allowed,
            "cadence_reason": reason,
            "last_published_at": state.get("last_published_at") or "",
            "total_evergreen_published": len(state.get("published") or []),
            "gsc_only": bool(args.gsc_only),
            "gsc_ok": gsc_data is not None or (isinstance(striking_data, dict) and bool(striking_data.get("has_data"))),
            "gsc_error": gsc_err,
            "topic_weights_ok": tw_data is not None,
            "topic_weights_error": tw_err,
            "selected_topic": topic,
        }
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return 0

    state["last_check"] = {
        "checked_at": now_dt.isoformat(),
        "allowed": allowed,
        "reason": reason,
        "gsc_ok": gsc_data is not None,
    }

    if not allowed:
        save_state(state)
        print(f"[EVERGREEN SKIP] {reason}")
        return 0

    if not topic:
        save_state(state)
        print("[EVERGREEN SKIP] No eligible GSC or backlog topic available.")
        return 0

    if not API_KEYS:
        print("[EVERGREEN SKIP] GEMINI_API_KEYS not configured.")
        return 0

    key_idx = [0, 0]
    art = generate_evergreen_article(topic, key_idx)
    if not art:
        save_state(state)
        print(f"[EVERGREEN WARN] Failed to generate valid article for: {topic['keyword']}")
        return 0

    paras = art["paragraphs"]
    headline = art["headline"]
    seo_title = art.get("seo_title") or build_keyword_plan.make_seo_title(topic["keyword"], max_len=60)
    cluster_id = build_keyword_plan.infer_cluster(
        f"{topic['keyword']} {headline}",
        explicit_cluster=str(topic.get("cluster") or ""),
        pillar=str(topic.get("pillar") or ""),
    )
    full_text = f"{headline} " + " ".join(paras)

    # Smart internal linking: state alerts + matching /guides/*.html + sibling Readiness articles
    mentioned_states = build_seo.detect_mentioned_states(headline, paras, max_states=1)
    if mentioned_states:
        st_name, st_slug = mentioned_states[0]
        paras, _ = ga4_learning.inject_internal_link(
            paras,
            {
                "kind": "state_alert",
                "matched": st_name,
                "href": f"/alerts/{st_slug}.html",
                "anchor": f"live {st_name} weather alerts and 72-hour blackout checklist",
            },
        )
    paras, _ = _inject_guide_link(paras, topic.get("default_guide", ""), full_text)
    sibs = _find_cluster_siblings(cluster_id, limit=2)
    paras, _ = build_seo.inject_readiness_cluster_links(paras, headline, cluster_id, sibs)

    today_utc = now_dt.strftime("%Y-%m-%d")
    uid = hashlib.md5(f"evergreen:{today_utc}:{topic['keyword']}".encode("utf-8")).hexdigest()[:8]
    target_slug = str(topic.get("target_slug") or build_keyword_plan.keyword_slug(topic["keyword"]))
    article_slug = build_seo.slugify(str(target_slug or headline), f"evergreen:{today_utc}:{uid}")
    synthetic_url = f"https://mwnwire.live/articles/{article_slug}.html"
    item = {
        "title": headline,
        "seo_title": seo_title,
        "summary": art["meta_description"],
        "card_summary": art["meta_description"],
        "url": synthetic_url,
        "seo_slug": target_slug,
        "source": "MWN Readiness Desk",
        "category": "Readiness",
        "published_at": now_dt.isoformat(),
        "image_query": topic.get("photo_query") or topic["keyword"],
    }

    pub_img, credit, info = media_engine.ensure_clean_image(item, allow_fallback_card=False)
    word_cnt = sum(len(p.split()) for p in paras)
    report_obj = {
        "byline": art["byline"],
        "read_time": f"{max(3, round(word_cnt / 200))} min read",
        "paragraphs": paras,
        "faqs": art["faqs"],
        "schema_type": "Article",
        "seo_title": seo_title,
        "card_summary": art["meta_description"],
        "written_at": now_dt.isoformat(),
        "evergreen_seo": {
            "mode": topic["mode"],
            "keyword": topic["keyword"],
            "secondary_keywords": topic.get("secondary_keywords") or [],
            "target_slug": target_slug,
            "seo_title": seo_title,
            "cluster": cluster_id,
            "pillar": topic.get("pillar", ""),
            "pillar_guide": topic.get("default_guide", ""),
            "gsc_position": topic.get("position"),
            "gsc_impressions": topic.get("impressions"),
        },
    }

    if info.get("is_fallback") or not pub_img or "graphic:" in (credit or "").lower() or "mwn editorial desk" in (credit or "").lower():
        img_id = info.get("img_id") or uid
        drafts = _load_json(DRAFT_PATH, {})
        if not isinstance(drafts, dict):
            drafts = {}
        drafts[img_id] = {
            "img_id": img_id,
            "kind": "readiness_evergreen",
            "item": dict(item, image=""),
            "report": report_obj,
            "held_at": int(time.time()),
            "reason": str(info.get("vision", "awaiting image"))[:160],
        }
        DRAFT_PATH.write_text(json.dumps(drafts, indent=2, ensure_ascii=False), encoding="utf-8")
        save_state(state)
        print(f"[EVERGREEN HELD-DRAFT] {headline} | awaiting clean photo ({img_id})")
        return 0

    item["image"] = pub_img
    item["image_credit"] = credit
    report_obj["image"] = pub_img
    report_obj["image_credit"] = credit
    for k in ("image_source_url", "image_license_name", "image_license_url"):
        if info.get(k):
            item[k] = info[k]
            report_obj[k] = info[k]

    news = _load_json(NEWS_PATH, {"articles": []})
    articles_map = _load_json(ARTICLES_PATH, {})
    arr = news.get("articles") or []
    arr.insert(min(3, len(arr)), item)
    news["articles"] = arr
    NEWS_PATH.write_text(json.dumps(news, indent=2, ensure_ascii=False), encoding="utf-8")

    articles_map[synthetic_url] = report_obj
    ARTICLES_PATH.write_text(json.dumps(articles_map, indent=2, ensure_ascii=False), encoding="utf-8")

    if topic.get("backlog_id") and topic["backlog_id"] not in state["used_backlog_ids"]:
        state["used_backlog_ids"].append(topic["backlog_id"])
    state["last_published_at"] = now_dt.isoformat()
    state["published"].append({
        "published_at": now_dt.isoformat(),
        "url": synthetic_url,
        "headline": headline,
        "keyword": topic["keyword"],
        "target_slug": target_slug,
        "seo_title": seo_title,
        "secondary_keywords": topic.get("secondary_keywords") or [],
        "mode": topic["mode"],
        "cluster": cluster_id,
        "pillar": topic.get("pillar", ""),
        "word_count": word_cnt,
        "meta_len": len(art["meta_description"]),
    })
    save_state(state)
    build_keyword_plan.mark_keyword_published(topic["keyword"], synthetic_url)
    print(f"[EVERGREEN OK] Published {synthetic_url} | mode={topic['mode']} | words={word_cnt} | meta={len(art['meta_description'])}c")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

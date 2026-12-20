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

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import build_guides  # noqa: E402
import build_keyword_plan  # noqa: E402
import build_seo  # noqa: E402
import build_state_pages  # noqa: E402
import editorial_guard as eg  # noqa: E402
import ga4_learning  # noqa: E402
import media_engine  # noqa: E402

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

PILLAR_GUIDE_HUBS: dict[str, dict] = {
    "/guides/best-72-hour-blackout-power-outage-kit.html": {
        "cluster": "blackout_72h",
        "title": "Best 72-Hour Blackout & Power Outage Kit",
        "anchors": [
            "complete 72-hour blackout and power outage kit guide",
            "household blackout backup power and food-safety kit",
            "72-hour power outage kit checklist and sizing breakdown",
        ],
    },
    "/guides/emergency-water-filtration-storage-guide.html": {
        "cluster": "water_filtration",
        "title": "Emergency Water Filtration & Storage Guide",
        "anchors": [
            "emergency water filtration and storage guide",
            "3-day to 2-week household water storage plan",
            "off-grid water boiling and filtration gear breakdown",
        ],
    },
    "/guides/solar-power-bank-emergency-charging-guide.html": {
        "cluster": "solar_power_bank",
        "title": "Emergency Power Bank & Off-Grid Charging Guide",
        "anchors": [
            "emergency power bank and off-grid charging guide",
            "portable outage battery sizing and solar charging plan",
            "solar power bank and jump-starter readiness checklist",
        ],
    },
    "/guides/hurricane-severe-storm-evacuation-go-bag-checklist.html": {
        "cluster": "hurricane_gobag",
        "title": "Hurricane & Severe Storm Evacuation Go-Bag Checklist",
        "anchors": [
            "72-hour hurricane and severe storm evacuation go-bag checklist",
            "storm evacuation vehicle and document readiness guide",
            "complete severe-storm go-bag packing breakdown",
        ],
    },
    "/guides/winter-freeze-ice-storm-home-survival-kit.html": {
        "cluster": "winter_freeze",
        "title": "Winter Freeze & Ice Storm Home Survival Kit",
        "anchors": [
            "winter freeze and ice storm home survival guide",
            "sub-zero blackout warm-room and pipe protection plan",
            "winter ice-storm outage survival kit checklist",
        ],
    },
}

DEFAULT_ACTIVE_ALERT_STATES: list[str] = [
    "south-carolina",
    "michigan",
    "arkansas",
    "west-virginia",
    "texas",
    "florida",
]

SPOKE_BLUEPRINTS: list[dict] = [
    {
        "id": "fridge-food-safety-hours-power-outage",
        "pillar": "food_safety",
        "cluster": "blackout_72h",
        "spoke_intent_angle": "food_safety_timeline",
        "keyword": "how long does food last in fridge without power",
        "question_title": "How Long Does Food Last in the Fridge Without Power? USDA 4-Hour & Freezer Rules",
        "default_guide": "/guides/best-72-hour-blackout-power-outage-kit.html",
        "example_states": ["South Carolina", "Texas"],
        "photo_query": "open refrigerator kitchen power outage food safety",
        "official_refs": "USDA FSIS and FEMA 4-hour refrigerator rule, 48-hour full freezer rule, 40°F threshold",
    },
    {
        "id": "cpap-medical-backup-power-outage",
        "pillar": "medical_power",
        "cluster": "solar_power_bank",
        "spoke_intent_angle": "medical_cpap_backup_power",
        "keyword": "how to run a cpap machine during a power outage",
        "question_title": "How to Run a CPAP Machine During a Power Outage: Watt-Hour & Battery Math",
        "default_guide": "/guides/solar-power-bank-emergency-charging-guide.html",
        "example_states": ["Michigan", "Texas"],
        "photo_query": "portable power station battery backup home",
        "official_refs": "DC vs AC inverter efficiency, humidifier wattage impact, utility medical baseline programs",
    },
    {
        "id": "water-boiling-or-filtration-emergency",
        "pillar": "water_safety",
        "cluster": "water_filtration",
        "spoke_intent_angle": "water_boiling_vs_filtration",
        "keyword": "how to purify water in an emergency without power",
        "question_title": "Water Boiling or Filtration in an Emergency: CDC Rules When Power Is Out",
        "default_guide": "/guides/emergency-water-filtration-storage-guide.html",
        "example_states": ["Arkansas", "Louisiana"],
        "photo_query": "emergency drinking water filtration camp stove boiling",
        "official_refs": "CDC 1-minute rolling boil rule, EPA 0.1-micron filtration vs unscented bleach disinfection",
    },
    {
        "id": "south-carolina-hurricane-outage-readiness",
        "pillar": "hurricane_prep",
        "cluster": "hurricane_gobag",
        "spoke_intent_angle": "state_outage_readiness_south_carolina",
        "keyword": "south carolina hurricane power outage readiness checklist",
        "question_title": "South Carolina Hurricane Power Outage Readiness: 72-Hour Coastal & Inland Plan",
        "default_guide": "/guides/hurricane-severe-storm-evacuation-go-bag-checklist.html",
        "example_states": ["South Carolina", "North Carolina"],
        "photo_query": "coastal hurricane storm preparedness supplies checklist",
        "official_refs": "SCEMD hurricane guide, FEMA 72-hour go-bag, Dominion & Duke Energy outage reporting",
    },
    {
        "id": "michigan-ice-storm-blackout-checklist",
        "pillar": "winter_grid",
        "cluster": "winter_freeze",
        "spoke_intent_angle": "state_outage_readiness_michigan",
        "keyword": "michigan ice storm power outage checklist",
        "question_title": "Michigan Ice Storm Power Outage Checklist: Multi-Day Freeze & Grid Readiness",
        "default_guide": "/guides/winter-freeze-ice-storm-home-survival-kit.html",
        "example_states": ["Michigan", "Ohio"],
        "photo_query": "winter ice storm downed power lines snow neighborhood",
        "official_refs": "MIREADY winter outage guidance, DTE & Consumers Energy restoration tiers, CDC CO safety",
    },
    {
        "id": "west-virginia-winter-grid-outage-prep",
        "pillar": "grid_safety",
        "cluster": "blackout_72h",
        "spoke_intent_angle": "state_outage_readiness_west_virginia",
        "keyword": "west virginia winter power outage readiness plan",
        "question_title": "West Virginia Winter Grid Outage Readiness: Well-Pump, Heat & Comms Plan",
        "default_guide": "/guides/best-72-hour-blackout-power-outage-kit.html",
        "example_states": ["West Virginia", "Virginia"],
        "photo_query": "rural mountain winter storm snow house power outage",
        "official_refs": "WV Emergency Management Division, well-pump backup water reserve, CDC 20-foot generator rule",
    },
    {
        "id": "arkansas-tornado-storm-outage-prep",
        "pillar": "hurricane_prep",
        "cluster": "hurricane_gobag",
        "spoke_intent_angle": "state_outage_readiness_arkansas",
        "keyword": "arkansas severe storm power outage readiness checklist",
        "question_title": "Arkansas Severe Storm & Tornado Power Outage Readiness: Shelter, Water & Comms",
        "default_guide": "/guides/hurricane-severe-storm-evacuation-go-bag-checklist.html",
        "example_states": ["Arkansas", "Texas"],
        "photo_query": "severe storm shelter emergency kit NOAA weather radio",
        "official_refs": "ADEM severe weather guidelines, NWS tornado shelter rules, FEMA 72-hour water reserve",
    },
]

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
    updated, stats = inject_hub_and_spoke_links(
        paragraphs,
        guide_href or "/guides/best-72-hour-blackout-power-outage-kit.html",
        headline=full_text[:120],
        min_hub_links=2,
        max_hub_links=3,
    )
    return updated, stats["hub_links_added"] > 0


_STOPWORDS_SPOKE = {
    "the", "a", "an", "and", "or", "for", "to", "of", "in", "on", "with",
    "during", "without", "from", "into", "your", "my", "you", "are", "is",
    "how", "what", "when", "why", "can", "should", "does", "much", "many",
    "long", "far", "deep", "us", "2026", "2027", "by", "at", "be",
}


def _stem_token(w: str) -> str:
    if len(w) <= 3:
        return w
    for suf in ("ies", "ing", "tion", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            if suf == "ies":
                return w[:-3] + "y"
            if suf == "tion":
                return w[:-4]
            return w[: -len(suf)]
    return w


def _norm_spoke_tokens(text: str, drop_boilerplate: bool = False) -> set[str]:
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    out: set[str] = set()
    for w in words:
        if len(w) < 2 or w in _STOPWORDS_SPOKE:
            continue
        if drop_boilerplate and w in build_keyword_plan._READINESS_BOILERPLATE_TOKENS:
            continue
        out.add(_stem_token(w))
    return out


def _clean_slug_stem(slug: str) -> str:
    s = Path(str(slug or "")).stem.lower()
    return re.sub(r"-[0-9a-f]{6,8}$", "", s).strip("-")


def _infer_hub_target(cluster_id: str, explicit_hub: str = "") -> str:
    exp = str(explicit_hub or "").strip()
    if exp in PILLAR_GUIDE_HUBS:
        return exp
    for href, meta in PILLAR_GUIDE_HUBS.items():
        if meta["cluster"] == cluster_id:
            return href
    return "/guides/best-72-hour-blackout-power-outage-kit.html"


def _collect_active_alert_hubs(gsc_data: dict | None) -> list[dict]:
    by_slug: dict[str, dict] = {}
    if isinstance(gsc_data, dict) and gsc_data.get("has_data"):
        windows = gsc_data.get("windows") or {}
        for win_name in ("28d", "90d"):
            win_obj = windows.get(win_name) or {}
            for row in win_obj.get("pages") or []:
                if not isinstance(row, dict):
                    continue
                raw_p = str(row.get("path") or urllib.parse.urlparse(str(row.get("page") or "")).path or "")
                m = re.match(r"^/alerts/([a-z0-9-]+)\.html$", raw_p.strip(), re.I)
                if not m:
                    continue
                st_slug = m.group(1).lower()
                impr = int(row.get("impressions") or 0)
                pos = float(row.get("position") or 0.0)
                rec = by_slug.setdefault(
                    st_slug,
                    {
                        "href": f"/alerts/{st_slug}.html",
                        "state_slug": st_slug,
                        "state_name": build_seo._STATE_NAME_BY_SLUG.get(st_slug, st_slug.replace("-", " ").title()),
                        "impressions": 0,
                        "position": pos or 99.0,
                    },
                )
                if impr > rec["impressions"]:
                    rec["impressions"] = impr
                if pos > 0 and pos < rec["position"]:
                    rec["position"] = pos
    hubs = sorted(by_slug.values(), key=lambda x: (-x["impressions"], x["position"], x["state_slug"]))
    seen = {h["state_slug"] for h in hubs}
    for st_slug in DEFAULT_ACTIVE_ALERT_STATES:
        if st_slug not in seen:
            hubs.append({
                "href": f"/alerts/{st_slug}.html",
                "state_slug": st_slug,
                "state_name": build_seo._STATE_NAME_BY_SLUG.get(st_slug, st_slug.replace("-", " ").title()),
                "impressions": 0,
                "position": 99.0,
            })
            seen.add(st_slug)
    return hubs


def _fix_acronyms(text: str) -> str:
    return re.sub(
        r"\b(Cpap|Ercot|Pjm|Caiso|Fema|Nws|Cdc|Usda|Noaa|Liheap|Uv|Co)\b",
        lambda m: m.group(1).upper(),
        text or "",
    )


def _detect_alert_hub_for_topic(
    text: str,
    example_states: list[str] | None,
    active_alert_hubs: list[dict],
) -> tuple[str, str]:
    active_rank = {h["state_slug"]: (h["impressions"], -h["position"]) for h in active_alert_hubs}
    detected = build_keyword_plan._detect_states(text, [])
    if detected:
        best_slug = max(detected, key=lambda s: active_rank.get(s, (0, -99.0)))
        name = build_seo._STATE_NAME_BY_SLUG.get(best_slug, best_slug.replace("-", " ").title())
        return f"/alerts/{best_slug}.html", name
    low = (text or "").lower()
    grid_state_hints = (
        (r"\bercot\b", "texas"),
        (r"\bcaiso\b", "california"),
        (r"\bscemd\b", "south-carolina"),
        (r"\b(?:dte|consumers\s+energy|miready)\b", "michigan"),
        (r"\badem\b", "arkansas"),
        (r"\bpjm\b", "west-virginia"),
    )
    for pat, st_slug in grid_state_hints:
        if re.search(pat, low):
            return f"/alerts/{st_slug}.html", build_seo._STATE_NAME_BY_SLUG.get(st_slug, st_slug.replace("-", " ").title())
    for ex in example_states or []:
        st_slug = build_keyword_plan.keyword_slug(ex)
        if st_slug in build_seo._STATE_NAME_BY_SLUG:
            return f"/alerts/{st_slug}.html", build_seo._STATE_NAME_BY_SLUG[st_slug]
    if active_alert_hubs:
        top = active_alert_hubs[0]
        return top["href"], top["state_name"]
    return "/alerts/south-carolina.html", "South Carolina"


def build_anti_cannibalization_index(
    gsc_data: dict | None,
    state: dict | None = None,
    *,
    articles_map: dict | None = None,
    news_obj: dict | None = None,
    slugs_map: dict | None = None,
    niche_log: list | None = None,
) -> dict[str, list[dict]]:
    hub_records: list[dict] = []
    for g in build_guides.GUIDES:
        hub_records.append({
            "kind": "guide_hub",
            "slug": g["slug"],
            "href": f"/guides/{g['slug']}.html",
            "title": g["title"],
            "seo_title": g.get("seo_title") or g["title"],
        })
    hub_records.append({
        "kind": "readiness_hub",
        "slug": "readiness",
        "href": "/readiness.html",
        "title": "MWN Readiness Hub",
        "seo_title": "U.S. Emergency Readiness Hub",
    })

    if articles_map is None:
        articles_map = _load_json(ARTICLES_PATH, {})
    if news_obj is None:
        news_obj = _load_json(NEWS_PATH, {})
    if slugs_map is None:
        slugs_map = _load_json(getattr(build_keyword_plan, "SLUGS_PATH", Path("data/slugs.json")), {})
    if niche_log is None:
        niche_log = _load_json(NICHE_LOG_PATH, [])

    news_by_url = {
        str(a.get("url") or ""): a
        for a in (news_obj.get("articles") or [])
        if isinstance(a, dict) and a.get("url")
    }
    rev_slugs = {
        "/" + str(v).strip().lstrip("/"): str(k).strip()
        for k, v in (slugs_map.items() if isinstance(slugs_map, dict) else [])
        if isinstance(v, str)
    }

    top30_by_path: dict[str, dict] = {}
    if isinstance(gsc_data, dict) and gsc_data.get("has_data"):
        windows = gsc_data.get("windows") or {}
        for win_name in ("28d", "90d"):
            win_obj = windows.get(win_name) or {}
            for row in win_obj.get("pages") or []:
                if not isinstance(row, dict):
                    continue
                pos = float(row.get("position") or 0.0)
                if pos <= 0 or pos > 30.0:
                    continue
                raw_p = str(row.get("path") or urllib.parse.urlparse(str(row.get("page") or "")).path or "").strip()
                if not raw_p.startswith("/"):
                    raw_p = "/" + raw_p
                if "/articles/" not in raw_p and "/guides/" not in raw_p:
                    continue
                url = rev_slugs.get(raw_p, "")
                news_item = news_by_url.get(url) or {}
                rep = articles_map.get(url) if isinstance(articles_map, dict) else {}
                title = str(news_item.get("title") or "").strip() or Path(raw_p).stem.replace("-", " ").title()
                eg_kw = ""
                if isinstance(rep, dict):
                    eg_kw = str((rep.get("evergreen_seo") or {}).get("keyword") or (rep.get("niche_seo") or {}).get("primary_keyword") or "").strip()
                rec = top30_by_path.setdefault(
                    raw_p,
                    {
                        "path": raw_p,
                        "slug": _clean_slug_stem(raw_p),
                        "title": title,
                        "keyword": eg_kw,
                        "position": pos,
                        "paired_queries": [],
                    },
                )
                if pos < rec["position"]:
                    rec["position"] = pos
            for row in win_obj.get("pairs") or []:
                if not isinstance(row, dict):
                    continue
                pos = float(row.get("position") or 0.0)
                q = re.sub(r"\s+", " ", str(row.get("query") or "").strip())
                if not q or pos <= 0 or pos > 30.0:
                    continue
                raw_p = str(row.get("path") or urllib.parse.urlparse(str(row.get("page") or "")).path or "").strip()
                if not raw_p.startswith("/"):
                    raw_p = "/" + raw_p
                if "/articles/" not in raw_p and "/guides/" not in raw_p:
                    continue
                rec = top30_by_path.setdefault(
                    raw_p,
                    {
                        "path": raw_p,
                        "slug": _clean_slug_stem(raw_p),
                        "title": Path(raw_p).stem.replace("-", " ").title(),
                        "keyword": "",
                        "position": pos,
                        "paired_queries": [],
                    },
                )
                if q not in rec["paired_queries"]:
                    rec["paired_queries"].append(q)

    existing_records: list[dict] = []
    seen_existing: set[str] = set()
    for url, rep in (articles_map.items() if isinstance(articles_map, dict) else []):
        if not isinstance(rep, dict) or rep.get("noindex"):
            continue
        news_item = news_by_url.get(url) or {}
        rel = str(slugs_map.get(url) or "") if isinstance(slugs_map, dict) else ""
        title = str(news_item.get("title") or "").strip()
        eg_blk = rep.get("evergreen_seo") if isinstance(rep.get("evergreen_seo"), dict) else {}
        nc_blk = rep.get("niche_seo") if isinstance(rep.get("niche_seo"), dict) else {}
        kw = str(eg_blk.get("keyword") or nc_blk.get("primary_keyword") or "").strip()
        t_slug = str(eg_blk.get("target_slug") or nc_blk.get("target_slug") or _clean_slug_stem(rel)).strip()
        cat = str(news_item.get("category") or "").strip()
        if cat not in ("Readiness", "Personal Finance", "Earth") and not (eg_blk or nc_blk):
            continue
        key = f"{url}|{t_slug}"
        if key not in seen_existing:
            seen_existing.add(key)
            existing_records.append({
                "url": url,
                "slug": _clean_slug_stem(t_slug or rel),
                "title": title,
                "keyword": kw,
                "seo_title": str(rep.get("seo_title") or news_item.get("seo_title") or "").strip(),
            })

    for entry in (state or {}).get("published") or []:
        if not isinstance(entry, dict):
            continue
        t_slug = _clean_slug_stem(str(entry.get("target_slug") or entry.get("keyword") or ""))
        existing_records.append({
            "url": str(entry.get("url") or ""),
            "slug": t_slug,
            "title": str(entry.get("headline") or ""),
            "keyword": str(entry.get("keyword") or ""),
            "seo_title": str(entry.get("seo_title") or ""),
        })

    for entry in (niche_log if isinstance(niche_log, list) else []):
        if not isinstance(entry, dict):
            continue
        t_slug = _clean_slug_stem(str(entry.get("target_slug") or entry.get("primary_keyword") or ""))
        existing_records.append({
            "url": str(entry.get("url") or ""),
            "slug": t_slug,
            "title": str(entry.get("headline") or ""),
            "keyword": str(entry.get("primary_keyword") or ""),
            "seo_title": "",
        })

    return {
        "hub_records": hub_records,
        "top30_records": list(top30_by_path.values()),
        "existing_records": existing_records,
    }


def check_anti_cannibalization(
    keyword: str,
    target_slug: str = "",
    headline: str = "",
    *,
    hub_records: list[dict] | None = None,
    top30_records: list[dict] | None = None,
    existing_records: list[dict] | None = None,
) -> tuple[bool, str, dict | None]:
    """Block any spoke whose primary keyword/intent overlaps an existing Hub, Top-30 GSC URL, or article."""
    kw_clean = re.sub(r"\s+", " ", str(keyword or "").strip())
    if not kw_clean:
        return False, "empty_keyword", None
    cand_slug = _clean_slug_stem(target_slug or build_keyword_plan.keyword_slug(kw_clean))
    cand_tokens = _norm_spoke_tokens(f"{kw_clean} {headline}", drop_boilerplate=False)
    cand_kw_tokens = _norm_spoke_tokens(kw_clean, drop_boilerplate=False)
    cand_states = set(build_keyword_plan._detect_states(f"{kw_clean} {headline}", []))

    for hub in hub_records or []:
        h_slug = _clean_slug_stem(str(hub.get("slug") or ""))
        h_title = str(hub.get("title") or "")
        if cand_slug and h_slug and (cand_slug == h_slug or cand_slug in h_slug):
            return False, f"overlaps_hub_slug:{h_slug}", hub
        h_tokens = _norm_spoke_tokens(f"{h_title} {h_slug.replace('-', ' ')}", drop_boilerplate=False)
        if cand_kw_tokens and h_tokens:
            shared = cand_kw_tokens & h_tokens
            jacc = len(shared) / len(cand_kw_tokens | h_tokens)
            cont = len(shared) / min(len(cand_kw_tokens), len(h_tokens))
            if jacc >= 0.50 or (cont >= 0.75 and len(shared) >= 3):
                return False, f"overlaps_hub_intent:{h_slug}", hub

    for rec in top30_records or []:
        r_slug = _clean_slug_stem(str(rec.get("slug") or rec.get("path") or ""))
        r_title = str(rec.get("title") or "")
        r_kw = str(rec.get("keyword") or "")
        if cand_slug and r_slug and cand_slug == r_slug:
            return False, f"overlaps_top30_gsc_slug:{rec.get('path') or r_slug}", rec
        for ref_text in (r_title, r_kw):
            if not ref_text:
                continue
            if build_keyword_plan._is_same_readiness_topic(kw_clean, ref_text, query_slug=cand_slug, existing_slug=r_slug):
                return False, f"overlaps_top30_gsc_url:{rec.get('path') or r_slug}", rec
            r_tokens = _norm_spoke_tokens(ref_text, drop_boilerplate=True)
            c_core = _norm_spoke_tokens(kw_clean, drop_boilerplate=True)
            if c_core and r_tokens:
                r_states = set(build_keyword_plan._detect_states(ref_text, []))
                if cand_states and r_states and not (cand_states & r_states):
                    continue
                shared = c_core & r_tokens
                jacc = len(shared) / len(c_core | r_tokens)
                cont = len(shared) / min(len(c_core), len(r_tokens))
                if jacc >= 0.55 or (len(shared) >= 3 and cont >= 0.70):
                    return False, f"overlaps_top30_gsc_url:{rec.get('path') or r_slug}", rec
        for pq in rec.get("paired_queries") or []:
            pq_str = str(pq or "").strip()
            if not pq_str:
                continue
            if build_keyword_plan._is_same_readiness_topic(kw_clean, pq_str, query_slug=cand_slug):
                return False, f"overlaps_top30_gsc_query:{pq_str}", rec
            pq_tokens = _norm_spoke_tokens(pq_str, drop_boilerplate=False)
            if cand_kw_tokens and pq_tokens:
                shared_pq = cand_kw_tokens & pq_tokens
                if len(shared_pq) / len(cand_kw_tokens | pq_tokens) >= 0.60:
                    return False, f"overlaps_top30_gsc_query:{pq_str}", rec

    for ex in existing_records or []:
        e_slug = _clean_slug_stem(str(ex.get("slug") or ""))
        if cand_slug and e_slug and cand_slug == e_slug:
            return False, f"overlaps_existing_slug:{e_slug}", ex
        for ref_text in (ex.get("keyword", ""), ex.get("title", ""), ex.get("seo_title", "")):
            ref_str = str(ref_text or "").strip()
            if not ref_str:
                continue
            if build_keyword_plan._is_same_readiness_topic(kw_clean, ref_str, query_slug=cand_slug, existing_slug=e_slug):
                return False, f"overlaps_existing_article:{e_slug or ref_str[:40]}", ex
            if cand_tokens:
                ex_states = set(build_keyword_plan._detect_states(ref_str, []))
                if cand_states and ex_states and not (cand_states & ex_states):
                    continue
                c_core = _norm_spoke_tokens(kw_clean, drop_boilerplate=True)
                e_core = _norm_spoke_tokens(ref_str, drop_boilerplate=True)
                if c_core and e_core:
                    shared = c_core & e_core
                    jacc = len(shared) / len(c_core | e_core)
                    if jacc >= 0.60 and len(shared) >= 2:
                        return False, f"overlaps_existing_intent:{e_slug or ref_str[:40]}", ex

    return True, "passed_distinct_intent", None


def count_hub_links(paragraphs: list[str], hub_target: str) -> int:
    if not hub_target:
        return 0
    return sum(str(p or "").count(hub_target) for p in paragraphs)


def inject_hub_and_spoke_links(
    paragraphs: list[str],
    hub_target: str,
    *,
    alert_href: str = "",
    alert_state_name: str = "",
    siblings: list[tuple[str, str]] | None = None,
    headline: str = "",
    cluster_id: str = "blackout_72h",
    min_hub_links: int = 2,
    max_hub_links: int = 3,
) -> tuple[list[str], dict]:
    """Enforce 2-3 contextual Hub links (intro, mid-body, closing callout) + state alert & siblings."""
    updated = [str(p) for p in paragraphs]
    chosen_hub = _infer_hub_target(cluster_id, hub_target)
    hub_meta = PILLAR_GUIDE_HUBS.get(chosen_hub, next(iter(PILLAR_GUIDE_HUBS.values())))
    anchors = list(hub_meta["anchors"])

    def _prose_indices(arr: list[str]) -> list[int]:
        return [
            idx for idx, p in enumerate(arr)
            if p.strip()
            and not p.lstrip().startswith(("## ", "### ", "- ", "* ", "|"))
            and "\n|" not in p
        ]

    prose_idxs = _prose_indices(updated)
    while len(prose_idxs) < min_hub_links:
        updated.append("Review local emergency guidance and verify household backup supplies ahead of severe weather watches.")
        prose_idxs = _prose_indices(updated)

    existing_count = count_hub_links(updated, chosen_hub)
    target_count = max(min_hub_links, min(max_hub_links, len(prose_idxs)))
    added = 0

    if existing_count < target_count:
        mid_idx = prose_idxs[len(prose_idxs) // 2]
        intro_idx = prose_idxs[1] if len(prose_idxs) >= 4 else prose_idxs[0]
        close_idx = prose_idxs[-1]
        slot_specs = [
            (
                intro_idx,
                anchors[0],
                f"For the full household baseline and step-by-step equipment framework, see our [{anchors[0]}]({chosen_hub}).",
            ),
            (
                mid_idx,
                anchors[1],
                f"To align these thresholds with your multi-day supply reserve, compare the [{anchors[1]}]({chosen_hub}).",
            ),
            (
                close_idx,
                anchors[2],
                f"Next step: review tested specifications and full sizing tables in our [{anchors[2]}]({chosen_hub}).",
            ),
        ]
        for slot_idx, anchor_txt, sentence in slot_specs:
            if existing_count + added >= target_count:
                break
            if chosen_hub in updated[slot_idx] or anchor_txt.lower() in updated[slot_idx].lower():
                continue
            updated[slot_idx] = updated[slot_idx].rstrip() + " " + sentence
            added += 1

        if existing_count + added < min_hub_links:
            for slot_idx in prose_idxs:
                if existing_count + added >= min_hub_links:
                    break
                if chosen_hub in updated[slot_idx]:
                    continue
                anchor_txt = anchors[(existing_count + added) % len(anchors)]
                updated[slot_idx] = updated[slot_idx].rstrip() + f" See our [{anchor_txt}]({chosen_hub}) for full readiness context."
                added += 1

    joined_after_hub = " ".join(updated)
    if "/alerts/" not in joined_after_hub:
        st_href = alert_href
        st_name = alert_state_name
        if not st_href:
            detected = build_seo.detect_mentioned_states(headline, updated, max_states=1)
            if detected:
                st_name, st_slug = detected[0]
                st_href = f"/alerts/{st_slug}.html"
        if st_href and st_href not in joined_after_hub:
            prose_idxs = _prose_indices(updated)
            st_slot = prose_idxs[min(1, len(prose_idxs) - 1)] if prose_idxs else len(updated) - 1
            label = st_name or Path(st_href).stem.replace("-", " ").title()
            updated[st_slot] = updated[st_slot].rstrip() + (
                f" Track live county advisories via our [live {label} weather alerts and outage checklist]({st_href})."
            )

    if siblings:
        updated, _ = build_seo.inject_readiness_cluster_links(updated, headline, cluster_id, siblings)

    final_hub_count = count_hub_links(updated, chosen_hub)
    return updated, {
        "hub_target": chosen_hub,
        "hub_links_added": added,
        "hub_link_count": final_hub_count,
        "alert_link_present": "/alerts/" in " ".join(updated),
    }


def _count_published_spokes_by_hub(articles_map: dict, state: dict) -> dict[str, int]:
    counts: dict[str, int] = {href: 0 for href in PILLAR_GUIDE_HUBS}
    seen_urls: set[str] = set()
    for url, rep in (articles_map.items() if isinstance(articles_map, dict) else []):
        if not isinstance(rep, dict) or rep.get("noindex"):
            continue
        eg_blk = rep.get("evergreen_seo")
        if not isinstance(eg_blk, dict):
            continue
        hub = str(eg_blk.get("hub_target") or eg_blk.get("pillar_guide") or "").strip()
        if hub in counts:
            counts[hub] += 1
            seen_urls.add(url)
    for entry in state.get("published") or []:
        if not isinstance(entry, dict):
            continue
        url = str(entry.get("url") or "")
        if url and url in seen_urls:
            continue
        hub = str(entry.get("hub_target") or "").strip()
        if hub in counts:
            counts[hub] += 1
    return counts


def select_spoke_candidates(
    state: dict,
    gsc_data: dict | None,
    topic_weights: dict | None,
    *,
    limit: int = 5,
    gsc_only: bool = False,
    plan: dict | None = None,
    articles_map: dict | None = None,
    news_obj: dict | None = None,
    slugs_map: dict | None = None,
    niche_log: list | None = None,
    locked_clusters: set[str] | None = None,
) -> dict:
    """Select ranked Hub-and-Spoke satellite candidates passing the Anti-Cannibalization Gate."""
    if articles_map is None:
        articles_map = _load_json(ARTICLES_PATH, {})
    if news_obj is None:
        news_obj = _load_json(NEWS_PATH, {})
    if slugs_map is None:
        slugs_map = _load_json(getattr(build_keyword_plan, "SLUGS_PATH", Path("data/slugs.json")), {})
    if niche_log is None:
        niche_log = _load_json(NICHE_LOG_PATH, [])
    if locked_clusters is None:
        locked_clusters = _niche_locked_clusters()

    active_alert_hubs = _collect_active_alert_hubs(gsc_data)
    active_state_boost = {h["state_slug"]: float(h["impressions"]) for h in active_alert_hubs}
    hub_spoke_counts = _count_published_spokes_by_hub(articles_map, state)
    anti_idx = build_anti_cannibalization_index(
        gsc_data,
        state,
        articles_map=articles_map,
        news_obj=news_obj,
        slugs_map=slugs_map,
        niche_log=niche_log,
    )

    last_cluster = ""
    if state.get("published"):
        lp = state["published"][-1]
        last_cluster = build_keyword_plan.infer_cluster(
            str(lp.get("keyword") or ""),
            explicit_cluster=str(lp.get("cluster") or ""),
            pillar=str(lp.get("pillar") or ""),
        )

    raw_pool: list[dict] = []
    seen_slugs: set[str] = set()

    def _push_raw(entry: dict) -> None:
        kw = re.sub(r"\s+", " ", str(entry.get("keyword") or "").strip())
        if not kw or build_keyword_plan.is_commercial_keyword(kw):
            return
        slug = str(entry.get("target_slug") or build_keyword_plan.keyword_slug(kw)).strip()
        if not slug or slug in seen_slugs:
            return
        seen_slugs.add(slug)
        entry["keyword"] = kw
        entry["target_slug"] = slug
        raw_pool.append(entry)

    if isinstance(gsc_data, dict) and gsc_data.get("has_data"):
        windows = gsc_data.get("windows") or {}
        for win_name in ("28d", "90d"):
            for row in (windows.get(win_name) or {}).get("pairs") or []:
                if not isinstance(row, dict):
                    continue
                q = re.sub(r"\s+", " ", str(row.get("query") or "").strip())
                if not q or len(q) < 8 or _BRAND_QUERY_RE.search(q) or build_keyword_plan.is_commercial_keyword(q):
                    continue
                if re.search(r"\b(?:today|tomorrow|now|near\s+me|alert\s+system|emergency\s+alert)\b", q, re.I) and not re.search(
                    r"\b(?:how\s+to|checklist|prepare|prep|tips|purify|boil|cpap|fridge|food|pipes?|heating)\b", q, re.I
                ):
                    continue
                if not build_keyword_plan.classify_intent(q):
                    continue
                raw_p = str(row.get("path") or "/")
                if not build_keyword_plan._is_weak_ranking_path(raw_p):
                    continue
                cid = build_keyword_plan.infer_cluster(q)
                if cid == "personal_finance":
                    continue
                hub = _infer_hub_target(cid)
                _push_raw({
                    "keyword": q,
                    "question_title": build_keyword_plan._make_title(q),
                    "seo_title": build_keyword_plan.make_seo_title(q, max_len=60),
                    "cluster": cid,
                    "pillar": cid,
                    "hub_target": hub,
                    "spoke_intent_angle": f"gsc_gap_{build_keyword_plan.keyword_slug(q)[:32]}",
                    "source": "gsc_gap",
                    "base_score": 215.0 + float(row.get("impressions") or 0) * 3.0,
                    "gsc_position": row.get("position"),
                    "gsc_impressions": row.get("impressions"),
                    "example_states": [s.replace("-", " ").title() for s in build_keyword_plan._detect_states(q, ["south-carolina", "texas"])],
                    "photo_query": f"{q} emergency preparedness home",
                    "official_refs": build_keyword_plan.CLUSTERS[cid]["official_refs"],
                })

    if not gsc_only:
        for bp in SPOKE_BLUEPRINTS:
            cid = bp["cluster"]
            _push_raw({
                "backlog_id": bp["id"],
                "keyword": bp["keyword"],
                "question_title": bp["question_title"],
                "seo_title": build_keyword_plan.make_seo_title(bp["keyword"], max_len=60),
                "cluster": cid,
                "pillar": bp["pillar"],
                "hub_target": bp["default_guide"],
                "spoke_intent_angle": bp["spoke_intent_angle"],
                "source": "spoke_blueprint",
                "base_score": 195.0,
                "example_states": list(bp["example_states"]),
                "photo_query": bp["photo_query"],
                "official_refs": bp["official_refs"],
            })

        kp = plan if isinstance(plan, dict) else build_keyword_plan.load_keyword_plan()
        for item in kp.get("keywords") or []:
            if item.get("status") != "queued":
                continue
            pg_guide = str(item.get("pillar_guide") or "").strip()
            cid = build_keyword_plan.infer_cluster(
                str(item.get("primary_keyword") or ""),
                explicit_cluster=str(item.get("cluster") or ""),
            )
            if pg_guide not in PILLAR_GUIDE_HUBS and cid == "personal_finance":
                continue
            hub = _infer_hub_target(cid, pg_guide)
            kw = str(item.get("primary_keyword") or "").strip()
            if re.search(r"\bnear\s+me\b|\bearthquake\s+now\b", kw, re.I):
                continue
            _push_raw({
                "keyword": kw,
                "target_slug": item.get("target_slug"),
                "question_title": item.get("suggested_title") or build_keyword_plan._make_title(kw),
                "seo_title": item.get("seo_title") or build_keyword_plan.make_seo_title(kw, max_len=60),
                "secondary_keywords": list(item.get("secondary_keywords") or [])[:5],
                "cluster": cid,
                "pillar": cid,
                "hub_target": hub,
                "spoke_intent_angle": f"plan_{build_keyword_plan.keyword_slug(kw)[:36]}",
                "source": str(item.get("source") or "keyword_plan"),
                "base_score": 170.0 + min(40.0, float(item.get("priority_score") or 0.0) * 0.15),
                "gsc_position": item.get("gsc_position"),
                "gsc_impressions": item.get("gsc_impressions"),
                "example_states": [s.replace("-", " ").title() for s in (item.get("target_alert_states") or ["south-carolina", "texas"])],
                "photo_query": item.get("photo_query") or f"{kw} emergency preparedness",
                "official_refs": item.get("official_refs") or build_keyword_plan.CLUSTERS[cid]["official_refs"],
            })

        used_backlog = set(state.get("used_backlog_ids") or [])
        for item in EVERGREEN_BACKLOG:
            if item["id"] in used_backlog:
                continue
            cid = build_keyword_plan.infer_cluster(item["keyword"], pillar=item.get("pillar", ""))
            hub = _infer_hub_target(cid, item.get("default_guide", ""))
            _push_raw({
                "backlog_id": item["id"],
                "keyword": item["keyword"],
                "question_title": item["question_title"],
                "seo_title": build_keyword_plan.make_seo_title(item["keyword"], max_len=60),
                "cluster": cid,
                "pillar": item["pillar"],
                "hub_target": hub,
                "spoke_intent_angle": item["id"].replace("-", "_"),
                "source": "evergreen_backlog",
                "base_score": 155.0,
                "example_states": list(item.get("example_states") or ["Texas", "Florida"]),
                "photo_query": item["photo_query"],
                "official_refs": item["official_refs"],
            })

    accepted: list[dict] = []
    rejected_sample: list[dict] = []
    rejected_count = 0

    for cand in raw_pool:
        cid = cand["cluster"]
        if locked_clusters and cid in locked_clusters:
            rejected_count += 1
            if len(rejected_sample) < 8:
                rejected_sample.append({"keyword": cand["keyword"], "reason": f"same_day_cluster_lock:{cid}"})
            continue
        ok_ac, ac_reason, _ = check_anti_cannibalization(
            cand["keyword"],
            cand["target_slug"],
            cand["question_title"],
            hub_records=anti_idx["hub_records"],
            top30_records=anti_idx["top30_records"],
            existing_records=anti_idx["existing_records"],
        )
        if not ok_ac:
            rejected_count += 1
            if len(rejected_sample) < 8:
                rejected_sample.append({"keyword": cand["keyword"], "reason": ac_reason})
            continue

        hub = cand["hub_target"]
        hub_meta = PILLAR_GUIDE_HUBS[hub]
        alert_href, alert_name = _detect_alert_hub_for_topic(
            f"{cand['keyword']} {cand['question_title']}",
            cand.get("example_states"),
            active_alert_hubs,
        )
        alert_slug = Path(alert_href).stem
        spoke_count = hub_spoke_counts.get(hub, 0)
        hub_balance_bonus = 30.0 if spoke_count == 0 else max(0.0, 18.0 - spoke_count * 6.0)
        alert_bonus = min(20.0, active_state_boost.get(alert_slug, 0.0) * 2.5)
        rotation_bonus = 12.0 if last_cluster and cid != last_cluster else 0.0
        tw_mult = _topic_weight_boost(cand["question_title"], topic_weights)
        final_score = round((cand["base_score"] + hub_balance_bonus + alert_bonus + rotation_bonus) * tw_mult, 2)

        accepted.append({
            "keyword": cand["keyword"],
            "target_slug": cand["target_slug"],
            "question_title": _fix_acronyms(cand["question_title"]),
            "seo_title": _fix_acronyms(cand["seo_title"]),
            "cluster": cid,
            "pillar": cand["pillar"],
            "backlog_id": cand.get("backlog_id", ""),
            "hub_target": hub,
            "hub_title": hub_meta["title"],
            "alert_hub_target": alert_href,
            "alert_state_name": alert_name,
            "spoke_intent_angle": cand["spoke_intent_angle"],
            "anti_cannibalization_checked": True,
            "anti_cannibalization_reason": ac_reason,
            "source": cand["source"],
            "score": final_score,
            "secondary_keywords": cand.get("secondary_keywords") or [],
            "example_states": cand.get("example_states") or [alert_name, "Texas"],
            "photo_query": cand["photo_query"],
            "official_refs": cand["official_refs"],
            "hub_anchor_suggestions": list(hub_meta["anchors"]),
            "byline": "Daniel Mercer · MWN U.S. Readiness Desk",
            "gsc_position": cand.get("gsc_position"),
            "gsc_impressions": cand.get("gsc_impressions"),
        })

    accepted.sort(key=lambda x: (-x["score"], x["target_slug"]))
    deduped: list[dict] = []
    seen_spoke_refs: list[dict] = []
    for cand in accepted:
        ok_unique, _, dup_match = check_anti_cannibalization(
            cand["keyword"],
            cand["target_slug"],
            cand["question_title"],
            existing_records=seen_spoke_refs,
        )
        if not ok_unique:
            if dup_match and cand.get("secondary_keywords"):
                for winner in deduped:
                    if winner["target_slug"] == dup_match.get("slug"):
                        merged_secs = list(dict.fromkeys([*(winner.get("secondary_keywords") or []), cand["keyword"], *cand["secondary_keywords"]]))
                        winner["secondary_keywords"] = merged_secs[:5]
                        break
            continue
        deduped.append(cand)
        seen_spoke_refs.append({
            "slug": cand["target_slug"],
            "keyword": cand["keyword"],
            "title": cand["question_title"],
            "seo_title": cand["seo_title"],
        })

    top_candidates = deduped[: max(1, limit)]
    for idx, c in enumerate(top_candidates, start=1):
        c["rank"] = idx

    return {
        "status": "candidates_ready" if top_candidates else "idle_no_candidates",
        "mode": "spoke",
        "gsc_only": gsc_only,
        "hub_inventory": {
            "guide_hubs": [
                {
                    "href": href,
                    "title": meta["title"],
                    "cluster": meta["cluster"],
                    "published_spokes": hub_spoke_counts.get(href, 0),
                }
                for href, meta in PILLAR_GUIDE_HUBS.items()
            ],
            "active_alert_hubs": active_alert_hubs[:8],
        },
        "rejected_count": rejected_count,
        "rejected_sample": rejected_sample,
        "candidate_count": len(top_candidates),
        "candidates": top_candidates,
    }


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


def _publish_validated_article(
    parsed: dict,
    *,
    img_in_path: Path,
    credit: str,
    source_url: str = "",
    license_name: str = "",
    license_url: str = "",
    state: dict,
    now_dt: datetime,
    force: bool = False,
    dry_run: bool = False,
    topic_override: str = "",
    articles_path: Path = ARTICLES_PATH,
    news_path: Path = NEWS_PATH,
    slugs_path: Path | None = None,
    state_path: Path = STATE_PATH,
    plan_path: Path | None = None,
    niche_log_path: Path = NICHE_LOG_PATH,
    gsc_data_override: dict | None = None,
    assets_dir: Path = Path("assets/images"),
) -> tuple[bool, str, dict | None]:
    credit_clean = (credit or "").strip()
    low_credit = credit_clean.lower()
    if (
        not credit_clean
        or low_credit.startswith("illustration:")
        or "graphic:" in low_credit
        or "mwn editorial desk" in low_credit
    ):
        return False, "Evergreen SEO requires a 100% real photograph credit (no AI illustration/graphic).", None

    if not img_in_path.exists():
        return False, f"Image file not found: {img_in_path}", None

    failures, paras, clean_faqs = _validate_evergreen_payload(parsed)
    if failures:
        return False, f"Quality gate failed: {'; '.join(failures)}", None

    headline = str(parsed.get("headline") or "").strip()[:110]
    if not headline:
        return False, "JSON must include non-empty 'headline'.", None

    raw_meta = str(parsed.get("meta_description") or parsed.get("summary") or "").strip()
    if eg.re.search(r"rel\s*=\s*[\"']sponsored|</?code>|<a\s+href=|<script\b", raw_meta, eg.re.I):
        return False, "meta_description contains raw HTML code/attribute leak.", None

    meta_desc = eg.fit_meta_description(raw_meta, paras, headline, min_len=140, max_len=155)
    keyword = str(parsed.get("keyword") or topic_override or headline).strip()
    if build_keyword_plan.is_commercial_keyword(keyword):
        return False, "Commercial/product-review keyword blocked (reserved for elesurvivor.com).", None

    secondary_kws = [str(x).strip() for x in (parsed.get("secondary_keywords") or []) if str(x).strip()][:5]
    target_slug = str(parsed.get("target_slug") or build_keyword_plan.keyword_slug(keyword)).strip()

    resolved_slugs_path = slugs_path or getattr(build_keyword_plan, "SLUGS_PATH", Path("data/slugs.json"))
    articles_map = _load_json(articles_path, {})
    news = _load_json(news_path, {"articles": []})
    slugs_map = _load_json(resolved_slugs_path, {})
    niche_log = _load_json(niche_log_path, [])
    gsc_for_check = gsc_data_override if isinstance(gsc_data_override, dict) else build_keyword_plan._load_best_gsc_striking_data()

    anti_idx = build_anti_cannibalization_index(
        gsc_for_check,
        state,
        articles_map=articles_map,
        news_obj=news,
        slugs_map=slugs_map,
        niche_log=niche_log,
    )
    ok_ac, ac_reason, matched_ac = check_anti_cannibalization(
        keyword,
        target_slug,
        headline,
        hub_records=anti_idx["hub_records"],
        top30_records=anti_idx["top30_records"],
        existing_records=anti_idx["existing_records"],
    )
    if not ok_ac:
        return False, f"Anti-cannibalization gate blocked ({ac_reason})", {"matched": matched_ac}

    mode = str(parsed.get("mode") or "hub_and_spoke_evergreen").strip()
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
    if not force and cluster_id in _niche_locked_clusters(now_dt.strftime("%Y-%m-%d")):
        return False, f"Same-day UTC cluster lock: publish_niche_seo.py already published cluster '{cluster_id}' today.", None

    backlog_id = str(parsed.get("backlog_id") or "").strip()
    hub_target = _infer_hub_target(
        cluster_id,
        str(parsed.get("hub_target") or parsed.get("default_guide") or build_keyword_plan.CLUSTERS[cluster_id]["pillar_guide"]),
    )
    spoke_intent_angle = str(
        parsed.get("spoke_intent_angle") or backlog_id or build_keyword_plan.keyword_slug(keyword)
    ).strip()
    active_alerts = _collect_active_alert_hubs(gsc_for_check)
    alert_href = str(parsed.get("alert_hub_target") or "").strip()
    alert_name = str(parsed.get("alert_state_name") or "").strip()
    if not alert_href:
        alert_href, alert_name = _detect_alert_hub_for_topic(f"{headline} {' '.join(paras[:3])}", None, active_alerts)
    elif not alert_name:
        alert_name = build_seo._STATE_NAME_BY_SLUG.get(Path(alert_href).stem, Path(alert_href).stem.replace("-", " ").title())

    seo_title = build_seo.fit_seo_title(str(parsed.get("seo_title") or keyword), max_len=60) or build_keyword_plan.make_seo_title(keyword, max_len=60)
    sibs = _find_cluster_siblings(cluster_id, limit=2)
    paras, hub_stats = inject_hub_and_spoke_links(
        paras,
        hub_target,
        alert_href=alert_href,
        alert_state_name=alert_name,
        siblings=sibs,
        headline=headline,
        cluster_id=cluster_id,
        min_hub_links=2,
        max_hub_links=3,
    )
    if hub_stats["hub_link_count"] < 2:
        return False, f"Hub Power Injection failed (<2 Hub links to {hub_target})", None

    today_utc = now_dt.strftime("%Y-%m-%d")
    uid = hashlib.md5(f"evergreen:{today_utc}:{keyword}".encode("utf-8")).hexdigest()[:8]
    article_slug = build_seo.slugify(str(target_slug or headline), f"evergreen:{today_utc}:{uid}")
    synthetic_url = f"https://mwnwire.live/articles/{article_slug}.html"
    img_id = hashlib.md5(synthetic_url.encode("utf-8")).hexdigest()[:10]
    out_img_path = assets_dir / f"{img_id}.webp"

    raw_bytes = img_in_path.read_bytes()
    if not force and media_engine._is_duplicate_media(
        source_url or "",
        raw_bytes,
        media_engine._load_used_history(),
        media_engine._load_used_urls(),
    ):
        return False, f"Duplicate image detected in 7-day history: {img_in_path}", None

    if dry_run:
        return True, "dry_run_ok", {
            "url": synthetic_url,
            "slug": article_slug,
            "hub_target": hub_target,
            "alert_hub_target": alert_href,
            "spoke_intent_angle": spoke_intent_angle,
            "anti_cannibalization_checked": True,
            "hub_link_count": hub_stats["hub_link_count"],
        }

    out_img_path.parent.mkdir(parents=True, exist_ok=True)
    if not media_engine._process_and_save(raw_bytes, out_img_path, is_portrait_bias=False, apply_grade=True):
        return False, f"Failed to process image: {img_in_path}", None

    saved_bytes = out_img_path.read_bytes()
    media_engine._record_used_media(
        source_url or f"antigravity://{img_id}",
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
        "image_credit": credit_clean,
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
        "image_credit": credit_clean,
        "evergreen_seo": {
            "mode": mode,
            "keyword": keyword,
            "secondary_keywords": secondary_kws,
            "target_slug": target_slug,
            "seo_title": seo_title,
            "cluster": cluster_id,
            "pillar": pillar,
            "pillar_guide": hub_target,
            "hub_target": hub_target,
            "alert_hub_target": alert_href,
            "spoke_intent_angle": spoke_intent_angle,
            "anti_cannibalization_checked": True,
            "hub_link_count": hub_stats["hub_link_count"],
            "gsc_position": parsed.get("gsc_position"),
            "gsc_impressions": parsed.get("gsc_impressions"),
        },
    }
    tasl = {
        "image_source_url": (source_url or "").strip(),
        "image_license_name": (license_name or "").strip(),
        "image_license_url": (license_url or "").strip(),
    }
    for k, v in tasl.items():
        if v:
            item[k] = v
            report_obj[k] = v

    arr = news.get("articles") or []
    arr.insert(min(3, len(arr)), item)
    news["articles"] = arr
    news_path.parent.mkdir(parents=True, exist_ok=True)
    news_path.write_text(json.dumps(news, indent=2, ensure_ascii=False), encoding="utf-8")

    articles_map[synthetic_url] = report_obj
    articles_path.parent.mkdir(parents=True, exist_ok=True)
    articles_path.write_text(json.dumps(articles_map, indent=2, ensure_ascii=False), encoding="utf-8")

    if isinstance(slugs_map, dict) and resolved_slugs_path.parent.exists():
        slugs_map[synthetic_url] = f"articles/{article_slug}.html"
        resolved_slugs_path.write_text(json.dumps(slugs_map, indent=2, ensure_ascii=False), encoding="utf-8")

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
        "hub_target": hub_target,
        "alert_hub_target": alert_href,
        "spoke_intent_angle": spoke_intent_angle,
        "anti_cannibalization_checked": True,
        "hub_link_count": hub_stats["hub_link_count"],
        "word_count": word_cnt,
        "meta_len": len(meta_desc),
    })
    save_state(state, path=state_path)
    if plan_path is not None:
        build_keyword_plan.mark_keyword_published(keyword, synthetic_url, path=plan_path)
    else:
        build_keyword_plan.mark_keyword_published(keyword, synthetic_url)
    return True, "published", {
        "url": synthetic_url,
        "slug": article_slug,
        "mode": mode,
        "word_count": word_cnt,
        "meta_len": len(meta_desc),
        "hub_target": hub_target,
        "alert_hub_target": alert_href,
        "spoke_intent_angle": spoke_intent_angle,
        "anti_cannibalization_checked": True,
        "hub_link_count": hub_stats["hub_link_count"],
    }


def _normalize_spoke_apply_items(raw: object) -> list[dict]:
    if isinstance(raw, dict):
        if isinstance(raw.get("spokes"), list):
            return [x for x in raw["spokes"] if isinstance(x, dict)]
        if isinstance(raw.get("articles"), list):
            return [x for x in raw["articles"] if isinstance(x, dict)]
        if "headline" in raw or "paragraphs" in raw:
            return [raw]
        return [v for v in raw.values() if isinstance(v, dict)]
    if isinstance(raw, list):
        return [x for x in raw if isinstance(x, dict)]
    return []


def apply_spoke_json(
    apply_path: Path,
    *,
    state: dict | None = None,
    now_dt: datetime | None = None,
    force: bool = False,
    skip_build: bool = False,
    dry_run: bool = False,
    image_override: str = "",
    credit_override: str = "",
    source_url_override: str = "",
    license_name_override: str = "",
    license_url_override: str = "",
    articles_path: Path = ARTICLES_PATH,
    news_path: Path = NEWS_PATH,
    slugs_path: Path | None = None,
    state_path: Path = STATE_PATH,
    plan_path: Path | None = None,
    niche_log_path: Path = NICHE_LOG_PATH,
    gsc_data_override: dict | None = None,
    assets_dir: Path = Path("assets/images"),
) -> dict:
    """Validate and publish Hub-and-Spoke satellite article(s) from JSON payload."""
    if not apply_path.exists():
        return {"status": "error_file_not_found", "published_count": 0, "published": [], "errors": [str(apply_path)]}
    raw_payload = json.loads(apply_path.read_text(encoding="utf-8"))
    items = _normalize_spoke_apply_items(raw_payload)
    if not items:
        return {"status": "error_empty_payload", "published_count": 0, "published": [], "errors": ["empty payload"]}

    cur_state = state if state is not None else load_state(state_path)
    cur_now = now_dt or datetime.now(timezone.utc)
    allowed, reason = check_cadence(cur_state, now_dt=cur_now, force=force)
    if not allowed and not force:
        return {"status": "skipped_cadence", "reason": reason, "published_count": 0, "published": [], "errors": []}

    published_recs: list[dict] = []
    errors: list[str] = []
    for entry in items:
        img_str = str(entry.get("image") or entry.get("image_path") or image_override or "").strip()
        credit_str = str(entry.get("credit") or entry.get("image_credit") or credit_override or "").strip()
        src_url = str(entry.get("source_url") or entry.get("image_source_url") or source_url_override or "").strip()
        lic_name = str(entry.get("license_name") or entry.get("image_license_name") or license_name_override or "").strip()
        lic_url = str(entry.get("license_url") or entry.get("image_license_url") or license_url_override or "").strip()
        ok, msg, info = _publish_validated_article(
            entry,
            img_in_path=Path(img_str) if img_str else Path("__missing__"),
            credit=credit_str,
            source_url=src_url,
            license_name=lic_name,
            license_url=lic_url,
            state=cur_state,
            now_dt=cur_now,
            force=force,
            dry_run=dry_run,
            articles_path=articles_path,
            news_path=news_path,
            slugs_path=slugs_path,
            state_path=state_path,
            plan_path=plan_path,
            niche_log_path=niche_log_path,
            gsc_data_override=gsc_data_override,
            assets_dir=assets_dir,
        )
        if not ok:
            errors.append(msg)
        elif info:
            published_recs.append(info)

    if not dry_run and not skip_build and published_recs:
        build_seo.main()
        build_guides.main()
        build_state_pages.main(offline=True)

    status = "dry_run" if dry_run else ("published" if published_recs and not errors else ("partial" if published_recs else "rejected"))
    return {
        "status": status,
        "published_count": len(published_recs),
        "published": published_recs,
        "errors": errors,
    }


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
    in_path = Path(args.input)
    if not in_path.exists():
        print(f"[EVERGREEN ERR] Input JSON not found: {in_path}", file=sys.stderr)
        return 1
    parsed = json.loads(in_path.read_text(encoding="utf-8"))
    ok, msg, info = _publish_validated_article(
        parsed,
        img_in_path=Path(args.image),
        credit=args.credit,
        source_url=args.source_url,
        license_name=args.license_name,
        license_url=args.license_url,
        state=state,
        now_dt=now_dt,
        force=bool(args.force),
        dry_run=bool(args.dry_run),
        topic_override=args.topic,
    )
    if not ok:
        print(f"[EVERGREEN REJECT] {msg}", file=sys.stderr)
        return 1
    if info and not args.dry_run and not getattr(args, "skip_build", False):
        build_seo.main()
        build_guides.main()
        build_state_pages.main(offline=True)
    if info:
        print(
            f"[EVERGREEN OK] Published {info['url']} | mode={info.get('mode', 'spoke')} | "
            f"hub={info['hub_target']} (links={info['hub_link_count']})"
        )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="MWN Evergreen Long-tail Keyword SEO Writer")
    parser.add_argument("--dry-run", action="store_true", help="Check cadence, GSC & backlog without writing")
    parser.add_argument("--status", action="store_true", help="Print weekly status and GSC candidates")
    parser.add_argument("--candidates", action="store_true", help="Emit ranked SEO candidates JSON")
    parser.add_argument("--mode", choices=("auto", "spoke"), default="auto", help="Candidate selection mode (use 'spoke' for Hub-and-Spoke)")
    parser.add_argument("--limit", type=int, default=5, help="Max spoke candidates to return")
    parser.add_argument("--apply-json", default="", help="Path to JSON payload of Hub-and-Spoke article(s) to validate and publish")
    parser.add_argument("--skip-build", action="store_true", help="Skip static HTML rebuild after publish")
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

    if args.apply_json:
        res = apply_spoke_json(
            Path(args.apply_json),
            state=state,
            now_dt=now_dt,
            force=force,
            skip_build=bool(args.skip_build),
            dry_run=bool(args.dry_run),
            image_override=args.image,
            credit_override=args.credit,
            source_url_override=args.source_url,
            license_name_override=args.license_name,
            license_url_override=args.license_url,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res.get("status") in ("published", "dry_run") else 1

    if args.publish:
        return cmd_publish_local(args, state, now_dt, allowed, reason)

    gsc_data, gsc_err = _fetch_json_safe(GSC_METRICS_URL)
    striking_data = build_keyword_plan._load_best_gsc_striking_data()
    best_gsc = striking_data if isinstance(striking_data, dict) and striking_data.get("has_data") else gsc_data
    tw_data, tw_err = _fetch_json_safe(TOPIC_WEIGHTS_URL)

    if args.candidates or args.mode == "spoke":
        spoke_res = select_spoke_candidates(
            state,
            best_gsc,
            tw_data,
            limit=args.limit,
            gsc_only=bool(args.gsc_only),
        )
        spoke_res["cadence_allowed"] = allowed
        spoke_res["cadence_reason"] = reason
        spoke_res["last_published_at"] = state.get("last_published_at") or ""
        spoke_res["total_evergreen_published"] = len(state.get("published") or [])
        spoke_res["gsc_ok"] = gsc_data is not None or (isinstance(striking_data, dict) and bool(striking_data.get("has_data")))
        spoke_res["gsc_error"] = gsc_err
        spoke_res["topic_weights_ok"] = tw_data is not None
        spoke_res["topic_weights_error"] = tw_err
        print(json.dumps(spoke_res, indent=2, ensure_ascii=False))
        return 0

    topic = select_topic(
        state,
        best_gsc,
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

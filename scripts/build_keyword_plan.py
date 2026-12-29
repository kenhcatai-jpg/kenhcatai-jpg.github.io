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
GSC_STRIKING_URL = "https://raw.githubusercontent.com/kenhcatai-jpg/mwn-reels-studio/main/data/gsc_striking_distance.json"
LOCAL_GSC_STRIKING_PATH = Path("../mwn-reels-studio/data/gsc_striking_distance.json")
TOPIC_WEIGHTS_URL = "https://raw.githubusercontent.com/kenhcatai-jpg/mwn-reels-studio/main/data/topic_weights.json"

GSC_POS_MIN = 4.0
GSC_POS_MAX = 45.0
GSC_MIN_IMPRESSIONS = int(os.environ.get("GSC_MIN_IMPRESSIONS", "2"))
GSC_GAP_MIN_IMPR_28D = 5
GSC_GAP_MIN_IMPR_90D = 10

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
    r"safety|emergency|rolling\s+blackout|grid\s+outage|outage|"
    r"electric\s+bill|utility\s+bill|homeowners\s+insurance|home\s+insurance|"
    r"flood\s+insurance|deductible|liheap|emergency\s+savings|cash\s+reserves|financial\s+checklist"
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
    "personal_finance": {
        "category": "Personal Finance",
        "pillar_guide": "/readiness.html",
        "default_states": ["florida", "texas"],
        "photo_query": "american household utility bill finance desk",
        "official_refs": "CFPB household emergency savings guidance, EIA average U.S. residential electricity rates, FEMA NFIP flood insurance rules, NAIC homeowners insurance guidelines",
        "seeds": [
            "how to lower winter electric bill during cold snap",
            "how much emergency savings for storm insurance deductible",
            "does homeowners insurance cover power outage food spoilage",
            "does homeowners insurance cover frozen burst pipes during blackout",
            "how to appeal rising home insurance premiums in hurricane states",
            "liheap utility bill assistance eligibility by state",
            "financial checklist before hurricane or winter storm season",
            "how to plan emergency cash reserves for a 72 hour outage",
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


def infer_cluster(text: str, explicit_cluster: str = "", pillar: str = "", fallback: str = "blackout_72h") -> str:
    exp = (explicit_cluster or "").strip()
    if exp in CLUSTERS:
        return exp
    pil = (pillar or "").strip().lower()
    pillar_map = {
        "winter_pipes": "winter_freeze",
        "winter_grid": "winter_freeze",
        "winter_freeze": "winter_freeze",
        "water_safety": "water_filtration",
        "water_filtration": "water_filtration",
        "solar_sizing": "solar_power_bank",
        "comms_power": "solar_power_bank",
        "medical_power": "solar_power_bank",
        "solar_power_bank": "solar_power_bank",
        "flood_driving": "hurricane_gobag",
        "hurricane_prep": "hurricane_gobag",
        "hurricane_gobag": "hurricane_gobag",
        "food_safety": "blackout_72h",
        "grid_safety": "blackout_72h",
        "urban_prep": "blackout_72h",
        "blackout_72h": "blackout_72h",
        "personal_finance": "personal_finance",
        "household_finance": "personal_finance",
    }
    if pil in pillar_map:
        return pillar_map[pil]
    return _match_cluster(text, fallback=fallback)


def _match_cluster(text: str, fallback: str = "blackout_72h") -> str:
    low = (text or "").lower()
    if any(k in low for k in ("insurance", "electric bill", "utility bill", "liheap", "deductible", "savings", "cash reserve", "financial", "premium", "spoilage")):
        return "personal_finance"
    if any(k in low for k in ("pipe", "freeze", "frozen", "winter", "blizzard", "snow", "heat a house", "heat home", "ice storm")):
        return "winter_freeze"
    if any(k in low for k in ("hurricane", "evacuat", "wildfire", "flood", "go bag", "go-bag", "tornado")):
        return "hurricane_gobag"
    if any(k in low for k in ("water", "boil", "formula", "purify", "filtration", "drought")):
        return "water_filtration"
    if any(k in low for k in ("solar", "watt", "cpap", "phone battery", "charging", "virtual power plant", "battery")):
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


def _load_existing_published() -> tuple[set[str], list[tuple[str, float | None]], list[dict], dict[str, int]]:
    used_slugs: set[str] = set()
    titles: list[tuple[str, float | None]] = []
    existing_pages: list[dict] = []
    seen_page_urls: set[str] = set()
    cluster_counts: dict[str, int] = {cid: 0 for cid in CLUSTERS}
    seen_cluster_urls: set[str] = set()

    slugs_map: dict[str, str] = {}
    if SLUGS_PATH.exists():
        try:
            raw_slugs = json.loads(SLUGS_PATH.read_text(encoding="utf-8"))
            if isinstance(raw_slugs, dict):
                slugs_map = {str(k): str(v) for k, v in raw_slugs.items() if isinstance(k, str) and isinstance(v, str)}
                for rel in slugs_map.values():
                    stem = Path(str(rel)).stem
                    stem = re.sub(r"-[0-9a-f]{6}$", "", stem, flags=re.I)
                    if stem:
                        used_slugs.add(stem.lower())
        except Exception:
            pass

    articles_map: dict = {}
    art_path = Path("data/articles.json")
    if art_path.exists():
        try:
            loaded_arts = json.loads(art_path.read_text(encoding="utf-8"))
            if isinstance(loaded_arts, dict):
                articles_map = loaded_arts
        except Exception:
            pass

    def _add_page(
        url: str,
        title: str,
        slug_hint: str = "",
        ts: float | None = None,
        is_readiness: bool = False,
        cluster: str = "",
        aliases: list[str] | None = None,
    ) -> None:
        if not url or not title:
            return
        if url not in seen_page_urls:
            seen_page_urls.add(url)
            clean_aliases = [
                str(a).strip() for a in dict.fromkeys(aliases or []) if str(a).strip() and str(a).strip() != title
            ]
            existing_pages.append({
                "url": url,
                "title": title,
                "slug": slug_hint or keyword_slug(title),
                "ts": ts,
                "is_readiness": is_readiness,
                "cluster": cluster,
                "aliases": clean_aliases,
            })
        if is_readiness and url not in seen_cluster_urls:
            seen_cluster_urls.add(url)
            cid = infer_cluster(title, explicit_cluster=cluster)
            if cid in cluster_counts:
                cluster_counts[cid] += 1

    if STATE_PATH.exists():
        try:
            st = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            for p in st.get("published") or []:
                ts = eg.parse_iso_ts(str(p.get("published_at") or ""))
                url = str(p.get("url") or "")
                headline = str(p.get("headline") or "")
                kw = str(p.get("keyword") or "")
                cid = infer_cluster(f"{kw} {headline}", pillar=str(p.get("pillar") or ""))
                _add_page(
                    url,
                    headline or kw,
                    str(p.get("target_slug") or ""),
                    ts=ts,
                    is_readiness=True,
                    cluster=cid,
                    aliases=[kw, str(p.get("target_slug") or "").replace("-", " ")],
                )
                for k in (kw, headline, p.get("target_slug", "")):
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
                    url = str(entry.get("url") or "")
                    headline = str(entry.get("headline") or "")
                    kw = str(entry.get("primary_keyword") or "")
                    cid = infer_cluster(f"{kw} {headline} {entry.get('event_title', '')}", explicit_cluster=str(entry.get("cluster") or ""))
                    _add_page(
                        url,
                        headline or kw,
                        str(entry.get("target_slug") or ""),
                        ts=ts,
                        is_readiness=True,
                        cluster=cid,
                        aliases=[kw, str(entry.get("target_slug") or "").replace("-", " ")],
                    )
                    for k in (kw, headline, entry.get("target_slug", "")):
                        if k:
                            used_slugs.add(keyword_slug(str(k)))
                            titles.append((str(k), ts))
        except Exception:
            pass

    if NEWS_PATH.exists():
        try:
            news = json.loads(NEWS_PATH.read_text(encoding="utf-8"))
            for a in news.get("articles") or []:
                u = str(a.get("url") or "")
                title = str(a.get("title") or "")
                if not u or not title:
                    continue
                rep = articles_map.get(u) if isinstance(articles_map, dict) else None
                rel = slugs_map.get(u, "")
                pub_url = f"https://mwnwire.live/{rel.lstrip('/')}" if rel else u
                ts = eg.parse_iso_ts(str(a.get("published_at") or ""))
                is_r = a.get("category") == "Readiness"
                exp_c = ""
                pil_c = ""
                if isinstance(rep, dict):
                    exp_c = str((rep.get("niche_seo") or {}).get("cluster") or (rep.get("evergreen_seo") or {}).get("cluster") or "")
                    pil_c = str((rep.get("evergreen_seo") or {}).get("pillar") or "")
                cid = infer_cluster(title, explicit_cluster=exp_c, pillar=pil_c) if is_r else ""
                if is_r:
                    used_slugs.add(keyword_slug(title))
                    titles.append((title, ts))
                if u in articles_map or rel:
                    _add_page(pub_url, title, Path(rel).stem if rel else "", ts=ts, is_readiness=is_r, cluster=cid)
        except Exception:
            pass

    return used_slugs, titles, existing_pages, cluster_counts


def make_seo_title(kw: str, max_len: int = 60) -> str:
    clean = re.sub(r"\s+", " ", (kw or "").strip()).rstrip("?.!")
    if not clean:
        return ""
    title = clean.title()
    if clean.lower().startswith(("how ", "what ", "when ", "why ", "can ", "should ")):
        cand = title + "?"
        if len(cand) <= max_len:
            return cand
    else:
        cand = f"{title}: U.S. Guide"
        if len(cand) <= max_len:
            return cand
    if len(title) <= max_len:
        return title
    cut = title[: max_len - 1].rsplit(" ", 1)[0].rstrip(",;:-")
    return cut or title[:max_len]


def _make_title(kw: str) -> str:
    clean = re.sub(r"\s+", " ", kw.strip()).rstrip("?.!")
    title = clean.title()
    if clean.lower().startswith(("how ", "what ", "when ", "why ", "can ", "should ")):
        return (title + "?")[:100]
    return f"{title}: Practical U.S. Household Guide"[:100]


_READINESS_BOILERPLATE_TOKENS = {
    "how", "what", "when", "why", "can", "should", "does", "much", "many", "long", "far", "deep",
    "the", "for", "and", "with", "during", "without", "from", "into", "your", "you", "are",
    "power", "outage", "outages", "blackout", "blackouts", "emergency", "prep", "prepare",
    "preparation", "guide", "checklist", "tips", "rules", "steps", "plan", "home", "house",
    "household", "households", "safely", "safe", "step", "practical", "risk",
}


def _readiness_core_tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {w for w in words if len(w) >= 3 and w not in _READINESS_BOILERPLATE_TOKENS}


def _is_same_readiness_topic(query: str, existing_title: str, query_slug: str = "", existing_slug: str = "") -> bool:
    if query_slug and existing_slug and (query_slug == existing_slug or query_slug in existing_slug):
        return True
    q_states = set(_detect_states(query, []))
    if q_states:
        e_states = set(_detect_states(existing_title, []))
        if not (q_states & e_states):
            return False
    c1 = _readiness_core_tokens(query)
    c2 = _readiness_core_tokens(existing_title)
    if not c1 or not c2:
        return False
    shared = c1 & c2
    if not shared:
        return False
    if min(len(c1), len(c2)) == 1:
        return c1 == c2
    jaccard = len(shared) / len(c1 | c2)
    min_ratio = len(shared) / min(len(c1), len(c2))
    return jaccard >= 0.50 or (len(shared) >= 2 and min_ratio >= 0.65)


def _match_existing_page_for_query(query: str, existing_pages: list[dict], gsc_top_pages: list[dict] | None = None) -> dict | None:
    q_slug = keyword_slug(query)
    best: tuple[float, dict] | None = None
    c1 = _readiness_core_tokens(query)
    for pg in existing_pages:
        pg_slug = str(pg.get("slug") or "")
        pg_title = str(pg.get("title") or "")
        cand_titles = [pg_title] + [str(a) for a in (pg.get("aliases") or []) if a]
        for cand_title in cand_titles:
            if _is_same_readiness_topic(query, cand_title, query_slug=q_slug, existing_slug=pg_slug):
                c2 = _readiness_core_tokens(cand_title)
                overlap = (len(c1 & c2) / len(c1 | c2)) if (c1 or c2) else 1.0
                score = overlap + (1.0 if q_slug and q_slug in pg_slug else 0.0) + (0.5 if pg.get("is_readiness") else 0.0)
                if best is None or score > best[0]:
                    best = (score, pg)

    if best:
        return best[1]

    for row in gsc_top_pages or []:
        if not isinstance(row, dict):
            continue
        p_url = str(row.get("page") or "")
        p_path = str(row.get("path") or "")
        if "/articles/" not in p_path and "/guides/" not in p_path:
            continue
        stem = Path(p_path).stem
        if _is_same_readiness_topic(query, stem.replace("-", " "), query_slug=q_slug, existing_slug=stem):
            return {"url": p_url, "title": stem.replace("-", " ").title(), "slug": stem}
    return None


def get_same_day_branch_activity(
    today_utc: str,
    niche_log_path: Path = NICHE_LOG_PATH,
    state_path: Path = STATE_PATH,
) -> dict[str, list[dict]]:
    """Return Readiness articles published today (UTC) by branch with inferred clusters."""
    out: dict[str, list[dict]] = {"niche": [], "evergreen": []}
    if niche_log_path.exists():
        try:
            log = json.loads(niche_log_path.read_text(encoding="utf-8"))
            if isinstance(log, list):
                for entry in log:
                    if not isinstance(entry, dict):
                        continue
                    if str(entry.get("date") or "") == today_utc:
                        cid = infer_cluster(
                            f"{entry.get('primary_keyword', '')} {entry.get('headline', '')} {entry.get('event_title', '')}",
                            explicit_cluster=str(entry.get("cluster") or ""),
                        )
                        out["niche"].append({
                            "cluster": cid,
                            "headline": str(entry.get("headline") or ""),
                            "keyword": str(entry.get("primary_keyword") or ""),
                            "url": str(entry.get("url") or ""),
                        })
        except Exception:
            pass

    if state_path.exists():
        try:
            st = json.loads(state_path.read_text(encoding="utf-8"))
            if isinstance(st, dict):
                for entry in st.get("published") or []:
                    if not isinstance(entry, dict):
                        continue
                    pub_at = str(entry.get("published_at") or "")
                    if pub_at[:10] == today_utc:
                        cid = infer_cluster(
                            f"{entry.get('keyword', '')} {entry.get('headline', '')}",
                            explicit_cluster=str(entry.get("cluster") or ""),
                            pillar=str(entry.get("pillar") or ""),
                        )
                        out["evergreen"].append({
                            "cluster": cid,
                            "headline": str(entry.get("headline") or ""),
                            "keyword": str(entry.get("keyword") or ""),
                            "url": str(entry.get("url") or ""),
                        })
        except Exception:
            pass
    return out


def _recompute_plan_stats(plan: dict, excluded_commercial: int | None = None) -> dict:
    items = plan.get("keywords") or []
    prev_stats = plan.get("stats") or {}
    ex_comm = int(prev_stats.get("excluded_commercial", 0) if excluded_commercial is None else excluded_commercial)
    by_cluster: dict[str, dict[str, int]] = {}
    for it in items:
        cid = str(it.get("cluster") or "blackout_72h")
        bucket = by_cluster.setdefault(cid, {"queued": 0, "published": 0, "update_existing": 0})
        st = str(it.get("status") or "queued")
        if st in bucket:
            bucket[st] += 1
    plan["stats"] = {
        "total": len(items),
        "queued": sum(1 for x in items if x.get("status") == "queued"),
        "published": sum(1 for x in items if x.get("status") == "published"),
        "update_existing": sum(1 for x in items if x.get("status") == "update_existing"),
        "excluded_commercial": ex_comm,
        "by_cluster": by_cluster,
    }
    return plan["stats"]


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
    is_dup = any(_is_same_readiness_topic(primary_kw, t, query_slug=slug) for t, _ in existing_titles)
    status = "published" if (slug in used_slugs or is_dup) else "queued"
    dedup_secs = [s for s in dict.fromkeys(secondary_kws) if s.lower() != primary_kw.lower()][:5]
    entry = {
        "id": slug,
        "target_slug": slug,
        "primary_keyword": primary_kw,
        "secondary_keywords": dedup_secs,
        "intent": intent,
        "source": source,
        "cluster": cluster_id,
        "pillar_guide": cfg["pillar_guide"],
        "target_alert_states": _detect_states(primary_kw, cfg["default_states"]),
        "suggested_title": _make_title(primary_kw),
        "seo_title": make_seo_title(primary_kw, max_len=60),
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
        _recompute_plan_stats(plan)
        path.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
    return changed


def _cluster_rotation_bonus(cluster_id: str, cluster_counts: dict[str, int]) -> float:
    count = int(cluster_counts.get(cluster_id, 0))
    if count == 0:
        return 32.0
    if count == 1:
        return 16.0
    return max(-18.0, (2 - count) * 6.0)


def _load_best_gsc_data() -> dict | None:
    remote = _fetch_json_safe(GSC_METRICS_URL)
    local = None
    if LOCAL_GSC_PATH.exists():
        try:
            loaded = json.loads(LOCAL_GSC_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                local = loaded
        except Exception:
            local = None
    if local and remote:
        l_ts = eg.parse_iso_ts(str(local.get("updated_at") or "")) or 0.0
        r_ts = eg.parse_iso_ts(str(remote.get("updated_at") or "")) or 0.0
        return local if l_ts >= r_ts else remote
    return local or remote


def _load_best_gsc_striking_data() -> dict | None:
    remote = _fetch_json_safe(GSC_STRIKING_URL)
    local = None
    if LOCAL_GSC_STRIKING_PATH.exists():
        try:
            loaded = json.loads(LOCAL_GSC_STRIKING_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                local = loaded
        except Exception:
            local = None
    if local and remote:
        l_ts = eg.parse_iso_ts(str(local.get("updated_at") or "")) or 0.0
        r_ts = eg.parse_iso_ts(str(remote.get("updated_at") or "")) or 0.0
        return local if l_ts >= r_ts else remote
    return local or remote


def _is_weak_ranking_path(path: str) -> bool:
    p = urllib.parse.urlparse(str(path or "").strip()).path or str(path or "").strip()
    if not p.startswith("/"):
        p = "/" + p
    p_low = p.lower()
    if p_low in ("/", "/index.html", "/readiness.html", "/alerts.html"):
        return True
    return p_low.startswith("/alerts/") and p_low.endswith(".html")


def refresh_keyword_plan(
    max_age_hours: float = 0.0,
    max_keywords: int = 60,
    dry_run: bool = False,
    path: Path = PLAN_PATH,
    gsc_data_override: dict | None = None,
    gsc_striking_override: dict | None = None,
) -> dict:
    existing = load_keyword_plan(path)
    if max_age_hours > 0 and existing.get("updated_at"):
        ts = eg.parse_iso_ts(str(existing["updated_at"]))
        if ts is not None and (time.time() - ts) < max_age_hours * 3600.0 and existing.get("keywords"):
            return existing

    used_slugs, existing_titles, existing_pages, cluster_counts = _load_existing_published()
    gsc_data = gsc_data_override if isinstance(gsc_data_override, dict) else _load_best_gsc_data()
    striking_data = gsc_striking_override if isinstance(gsc_striking_override, dict) else _load_best_gsc_striking_data()
    tw_data = _fetch_json_safe(TOPIC_WEIGHTS_URL)
    cat_weights = (tw_data or {}).get("category_weights") or {}
    readiness_boost = max(0.85, min(1.35, float(cat_weights.get("Readiness", 1.0) or 1.0)))

    entries_by_slug: dict[str, dict] = {}
    existing_by_slug: dict[str, dict] = {}
    for old_it in existing.get("keywords") or []:
        if isinstance(old_it, dict):
            oslug = str(old_it.get("target_slug") or old_it.get("id") or keyword_slug(str(old_it.get("primary_keyword") or "")))
            if oslug:
                existing_by_slug[oslug] = old_it
    excluded_commercial = 0

    # 1a. Paired GSC striking-distance demand (90d & 28d) -> gsc_gap vs gsc_opportunity
    if isinstance(striking_data, dict) and striking_data.get("has_data"):
        s_windows = striking_data.get("windows") or {}
        agg_pairs: dict[str, dict] = {}
        s_top_pages: list[dict] = []
        for win_name in ("90d", "28d"):
            win_obj = s_windows.get(win_name) or {}
            s_top_pages.extend([p for p in (win_obj.get("pages") or []) if isinstance(p, dict)])
            for row in win_obj.get("pairs") or []:
                if not isinstance(row, dict):
                    continue
                q = re.sub(r"\s+", " ", str(row.get("query") or "").strip())
                if not q or _BRAND_QUERY_RE.search(q):
                    continue
                if is_commercial_keyword(q):
                    excluded_commercial += 1
                    continue
                intent = classify_intent(q)
                if not intent:
                    continue
                impr = int(row.get("impressions") or 0)
                clicks = int(row.get("clicks") or 0)
                pos = float(row.get("position") or 0.0)
                raw_path = str(row.get("path") or urllib.parse.urlparse(str(row.get("page") or "")).path or "/")
                if not raw_path.startswith("/"):
                    raw_path = "/" + raw_path
                key = q.lower()
                rec = agg_pairs.setdefault(key, {
                    "query": q,
                    "intent": intent,
                    "impr_28d": 0,
                    "impr_90d": 0,
                    "clicks_28d": 0,
                    "clicks_90d": 0,
                    "best_pos": None,
                    "ranking_pages": set(),
                })
                if win_name == "28d":
                    rec["impr_28d"] += impr
                    rec["clicks_28d"] += clicks
                else:
                    rec["impr_90d"] += impr
                    rec["clicks_90d"] += clicks
                if pos > 0 and (rec["best_pos"] is None or pos < rec["best_pos"]):
                    rec["best_pos"] = pos
                rec["ranking_pages"].add(raw_path)

        for rec in agg_pairs.values():
            best_pos = rec["best_pos"]
            if best_pos is None or not (GSC_POS_MIN <= best_pos <= GSC_POS_MAX):
                continue
            if rec["impr_90d"] < GSC_GAP_MIN_IMPR_90D and rec["impr_28d"] < GSC_GAP_MIN_IMPR_28D:
                continue
            q = rec["query"]
            slug = keyword_slug(q)
            if not slug or slug in entries_by_slug:
                continue
            cid = _match_cluster(q)
            sug = [s for s in fetch_google_suggest_us(q) if s.lower() != q.lower() and classify_intent(s)]
            time.sleep(0.15)

            ranking_pages = sorted(rec["ranking_pages"])
            matched_page = None
            for rp in ranking_pages:
                if _is_weak_ranking_path(rp):
                    continue
                if "/articles/" in rp or "/guides/" in rp:
                    stem = Path(rp).stem
                    if _is_same_readiness_topic(q, stem.replace("-", " "), query_slug=slug, existing_slug=stem):
                        matched_page = {"url": f"https://mwnwire.live{rp}", "title": stem.replace("-", " ").title(), "slug": stem}
                        break
            if not matched_page:
                matched_page = _match_existing_page_for_query(q, existing_pages, s_top_pages)
                if matched_page:
                    m_path = urllib.parse.urlparse(str(matched_page.get("url") or "")).path
                    if _is_weak_ranking_path(m_path):
                        matched_page = None

            if matched_page:
                source = "gsc_opportunity"
                gsc_action = "update_existing"
                base_score = 100.0
            else:
                source = "gsc_gap"
                gsc_action = "write_new_evergreen"
                base_score = 200.0

            score = (
                base_score
                + rec["impr_28d"] * 3.0
                + rec["impr_90d"] * 1.0
                + max(0.0, 46.0 - best_pos)
                + _cluster_rotation_bonus(cid, cluster_counts)
            ) * readiness_boost
            extra = {
                "gsc_position": round(best_pos, 2),
                "gsc_impressions": max(rec["impr_28d"], rec["impr_90d"]),
                "impr_28d": rec["impr_28d"],
                "impr_90d": rec["impr_90d"],
                "clicks_28d": rec["clicks_28d"],
                "clicks_90d": rec["clicks_90d"],
                "ranking_pages": ranking_pages,
                "gsc_action": gsc_action,
            }
            if matched_page:
                extra["matched_existing_url"] = matched_page.get("url", "")
                extra["matched_existing_title"] = matched_page.get("title", "")
            entry = _build_entry(
                q, sug, rec["intent"], source, cid, score,
                used_slugs, existing_titles, extra=extra,
            )
            if gsc_action == "update_existing":
                entry["status"] = "update_existing"
            entries_by_slug[slug] = entry

    # 1b. Legacy GSC striking-distance opportunities (gsc_metrics.json fallback)
    if isinstance(gsc_data, dict) and gsc_data.get("has_data"):
        windows = gsc_data.get("windows") or {}
        merged_gsc: dict[str, dict] = {}
        gsc_top_pages: list[dict] = []
        for win_name in ("28d", "7d"):
            win_obj = windows.get(win_name) or {}
            gsc_top_pages.extend([p for p in (win_obj.get("top_pages") or []) if isinstance(p, dict)])
            for row in win_obj.get("top_queries") or []:
                if not isinstance(row, dict):
                    continue
                q = re.sub(r"\s+", " ", str(row.get("query") or "").strip())
                if not q or _BRAND_QUERY_RE.search(q):
                    continue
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
                key = q.lower()
                if key not in merged_gsc or impr > merged_gsc[key]["impressions"]:
                    merged_gsc[key] = {"query": q, "impressions": impr, "position": pos, "intent": intent}

        for row in merged_gsc.values():
            q = row["query"]
            impr = row["impressions"]
            pos = row["position"]
            intent = row["intent"]
            slug = keyword_slug(q)
            if not slug or slug in entries_by_slug:
                continue
            cid = _match_cluster(q)
            sug = [s for s in fetch_google_suggest_us(q) if s.lower() != q.lower() and classify_intent(s)]
            time.sleep(0.15)
            matched_page = _match_existing_page_for_query(q, existing_pages, gsc_top_pages)
            gsc_action = "update_existing" if matched_page else "write_new_evergreen"
            score = (100.0 + impr * 2.0 + max(0.0, 31.0 - pos) + _cluster_rotation_bonus(cid, cluster_counts)) * readiness_boost
            extra = {
                "gsc_position": round(pos, 2),
                "gsc_impressions": impr,
                "gsc_action": gsc_action,
            }
            if matched_page:
                extra["matched_existing_url"] = matched_page.get("url", "")
                extra["matched_existing_title"] = matched_page.get("title", "")
            entry = _build_entry(
                q, sug, intent, "gsc_opportunity", cid, score,
                used_slugs, existing_titles, extra=extra,
            )
            if gsc_action == "update_existing":
                entry["status"] = "update_existing"
            entries_by_slug[slug] = entry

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
            cid = _match_cluster(primary)
            score = (85.0 + _cluster_rotation_bonus(cid, cluster_counts)) * readiness_boost
            entries_by_slug[slug] = _build_entry(
                primary, [s for s in sug[1:] if s.lower() != primary.lower()],
                intent, "google_trends_us", cid, score,
                used_slugs, existing_titles,
                extra={"trend_topic": q, "trend_traffic": tr.get("traffic", "")},
            )

    # 3. Google Suggest US across all 5 Readiness Clusters (true seed-specific long-tails only, no cross-seed stuffing)
    for cid, cfg in CLUSTERS.items():
        rot_bonus = _cluster_rotation_bonus(cid, cluster_counts)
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

            primary = valid_list[0] if valid_list else seed
            intent = classify_intent(primary) or "informational_problem_aware"
            slug = keyword_slug(primary)
            if slug in entries_by_slug:
                continue
            secondaries = [s for s in valid_list[1:] if s.lower() != primary.lower()]
            state_bonus = 8.0 if intent == "state_season_readiness" else 0.0
            score = (60.0 + len(valid_list) * 1.5 + state_bonus + rot_bonus) * readiness_boost
            entries_by_slug[slug] = _build_entry(
                primary, secondaries, intent, "google_suggest_us", cid, score,
                used_slugs, existing_titles,
            )

    pages_by_slug = {str(pg.get("slug") or "").lower(): pg for pg in existing_pages if pg.get("slug") and pg.get("url")}
    for oslug, prev in existing_by_slug.items():
        if prev.get("status") == "published" and prev.get("published_url") and oslug not in entries_by_slug:
            entries_by_slug[oslug] = dict(prev)

    for slug, entry in entries_by_slug.items():
        prev = existing_by_slug.get(slug)
        if prev:
            if prev.get("status") == "published" and entry.get("status") != "published":
                entry["status"] = "published"
            if prev.get("published_url") and not entry.get("published_url"):
                entry["published_url"] = str(prev["published_url"])
            if prev.get("published_at") and not entry.get("published_at"):
                entry["published_at"] = str(prev["published_at"])
        if entry.get("status") == "published" and not entry.get("published_url"):
            matched = pages_by_slug.get(slug.lower()) or _match_existing_page_for_query(
                str(entry.get("primary_keyword") or ""), existing_pages
            )
            if matched and matched.get("url"):
                entry["published_url"] = str(matched["url"])

    ranked = sorted(
        entries_by_slug.values(),
        key=lambda x: (0 if x["status"] == "queued" else (1 if x["status"] == "update_existing" else 2), -float(x["priority_score"])),
    )[:max_keywords]

    if not ranked and existing.get("keywords"):
        return existing

    plan = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "policy": {
            "mwn_intent": ["informational_problem_aware", "state_season_readiness"],
            "excluded_commercial_for": "elesurvivor.com",
            "gsc_thresholds": {"pos_min": GSC_POS_MIN, "pos_max": GSC_POS_MAX, "min_impressions": GSC_MIN_IMPRESSIONS},
            "cluster_rotation_counts": cluster_counts,
        },
        "stats": {},
        "keywords": ranked,
    }
    _recompute_plan_stats(plan, excluded_commercial=excluded_commercial)
    if not dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
    return plan


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Google-data-driven MWN Readiness Keyword Plan")
    parser.add_argument("--refresh-if-stale", type=float, default=0.0, help="Only refresh if older than N hours")
    parser.add_argument("--force", action="store_true", help="Force refresh even if keyword_plan.json is fresh")
    parser.add_argument("--max-keywords", type=int, default=60, help="Max keywords to keep in plan")
    parser.add_argument("--top", type=int, default=15, help="Print top N queued keywords")
    parser.add_argument("--dry-run", action="store_true", help="Do not write data/keyword_plan.json")
    args = parser.parse_args()

    max_age = 0.0 if args.force else args.refresh_if_stale
    plan = refresh_keyword_plan(
        max_age_hours=max_age,
        max_keywords=args.max_keywords,
        dry_run=args.dry_run,
    )
    stats = plan.get("stats") or {}
    print(
        f"[KEYWORD PLAN] total={stats.get('total', 0)} queued={stats.get('queued', 0)} "
        f"published={stats.get('published', 0)} update_existing={stats.get('update_existing', 0)} "
        f"excluded_commercial={stats.get('excluded_commercial', 0)}"
    )
    if stats.get("by_cluster"):
        print(f"[CLUSTER PLAN] {json.dumps(stats['by_cluster'])}")
    queued = [k for k in (plan.get("keywords") or []) if k.get("status") == "queued"]
    for idx, k in enumerate(queued[: args.top], start=1):
        print(
            f"{idx:2d}. [{k['source']}] ({k['cluster']} -> {k['pillar_guide']}) "
            f"{k['primary_keyword']} | slug={k['target_slug']} | sec={len(k['secondary_keywords'])}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

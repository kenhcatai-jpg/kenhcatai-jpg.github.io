#!/usr/bin/env python3
"""Closed-loop GA4 learning for MWN Web Newsroom (topic weighting, style hints, internal links, state)."""
import json
import math
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
import editorial_guard as eg

TOPIC_WEIGHTS_URL = "https://raw.githubusercontent.com/kenhcatai-jpg/mwn-reels-studio/main/data/topic_weights.json"
GA4_METRICS_URL = "https://raw.githubusercontent.com/kenhcatai-jpg/mwn-reels-studio/main/data/ga4_metrics.json"
FULL_OPTIMIZATION_SESSIONS_THRESHOLD = 200
LEARNING_STATE_PATH = Path("data/web_learning_state.json")
HIGH_RETENTION_CATEGORIES = {"Readiness", "Earth", "US & Canada"}
BUSINESS_VALUE_MULTIPLIERS: dict[str, float] = {
    "Readiness": 1.25,
    "Personal Finance": 1.25,
    "Earth": 1.08,
    "Business": 1.05,
    "Economy": 1.05,
    "US & Canada": 1.00,
    "Markets": 1.00,
    "Innovation": 0.98,
    "World": 0.85,
    "Culture": 0.80,
    "Sport": 0.80,
}

_UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"

# All 50 U.S. states + District of Columbia matching alerts/*.html
US_STATE_ALERTS: tuple[tuple[str, str, re.Pattern], ...] = (
    ("District of Columbia", "/alerts/district-of-columbia.html", re.compile(r"\b(?:washington,?\s*d\.?c\.?|district\s+of\s+columbia)\b", re.I)),
    ("Washington", "/alerts/washington.html", re.compile(r"\b(?:washington\s+state|seattle|spokane|tacoma)\b", re.I)),
    ("Alabama", "/alerts/alabama.html", re.compile(r"\balabama\b", re.I)),
    ("Alaska", "/alerts/alaska.html", re.compile(r"\balaska\b", re.I)),
    ("Arizona", "/alerts/arizona.html", re.compile(r"\barizona\b", re.I)),
    ("Arkansas", "/alerts/arkansas.html", re.compile(r"\barkansas\b", re.I)),
    ("California", "/alerts/california.html", re.compile(r"\bcalifornia\b", re.I)),
    ("Colorado", "/alerts/colorado.html", re.compile(r"\bcolorado\b", re.I)),
    ("Connecticut", "/alerts/connecticut.html", re.compile(r"\bconnecticut\b", re.I)),
    ("Delaware", "/alerts/delaware.html", re.compile(r"\bdelaware\b", re.I)),
    ("Florida", "/alerts/florida.html", re.compile(r"\bflorida\b", re.I)),
    ("Georgia", "/alerts/georgia.html", re.compile(r"\bgeorgia\b", re.I)),
    ("Hawaii", "/alerts/hawaii.html", re.compile(r"\bhawaii\b", re.I)),
    ("Idaho", "/alerts/idaho.html", re.compile(r"\bidaho\b", re.I)),
    ("Illinois", "/alerts/illinois.html", re.compile(r"\billinois\b", re.I)),
    ("Indiana", "/alerts/indiana.html", re.compile(r"\bindiana\b", re.I)),
    ("Iowa", "/alerts/iowa.html", re.compile(r"\biowa\b", re.I)),
    ("Kansas", "/alerts/kansas.html", re.compile(r"\bkansas\b", re.I)),
    ("Kentucky", "/alerts/kentucky.html", re.compile(r"\bkentucky\b", re.I)),
    ("Louisiana", "/alerts/louisiana.html", re.compile(r"\blouisiana\b", re.I)),
    ("Maine", "/alerts/maine.html", re.compile(r"\bmaine\b", re.I)),
    ("Maryland", "/alerts/maryland.html", re.compile(r"\bmaryland\b", re.I)),
    ("Massachusetts", "/alerts/massachusetts.html", re.compile(r"\bmassachusetts\b", re.I)),
    ("Michigan", "/alerts/michigan.html", re.compile(r"\bmichigan\b", re.I)),
    ("Minnesota", "/alerts/minnesota.html", re.compile(r"\bminnesota\b", re.I)),
    ("Mississippi", "/alerts/mississippi.html", re.compile(r"\bmississippi\b", re.I)),
    ("Missouri", "/alerts/missouri.html", re.compile(r"\bmissouri\b", re.I)),
    ("Montana", "/alerts/montana.html", re.compile(r"\bmontana\b", re.I)),
    ("Nebraska", "/alerts/nebraska.html", re.compile(r"\bnebraska\b", re.I)),
    ("Nevada", "/alerts/nevada.html", re.compile(r"\bnevada\b", re.I)),
    ("New Hampshire", "/alerts/new-hampshire.html", re.compile(r"\bnew\s+hampshire\b", re.I)),
    ("New Jersey", "/alerts/new-jersey.html", re.compile(r"\bnew\s+jersey\b", re.I)),
    ("New Mexico", "/alerts/new-mexico.html", re.compile(r"\bnew\s+mexico\b", re.I)),
    ("New York", "/alerts/new-york.html", re.compile(r"\bnew\s+york\b", re.I)),
    ("North Carolina", "/alerts/north-carolina.html", re.compile(r"\bnorth\s+carolina\b", re.I)),
    ("North Dakota", "/alerts/north-dakota.html", re.compile(r"\bnorth\s+dakota\b", re.I)),
    ("Ohio", "/alerts/ohio.html", re.compile(r"\bohio\b", re.I)),
    ("Oklahoma", "/alerts/oklahoma.html", re.compile(r"\boklahoma\b", re.I)),
    ("Oregon", "/alerts/oregon.html", re.compile(r"\boregon\b", re.I)),
    ("Pennsylvania", "/alerts/pennsylvania.html", re.compile(r"\bpennsylvania\b", re.I)),
    ("Rhode Island", "/alerts/rhode-island.html", re.compile(r"\brhode\s+island\b", re.I)),
    ("South Carolina", "/alerts/south-carolina.html", re.compile(r"\bsouth\s+carolina\b", re.I)),
    ("South Dakota", "/alerts/south-dakota.html", re.compile(r"\bsouth\s+dakota\b", re.I)),
    ("Tennessee", "/alerts/tennessee.html", re.compile(r"\btennessee\b", re.I)),
    ("Texas", "/alerts/texas.html", re.compile(r"\btexas\b", re.I)),
    ("Utah", "/alerts/utah.html", re.compile(r"\butah\b", re.I)),
    ("Vermont", "/alerts/vermont.html", re.compile(r"\bvermont\b", re.I)),
    ("Virginia", "/alerts/virginia.html", re.compile(r"\bvirginia\b", re.I)),
    ("West Virginia", "/alerts/west-virginia.html", re.compile(r"\bwest\s+virginia\b", re.I)),
    ("Wisconsin", "/alerts/wisconsin.html", re.compile(r"\bwisconsin\b", re.I)),
    ("Wyoming", "/alerts/wyoming.html", re.compile(r"\bwyoming\b", re.I)),
)

_LOCAL_EMERGENCY_CONTEXT_RE = re.compile(
    r"\b(?:power\s+outage|blackout|grid|ercot|storm|hurricane|tornado|flood|wildfire|freeze|blizzard|ice\s+storm|heat\s*wave|emergency|evacuat|nws|fema|boil\s+water|utility)\b",
    re.I,
)

GUIDE_TARGETS: tuple[tuple[str, str, str, re.Pattern], ...] = (
    (
        "winter_freeze",
        "/guides/winter-freeze-ice-storm-home-survival-kit.html",
        "winter freeze and ice-storm home survival kit",
        re.compile(r"\b(?:winter\s+storm|ice\s+storm|blizzard|freeze\s+warning|arctic\s+blast|polar\s+vortex|snowstorm|wind\s+chill|sub-zero)\b", re.I),
    ),
    (
        "hurricane_gobag",
        "/guides/hurricane-severe-storm-evacuation-go-bag-checklist.html",
        "hurricane and severe-storm evacuation go-bag checklist",
        re.compile(r"\b(?:hurricane|tropical\s+storm|tornado(?:es)?|storm\s+surge|evacuation|severe\s+storm|flash\s+flood|flood\s+warning|wildfire|derecho)\b", re.I),
    ),
    (
        "water_filtration",
        "/guides/emergency-water-filtration-storage-guide.html",
        "emergency water filtration and storage guide",
        re.compile(r"\b(?:boil\s+water|water\s+main|drinking\s+water|water\s+outage|water\s+filtration|contaminated\s+water|drought)\b", re.I),
    ),
    (
        "solar_power_bank",
        "/guides/solar-power-bank-emergency-charging-guide.html",
        "solar power bank and off-grid emergency charging guide",
        re.compile(r"\b(?:solar\s+(?:power|charger|panel)|portable\s+power|backup\s+power|power\s+bank|battery\s+reserve|off-grid\s+charging|generator)\b", re.I),
    ),
    (
        "blackout_72h",
        "/guides/best-72-hour-blackout-power-outage-kit.html",
        "72-hour blackout and power outage kit guide",
        re.compile(r"\b(?:power\s+outage|blackout|rolling\s+blackout|power\s+grid|electric(?:al)?\s+grid|transmission\s+grid|ercot|pjm|grid\s+(?:emergency|strain|capacity)|without\s+power|substation|utility\s+outage)\b", re.I),
    ),
)


def _fetch_json_safe(url: str, timeout: int = 10) -> tuple[dict | None, str | None]:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": _UA})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if not isinstance(data, dict):
            return None, "invalid_json_root"
        return data, None
    except Exception as exc:
        return None, str(exc)[:160]


def _humanize_slug(page_path: str) -> str:
    slug = Path(page_path).stem
    slug = re.sub(r"-[0-9a-f]{6}$", "", slug, flags=re.I)
    return slug.replace("-", " ").strip().title()


def _build_article_lookup(
    news_articles: list[dict] | None,
    articles_map: dict | None,
    slugs_map: dict | None,
) -> dict[str, dict]:
    by_url: dict[str, dict] = {}
    for item in news_articles or []:
        if isinstance(item, dict) and item.get("url"):
            by_url[item["url"]] = item

    by_path: dict[str, dict] = {}
    for url, rel_path in (slugs_map or {}).items():
        if not isinstance(rel_path, str):
            continue
        norm_path = "/" + rel_path.lstrip("/")
        item = by_url.get(url) or {}
        rep = (articles_map or {}).get(url) if isinstance(articles_map, dict) else None
        title = str(item.get("title") or "").strip()
        paras = rep.get("paragraphs") if isinstance(rep, dict) else None
        lead = ""
        if isinstance(paras, list) and paras:
            lead = re.sub(r"\s+", " ", str(paras[0] or "")).strip()[:160]
        elif item.get("summary"):
            lead = re.sub(r"\s+", " ", str(item.get("summary") or "")).strip()[:160]
        by_path[norm_path] = {
            "title": title,
            "lead": lead,
            "category": str(item.get("category") or ""),
            "noindex": bool(rep.get("noindex")) if isinstance(rep, dict) else False,
        }
    return by_path


def _extract_page_samples(
    ga4_metrics: dict | None,
    article_lookup: dict[str, dict],
) -> tuple[list[dict], list[dict]]:
    pages = (ga4_metrics or {}).get("pages")
    if not isinstance(pages, list):
        return [], []

    positive_candidates: list[dict] = []
    bounce_candidates: list[dict] = []

    for row in pages:
        if not isinstance(row, dict):
            continue
        page_path = str(row.get("page_path") or "").strip()
        if not page_path.startswith("/articles/"):
            continue
        sessions = int(row.get("sessions") or 0)
        engaged = int(row.get("engaged_sessions") or 0)
        avg_dur = float(row.get("average_session_duration") or 0.0)
        if sessions < 15:
            continue

        meta = article_lookup.get(page_path) or {}
        if meta.get("noindex"):
            continue
        title = (meta.get("title") or _humanize_slug(page_path)).strip()
        if not title or eg.is_stub_title(title):
            continue
        lead = str(meta.get("lead") or "").strip()

        entry = {
            "page_path": page_path,
            "title": title,
            "lead": lead,
            "avg_duration_sec": round(avg_dur, 1),
            "sessions": sessions,
            "engaged_sessions": engaged,
        }
        if avg_dur > 0:
            positive_candidates.append(entry)
        if engaged == 0 or avg_dur < 10.0:
            bounce_candidates.append(entry)

    positive_candidates.sort(
        key=lambda x: (x["engaged_sessions"] > 0, x["avg_duration_sec"], x["engaged_sessions"], x["sessions"]),
        reverse=True,
    )
    bounce_candidates.sort(
        key=lambda x: (-x["sessions"], x["avg_duration_sec"]),
    )
    return positive_candidates[:3], bounce_candidates[:3]


def load_ga4_learning_context(
    news_articles: list[dict] | None = None,
    articles_map: dict | None = None,
    slugs_map: dict | None = None,
    *,
    topic_weights_data: dict | None = None,
    ga4_metrics_data: dict | None = None,
    topic_weights_url: str = TOPIC_WEIGHTS_URL,
    ga4_metrics_url: str = GA4_METRICS_URL,
) -> dict:
    """Safely load GA4 + topic_weights learning context with full network/schema fallback."""
    tw_err = None
    ga_err = None
    if topic_weights_data is None:
        topic_weights_data, tw_err = _fetch_json_safe(topic_weights_url)
    if ga4_metrics_data is None:
        ga4_metrics_data, ga_err = _fetch_json_safe(ga4_metrics_url)

    tw_ok = isinstance(topic_weights_data, dict)
    ga_ok = isinstance(ga4_metrics_data, dict)

    summary = (ga4_metrics_data or {}).get("summary") or {}
    try:
        total_sessions_7d = int(summary.get("total_sessions") or 0)
    except (TypeError, ValueError):
        total_sessions_7d = 0

    raw_weights = (topic_weights_data or {}).get("category_weights") or {}
    clean_raw_weights: dict[str, float] = {}
    for cat, val in raw_weights.items():
        if not isinstance(cat, str):
            continue
        try:
            clean_raw_weights[cat] = float(val)
        except (TypeError, ValueError):
            continue
    if tw_ok or ga_ok:
        clean_raw_weights.setdefault("Readiness", 1.0)
        clean_raw_weights.setdefault("Personal Finance", 1.0)

    lookup = _build_article_lookup(news_articles, articles_map, slugs_map)
    noindex_paths = {p for p, m in lookup.items() if m.get("noindex")}
    ga_pages = (ga4_metrics_data or {}).get("pages") or []
    excluded_noindex_pages = sum(
        1 for row in ga_pages
        if isinstance(row, dict) and str(row.get("page_path") or "").strip() in noindex_paths
    )

    if not tw_ok and not ga_ok:
        mode = "fallback"
        mode_label = "Fallback (lỗi mạng/dữ liệu)"
        applied_weights: dict[str, float] = {}
        policy = {"exploit_ratio": 0.0, "explore_ratio": 1.0, "min_diversity_ratio": 0.30, "weight_bounds": [1.0, 1.0]}
        top_categories: list[str] = []
    elif total_sessions_7d < FULL_OPTIMIZATION_SESSIONS_THRESHOLD:
        mode = "ramp_up"
        mode_label = f"Chạy đà (<{FULL_OPTIMIZATION_SESSIONS_THRESHOLD} sessions)"
        applied_weights = {
            cat: round(max(0.80, min(1.20, w * BUSINESS_VALUE_MULTIPLIERS.get(cat, 1.0))), 2)
            for cat, w in clean_raw_weights.items()
        }
        policy = {"exploit_ratio": 0.70, "explore_ratio": 0.30, "min_diversity_ratio": 0.30, "weight_bounds": [0.80, 1.20]}
        top_categories = [
            cat for cat, _ in sorted(applied_weights.items(), key=lambda kv: kv[1], reverse=True)[:2]
        ]
    else:
        mode = "full_70_30"
        mode_label = "Tối ưu đầy đủ (70/30)"
        applied_weights = {
            cat: round(max(0.60, min(1.80, w * BUSINESS_VALUE_MULTIPLIERS.get(cat, 1.0))), 2)
            for cat, w in clean_raw_weights.items()
        }
        policy = {"exploit_ratio": 0.70, "explore_ratio": 0.30, "min_diversity_ratio": 0.30, "weight_bounds": [0.60, 1.80]}
        breakdown = (topic_weights_data or {}).get("category_breakdown") or []
        ranked_cats = [
            str(r.get("category"))
            for r in sorted(
                [b for b in breakdown if isinstance(b, dict) and b.get("category")],
                key=lambda b: (
                    float(b.get("score") or 0.0) * BUSINESS_VALUE_MULTIPLIERS.get(str(b.get("category")), 1.0),
                    applied_weights.get(str(b.get("category")), 1.0),
                ),
                reverse=True,
            )
            if applied_weights.get(str(r.get("category")), 1.0) > 1.0 or float(r.get("score") or 0.0) > 0
        ]
        if not ranked_cats:
            ranked_cats = [c for c, _ in sorted(applied_weights.items(), key=lambda kv: kv[1], reverse=True)]
        top_categories = ranked_cats[:3]

    top_duration_samples, avoid_bounce_samples = _extract_page_samples(ga4_metrics_data, lookup)

    return {
        "source_status": {
            "topic_weights_ok": tw_ok,
            "ga4_metrics_ok": ga_ok,
            "topic_weights_error": tw_err,
            "ga4_metrics_error": ga_err,
        },
        "ga4_updated_at": str((ga4_metrics_data or {}).get("updated_at") or ""),
        "topic_weights_updated_at": str((topic_weights_data or {}).get("updated_at") or ""),
        "total_sessions_7d": total_sessions_7d,
        "threshold_sessions": FULL_OPTIMIZATION_SESSIONS_THRESHOLD,
        "excluded_noindex_pages": excluded_noindex_pages,
        "mode": mode,
        "mode_label": mode_label,
        "policy": policy,
        "applied_category_weights": applied_weights,
        "top_categories": top_categories,
        "top_duration_samples": top_duration_samples,
        "avoid_bounce_samples": avoid_bounce_samples,
    }


def apply_ga4_score_adjustment(base_score: float, category: str, ctx: dict | None) -> float:
    """Adjust candidate priority score using GA4 category weight without flipping sign."""
    if not ctx:
        return base_score
    weights = ctx.get("applied_category_weights") or {}
    mult = float(weights.get(category, 1.0))
    if abs(mult - 1.0) < 1e-6:
        return base_score
    delta = max(abs(base_score), 20.0) * (mult - 1.0)
    return round(base_score + delta, 2)


def apply_learning_slot_policy(ordered: list[dict], ctx: dict | None, max_slots: int = 6) -> list[dict]:
    """Enforce >=30% diversity in ramp_up (<200) or 70/30 exploit/explore in full_70_30 (>=200)."""
    if not ordered or not ctx or max_slots <= 1:
        return ordered
    mode = ctx.get("mode")
    if mode not in ("ramp_up", "full_70_30"):
        return ordered

    window = min(max_slots, len(ordered))
    if mode == "ramp_up":
        weights = ctx.get("applied_category_weights") or {}
        dominant_cat = max(weights.items(), key=lambda kv: kv[1])[0] if weights else ""
        if not dominant_cat:
            return ordered
        min_diverse = max(1, math.ceil(window * 0.30))
        diverse_pool = [it for it in ordered if it.get("category") != dominant_cat]
        if not diverse_pool:
            return ordered
        dom_pool = [it for it in ordered if it.get("category") == dominant_cat]
        max_dom = window - min_diverse
        top_dom = dom_pool[:max_dom]
        top_div = diverse_pool[: window - len(top_dom)]
        selected_top = top_dom + top_div
        selected_urls = {it.get("url") for it in selected_top if it.get("url")}
        rest = [it for it in ordered if it.get("url") not in selected_urls]
        return selected_top + rest

    # full_70_30
    top_cats = set(ctx.get("top_categories") or [])
    if not top_cats:
        return ordered
    exploit_target = max(1, round(window * 0.70))
    explore_target = max(1, window - exploit_target)
    exploit_pool = [it for it in ordered if it.get("category") in top_cats]
    explore_pool = [it for it in ordered if it.get("category") not in top_cats]
    if not exploit_pool or not explore_pool:
        return ordered

    chosen_exploit = exploit_pool[:exploit_target]
    chosen_explore = explore_pool[:explore_target]
    selected_top = chosen_exploit + chosen_explore
    selected_urls = {it.get("url") for it in selected_top if it.get("url")}
    rest = [it for it in ordered if it.get("url") not in selected_urls]
    return selected_top + rest


def format_ga4_style_hint(ctx: dict | None) -> str:
    """Build concise few-shot headline/lead style hint from GA4 high-duration & quick-bounce pages."""
    if not ctx:
        return ""
    top_samples = ctx.get("top_duration_samples") or []
    bounce_samples = ctx.get("avoid_bounce_samples") or []
    parts: list[str] = []
    if top_samples:
        examples = "; ".join(
            f'"{s["title"]}" ({s["avg_duration_sec"]}s avg read)'
            for s in top_samples[:3]
        )
        parts.append(
            "GA4 High-Retention Examples (mirror this concrete, high-stakes U.S. framing in your lead): "
            + examples
        )
    if bounce_samples:
        avoid = "; ".join(f'"{s["title"]}"' for s in bounce_samples[:3])
        parts.append(
            "GA4 Quick-Bounce Patterns to AVOID (do not write vague, generic, or low-stakes openings like): "
            + avoid
        )
    return "\n".join(parts)


def select_internal_link(item: dict, paragraphs: list[str]) -> dict | None:
    """Pick 1 natural /alerts/<state>.html or /guides/*.html link for high-retention categories."""
    cat = str(item.get("category") or "").strip()
    if cat not in HIGH_RETENTION_CATEGORIES:
        return None
    joined_paras = " ".join(str(p or "") for p in paragraphs)
    if "/alerts/" in joined_paras or "/guides/" in joined_paras:
        return None

    full_text = " ".join([
        str(item.get("title") or ""),
        str(item.get("summary") or ""),
        joined_paras,
    ])
    has_emergency_ctx = bool(_LOCAL_EMERGENCY_CONTEXT_RE.search(full_text))

    if cat in ("Readiness", "Earth") or has_emergency_ctx:
        for state_name, href, pat in US_STATE_ALERTS:
            if pat.search(full_text):
                return {
                    "kind": "state_alert",
                    "matched": state_name,
                    "href": href,
                    "anchor": f"live {state_name} weather alerts and 72-hour blackout checklist",
                }

    for guide_key, href, anchor, pat in GUIDE_TARGETS:
        if pat.search(full_text):
            return {
                "kind": "guide",
                "matched": guide_key,
                "href": href,
                "anchor": anchor,
            }
    return None


def inject_internal_link(paragraphs: list[str], link_info: dict | None) -> tuple[list[str], bool]:
    """Append 1 natural newsroom sentence with [anchor](href) into the penultimate paragraph."""
    if not paragraphs or not link_info:
        return paragraphs, False
    joined = " ".join(paragraphs)
    if link_info["href"] in joined:
        return paragraphs, False

    if link_info["kind"] == "state_alert":
        sentence = (
            f"Affected residents can track local updates via our "
            f"[{link_info['anchor']}]({link_info['href']})."
        )
    else:
        sentence = (
            f"Households preparing for service disruptions can review our "
            f"[{link_info['anchor']}]({link_info['href']})."
        )

    updated = list(paragraphs)
    target_idx = len(updated) - 2 if len(updated) >= 3 else len(updated) - 1
    updated[target_idx] = updated[target_idx].rstrip() + " " + sentence
    return updated, True


def write_learning_state(
    ctx: dict,
    run_summary: dict | None = None,
    path: Path = LEARNING_STATE_PATH,
) -> dict:
    """Persist lightweight GA4->Newsroom learning state for dashboard.html."""
    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "source_status": ctx.get("source_status") or {},
        "ga4_updated_at": ctx.get("ga4_updated_at") or "",
        "topic_weights_updated_at": ctx.get("topic_weights_updated_at") or "",
        "total_sessions_7d": int(ctx.get("total_sessions_7d") or 0),
        "threshold_sessions": int(ctx.get("threshold_sessions") or FULL_OPTIMIZATION_SESSIONS_THRESHOLD),
        "excluded_noindex_pages": int(ctx.get("excluded_noindex_pages") or 0),
        "mode": ctx.get("mode") or "fallback",
        "mode_label": ctx.get("mode_label") or "Fallback",
        "policy": ctx.get("policy") or {},
        "applied_category_weights": ctx.get("applied_category_weights") or {},
        "top_categories": ctx.get("top_categories") or [],
        "top_duration_samples": ctx.get("top_duration_samples") or [],
        "avoid_bounce_samples": ctx.get("avoid_bounce_samples") or [],
        "last_run_summary": run_summary or {},
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload

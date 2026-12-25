#!/usr/bin/env python3
"""
Static SEO Page, Sitemap, Robots & RSS Feed Generator for MWN.
Generates:
- articles/<slug>.html (pure static HTML with NewsArticle JSON-LD, Open Graph, Twitter Cards)
- sitemap.xml
- robots.txt
- feed.xml (site's own RSS feed for automated social posting to your own Fanpages)
"""
import hashlib
import unicodedata
import html
import json
import re
import shutil
import subprocess
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import quote
import editorial_guard as eg

BASE_URL = "https://mwnwire.live"
DEFAULT_BEEHIIV_FORM_ID = "55e73051-3a73-4e9a-9d8b-5d00992606bf"
DEFAULT_BEEHIIV_LOADER = "https://subscribe-forms.beehiiv.com/v3/loader.js"
DEFAULT_BEEHIIV_ATTR = "https://subscribe-forms.beehiiv.com/attribution.js"


def _load_newsletter_cfg() -> dict:
    p = Path("data/newsletter_config.json")
    try:
        if p.exists():
            cfg = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(cfg, dict):
                return cfg
    except Exception:
        pass
    return {}


_NL_CFG = _load_newsletter_cfg()
# Disabled until site reaches 10,000 monthly sessions to optimize mobile speed and reduce banner fatigue.
GROW_SCRIPT = ""
OFFICIAL_SAME_AS = [
    "https://t.me/mwnwire",
    "https://bsky.app/profile/mwnwire.live",
    "https://www.youtube.com/@MWNWire",
]
EDITORIAL_AUTHORS = {
    "daniel-mercer": {
        "name": "Daniel Mercer",
        "job_title": "Senior Grid & Emergency Readiness Editor",
        "desk": "MWN U.S. Readiness Desk",
        "anchor": "daniel-mercer",
    },
    "claire-vance": {
        "name": "Claire Vance",
        "job_title": "U.S. Personal Finance & Energy Markets Editor",
        "desk": "MWN Personal Finance & Economy Desk",
        "anchor": "claire-vance",
    },
    "hannah-caldwell": {
        "name": "Hannah Caldwell",
        "job_title": "Washington Policy & Federal Agencies Editor",
        "desk": "MWN Washington Desk",
        "anchor": "hannah-caldwell",
    },
    "marcus-lin": {
        "name": "Marcus Lin",
        "job_title": "U.S. Infrastructure & Technology Editor",
        "desk": "MWN Infrastructure & Tech Desk",
        "anchor": "marcus-lin",
    },
    "david-kowalski": {
        "name": "David Kowalski",
        "job_title": "Severe Weather & Earth Systems Editor",
        "desk": "MWN Severe Weather & Grid Desk",
        "anchor": "david-kowalski",
    },
}


def resolve_author_profile(category: str, raw_byline: str = "") -> dict:
    low_by = (raw_byline or "").lower()
    for profile in EDITORIAL_AUTHORS.values():
        if profile["name"].lower() in low_by:
            return profile
    cat = (category or "").strip().lower()
    if cat == "personal finance" or "finance" in low_by or "markets" in low_by or "business" in cat:
        return EDITORIAL_AUTHORS["claire-vance"]
    if cat == "readiness" or "readiness" in low_by or "survival" in low_by or "outage" in low_by:
        return EDITORIAL_AUTHORS["daniel-mercer"]
    if cat == "earth" or "weather" in low_by or "climate" in low_by or "earth" in low_by:
        return EDITORIAL_AUTHORS["david-kowalski"]
    if cat == "innovation" or "tech" in low_by or "ai" in low_by or "cyber" in low_by:
        return EDITORIAL_AUTHORS["marcus-lin"]
    return EDITORIAL_AUTHORS["hannah-caldwell"]


DESK_ANCHORS = {
    "US & Canada": "hannah-caldwell",
    "Business": "claire-vance",
    "Personal Finance": "claire-vance",
    "Innovation": "marcus-lin",
    "Earth": "david-kowalski",
    "Readiness": "daniel-mercer",
}
NAV_CATEGORIES = ["US & Canada", "World", "Business", "Personal Finance", "Innovation", "Earth", "Readiness"]
HOME_STRIP_CATEGORIES = ("US & Canada", "World", "Business", "Personal Finance", "Innovation", "Earth", "Readiness")

READINESS_CLUSTERS = [
    {
        "id": "blackout_72h",
        "title": "72-Hour Blackout & Grid Outage Readiness",
        "desc": "Grid strain, rolling blackouts, refrigerator food safety, backup power checklists, and carbon monoxide safety.",
        "guide": "/guides/best-72-hour-blackout-power-outage-kit.html",
        "guide_title": "Best 72-Hour Blackout & Power Outage Kit",
        "guide_anchor": "72-hour blackout and power outage kit guide",
        "default_states": [("Texas", "texas"), ("California", "california")],
    },
    {
        "id": "winter_freeze",
        "title": "Winter Freeze & Ice-Storm Home Survival",
        "desc": "Frozen pipe prevention, safe off-grid home heating, winter blizzard car kits, and cold-weather outages.",
        "guide": "/guides/winter-freeze-ice-storm-home-survival-kit.html",
        "guide_title": "Winter Freeze & Ice-Storm Home Survival Kit",
        "guide_anchor": "winter freeze and ice-storm home survival kit",
        "default_states": [("Texas", "texas"), ("Minnesota", "minnesota")],
    },
    {
        "id": "hurricane_gobag",
        "title": "Hurricane, Flood & Evacuation Go-Bag",
        "desc": "15-minute evacuation go-bags, flash flood driving thresholds, wildfire evacuations, and severe storm prep.",
        "guide": "/guides/hurricane-severe-storm-evacuation-go-bag-checklist.html",
        "guide_title": "Hurricane & Severe-Storm Evacuation Go-Bag Checklist",
        "guide_anchor": "hurricane and severe-storm evacuation go-bag checklist",
        "default_states": [("Florida", "florida"), ("Louisiana", "louisiana")],
    },
    {
        "id": "water_filtration",
        "title": "Emergency Water Filtration & Boiling",
        "desc": "FEMA 1-gallon daily water math, CDC 1-minute boil-water advisory steps, infant formula, and purification.",
        "guide": "/guides/emergency-water-filtration-storage-guide.html",
        "guide_title": "Emergency Water Filtration & Storage Guide",
        "guide_anchor": "emergency water filtration and storage guide",
        "default_states": [("Louisiana", "louisiana"), ("Arizona", "arizona")],
    },
    {
        "id": "solar_power_bank",
        "title": "Solar & Off-Grid Emergency Charging",
        "desc": "Portable solar panel sizing, CPAP battery math, virtual power plants, and multi-day phone battery settings.",
        "guide": "/guides/solar-power-bank-emergency-charging-guide.html",
        "guide_title": "Solar Power Bank & Off-Grid Emergency Charging Guide",
        "guide_anchor": "solar power bank and off-grid emergency charging guide",
        "default_states": [("California", "california"), ("Texas", "texas")],
    },
]
READINESS_CLUSTER_BY_ID = {c["id"]: c for c in READINESS_CLUSTERS}

US_STATE_LINKS = [
    ("District of Columbia", "district-of-columbia"),
    ("North Carolina", "north-carolina"),
    ("North Dakota", "north-dakota"),
    ("South Carolina", "south-carolina"),
    ("South Dakota", "south-dakota"),
    ("New Hampshire", "new-hampshire"),
    ("New Jersey", "new-jersey"),
    ("New Mexico", "new-mexico"),
    ("New York", "new-york"),
    ("Rhode Island", "rhode-island"),
    ("West Virginia", "west-virginia"),
    ("Connecticut", "connecticut"),
    ("Massachusetts", "massachusetts"),
    ("Mississippi", "mississippi"),
    ("Pennsylvania", "pennsylvania"),
    ("California", "california"),
    ("Washington", "washington"),
    ("Minnesota", "minnesota"),
    ("Louisiana", "louisiana"),
    ("Tennessee", "tennessee"),
    ("Wisconsin", "wisconsin"),
    ("Alabama", "alabama"),
    ("Arizona", "arizona"),
    ("Arkansas", "arkansas"),
    ("Colorado", "colorado"),
    ("Delaware", "delaware"),
    ("Florida", "florida"),
    ("Georgia", "georgia"),
    ("Hawaii", "hawaii"),
    ("Illinois", "illinois"),
    ("Indiana", "indiana"),
    ("Kentucky", "kentucky"),
    ("Maryland", "maryland"),
    ("Michigan", "michigan"),
    ("Missouri", "missouri"),
    ("Montana", "montana"),
    ("Nebraska", "nebraska"),
    ("Nevada", "nevada"),
    ("Oklahoma", "oklahoma"),
    ("Oregon", "oregon"),
    ("Vermont", "vermont"),
    ("Virginia", "virginia"),
    ("Wyoming", "wyoming"),
    ("Alaska", "alaska"),
    ("Idaho", "idaho"),
    ("Kansas", "kansas"),
    ("Maine", "maine"),
    ("Texas", "texas"),
    ("Iowa", "iowa"),
    ("Ohio", "ohio"),
    ("Utah", "utah"),
]
_STATE_NAME_BY_SLUG = {slug: name for name, slug in US_STATE_LINKS}


def detect_mentioned_states(title: str, paragraphs: list[str], max_states: int = 3) -> list[tuple[str, str]]:
    """Detect U.S. states/DC mentioned in title and paragraphs, ordered by relevance."""
    cleaned_paras = [re.sub(r"\[([^\[\]]+)\]\([^)]+\)", r"\1", str(p or "")) for p in (paragraphs or [])]
    title_txt = str(title or "")
    body_txt = "\n".join(cleaned_paras)
    full_txt = f"{title_txt}\n{body_txt}"

    dc_re = re.compile(r"\b(?:Washington,?\s*D\.?C\.?|District\s+of\s+Columbia)\b")
    dc_hits = len(dc_re.findall(full_txt))
    title_scrub = dc_re.sub(" ", title_txt)
    body_scrub = dc_re.sub(" ", body_txt)

    scored: list[tuple[int, int, int, str, str]] = []
    for name, slug in US_STATE_LINKS:
        if slug == "district-of-columbia":
            if dc_hits > 0:
                in_title = 1 if dc_re.search(title_txt) else 0
                first_pos = dc_re.search(full_txt).start()
                scored.append((in_title, dc_hits, -first_pos, name, slug))
            continue
        if slug == "washington":
            if dc_hits > 0 and not re.search(r"\b(?:Washington\s+state|Seattle|Spokane|Tacoma|Olympia|Pacific\s+Northwest)\b", full_txt, re.I):
                continue
        pat = re.compile(r"\b" + re.escape(name) + r"\b")
        t_hits = len(pat.findall(title_scrub))
        b_hits = len(pat.findall(body_scrub))
        total_hits = t_hits + b_hits
        if total_hits > 0:
            m_first = pat.search(f"{title_scrub}\n{body_scrub}")
            first_pos = m_first.start() if m_first else 999999
            scored.append((1 if t_hits > 0 else 0, total_hits, -first_pos, name, slug))

    scored.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
    return [(name, slug) for _, _, _, name, slug in scored[:max_states]]


def _inject_state_link_in_para_html(para_html: str, state_name: str, state_slug: str) -> tuple[str, bool]:
    """Link the first plain-text mention of state_name outside <a> tags to ../alerts/<slug>.html."""
    if f"../alerts/{state_slug}.html" in para_html:
        return para_html, False
    pat = re.compile(r"\b" + re.escape(state_name) + r"\b")
    parts = re.split(r"(<a\b[^>]*>.*?</a>)", para_html, flags=re.I | re.S)
    for idx, part in enumerate(parts):
        if idx % 2 == 1:
            continue
        m = pat.search(part)
        if m:
            link = f'<a href="../alerts/{esc(state_slug)}.html" class="inline-internal-link">{m.group(0)}</a>'
            parts[idx] = part[:m.start()] + link + part[m.end():]
            return "".join(parts), True
    return para_html, False


def infer_readiness_cluster(title: str, summary: str = "", rep: dict | None = None) -> str:
    if isinstance(rep, dict):
        for blk_key in ("evergreen_seo", "niche_seo"):
            blk = rep.get(blk_key)
            if isinstance(blk, dict):
                c = str(blk.get("cluster") or "").strip()
                if c in READINESS_CLUSTER_BY_ID:
                    return c
                pil = str(blk.get("pillar") or "").strip().lower()
                pil_map = {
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
                }
                if pil in pil_map:
                    return pil_map[pil]
    low = f"{title} {summary}".lower()
    if any(k in low for k in ("pipe", "freeze", "frozen", "winter", "blizzard", "snow", "heat a house", "heat home", "ice storm")):
        return "winter_freeze"
    if any(k in low for k in ("hurricane", "evacuat", "wildfire", "flood", "go bag", "go-bag", "tornado")):
        return "hurricane_gobag"
    if any(k in low for k in ("water", "boil", "formula", "purify", "filtration", "drought")):
        return "water_filtration"
    if any(k in low for k in ("solar", "watt", "cpap", "phone battery", "charging", "virtual power plant", "battery")):
        return "solar_power_bank"
    return "blackout_72h"


_TITLE_STOPWORDS = frozenset({
    "a", "an", "and", "as", "at", "by", "for", "from", "in", "into",
    "of", "on", "or", "the", "to", "with", "without",
})


def fit_seo_title(raw_title: str, max_len: int = 60) -> str:
    txt = html.unescape(raw_title or "")
    txt = re.sub(r"\s+", " ", txt).strip()
    if not txt or len(txt) <= max_len:
        return txt
    cut = txt[: max_len + 1].rsplit(" ", 1)[0].rstrip(",;:-|—–")
    while cut and " " in cut:
        last_word = cut.rsplit(" ", 1)[-1].lower().strip(".,;:-|—–'\"")
        if last_word in _TITLE_STOPWORDS and len(cut.rsplit(" ", 1)[0]) >= 18:
            cut = cut.rsplit(" ", 1)[0].rstrip(",;:-|—–")
        else:
            break
    return cut if len(cut) >= 18 else txt[:max_len].rstrip()


_ELESURVIVOR_EARTH_RE = re.compile(
    r"\b(?:power\s+outage|blackout|rolling\s+blackout|power\s+grid|"
    r"grid\s+(?:strain|alert|reliability|supply|outage)|ercot|pjm|"
    r"severe\s+weather|hurricane|tornado|flash\s+flood|wildfire|blizzard|"
    r"ice\s+storm|freeze\s+warning|winter\s+storm|evacuat|boil\s+water|"
    r"backup\s+power|emergency\s+preparedness|72-hour)\b",
    re.I,
)


def is_elesurvivor_eligible_article(a: dict, rep: dict | None = None) -> bool:
    """Allow EleSurvivor CTAs only on Readiness, Evergreen/Niche prep, or severe-weather/grid Earth stories."""
    rep_obj = rep if isinstance(rep, dict) else {}
    cat = str(a.get("category") or "").strip().lower()
    if cat == "readiness":
        return True
    if rep_obj.get("evergreen_seo") or rep_obj.get("niche_seo"):
        return True
    if cat == "earth":
        combined = " ".join([
            str(a.get("title") or ""),
            str(a.get("summary") or ""),
            " ".join(str(p or "") for p in (rep_obj.get("paragraphs") or [])[:2]),
        ])
        return bool(_ELESURVIVOR_EARTH_RE.search(combined))
    return False


def inject_readiness_cluster_links(
    paragraphs: list[str],
    title: str,
    cluster_id: str,
    sibling_articles: list[tuple[str, str]],
    state_pair: tuple[str, str] | None = None,
) -> tuple[list[str], bool]:
    """Ensure Readiness article paragraphs include /alerts/<state>.html, /guides/<cluster>.html, and 1-2 cluster siblings."""
    if not paragraphs:
        return paragraphs, False
    updated = list(paragraphs)
    joined = " ".join(str(p or "") for p in updated)
    c_meta = READINESS_CLUSTER_BY_ID.get(cluster_id, READINESS_CLUSTERS[0])
    changed = False

    prose_idxs = [
        i for i, p in enumerate(updated)
        if i > 0 and str(p).strip() and not str(p).strip().startswith(("## ", "### ", "- ", "* ", "|"))
    ]
    if not prose_idxs:
        prose_idxs = [i for i, p in enumerate(updated) if str(p).strip() and not str(p).strip().startswith(("## ", "### "))]
    if not prose_idxs:
        return updated, False

    if "/alerts/" not in joined:
        if state_pair is None:
            detected = detect_mentioned_states(title, updated, max_states=1)
            state_pair = detected[0] if detected else c_meta["default_states"][0]
        st_name, st_slug = state_pair
        slot = prose_idxs[min(1, len(prose_idxs) - 1)]
        updated[slot] = updated[slot].rstrip() + (
            f" Affected residents can monitor [live {st_name} weather alerts and 72-hour blackout checklist](/alerts/{st_slug}.html)."
        )
        joined += f" /alerts/{st_slug}.html"
        changed = True

    if "/guides/" not in joined:
        guide_href = c_meta["guide"]
        guide_anchor = c_meta["guide_anchor"]
        slot = prose_idxs[-1]
        updated[slot] = updated[slot].rstrip() + (
            f" For step-by-step kit sizing, review our [{guide_anchor}]({guide_href})."
        )
        joined += f" {guide_href}"
        changed = True

    added_sibs = 0
    for sib_title, sib_href in sibling_articles:
        if added_sibs >= 2:
            break
        if not sib_href or sib_href in joined:
            continue
        clean_t = re.sub(r"[\[\]]", "", sib_title).strip().rstrip(".!?")
        if len(clean_t) > 85:
            clean_t = clean_t[:82].rsplit(" ", 1)[0].rstrip(",;:-") + "…"
        slot = prose_idxs[len(prose_idxs) // 2] if added_sibs == 0 else prose_idxs[max(0, len(prose_idxs) - 2)]
        updated[slot] = updated[slot].rstrip() + f" See also our related readiness guide: [{clean_t}]({sib_href})."
        joined += f" {sib_href}"
        added_sibs += 1
        changed = True

    return updated, changed


def build_home_feed(
    selected: list[tuple[dict, str]],
    updated_at: str,
    max_recent: int = 50,
    strip_min_per_cat: int = 8,
) -> dict:
    """Build a slim homepage feed (~50 newest full reports + strip category backfill)."""
    chosen: list[tuple[dict, str]] = list(selected[:max_recent])
    seen_urls = {a.get("url") for a, _ in chosen if a.get("url")}

    cat_img_counts: dict[str, int] = {}
    for a, _ in chosen:
        if a.get("image"):
            cat = a.get("category") or ""
            cat_img_counts[cat] = cat_img_counts.get(cat, 0) + 1

    for cat in HOME_STRIP_CATEGORIES:
        if cat_img_counts.get(cat, 0) >= strip_min_per_cat:
            continue
        for a, slug in selected[max_recent:]:
            if a.get("category") != cat or not a.get("image"):
                continue
            u = a.get("url")
            if not u or u in seen_urls:
                continue
            chosen.append((a, slug))
            seen_urls.add(u)
            cat_img_counts[cat] = cat_img_counts.get(cat, 0) + 1
            if cat_img_counts[cat] >= strip_min_per_cat:
                break

    slim_articles = []
    for a, slug in chosen:
        summary = a.get("card_summary") or a.get("summary") or ""
        slim_articles.append({
            "title": a.get("title", ""),
            "url": a.get("url", ""),
            "image": a.get("image", ""),
            "category": a.get("category", ""),
            "published_at": a.get("published_at", ""),
            "source": a.get("source", ""),
            "card_summary": summary,
            "slug": f"articles/{slug}.html",
            "has_full": True,
        })

    return {
        "updated_at": updated_at,
        "total": len(selected),
        "articles": slim_articles,
    }


def slugify(text: str, url: str) -> str:
    norm = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^a-z0-9]+", "-", norm.lower()).strip("-")
    s = re.sub(r"-+", "-", s).strip("-")
    if len(s) > 55:
        cut = s[:56].rsplit("-", 1)[0].strip("-")
        s = cut if len(cut) >= 12 else s[:55].strip("-")
    h = hashlib.md5((url or text).encode("utf-8")).hexdigest()[:6]
    return f"{s or 'story'}-{h}"


def esc(s: str) -> str:
    return html.escape(s or "", quote=True)


def version_local_image(img_url: str) -> str:
    if not img_url:
        return img_url
    base = img_url.split("?", 1)[0]
    prefix = f"{BASE_URL}/assets/images/"
    if base.startswith(prefix):
        rel = Path("assets/images") / base[len(prefix):]
        if rel.exists():
            h = hashlib.md5(rel.read_bytes()).hexdigest()[:8]
            return f"{base}?v={h}"
    return img_url


def _parse_iso_utc(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(str(ts).strip().replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def to_rfc822(iso_str: str | None, fallback_dt: datetime) -> str:
    """Convert an ISO-8601 timestamp to strict RFC-822 (GMT) format."""
    dt = fallback_dt
    if iso_str:
        try:
            parsed = datetime.fromisoformat(iso_str.strip().replace("Z", "+00:00"))
            dt = parsed.astimezone(timezone.utc) if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except Exception:
            dt = fallback_dt
    return format_datetime(dt, usegmt=True)


def rss_image_meta(img_url: str) -> tuple[str, str, int]:
    """Return (absolute_url, mime_type, byte_length) for an RSS image."""
    abs_url = img_url if img_url.startswith(("http://", "https://")) else f"{BASE_URL}/{img_url.lstrip('/')}"
    clean = abs_url.split("?", 1)[0]
    ext = Path(clean).suffix.lower()
    mime = {".png": "image/png", ".webp": "image/webp", ".gif": "image/gif"}.get(ext, "image/jpeg")
    byte_len = 0
    prefix = f"{BASE_URL}/assets/images/"
    if clean.startswith(prefix):
        rel = Path("assets/images") / clean[len(prefix):]
        if rel.exists():
            byte_len = rel.stat().st_size
    return abs_url, mime, byte_len


def clean_inline_md(s: str) -> str:
    s = re.sub(r"\*\*(.+?)\*\*", r"\1", s or "")
    s = re.sub(r"__(.+?)__", r"\1", s)
    return s


_INTERNAL_LINK_RE = re.compile(
    r"\[([^\[\]]+)\]\((/(?:readiness|alerts(?:/[a-z0-9-]+)?|guides/[a-z0-9-]+|articles/[a-z0-9-]+)\.html)\)"
)


def render_paragraph_html(text: str) -> str:
    """Escape text and safely render allowlisted internal /alerts/, /guides/, and /articles/ links."""
    s = re.sub(r"\[([^\[\]]+)\]\(https?://[^)]+\)", r"\1", text or "")
    s = re.sub(
        r"\[([^\[\]]+)\]\((?!/(?:readiness|alerts(?:/[a-z0-9-]+)?|guides/[a-z0-9-]+|articles/[a-z0-9-]+)\.html\))[^)]+\)",
        r"\1",
        s,
    )
    s = re.sub(r"\[(?:internal\s+link[^\]]*|https?://[^\]]+)\]", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\[([A-Z][^\[\]]{18,})\](?!\()", r"\1", s)
    s = re.sub(r"[ \t]{2,}", " ", s)
    s = re.sub(r"\s+([.,;:!?])", r"\1", s).strip()
    out: list[str] = []
    pos = 0
    for m in _INTERNAL_LINK_RE.finditer(s):
        if m.start() > pos:
            out.append(esc(s[pos:m.start()]))
        label = esc(m.group(1))
        raw_href = m.group(2)
        rel_href = raw_href[len("/articles/"):] if raw_href.startswith("/articles/") else f"..{raw_href}"
        out.append(f'<a href="{esc(rel_href)}" class="inline-internal-link">{label}</a>')
        pos = m.end()
    if pos < len(s):
        out.append(esc(s[pos:]))
    return "".join(out)


def make_image_alt(a: dict, rep: dict | None) -> str:
    alt = (rep or {}).get("image_alt") or ""
    if alt.strip():
        return alt.strip()[:160]
    cat = a.get("category") or "News"
    return f"{a.get('title', 'MWN story')} — {cat} news photo"[:160]


def build_related_card(r: dict, rslug: str) -> str:
    img = ""
    if r.get("image"):
        img = (
            f'<div class="card-img-wrap"><a href="{esc(rslug)}.html">'
            f'<img src="{esc(r["image"])}" alt="{esc(make_image_alt(r, None))}" width="1200" height="675" loading="lazy" decoding="async" />'
            f"</a></div>"
        )
    return (
        f'<article class="card">{img}'
        f'<h3><a href="{esc(rslug)}.html">{esc(r["title"])}</a></h3>'
        f'<div class="meta-row"><span class="meta-cat">{esc(r["category"])}</span></div>'
        f"</article>"
    )


_ALLOWED_CREDIT_LINK_RE = re.compile(
    r'<a\s+href=(?:"|\')?(https://(?:www\.)?(?:unsplash\.com|commons\.wikimedia\.org|wikimedia\.org|openverse\.org)(?:/[^\s"\'<>]*)?)(?:"|\')?'
    r'(?:\s+target=(?:"_blank"|\'_blank\'|_blank))?(?:\s+rel=(?:"noopener(?:\s+nofollow)?"|\'noopener(?:\s+nofollow)?\'|noopener))?\s*>([^<]+)</a>',
    re.I,
)


def sanitize_credit_html(raw: str) -> str:
    txt = raw or ""
    out: list[str] = []
    pos = 0
    for m in _ALLOWED_CREDIT_LINK_RE.finditer(txt):
        if m.start() > pos:
            out.append(esc(txt[pos:m.start()]))
        href = esc(m.group(1))
        label = esc(html.unescape(m.group(2)))
        out.append(f'<a href="{href}" target="_blank" rel="noopener">{label}</a>')
        pos = m.end()
    if pos < len(txt):
        out.append(esc(txt[pos:]))
    return "".join(out)


_ABBREV_RE = re.compile(
    r"\b(?:U\.S|U\.K|U\.N|Mr|Mrs|Ms|Dr|Jr|Sr|St|Gov|Sen|Rep|Gen|Lt|Col|Prof|Inc|Corp|Ltd|Co|vs|No|Jan|Feb|Mar|Apr|Aug|Sep|Sept|Oct|Nov|Dec|[A-Z])\."
    r"|\b[ap]\.m\.",
    re.I,
)


def _split_lead_paragraph(text: str, max_sentences: int = 2, max_words: int = 50) -> tuple[str, str]:
    txt = (text or "").strip()
    if not txt:
        return ("", "")
    DOT = "\x00"
    protected = _ABBREV_RE.sub(lambda m: m.group(0).replace(".", DOT), txt)
    protected = re.sub(r"(?<=\d)\.(?=\d)", DOT, protected)
    sentences = [
        s.replace(DOT, ".").strip()
        for s in re.split(r'(?:(?<=[.!?])|(?<=[.!?]["”’\)\]]))\s+(?=[A-Z0-9"“‘\(])', protected)
        if s.strip()
    ]
    if len(sentences) <= 1:
        return (txt, "")
    if len(sentences) == 2:
        if len(txt.split()) > 55 and len(sentences[0].split()) >= 18:
            return (sentences[0], sentences[1])
        return (txt, "")
    cand = " ".join(sentences[:max_sentences])
    if len(cand.split()) <= max_words or len(sentences[0].split()) < 18:
        return (cand, " ".join(sentences[max_sentences:]))
    return (sentences[0], " ".join(sentences[1:]))


def _render_table_html(rows: list[str]) -> str:
    parsed_rows: list[list[str]] = []
    for r in rows:
        cells = [c.strip() for c in r.strip().strip("|").split("|")]
        if cells and all(re.fullmatch(r":?-{2,}:?", c or "") for c in cells):
            continue
        if cells:
            parsed_rows.append(cells)
    if not parsed_rows:
        return ""
    header = parsed_rows[0]
    body = parsed_rows[1:]
    th_html = "".join(
        f'<th style="text-align:left;padding:10px 12px;border-bottom:2px solid #cbd5e1;background:#f8fafc;font-weight:700;color:#0f172a;">{render_paragraph_html(c)}</th>'
        for c in header
    )
    body_html = ""
    for row in body:
        tds = "".join(
            f'<td style="padding:9px 12px;border-bottom:1px solid #e2e8f0;color:#1e293b;vertical-align:top;">{render_paragraph_html(c)}</td>'
            for c in row
        )
        body_html += f"<tr>{tds}</tr>"
    return (
        '<div style="overflow-x:auto;margin:18px 0;">'
        '<table style="width:100%;border-collapse:collapse;font-size:0.94rem;border:1px solid #e2e8f0;">'
        f"<thead><tr>{th_html}</tr></thead>"
        f"<tbody>{body_html}</tbody>"
        "</table></div>"
    )


def _insert_early_readiness_cta(chunks: list[str], cta_html: str) -> list[str]:
    """Insert compact Readiness CTA early (~30% into article chars, right after intro/first section) outside any <ul>."""
    if not chunks or len(chunks) < 2 or not cta_html:
        return chunks
    ul_depth = 0
    valid_boundaries: list[tuple[int, int]] = []
    h2_boundaries: list[tuple[int, int]] = []
    cum_chars = 0
    total_chars = sum(len(c) for c in chunks)
    for i, chunk in enumerate(chunks):
        if i > 0 and ul_depth == 0:
            valid_boundaries.append((i, cum_chars))
            if chunk.startswith("<h2"):
                h2_boundaries.append((i, cum_chars))
        if chunk.startswith("<ul"):
            ul_depth += 1
        elif chunk == "</ul>":
            ul_depth = max(0, ul_depth - 1)
        cum_chars += len(chunk)
    if not valid_boundaries:
        return chunks + [cta_html]
    max_early_chars = int(total_chars * 0.42)
    min_early_chars = int(total_chars * 0.15)
    insert_at = None
    if len(h2_boundaries) >= 2 and min_early_chars <= h2_boundaries[1][1] <= max_early_chars:
        insert_at = h2_boundaries[1][0]
    elif len(h2_boundaries) >= 1 and min_early_chars <= h2_boundaries[0][1] <= max_early_chars:
        insert_at = h2_boundaries[0][0]
    if insert_at is None:
        target_chars = int(total_chars * 0.30)
        non_first = [b for b in valid_boundaries if b[0] >= (2 if len(chunks) >= 4 else 1)] or valid_boundaries
        insert_at = min(non_first, key=lambda b: abs(b[1] - target_chars))[0]
    return chunks[:insert_at] + [cta_html] + chunks[insert_at:]


def build_article_html(
    a: dict,
    slug: str,
    rep: dict | None,
    related: list[tuple[dict, str]],
    cluster_siblings: list[tuple[dict, str]] | None = None,
    *,
    indexable: bool = True,
) -> str:
    url = f"{BASE_URL}/articles/{slug}.html"
    raw_byline = rep.get("byline", "MWN News Desk") if rep else "MWN News Desk"
    author_prof = resolve_author_profile(a.get("category", ""), raw_byline)
    byline = f"{author_prof['name']} · {author_prof['desk']}"
    read_time = rep.get("read_time", "3 min read") if rep else "1 min briefing"
    paragraphs = rep["paragraphs"] if (rep and rep.get("paragraphs")) else [
        a.get("summary") or a["title"],
        f"This developing story is tracked by the MWN {a['category']} Desk. Full original reporting is available via {a['source']} below, and readers can share analysis in the commentary section.",
    ]
    cat_name = (a.get("category") or "General").strip()
    is_readiness = cat_name.lower() == "readiness"
    is_readiness_or_earth = cat_name.lower() in ("readiness", "earth")
    mentioned_states = detect_mentioned_states(a.get("title", ""), paragraphs) if is_readiness_or_earth else []

    already_linked_slugs = {
        m.group(1)
        for p in paragraphs
        for m in re.finditer(r"\]\(/alerts/([a-z0-9-]+)\.html\)", str(p or ""))
    }
    auto_link_targets = [(n, s) for n, s in mentioned_states if s not in already_linked_slugs][:2]
    linked_done: set[str] = set()

    chunks = []
    in_ul = False
    next_ul_key_takeaways = False
    table_rows: list[str] = []
    p_idx = 0
    for raw_p in paragraphs:
        p = clean_inline_md((raw_p or "").strip())
        if not p:
            continue
        lines = [ln.strip() for ln in p.splitlines() if ln.strip()]
        if lines and all(ln.startswith("|") and ln.endswith("|") for ln in lines):
            if in_ul:
                chunks.append("</ul>")
                in_ul = False
            next_ul_key_takeaways = False
            table_rows.extend(lines)
            continue
        if table_rows:
            t_html = _render_table_html(table_rows)
            if t_html:
                chunks.append(t_html)
            table_rows = []
        if p.startswith("## "):
            if in_ul:
                chunks.append("</ul>")
                in_ul = False
            h2_text = p[3:].strip()
            next_ul_key_takeaways = h2_text.lower().startswith("key takeaways")
            chunks.append(f'<h2 style="font-size:1.35rem;font-weight:800;margin:28px 0 12px;line-height:1.3;color:#111;">{esc(h2_text)}</h2>')
        elif p.startswith("### "):
            if in_ul:
                chunks.append("</ul>")
                in_ul = False
            next_ul_key_takeaways = False
            chunks.append(f'<h3 style="font-size:1.12rem;font-weight:700;margin:20px 0 8px;line-height:1.35;color:#1e293b;">{esc(p[4:].strip())}</h3>')
        elif p.startswith("- ") or p.startswith("* "):
            if not in_ul:
                ul_cls = ' class="key-takeaways"' if next_ul_key_takeaways else ""
                chunks.append(f'<ul{ul_cls} style="margin:12px 0 20px 22px;line-height:1.65;">')
                in_ul = True
                next_ul_key_takeaways = False
            li_html = render_paragraph_html(p[2:].strip())
            for st_name, st_slug in auto_link_targets:
                if st_slug not in linked_done:
                    li_html, did_link = _inject_state_link_in_para_html(li_html, st_name, st_slug)
                    if did_link:
                        linked_done.add(st_slug)
            chunks.append(f'<li style="margin-bottom:8px;">{li_html}</li>')
        else:
            if in_ul:
                chunks.append("</ul>")
                in_ul = False
            next_ul_key_takeaways = False
            if p_idx == 0:
                lead_txt, rest_txt = _split_lead_paragraph(p)
                chunks.append(f'<p class="lead-p">{render_paragraph_html(lead_txt)}</p>')
                if rest_txt:
                    rest_html = render_paragraph_html(rest_txt)
                    for st_name, st_slug in auto_link_targets:
                        if st_slug not in linked_done:
                            rest_html, did_link = _inject_state_link_in_para_html(rest_html, st_name, st_slug)
                            if did_link:
                                linked_done.add(st_slug)
                    chunks.append(f"<p>{rest_html}</p>")
            else:
                p_html = render_paragraph_html(p)
                for st_name, st_slug in auto_link_targets:
                    if st_slug not in linked_done:
                        p_html, did_link = _inject_state_link_in_para_html(p_html, st_name, st_slug)
                        if did_link:
                            linked_done.add(st_slug)
                chunks.append(f"<p>{p_html}</p>")
            p_idx += 1
    if table_rows:
        t_html = _render_table_html(table_rows)
        if t_html:
            chunks.append(t_html)
    if in_ul:
        chunks.append("</ul>")
    if is_readiness and len(chunks) >= 3:
        early_cta_html = (
            '<aside class="readiness-inline-cta" aria-label="72-Hour Blackout Gear &amp; Offline Alerts">'
            '<div class="readiness-inline-cta-kicker">72-HOUR READINESS ACTION</div>'
            '<p>Save live NWS storm &amp; blackout alerts offline on your phone, or inspect tested 72-hour backup power &amp; outage gear.</p>'
            '<div class="readiness-inline-cta-actions">'
            '<a class="readiness-inline-cta-btn" '
            'href="https://elesurvivor.com/?utm_source=mwnwire&amp;utm_medium=readiness_inline_cta&amp;utm_campaign=blackout_prep" '
            'target="_blank" rel="sponsored noopener noreferrer" '
            'data-ga-event="elesurvivor_click" data-ga-placement="readiness_inline_cta">'
            '72-Hour Blackout Gear &amp; Checklist ↗</a>'
            '<button type="button" class="readiness-inline-cta-pwa" '
            'data-pwa-install-btn data-pwa-category="Readiness" data-ga-event="pwa_install_click">'
            'Save Offline Alerts</button>'
            '</div>'
            '<div class="mwn-pwa-ios-guide" data-pwa-ios-guide hidden></div>'
            '</aside>'
        )
        chunks = _insert_early_readiness_cta(chunks, early_cta_html)
    body_html = "\n".join(chunks)
    fig_html = ""
    if a.get("image"):
        cred_text = a.get("image_credit") or (rep or {}).get("image_credit") or "Photo: Wikimedia Commons (Public Domain)"
        src_u = (a.get("image_source_url") or (rep or {}).get("image_source_url") or "").strip()
        lic_u = (a.get("image_license_url") or (rep or {}).get("image_license_url") or "").strip()
        lic_n = (a.get("image_license_name") or (rep or {}).get("image_license_name") or "").strip()
        safe_cred = sanitize_credit_html(cred_text)
        if lic_u.startswith("https://") and lic_u.lower() not in safe_cred.lower():
            lic_pat = re.compile(
                r"\(((?:CC[\s-]*BY(?:-[A-Z]+)*(?:\s+\d+(?:\.\d+)?)?|CC0(?:\s+\d+(?:\.\d+)?)?|Public\s+Domain))\)",
                re.IGNORECASE,
            )
            linked_cred, n_subs = lic_pat.subn(
                lambda m: f'(<a href="{esc(lic_u)}" target="_blank" rel="nofollow noopener">{m.group(1)}</a>)',
                safe_cred,
                count=1,
            )
            if n_subs > 0 and "<a " not in safe_cred.lower():
                safe_cred = linked_cred
                cap_parts = [safe_cred]
                if src_u.startswith("https://"):
                    cap_parts.append(f'<a href="{esc(src_u)}" target="_blank" rel="nofollow noopener">Source</a>')
            else:
                cap_parts = [safe_cred]
                if "<a " not in safe_cred.lower() and src_u.startswith("https://"):
                    cap_parts.append(f'<a href="{esc(src_u)}" target="_blank" rel="nofollow noopener">Source</a>')
                cap_parts.append(f'<a href="{esc(lic_u)}" target="_blank" rel="nofollow noopener">{esc(lic_n or "License")}</a>')
        else:
            cap_parts = [safe_cred]
            if "<a " not in safe_cred.lower() and src_u.startswith("https://"):
                cap_parts.append(f'<a href="{esc(src_u)}" target="_blank" rel="nofollow noopener">Source</a>')
        img_alt = make_image_alt(a, rep)
        fig_html = (
            f'<figure class="art-figure"><img src="{esc(a["image"])}" alt="{esc(img_alt)}" width="1200" height="675" fetchpriority="high" decoding="async" />'
            f'<figcaption>{" · ".join(cap_parts)}</figcaption></figure>'
        )
    rel_html = "\n".join(build_related_card(r, rslug) for r, rslug in related)
    img_abs = a.get("image") if (a.get("image") or "").startswith("https://") else f"{BASE_URL}/assets/og-mwn-clean.png"
    img_ext = Path(img_abs.split("?", 1)[0]).suffix.lower()
    img_mime = {".webp": "image/webp", ".png": "image/png", ".gif": "image/gif"}.get(img_ext, "image/jpeg")
    og_img = "\n  ".join([
        f'<meta property="og:image" content="{esc(img_abs)}" />',
        f'<meta property="og:image:type" content="{img_mime}" />',
        '<meta property="og:image:width" content="1200" />',
        '<meta property="og:image:height" content="675" />',
        f'<meta property="og:image:alt" content="{esc(a["title"])}" />',
        f'<meta property="article:published_time" content="{esc(a["published_at"])}" />',
        f'<meta property="article:section" content="{esc(a["category"])}" />',
    ])
    tw_img = f'<meta name="twitter:image" content="{esc(img_abs)}" />'
    orig_badge = '<span class="orig-tag">MWN REPORT</span>' if rep else ""

    raw_meta_pref = str(
        (rep or {}).get("meta_description")
        or a.get("meta_description")
        or a.get("summary", "")
    ).strip()
    meta_desc = eg.fit_meta_description(raw_meta_pref, paragraphs, a.get("title", ""), min_len=140, max_len=155)
    date_published = a["published_at"]
    raw_modified = (rep or {}).get("written_at") or date_published
    pub_dt = _parse_iso_utc(date_published)
    mod_dt = _parse_iso_utc(raw_modified)
    if pub_dt is not None and (mod_dt is None or mod_dt < pub_dt):
        date_modified = date_published
    else:
        date_modified = raw_modified
    raw_schema_type = str((rep or {}).get("schema_type") or "NewsArticle").strip()
    schema_type = raw_schema_type if raw_schema_type in ("NewsArticle", "Article") else "NewsArticle"
    ld_data = {
        "@context": "https://schema.org",
        "@type": schema_type,
        "headline": a["title"][:110],
        "description": meta_desc,
        "image": {
            "@type": "ImageObject",
            "url": img_abs,
            "width": 1200,
            "height": 675,
        },
        "datePublished": a["published_at"],
        "dateModified": date_modified,
        "articleSection": a["category"],
        "inLanguage": "en-US",
        "isAccessibleForFree": True,
        "speakable": {
            "@type": "SpeakableSpecification",
            "cssSelector": ["h1", ".lead-p", ".key-takeaways"],
        },
        "author": {
            "@type": "Person",
            "name": author_prof["name"],
            "jobTitle": author_prof["job_title"],
            "url": f"{BASE_URL}/about.html#{author_prof['anchor']}",
            "worksFor": {"@type": "NewsMediaOrganization", "name": "Meridian World News (MWN)", "url": f"{BASE_URL}/"},
            "sameAs": OFFICIAL_SAME_AS,
        },
        "publisher": {
            "@type": "NewsMediaOrganization",
            "name": "Meridian World News (MWN)",
            "url": f"{BASE_URL}/",
            "logo": {"@type": "ImageObject", "url": f"{BASE_URL}/brand/mwn-avatar.jpg", "width": 800, "height": 800},
        },
        "mainEntityOfPage": {"@type": "WebPage", "@id": url},
    }
    src_url = str(a.get("url") or "").strip()
    if src_url.startswith("https://") and "mwnwire.live" not in src_url.lower():
        ld_data["isBasedOn"] = src_url
    ld_json = json.dumps(ld_data, ensure_ascii=False)
    level2_name = "Readiness" if is_readiness else a["category"]
    level2_url = f"{BASE_URL}/readiness.html" if is_readiness else f"{BASE_URL}/"
    breadcrumb_json = json.dumps({
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": f"{BASE_URL}/"},
            {"@type": "ListItem", "position": 2, "name": level2_name, "item": level2_url},
            {"@type": "ListItem", "position": 3, "name": a["title"][:110], "item": url},
        ],
    }, ensure_ascii=False)
    faq_pairs: list[tuple[str, str]] = []
    for item_faq in (rep or {}).get("faqs") or []:
        if isinstance(item_faq, dict):
            q = str(item_faq.get("q") or item_faq.get("question") or "").strip()
            ans = str(item_faq.get("a") or item_faq.get("answer") or "").strip()
        elif isinstance(item_faq, (list, tuple)) and len(item_faq) >= 2:
            q = str(item_faq[0] or "").strip()
            ans = str(item_faq[1] or "").strip()
        else:
            continue
        if q and ans:
            faq_pairs.append((q, ans))

    faq_ld_tag = ""
    faq_section_html = ""
    allow_faq = (
        bool((rep or {}).get("evergreen_seo"))
        or bool((rep or {}).get("niche_seo"))
        or str((rep or {}).get("schema_type") or "").strip() == "Article"
    )
    if allow_faq and faq_pairs:
        faq_ld_json = json.dumps({
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [
                {
                    "@type": "Question",
                    "name": q,
                    "acceptedAnswer": {"@type": "Answer", "text": ans},
                }
                for q, ans in faq_pairs
            ],
        }, ensure_ascii=False)
        faq_ld_tag = f'\n  <script type="application/ld+json">{faq_ld_json}</script>'
        faq_items_html = "".join(
            f'<details style="border:1px solid #e5e7eb;border-radius:8px;padding:12px 14px;margin-bottom:10px;background:#fff;">'
            f'<summary style="font-weight:700;cursor:pointer;font-size:14.5px;">{esc(q)}</summary>'
            f'<p style="margin:8px 0 0;font-size:14px;line-height:1.6;color:#374151;">{esc(ans)}</p>'
            f'</details>'
            for q, ans in faq_pairs
        )
        faq_section_html = (
            f'\n        <section class="article-faq" aria-label="Frequently Asked Questions" style="margin:28px 0 18px;">'
            f'\n          <h2 style="font-size:1.3rem;font-weight:800;margin:0 0 12px;color:#111;">Frequently Asked Questions</h2>'
            f'\n          {faq_items_html}'
            f'\n        </section>'
        )
    crumb_title = a["title"] if len(a["title"]) <= 68 else a["title"][:65].rstrip() + "…"
    level2_href = "../readiness.html" if is_readiness else f"../?cat={quote(a['category'])}"
    breadcrumb_html = (
        f'<nav class="breadcrumb" aria-label="Breadcrumb">'
        f'<a href="../">Home</a><span aria-hidden="true">›</span>'
        f'<a href="{level2_href}">{esc(a["category"])}</a><span aria-hidden="true">›</span>'
        f'<span aria-current="page">{esc(crumb_title)}</span>'
        f'</nav>'
    )

    readiness_funnel_html = ""
    if is_readiness:
        cid = infer_readiness_cluster(a.get("title", ""), a.get("summary", ""), rep)
        c_meta = READINESS_CLUSTER_BY_ID.get(cid, READINESS_CLUSTERS[0])
        st_name, st_slug = mentioned_states[0] if mentioned_states else c_meta["default_states"][0]
        guide_rel = ".." + c_meta["guide"]
        sibs = [
            (ra, rs) for ra, rs in (cluster_siblings or [])
            if rs != slug
        ][:2]
        sib_links_html = ""
        if sibs:
            sib_items = "".join(
                f'<li><a href="{esc(rs)}.html" style="color:#0f172a;font-weight:600;text-decoration:underline;">{esc(ra["title"])}</a></li>'
                for ra, rs in sibs
            )
            sib_links_html = (
                f'<div style="margin-top:10px;padding-top:10px;border-top:1px solid #e2e8f0;">'
                f'<div style="font-size:11.5px;font-weight:800;text-transform:uppercase;letter-spacing:0.05em;color:#475569;margin-bottom:4px;">More in {esc(c_meta["title"])}</div>'
                f'<ul style="margin:0;padding-left:18px;font-size:13.5px;line-height:1.6;">{sib_items}</ul>'
                f'</div>'
            )
        readiness_funnel_html = (
            f'\n        <aside class="readiness-funnel-cta" aria-label="Household Readiness Action Checklist" '
            f'style="background:#f8fafc;border:1px solid #cbd5e1;border-left:4px solid #b80000;border-radius:8px;padding:16px 18px;margin:24px 0;">'
            f'\n          <div style="font-size:11px;font-weight:800;letter-spacing:0.06em;text-transform:uppercase;color:#b80000;margin-bottom:6px;">2-STEP U.S. READINESS CHECKLIST</div>'
            f'\n          <h3 style="margin:0 0 8px;font-size:1.05rem;font-weight:800;color:#0f172a;">Turn This Guide Into a Household Action Plan</h3>'
            f'\n          <p style="margin:0 0 12px;font-size:14px;line-height:1.55;color:#334155;">Check live county alerts first, then verify your 72-hour gear baseline in our cluster guide or browse all topics in the <a href="../readiness.html" style="color:#b80000;font-weight:700;text-decoration:underline;">MWN Readiness Hub</a>.</p>'
            f'\n          <div style="display:flex;flex-wrap:wrap;gap:8px;">'
            f'\n            <a class="mwn-pwa-link" href="../alerts/{esc(st_slug)}.html" style="background:#fff;border:1px solid #cbd5e1;padding:7px 12px;border-radius:6px;font-weight:700;font-size:13px;color:#0f172a;">1. Live {esc(st_name)} Alerts →</a>'
            f'\n            <a class="mwn-pwa-link" href="{esc(guide_rel)}" style="background:#b80000;color:#fff;padding:7px 12px;border-radius:6px;font-weight:700;font-size:13px;">2. {esc(c_meta["guide_title"])} →</a>'
            f'\n          </div>'
            f'\n          {sib_links_html}'
            f'\n        </aside>'
        )

    if is_readiness_or_earth:
        if mentioned_states:
            primary_name, primary_slug = mentioned_states[0]
            primary_href = f"../alerts/{esc(primary_slug)}.html"
            primary_label = f"Live {esc(primary_name)} Alerts &amp; Tool →"
            extra_state_links = "".join(
                f' <a class="mwn-pwa-link" href="../alerts/{esc(st_slug)}.html">{esc(st_name)} Alerts →</a>'
                for st_name, st_slug in mentioned_states[1:]
            )
        else:
            primary_href = "../alerts.html"
            primary_label = "Open Tool →"
            extra_state_links = ""
        pwa_promo_html = f"""
        <section class="mwn-pwa-banner" aria-label="Save MWN Emergency Tool" data-pwa-category="{esc(cat_name)}" data-article-slug="{esc(slug)}" data-article-title="{esc(a["title"])}">
          <h3>Free 72-Hour Storm &amp; Blackout Tool (Works Offline)</h3>
          <p>Live U.S. state weather alerts, 72-hour water &amp; power calculator, and offline checklist.</p>
          <div class="mwn-pwa-actions">
            <button type="button" class="mwn-pwa-btn" data-pwa-install-btn data-pwa-category="{esc(cat_name)}">Save Tool to Phone</button>
            <a class="mwn-pwa-link" href="{primary_href}">{primary_label}</a>{extra_state_links}
          </div>
          <div class="mwn-pwa-ios-guide" data-pwa-ios-guide hidden></div>
        </section>"""
    else:
        pwa_promo_html = f"""
        <section class="mwn-pwa-banner mwn-pwa-banner-news" aria-label="Add MWN Wire to Home Screen" data-pwa-category="{esc(cat_name)}" data-article-slug="{esc(slug)}" data-article-title="{esc(a["title"])}">
          <h3>Read MWN Wire Faster — Add to Your Home Screen</h3>
          <p>Live U.S. breaking news, NWS storm alerts &amp; offline 72-hour blackout tool in 1 tap.</p>
          <div class="mwn-pwa-actions">
            <button type="button" class="mwn-pwa-btn" data-pwa-install-btn data-pwa-category="{esc(cat_name)}">Save Tool to Phone</button>
            <a class="mwn-pwa-link" href="../alerts.html">Open Tool →</a>
          </div>
          <div class="mwn-pwa-ios-guide" data-pwa-ios-guide hidden></div>
        </section>"""

    nl_form_id = str(_NL_CFG.get("beehiiv_form_id") or DEFAULT_BEEHIIV_FORM_ID).strip()
    nl_loader = str(_NL_CFG.get("beehiiv_loader_src") or DEFAULT_BEEHIIV_LOADER).strip()
    nl_attr = str(_NL_CFG.get("beehiiv_attribution_src") or DEFAULT_BEEHIIV_ATTR).strip()
    nl_heading = (
        "Get the 7:00 AM U.S. Morning &amp; Grid Alert Briefing"
        if is_readiness_or_earth
        else "Get the 7:00 AM U.S. Morning Briefing"
    )
    newsletter_html = (
        f'\n        <section class="mwn-nl-box mwn-nl-article" id="mwn-newsletter-box" '
        f'aria-label="Subscribe to MWN Morning Briefing" data-nl-placement="article_bottom" data-nl-category="{esc(cat_name)}">'
        f'\n          <span class="mwn-nl-kicker">MWN MORNING BRIEFING · FREE</span>'
        f'\n          <h3>{nl_heading}</h3>'
        f'\n          <p>Free 3-minute daily economy, severe weather &amp; grid alerts. Zero spam.</p>'
        f'\n          <script async src="{esc(nl_loader)}" data-beehiiv-form="{esc(nl_form_id)}"></script>'
        f'\n          <script async src="{esc(nl_attr)}"></script>'
        f'\n        </section>'
    ) if nl_form_id else ""

    nav_cat_html = "\n        ".join(
        f'<a class="{"nav-link active" if cat_name.lower() == c.lower() else "nav-link"}" '
        f'href="{"../readiness.html" if c == "Readiness" else "../?cat=" + quote(c)}">{esc(c)}</a>'
        for c in NAV_CATEGORIES
    )

    raw_seo_title = str(
        (rep or {}).get("seo_title")
        or a.get("seo_title")
        or ((rep or {}).get("evergreen_seo") or {}).get("seo_title")
        or ((rep or {}).get("niche_seo") or {}).get("seo_title")
        or ""
    ).strip()
    seo_title = fit_seo_title(raw_seo_title, max_len=62) if raw_seo_title else ""
    if seo_title:
        doc_title = f"{seo_title} — MWN" if len(seo_title) <= 55 else seo_title
        social_title = seo_title
    else:
        fitted_title = fit_seo_title(a["title"], max_len=54)
        doc_title = f"{fitted_title} — MWN" if len(fitted_title) <= 54 else fitted_title
        social_title = html.unescape(a["title"])

    es_campaign = esc(a["category"].lower().replace(" ", "_").replace("&", "and"))
    es_eligible = is_elesurvivor_eligible_article(a, rep)
    es_nav_html = (
        f'\n        <a class="nav-link" href="https://elesurvivor.com/?utm_source=mwnwire&amp;utm_medium=article_nav&amp;utm_campaign={es_campaign}" '
        f'target="_blank" rel="sponsored noopener noreferrer" style="color:#b80000;">Survival Gear ↗</a>'
        if es_eligible
        else ""
    )
    es_footer_html = (
        f'<a href="https://elesurvivor.com/?utm_source=mwnwire&amp;utm_medium=article_footer&amp;utm_campaign={es_campaign}" '
        f'target="_blank" rel="sponsored noopener noreferrer">Survival Gear</a>'
        if es_eligible
        else ""
    )

    robots_content = (
        "index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1"
        if indexable
        else "noindex, follow"
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="robots" content="{robots_content}" />
  <title>{esc(doc_title)}</title>
  <meta name="description" content="{esc(meta_desc)}" />
  <link rel="canonical" href="{esc(url)}" />
  <meta property="og:type" content="article" />
  <meta property="og:site_name" content="Meridian World News (MWN)" />
  <meta property="og:title" content="{esc(social_title)}" />
  <meta property="og:description" content="{esc(meta_desc)}" />
  <meta property="og:url" content="{esc(url)}" />
  {og_img}
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{esc(social_title)}" />
  <meta name="twitter:description" content="{esc(meta_desc)}" />
  {tw_img}
  <script type="application/ld+json">{ld_json}</script>
  <script type="application/ld+json">{breadcrumb_json}</script>{faq_ld_tag}
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Newsreader:ital,opsz,wght@0,6..72,400;0,6..72,600;0,6..72,700;1,6..72,400&family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet" />
  <link rel="stylesheet" href="../styles.css" />
  <link rel="manifest" href="/manifest.webmanifest" />
  <meta name="theme-color" content="#000000" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent" />
  <meta name="apple-mobile-web-app-title" content="MWN Wire" />
  <link rel="apple-touch-icon" href="/brand/apple-touch-icon.png?v=2" />
  <script src="../analytics.js" defer></script>
  <script src="../promo.js?v=7" defer></script>
  <script src="/pwa.js?v=5" defer></script>
  {GROW_SCRIPT}
</head>
<body>
  <header class="bbc-header">
    <div class="container header-top">
      <div class="header-left"></div>
      <a href="../" class="monogram" aria-label="MWN Home"><span>M</span><span>W</span><span>N</span></a>
      <div class="header-right"><span class="sync-pill">{esc(a["category"].upper())}</span></div>
    </div>
    <nav class="bbc-nav" aria-label="Primary sections">
      <div class="container nav-scroll">
        <a class="nav-link nav-link-home" href="../">Home</a>
        {nav_cat_html}
        <a class="nav-link nav-link-alerts" href="../alerts.html" style="color:#b80000;font-weight:800;">Alerts &amp; Tool</a>{es_nav_html}
      </div>
    </nav>
  </header>

  <main class="container article-page">
    <div class="article-layout">
      <article class="article-main">
        {breadcrumb_html}
        {orig_badge}
        <h1>{esc(a["title"])}</h1>
        <div class="art-meta"><a href="../about.html#{esc(author_prof['anchor'])}"><strong>{esc(author_prof['name'])}</strong></a> · <span>{esc(author_prof['desk'])}</span> · <span>{esc(a["published_at"][:10])}</span> · <span>{esc(read_time)}</span></div>
        {fig_html}
        <div class="art-body">{body_html}</div>{faq_section_html}{readiness_funnel_html}

        <div class="source-attribution-box">
          <a href="{esc((rep or {}).get("niche_source_url") or a["url"])}" target="_blank" rel="nofollow noopener">Source: {esc(a["source"].split("· via ")[-1].strip())} ↗</a>
          {"".join(f' <a href="{esc(cs["url"])}" target="_blank" rel="nofollow noopener">Corroborating: {esc(cs["source"])} ↗</a>' for cs in ((rep or {}).get("corroborating_sources") or []) if isinstance(cs, dict) and cs.get("url") and cs.get("source"))}
        </div>
        <aside class="mwn-tg-editorial" aria-label="Follow MWN on Telegram">
          <div class="mwn-tg-editorial-copy">
            <span class="mwn-tg-kicker">MWN TELEGRAM WIRE · FREE</span>
            <p>Get breaking U.S. &amp; world news briefings plus live severe weather and power grid alerts directly on Telegram.</p>
          </div>
          <a class="mwn-tg-btn" href="https://t.me/mwnwire" target="_blank" rel="noopener noreferrer">Follow MWN on Telegram (@mwnwire)</a>
        </aside>{newsletter_html}
        {pwa_promo_html}

        <section class="article-comments">
          <h3>Reader Commentary &amp; Debate</h3>
          <p class="comments-sub">Share your take on this story below.</p>
          <form id="c-form" class="comment-form">
            <input id="c-name" type="text" placeholder="Your name (optional)" maxlength="40" class="name-input" />
            <div class="comment-row">
              <input id="c-text" type="text" placeholder="Write your comment…" maxlength="400" required />
              <button type="submit">Post Comment</button>
            </div>
          </form>
          <ul id="c-list" class="comment-list"></ul>
        </section>
      </article>

      <aside class="article-sidebar">
        <div class="strip-head"><h2>Related Stories</h2></div>
        <div class="related-stack">{rel_html}</div>
      </aside>
    </div>
  </main>

  <footer class="bbc-footer">
    <div class="container">
      <div class="footer-brand-row">
        <a href="../" class="monogram monogram-sm"><span>M</span><span>W</span><span>N</span></a>
        <div class="footer-nav"><a href="../">Home</a><a href="../alerts.html">Alerts &amp; Tool</a><a href="https://t.me/mwnwire" target="_blank" rel="noopener noreferrer">Telegram (@mwnwire)</a><a href="../about.html">About MWN</a><a href="../editorial-policy.html">Editorial Policy</a><a href="../dmca.html">DMCA / Copyright</a><a href="../privacy.html">Privacy</a><a href="../feed.xml">RSS Feed</a><a href="../sitemap.xml">Sitemap</a>{es_footer_html}</div>
      </div>
      <p class="footer-legal"><strong>Meridian World News (MWN)</strong> — Original newsroom briefings and curated global news with direct publisher attribution.</p>
    </div>
  </footer>

  <script>
    const KEY = "mwn_static_{esc(slug)}";
    const escH = s => (s||"").replace(/[&<>"']/g, m => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}}[m]));
    function renderC() {{
      const list = JSON.parse(localStorage.getItem(KEY) || "[]");
      document.getElementById("c-list").innerHTML = list.length
        ? list.map(c => `<li><div class="c-head"><strong>${{escH(c.n)}}</strong> · ${{escH(c.t)}}</div><div>${{escH(c.m)}}</div></li>`).join("")
        : '<li style="color:#777;">No comments yet. Be the first to comment.</li>';
    }}
    document.getElementById("c-form").addEventListener("submit", e => {{
      e.preventDefault();
      const m = document.getElementById("c-text").value.trim();
      if (!m) return;
      const list = JSON.parse(localStorage.getItem(KEY) || "[]");
      list.unshift({{ n: document.getElementById("c-name").value.trim() || "Reader", m, t: new Date().toLocaleTimeString("en-US", {{hour:"2-digit",minute:"2-digit"}}) }});
      localStorage.setItem(KEY, JSON.stringify(list.slice(0, 30)));
      document.getElementById("c-text").value = "";
      renderC();
    }});
    renderC();
  </script>
  <script src="../newsletter.js?v=7" defer></script>
</body>
</html>
"""


def build_readiness_hub_html(
    selected: list[tuple[dict, str]],
    reports: dict,
    now_dt: datetime,
) -> str:
    """Generate static /readiness.html grouping all Readiness articles and all 5 Gear Guides by cluster."""
    by_cluster: dict[str, list[tuple[dict, str, dict]]] = {c["id"]: [] for c in READINESS_CLUSTERS}
    for a, slug in selected:
        if (a.get("category") or "").strip().lower() != "readiness":
            continue
        rep = reports.get(a.get("url", "")) or {}
        cid = infer_readiness_cluster(a.get("title", ""), a.get("summary", ""), rep)
        by_cluster.setdefault(cid, []).append((a, slug, rep))

    total_readiness = sum(len(v) for v in by_cluster.values())
    canonical = f"{BASE_URL}/readiness.html"
    page_title = "U.S. Household Readiness & Blackout Preparedness Hub — MWN"
    page_desc = (
        "U.S. emergency readiness hub: blackout checklists, winter freeze survival, "
        "water filtration, solar charging math, and evacuation go-bag guides."
    )

    latest_readiness_iso = max(
        (str(art.get("published_at") or "") for cl in by_cluster.values() for art, _, _ in cl),
        default="",
    ) or now_dt.strftime("%Y-%m-%dT%H:%M:%S+00:00")
    ld_collection = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": "MWN U.S. Household Readiness Hub",
        "description": page_desc,
        "url": canonical,
        "dateModified": latest_readiness_iso,
        "inLanguage": "en-US",
        "isPartOf": {"@type": "WebSite", "name": "Meridian World News (MWN)", "url": f"{BASE_URL}/"},
    }
    ld_breadcrumb = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": f"{BASE_URL}/"},
            {"@type": "ListItem", "position": 2, "name": "Readiness Hub", "item": canonical},
        ],
    }

    jump_pills = "".join(
        f'<a href="#cluster-{esc(c["id"])}" style="display:inline-block;padding:6px 12px;border:1px solid #cbd5e1;border-radius:999px;background:#fff;font-size:13px;font-weight:600;color:#0f172a;">'
        f'{esc(c["title"])} ({len(by_cluster.get(c["id"], []))})</a>'
        for c in READINESS_CLUSTERS
    )

    guides_overview_cards = "".join(
        f'<article class="card" style="border:1px solid #e2e8f0;border-radius:8px;padding:14px;background:#fff;">'
        f'<span class="orig-tag">GEAR GUIDE</span>'
        f'<h3 style="margin:6px 0 8px;font-size:1rem;"><a href="{esc(c["guide"])}">{esc(c["guide_title"])}</a></h3>'
        f'<p style="font-size:13px;color:#475569;margin:0 0 10px;">{esc(c["desc"])}</p>'
        f'<div class="meta-row"><a href="{esc(c["guide"])}" style="color:#b80000;font-weight:700;">Read Gear Guide →</a></div>'
        f'</article>'
        for c in READINESS_CLUSTERS
    )

    cluster_sections = []
    for c in READINESS_CLUSTERS:
        items = by_cluster.get(c["id"], [])
        state_chips = "".join(
            f'<a href="/alerts/{esc(st_slug)}.html" style="padding:4px 10px;border:1px solid #cbd5e1;border-radius:6px;font-size:12px;font-weight:600;color:#1e293b;background:#f8fafc;">{esc(st_name)} Alerts →</a>'
            for st_name, st_slug in c["default_states"]
        )
        if items:
            cards_html = "".join(
                f'<article class="card" style="border:1px solid #e5e7eb;border-radius:8px;overflow:hidden;background:#fff;">'
                + (
                    f'<div class="card-img-wrap"><a href="/articles/{esc(sl)}.html">'
                    f'<img src="{esc(art["image"])}" alt="{esc(make_image_alt(art, rp))}" width="1200" height="675" loading="lazy" /></a></div>'
                    if art.get("image") else ""
                )
                + f'<div style="padding:12px 14px;display:flex;flex-direction:column;flex:1;">'
                f'<span class="orig-tag">{"EVERGREEN HOW-TO" if str((rp or {}).get("schema_type") or "") == "Article" else "GRID & STORM BRIEF"}</span>'
                f'<h3 style="margin:6px 0;"><a href="/articles/{esc(sl)}.html">{esc(art["title"])}</a></h3>'
                f'<p style="font-size:13px;color:#475569;margin:0 0 10px;">{esc(art.get("card_summary") or art.get("summary") or "")}</p>'
                f'<div class="meta-row"><span>{esc((art.get("published_at") or "")[:10])}</span><span class="meta-sep">|</span><span class="meta-cat">{esc((rp or {}).get("read_time") or "Readiness")}</span></div>'
                f'</div></article>'
                for art, sl, rp in items
            )
            grid_block = f'<div class="grid-4" style="margin-top:14px;">{cards_html}</div>'
        else:
            grid_block = (
                f'<div style="margin-top:12px;padding:14px 16px;border:1px dashed #cbd5e1;border-radius:8px;background:#f8fafc;font-size:13.5px;color:#475569;">'
                f'New how-to guides in this cluster are queued. Start with our pillar <a href="{esc(c["guide"])}" style="color:#b80000;font-weight:700;">{esc(c["guide_title"])}</a> or check live <a href="/alerts.html" style="color:#0f172a;font-weight:700;">U.S. state alerts</a>.'
                f'</div>'
            )

        cluster_sections.append(
            f'<section class="container strip-section" id="cluster-{esc(c["id"])}">'
            f'  <div class="strip-head" style="flex-wrap:wrap;gap:10px;">'
            f'    <h2>{esc(c["title"])}</h2>'
            f'    <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;">'
            f'      {state_chips}'
            f'      <a href="{esc(c["guide"])}" style="padding:5px 11px;border-radius:6px;background:#b80000;color:#fff;font-size:12.5px;font-weight:700;">Gear Guide →</a>'
            f'    </div>'
            f'  </div>'
            f'  <p style="margin:0 0 12px;color:#475569;font-size:14.5px;">{esc(c["desc"])}</p>'
            f'  {grid_block}'
            f'</section>'
        )

    nl_form_id = str(_NL_CFG.get("beehiiv_form_id") or DEFAULT_BEEHIIV_FORM_ID).strip()
    nl_loader = str(_NL_CFG.get("beehiiv_loader_src") or DEFAULT_BEEHIIV_LOADER).strip()
    nl_attr = str(_NL_CFG.get("beehiiv_attribution_src") or DEFAULT_BEEHIIV_ATTR).strip()
    nl_block = (
        f'<section class="container strip-section" id="mwn-newsletter-box" data-nl-placement="readiness_hub" data-nl-category="Readiness" aria-label="Morning Grid Briefing Signup">'
        f'  <div style="background:#f8fafc;border:1px solid #cbd5e1;border-radius:8px;padding:20px;">'
        f'    <h2 style="margin:0 0 6px;font-size:1.15rem;">Get Free 7:00 AM U.S. Weather &amp; Grid Alert Briefings</h2>'
        f'    <p style="margin:0 0 12px;font-size:14px;color:#475569;">Daily severe weather watches, power grid alerts, and practical readiness checklists.</p>'
        f'    <script async src="{esc(nl_loader)}" data-beehiiv-form="{esc(nl_form_id)}"></script>'
        f'    <script async src="{esc(nl_attr)}"></script>'
        f'  </div>'
        f'</section>'
    ) if nl_form_id else ""

    nav_links = "\n        ".join(
        f'<a class="{"nav-link active" if c == "Readiness" else "nav-link"}" '
        f'href="{"/readiness.html" if c == "Readiness" else "/?cat=" + quote(c)}">{esc(c)}</a>'
        for c in NAV_CATEGORIES
    )

    es_campaign = esc(a["category"].lower().replace(" ", "_").replace("&", "and"))
    es_eligible = is_elesurvivor_eligible_article(a, rep)
    es_nav_html = (
        f'\n        <a class="nav-link" href="https://elesurvivor.com/?utm_source=mwnwire&amp;utm_medium=article_nav&amp;utm_campaign={es_campaign}" '
        f'target="_blank" rel="sponsored noopener noreferrer" style="color:#b80000;">Survival Gear ↗</a>'
        if es_eligible
        else ""
    )
    es_footer_html = (
        f'<a href="https://elesurvivor.com/?utm_source=mwnwire&amp;utm_medium=article_footer&amp;utm_campaign={es_campaign}" '
        f'target="_blank" rel="sponsored noopener noreferrer">Survival Gear</a>'
        if es_eligible
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1" />
  <title>{esc(page_title)}</title>
  <meta name="description" content="{esc(page_desc)}" />
  <link rel="canonical" href="{esc(canonical)}" />
  <meta property="og:type" content="website" />
  <meta property="og:site_name" content="Meridian World News (MWN)" />
  <meta property="og:title" content="{esc(page_title)}" />
  <meta property="og:description" content="{esc(page_desc)}" />
  <meta property="og:url" content="{esc(canonical)}" />
  <meta property="og:image" content="{BASE_URL}/assets/og-mwn-clean.png" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:image" content="{BASE_URL}/assets/og-mwn-clean.png" />
  <script type="application/ld+json">{json.dumps(ld_collection, ensure_ascii=False)}</script>
  <script type="application/ld+json">{json.dumps(ld_breadcrumb, ensure_ascii=False)}</script>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Newsreader:ital,opsz,wght@0,6..72,400;0,6..72,600;0,6..72,700;1,6..72,400&family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet" />
  <link rel="stylesheet" href="/styles.css" />
  <link rel="manifest" href="/manifest.webmanifest" />
  <meta name="theme-color" content="#000000" />
  <script src="/analytics.js" defer></script>
  <script src="/pwa.js?v=5" defer></script>
  {GROW_SCRIPT}
</head>
<body>
  <header class="bbc-header">
    <div class="container header-top">
      <div class="header-left"></div>
      <a href="/" class="monogram" aria-label="MWN Home"><span>M</span><span>W</span><span>N</span></a>
      <div class="header-right"><span class="sync-pill">READINESS HUB</span></div>
    </div>
    <nav class="bbc-nav" aria-label="Primary sections">
      <div class="container nav-scroll">
        <a class="nav-link nav-link-home" href="/">Home</a>
        {nav_links}
        <a class="nav-link nav-link-alerts" href="/alerts.html" style="color:#b80000;font-weight:800;">Alerts &amp; Tool</a>
        <a class="nav-link" href="/guides/best-72-hour-blackout-power-outage-kit.html">Gear Guides</a>
        <a class="nav-link" href="https://elesurvivor.com/?utm_source=mwnwire&amp;utm_medium=readiness_hub_nav" target="_blank" rel="sponsored noopener noreferrer" style="color:#b80000;">Survival Gear ↗</a>
      </div>
    </nav>
  </header>

  <main style="padding-bottom:48px;">
    <section class="container" style="padding-top:24px;padding-bottom:20px;border-bottom:1px solid var(--line);">
      <nav class="breadcrumb" aria-label="Breadcrumb"><a href="/">Home</a><span aria-hidden="true">›</span><span aria-current="page">Readiness Hub</span></nav>
      <div style="background:#f8fafc;border:1px solid #e2e8f0;border-top:4px solid #b80000;border-radius:8px;padding:22px 24px;">
        <div style="font-size:11.5px;font-weight:800;letter-spacing:0.07em;color:#b80000;text-transform:uppercase;margin-bottom:6px;">MWN U.S. HOUSEHOLD READINESS · {total_readiness} GUIDES &amp; BRIEFINGS · 5 GEAR CLUSTERS</div>
        <h1 style="font-family:var(--serif);font-size:clamp(1.75rem,3vw,2.45rem);line-height:1.15;margin:0 0 10px;color:#0f172a;">U.S. Household Readiness &amp; Emergency Preparedness Hub</h1>
        <p style="margin:0 0 16px;font-size:15px;line-height:1.6;color:#334155;max-width:820px;">FEMA, CDC, USDA, and NWS-grounded survival checklists, power-outage sizing math, and live state weather alert trackers organized by hazard cluster.</p>
        <div style="display:flex;flex-wrap:wrap;gap:10px;margin-bottom:14px;align-items:center;">
          <a href="/alerts.html" style="background:#b80000;color:#fff;padding:9px 16px;border-radius:6px;font-weight:700;font-size:13.5px;">Open Live 50-State Alerts &amp; 72h Calculator →</a>
          <a href="/guides/best-72-hour-blackout-power-outage-kit.html" style="background:#fff;border:1px solid #cbd5e1;color:#0f172a;padding:9px 16px;border-radius:6px;font-weight:700;font-size:13.5px;">Browse 72h Blackout Gear Guide →</a>
          <button type="button" class="mwn-pwa-btn" data-pwa-install-btn data-pwa-category="Readiness">Save Offline Tool</button>
        </div>
        <div class="mwn-pwa-ios-guide" data-pwa-ios-guide hidden></div>
        <div style="display:flex;flex-wrap:wrap;gap:8px;">{jump_pills}</div>
      </div>
    </section>

    <section class="container strip-section">
      <div class="strip-head">
        <h2>5 Core Emergency Gear Guides</h2>
        <a class="strip-more" href="/alerts.html">50-State Alert Tracker →</a>
      </div>
      <div class="grid-4" style="grid-template-columns:repeat(auto-fit,minmax(220px,1fr));">
        {guides_overview_cards}
      </div>
    </section>

    {"".join(cluster_sections)}
    {nl_block}
  </main>

  <footer class="bbc-footer">
    <div class="container">
      <div class="footer-brand-row">
        <a href="/" class="monogram monogram-sm"><span>M</span><span>W</span><span>N</span></a>
        <div class="footer-nav">
          <a href="/">Home</a>
          <a href="/readiness.html">Readiness Hub</a>
          <a href="/alerts.html">Alerts &amp; Tool</a>
          <a href="/guides/best-72-hour-blackout-power-outage-kit.html">Gear Guides</a>
          <a href="https://t.me/mwnwire" target="_blank" rel="noopener noreferrer">Telegram (@mwnwire)</a>
          <a href="https://elesurvivor.com/?utm_source=mwnwire&amp;utm_medium=readiness_hub_footer" target="_blank" rel="sponsored noopener noreferrer">Survival Gear (EleSurvivor)</a>
          <a href="/about.html">About MWN</a>
          <a href="/editorial-policy.html">Editorial Policy</a>
          <a href="/privacy.html">Privacy</a>
          <a href="/sitemap.xml">Sitemap</a>
        </div>
      </div>
      <p class="footer-legal"><strong>Meridian World News (MWN)</strong> — U.S. emergency readiness guides, live state weather trackers, and household survival checklists.</p>
    </div>
  </footer>
  <script src="/newsletter.js?v=7" defer></script>
</body>
</html>
"""


def _write_if_changed(path: Path, content: str) -> bool:
    if path.exists():
        try:
            if path.read_text(encoding="utf-8") == content:
                return False
        except Exception:
            pass
    path.write_text(content, encoding="utf-8")
    return True


def _resolve_static_lastmod(
    rel_paths: list[str],
    now_iso: str,
    cache_path: Path = Path("data/sitemap_lastmod.json"),
) -> dict[str, str]:
    """Return content-hashed <lastmod> timestamps so unchanged static pages keep stable dates."""
    cache: dict[str, dict] = {}
    if cache_path.exists():
        try:
            loaded = json.loads(cache_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                cache = loaded
        except Exception:
            cache = {}

    result: dict[str, str] = {}
    updated_cache: dict[str, dict] = dict(cache)
    for rel in rel_paths:
        p = Path(rel)
        if not p.exists():
            continue
        digest = hashlib.sha256(p.read_bytes()).hexdigest()
        prev = cache.get(rel)
        if isinstance(prev, dict) and prev.get("sha256") == digest and prev.get("lastmod"):
            lastmod = str(prev["lastmod"])
        elif rel not in cache:
            lastmod = ""
            try:
                out = subprocess.check_output(
                    ["git", "log", "-1", "--format=%cI", "--", rel],
                    stderr=subprocess.DEVNULL,
                    text=True,
                    timeout=15,
                ).strip()
                if out and _parse_iso_utc(out) is not None:
                    lastmod = out
            except Exception:
                lastmod = ""
            if not lastmod:
                lastmod = now_iso
        else:
            lastmod = now_iso
        result[rel] = lastmod
        updated_cache[rel] = {"sha256": digest, "lastmod": lastmod}

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(updated_cache, indent=2, sort_keys=True), encoding="utf-8")
    return result


def build_llms_txt(selected: list[tuple[dict, str]]) -> str:
    """Generate llms.txt Markdown index for AI search and LLM crawlers."""
    lines = [
        "# Meridian World News (MWN)",
        "",
        "> Independent U.S. and global newsroom briefings covering breaking news, economy, technology, severe weather, power grid reliability, and household emergency readiness.",
        "",
        "## Core Pages",
        f"- [About MWN]({BASE_URL}/about.html): Newsroom mission, editorial desks, and contact information.",
        f"- [Editorial Policy]({BASE_URL}/editorial-policy.html): Sourcing standards, corrections policy, and journalistic guidelines.",
        f"- [U.S. Readiness Hub]({BASE_URL}/readiness.html): All household emergency readiness guides, checklists, and gear clusters.",
        f"- [Live U.S. Alerts & 72-Hour Tool]({BASE_URL}/alerts.html): Real-time state severe weather alerts and offline emergency preparedness calculator.",
        "",
        "## Preparedness Guides",
    ]
    guides_dir = Path("guides")
    if guides_dir.exists():
        for guide_file in sorted(guides_dir.glob("*.html")):
            title = guide_file.stem.replace("-", " ").title()
            try:
                g_txt = guide_file.read_text(encoding="utf-8", errors="ignore")
                m = re.search(r"<title>(.*?)</title>", g_txt, re.I | re.S)
                if m:
                    parsed_t = html.unescape(re.sub(r"\s+", " ", m.group(1)).strip())
                    parsed_t = re.sub(r"\s*[\u2014\-]\s*MWN\s*$", "", parsed_t).strip()
                    if parsed_t:
                        title = parsed_t
            except Exception:
                pass
            lines.append(f"- [{title}]({BASE_URL}/guides/{guide_file.name})")
    lines.extend([
        "",
        "## Sitemaps & Feeds",
        f"- [Sitemap]({BASE_URL}/sitemap.xml)",
        f"- [Google News Sitemap]({BASE_URL}/news-sitemap.xml)",
        f"- [RSS Feed]({BASE_URL}/feed.xml)",
        "",
        "## Latest 20 Reports",
    ])
    for a, slug in selected[:20]:
        raw_title = re.sub(r"\s+", " ", str(a.get("title") or "")).strip().replace("[", "(").replace("]", ")")
        raw_sum = re.sub(r"\s+", " ", str(a.get("card_summary") or a.get("summary") or raw_title)).strip()
        if len(raw_sum) > 180:
            raw_sum = raw_sum[:177].rsplit(" ", 1)[0].rstrip(",;:-") + "…"
        lines.append(f"- [{raw_title}]({BASE_URL}/articles/{slug}.html): {raw_sum}")
    return "\n".join(lines) + "\n"


_REL_STOPWORDS = frozenset({
    "the", "and", "for", "with", "that", "this", "from", "into", "over", "after",
    "about", "under", "what", "when", "where", "which", "while", "will", "would",
    "could", "should", "have", "been", "being", "their", "there", "these", "those",
    "your", "more", "than", "says", "said", "amid", "near", "how", "why",
})


def select_related_articles(
    selected: list[tuple[dict, str]],
    idx: int,
    by_cat: dict[str, list[int]],
    count: int = 4,
) -> list[tuple[dict, str]]:
    """Select related articles with circular category neighbors + global Hamiltonian cycle so 0 pages are orphaned."""
    n = len(selected)
    if n <= 1:
        return []
    a, _ = selected[idx]
    cat = a.get("category", "")
    cat_idxs = by_cat.get(cat, [])
    chosen_idxs: list[int] = []
    seen = {idx}

    def _add(cand: int) -> None:
        if cand not in seen and len(chosen_idxs) < count:
            seen.add(cand)
            chosen_idxs.append(cand)

    pos = cat_idxs.index(idx) if idx in cat_idxs else -1
    if pos != -1:
        if len(cat_idxs) > 1:
            _add(cat_idxs[(pos + 1) % len(cat_idxs)])
        if len(cat_idxs) > 2:
            _add(cat_idxs[(pos - 1) % len(cat_idxs)])

    # Guaranteed global Hamiltonian cycle link so even singleton categories get >=1 inbound link
    _add((idx + 1) % n)

    if len(chosen_idxs) < count and len(cat_idxs) > 1:
        title_tokens = {
            t for t in re.findall(r"[a-z0-9]+", str(a.get("title") or "").lower())
            if len(t) >= 4 and t not in _REL_STOPWORDS
        }
        cands: list[tuple[int, int, int]] = []
        m = len(cat_idxs)
        for c_pos, c_idx in enumerate(cat_idxs):
            if c_idx in seen:
                continue
            c_title = str(selected[c_idx][0].get("title") or "").lower()
            c_tokens = {
                t for t in re.findall(r"[a-z0-9]+", c_title)
                if len(t) >= 4 and t not in _REL_STOPWORDS
            }
            overlap = len(title_tokens & c_tokens)
            dist = (c_pos - pos) % m if pos != -1 else c_pos
            cands.append((overlap, -dist, c_idx))
        cands.sort(key=lambda x: (x[0], x[1]), reverse=True)
        for _, _, c_idx in cands:
            _add(c_idx)
            if len(chosen_idxs) >= count:
                break

    step = 2
    while len(chosen_idxs) < min(count, n - 1) and step < n:
        _add((idx + step) % n)
        step += 1

    return [selected[i] for i in chosen_idxs[:count]]


def _sync_noindex_html_seo(txt: str, rep: dict) -> str:
    """Ensure noindex HTML files keep robots=noindex and reflect updated seo_title/meta_description."""
    new_txt = re.sub(
        r'<meta\s+name="robots"\s+content="[^"]*"\s*/?>',
        '<meta name="robots" content="noindex, follow" />',
        txt,
        count=1,
        flags=re.IGNORECASE,
    )
    raw_seo_title = str(rep.get("seo_title") or "").strip()
    if raw_seo_title:
        seo_title = fit_seo_title(raw_seo_title, max_len=62)
        doc_title = f"{seo_title} — MWN" if len(seo_title) <= 55 else seo_title
        new_txt = re.sub(
            r"<title>.*?</title>",
            lambda _: f"<title>{esc(doc_title)}</title>",
            new_txt,
            count=1,
            flags=re.IGNORECASE | re.DOTALL,
        )
        new_txt = re.sub(
            r'<meta\s+property="og:title"\s+content="[^"]*"\s*/?>',
            lambda _: f'<meta property="og:title" content="{esc(seo_title)}" />',
            new_txt,
            count=1,
            flags=re.IGNORECASE,
        )
        new_txt = re.sub(
            r'<meta\s+name="twitter:title"\s+content="[^"]*"\s*/?>',
            lambda _: f'<meta name="twitter:title" content="{esc(seo_title)}" />',
            new_txt,
            count=1,
            flags=re.IGNORECASE,
        )
    raw_meta = str(rep.get("meta_description") or "").strip()
    if raw_meta:
        meta_desc = eg.fit_meta_description(raw_meta, rep.get("paragraphs") or [], raw_seo_title or "", min_len=140, max_len=155)
        new_txt = re.sub(
            r'<meta\s+name="description"\s+content="[^"]*"\s*/?>',
            lambda _: f'<meta name="description" content="{esc(meta_desc)}" />',
            new_txt,
            count=1,
            flags=re.IGNORECASE,
        )
        new_txt = re.sub(
            r'<meta\s+property="og:description"\s+content="[^"]*"\s*/?>',
            lambda _: f'<meta property="og:description" content="{esc(meta_desc)}" />',
            new_txt,
            count=1,
            flags=re.IGNORECASE,
        )
        new_txt = re.sub(
            r'<meta\s+name="twitter:description"\s+content="[^"]*"\s*/?>',
            lambda _: f'<meta name="twitter:description" content="{esc(meta_desc)}" />',
            new_txt,
            count=1,
            flags=re.IGNORECASE,
        )
    return new_txt


def main():
    news = json.loads(Path("data/news.json").read_text(encoding="utf-8"))
    art_path = Path("data/articles.json")
    reports = json.loads(art_path.read_text(encoding="utf-8")) if art_path.exists() else {}
    articles = news.get("articles", [])

    for a in articles:
        if a.get("image"):
            a["image"] = version_local_image(a["image"])
        rep = reports.get(a.get("url", ""))
        if isinstance(rep, dict):
            if rep.get("seo_title"):
                a["seo_title"] = str(rep["seo_title"]).strip()
            preferred_desc = str(
                rep.get("meta_description")
                or a.get("meta_description")
                or a.get("summary", "")
            ).strip()
            cs = eg.make_meta_description(preferred_desc, rep.get("paragraphs") or [], a.get("title", ""), max_len=155)
            if cs:
                a["card_summary"] = cs
                a["summary"] = cs
                rep["card_summary"] = cs
            if rep.get("meta_description"):
                a["meta_description"] = str(rep["meta_description"]).strip()
    for r in reports.values():
        if isinstance(r, dict) and r.get("image"):
            r["image"] = version_local_image(r["image"])
    Path("data/news.json").write_text(json.dumps(news, indent=2, ensure_ascii=False), encoding="utf-8")
    if art_path.exists():
        art_path.write_text(json.dumps(reports, indent=2, ensure_ascii=False), encoding="utf-8")

    out_dir = Path("articles")
    out_dir.mkdir(parents=True, exist_ok=True)

    slugs_path = Path("data/slugs.json")
    slug_map: dict[str, str] = {}
    if slugs_path.exists():
        try:
            loaded_slugs = json.loads(slugs_path.read_text(encoding="utf-8"))
            if isinstance(loaded_slugs, dict):
                slug_map = {
                    str(k): str(v)
                    for k, v in loaded_slugs.items()
                    if isinstance(k, str) and isinstance(v, str)
                }
        except Exception:
            slug_map = {}

    selected = []
    for idx, a in enumerate(articles):
        if a["url"] in reports and not (isinstance(reports.get(a["url"]), dict) and reports[a["url"]].get("noindex")):
            existing_rel = slug_map.get(a["url"], "")
            if existing_rel.startswith("articles/") and existing_rel.endswith(".html"):
                slug = existing_rel[len("articles/"):-len(".html")]
            elif a["url"].startswith(f"{BASE_URL}/articles/") and a["url"].endswith(".html"):
                slug = a["url"][len(f"{BASE_URL}/articles/"):-len(".html")]
                slug_map[a["url"]] = f"articles/{slug}.html"
            else:
                rep_obj = reports.get(a["url"]) or {}
                seo_slug = (
                    a.get("seo_slug")
                    or (rep_obj.get("evergreen_seo") or {}).get("target_slug")
                    or (rep_obj.get("niche_seo") or {}).get("target_slug")
                    or a["title"]
                )
                slug = slugify(str(seo_slug), a["url"])
                slug_map[a["url"]] = f"articles/{slug}.html"
            selected.append((a, slug))

    readiness_by_cluster: dict[str, list[tuple[dict, str]]] = {c["id"]: [] for c in READINESS_CLUSTERS}
    for a, slug in selected:
        if (a.get("category") or "").strip().lower() == "readiness":
            cid = infer_readiness_cluster(a.get("title", ""), a.get("summary", ""), reports.get(a["url"]))
            readiness_by_cluster.setdefault(cid, []).append((a, slug))

    by_cat: dict[str, list[int]] = {}
    for c_idx, (ca, _) in enumerate(selected):
        by_cat.setdefault(ca.get("category", ""), []).append(c_idx)

    whitelist_paths = eg.load_seo_index_whitelist()
    indexed_selected: list[tuple[dict, str]] = []
    indexed_pos_by_slug: dict[str, int] = {}
    for a, slug in selected:
        is_idx, _ = eg.classify_article_indexability(
            a,
            reports.get(a["url"]),
            f"articles/{slug}.html",
            whitelist_paths=whitelist_paths,
        )
        if is_idx:
            indexed_pos_by_slug[slug] = len(indexed_selected)
            indexed_selected.append((a, slug))

    indexed_by_cat: dict[str, list[int]] = {}
    for ic_idx, (ca, _) in enumerate(indexed_selected):
        indexed_by_cat.setdefault(ca.get("category", ""), []).append(ic_idx)

    written_html = 0
    for idx, (a, slug) in enumerate(selected):
        is_idx = slug in indexed_pos_by_slug
        if is_idx:
            related = select_related_articles(
                indexed_selected, indexed_pos_by_slug[slug], indexed_by_cat, count=4
            )
        else:
            related = select_related_articles(selected, idx, by_cat, count=4)
        cluster_sibs: list[tuple[dict, str]] = []
        if (a.get("category") or "").strip().lower() == "readiness":
            cid = infer_readiness_cluster(a.get("title", ""), a.get("summary", ""), reports.get(a["url"]))
            cluster_sibs = [(ra, rs) for ra, rs in readiness_by_cluster.get(cid, []) if rs != slug]
        if _write_if_changed(
            out_dir / f"{slug}.html",
            build_article_html(
                a,
                slug,
                reports.get(a["url"]),
                related,
                cluster_siblings=cluster_sibs,
                indexable=is_idx,
            ),
        ):
            written_html += 1

    for u, rep in reports.items():
        if isinstance(rep, dict) and rep.get("noindex"):
            rel = slug_map.get(u, "")
            if rel:
                html_path = Path(rel)
                if html_path.exists():
                    txt = html_path.read_text(encoding="utf-8")
                    new_txt = _sync_noindex_html_seo(txt, rep)
                    if new_txt != txt:
                        html_path.write_text(new_txt, encoding="utf-8")

    _write_if_changed(Path("data/slugs.json"), json.dumps(slug_map, indent=2))

    now_dt = datetime.now(timezone.utc)
    now_iso = now_dt.strftime("%Y-%m-%dT%H:%M:%S+00:00")
    _write_if_changed(Path("readiness.html"), build_readiness_hub_html(selected, reports, now_dt))
    home_feed = build_home_feed(selected, news.get("updated_at") or now_iso)
    Path("data/home_feed.json").write_text(
        json.dumps(home_feed, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    guide_files = sorted(Path("guides").glob("*.html")) if Path("guides").exists() else []
    state_files = sorted(Path("alerts").glob("*.html")) if Path("alerts").exists() else []
    static_rels = [
        "readiness.html",
        "alerts.html",
        "about.html",
        "editorial-policy.html",
        "dmca.html",
        "privacy.html",
        *[f"guides/{f.name}" for f in guide_files],
        *[f"alerts/{f.name}" for f in state_files],
    ]
    static_lastmod = _resolve_static_lastmod(static_rels, now_iso)
    home_lastmod = max((str(a.get("published_at") or "") for a, _ in selected), default="") or (news.get("updated_at") or now_iso)
    readiness_lastmod = max(
        (str(a.get("published_at") or "") for a, _ in selected if (a.get("category") or "").strip().lower() == "readiness"),
        default="",
    ) or static_lastmod.get("readiness.html", now_iso)

    urls_xml = [
        f"  <url><loc>{BASE_URL}/</loc><lastmod>{esc(home_lastmod)}</lastmod><changefreq>hourly</changefreq><priority>1.0</priority></url>",
        f"  <url><loc>{BASE_URL}/readiness.html</loc><lastmod>{esc(readiness_lastmod)}</lastmod><changefreq>daily</changefreq><priority>0.9</priority></url>",
        f"  <url><loc>{BASE_URL}/alerts.html</loc><lastmod>{esc(static_lastmod.get('alerts.html', now_iso))}</lastmod><changefreq>daily</changefreq><priority>0.9</priority></url>",
        f"  <url><loc>{BASE_URL}/about.html</loc><lastmod>{esc(static_lastmod.get('about.html', now_iso))}</lastmod><changefreq>monthly</changefreq><priority>0.5</priority></url>",
        f"  <url><loc>{BASE_URL}/editorial-policy.html</loc><lastmod>{esc(static_lastmod.get('editorial-policy.html', now_iso))}</lastmod><changefreq>monthly</changefreq><priority>0.5</priority></url>",
        f"  <url><loc>{BASE_URL}/dmca.html</loc><lastmod>{esc(static_lastmod.get('dmca.html', now_iso))}</lastmod><changefreq>monthly</changefreq><priority>0.5</priority></url>",
        f"  <url><loc>{BASE_URL}/privacy.html</loc><lastmod>{esc(static_lastmod.get('privacy.html', now_iso))}</lastmod><changefreq>monthly</changefreq><priority>0.5</priority></url>",
    ]
    for guide_file in guide_files:
        lm = static_lastmod.get(f"guides/{guide_file.name}", now_iso)
        urls_xml.append(
            f"  <url><loc>{BASE_URL}/guides/{esc(guide_file.name)}</loc><lastmod>{esc(lm)}</lastmod><changefreq>weekly</changefreq><priority>0.85</priority></url>"
        )
    for state_file in state_files:
        lm = static_lastmod.get(f"alerts/{state_file.name}", now_iso)
        urls_xml.append(
            f"  <url><loc>{BASE_URL}/alerts/{esc(state_file.name)}</loc><lastmod>{esc(lm)}</lastmod><changefreq>daily</changefreq><priority>0.8</priority></url>"
        )
    news_urls_xml = []
    for a, slug in indexed_selected:
        lastmod = a.get("published_at") or now_iso
        rep_obj = reports.get(a["url"]) or {}
        schema_type = str(rep_obj.get("schema_type") or "NewsArticle").strip()
        prio = "0.9" if a["url"] in reports else "0.7"
        urls_xml.append(f"  <url><loc>{BASE_URL}/articles/{slug}.html</loc><lastmod>{esc(lastmod)}</lastmod><changefreq>daily</changefreq><priority>{prio}</priority></url>")
        try:
            pub_dt = datetime.fromisoformat(lastmod.replace("Z", "+00:00"))
            age_hours = (now_dt - pub_dt).total_seconds() / 3600.0
        except Exception:
            age_hours = 9999.0
        is_pillar, _ = eg.is_pillar_or_evergreen_article(a, rep_obj)
        if is_pillar and schema_type != "Article" and age_hours <= 48.0 and len(news_urls_xml) < 1000:
            img_loc = a.get("image") or ""
            img_xml = (
                f"    <image:image>\n"
                f"      <image:loc>{esc(img_loc)}</image:loc>\n"
                f"    </image:image>\n"
                if img_loc.startswith("https://")
                else ""
            )
            news_urls_xml.append(
                f"  <url>\n"
                f"    <loc>{BASE_URL}/articles/{slug}.html</loc>\n"
                f"    <news:news>\n"
                f"      <news:publication>\n"
                f"        <news:name>Meridian World News (MWN)</news:name>\n"
                f"        <news:language>en</news:language>\n"
                f"      </news:publication>\n"
                f"      <news:publication_date>{esc(lastmod)}</news:publication_date>\n"
                f"      <news:title>{esc(a['title'])}</news:title>\n"
                f"    </news:news>\n"
                f"{img_xml}"
                f"  </url>"
            )
    sitemap = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(urls_xml) + "\n</urlset>\n"
    _write_if_changed(Path("sitemap.xml"), sitemap)
    news_sitemap = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:news="http://www.google.com/schemas/sitemap-news/0.9" '
        'xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n'
        + "\n".join(news_urls_xml) + "\n</urlset>\n"
    )
    _write_if_changed(Path("news-sitemap.xml"), news_sitemap)
    _write_if_changed(Path("CNAME"), "mwnwire.live\n")
    _write_if_changed(
        Path("robots.txt"),
        f"User-agent: *\nAllow: /\n\n"
        f"Sitemap: {BASE_URL}/sitemap.xml\n"
        f"Sitemap: {BASE_URL}/news-sitemap.xml\n",
    )

    rss_items = []
    for a, slug in selected[:20]:
        link = f"{BASE_URL}/articles/{slug}.html"
        pub_date = to_rfc822(a.get("published_at"), now_dt)
        media_tags = ""
        if a.get("image"):
            img_url, img_mime, img_len = rss_image_meta(a["image"])
            media_tags = (
                f'      <media:content url="{esc(img_url)}" medium="image" width="1200" height="675"/>\n'
                f'      <enclosure url="{esc(img_url)}" length="{img_len}" type="{img_mime}"/>\n'
            )
        rss_items.append(
            f"    <item>\n"
            f"      <title>{esc(a['title'])}</title>\n"
            f"      <link>{esc(link)}</link>\n"
            f"      <guid>{esc(link)}</guid>\n"
            f"      <pubDate>{pub_date}</pubDate>\n"
            f"      <dc:creator>MWN News Desk</dc:creator>\n"
            f"      <category>{esc(a['category'])}</category>\n"
            f"      <description>{esc(a.get('summary') or a['title'])}</description>\n"
            f"{media_tags}"
            f"    </item>"
        )
    feed_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/" xmlns:dc="http://purl.org/dc/elements/1.1/">\n  <channel>\n'
        f'    <title>Meridian World News (MWN)</title>\n'
        f'    <link>{BASE_URL}/</link>\n'
        f'    <description>Latest U.S. &amp; World news briefings from MWN</description>\n'
        f'    <language>en-US</language>\n'
        f'    <lastBuildDate>{format_datetime(now_dt, usegmt=True)}</lastBuildDate>\n'
        + "\n".join(rss_items) + "\n  </channel>\n</rss>\n"
    )
    _write_if_changed(Path("feed.xml"), feed_xml)
    _write_if_changed(Path("llms.txt"), build_llms_txt(selected))
    ssr_count = inject_index_ssr(selected, reports)
    print(
        f"Built {len(selected)} static SEO HTML pages ({written_html} changed, {len(indexed_selected)} indexable in sitemap.xml / {len(urls_xml)} total URLs), "
        f"data/home_feed.json ({len(home_feed['articles'])} items), news-sitemap.xml ({len(news_urls_xml)} URLs), robots.txt, feed.xml, llms.txt, and {ssr_count} SSR links in index.html."
    )


def inject_index_ssr(selected: list[tuple[dict, str]], reports: dict) -> int:
    idx_path = Path("index.html")
    if not idx_path.exists():
        return 0
    html_txt = idx_path.read_text(encoding="utf-8")
    with_img = [(a, s) for a, s in selected if a.get("image")]
    lead = with_img[0] if with_img else None
    left_two = with_img[1:3]
    bullets = selected[3:6]
    right_four = selected[6:10]

    def ssr_card(a: dict, s: str) -> str:
        href = f"articles/{esc(s)}.html"
        img_b = (
            f'<div class="card-img-wrap"><a href="{href}">'
            f'<img src="{esc(a["image"])}" alt="{esc(make_image_alt(a, reports.get(a["url"])))}" width="1200" height="675" loading="lazy" />'
            f'</a></div>'
        ) if a.get("image") else ""
        return (
            f'<article class="card">{img_b}'
            f'<span class="orig-tag">MWN REPORT</span>'
            f'<h3><a href="{href}">{esc(a["title"])}</a></h3>'
            f'<p>{esc(a.get("summary") or "")}</p>'
            f'<div class="meta-row"><span class="meta-cat">{esc(a["category"])}</span></div>'
            f'</article>'
        )

    lead_html = ""
    if lead:
        la, ls = lead
        lhref = f"articles/{esc(ls)}.html"
        lead_html = (
            f'<a href="{lhref}"><img class="lead-img" src="{esc(la["image"])}" alt="{esc(make_image_alt(la, reports.get(la["url"])))}" width="1200" height="675" /></a>'
            f'<span class="orig-tag">MWN REPORT</span>'
            f'<h2 class="lead-headline"><a href="{lhref}">{esc(la["title"])}</a></h2>'
            f'<p class="lead-desc">{esc(la.get("summary") or "")}</p>'
            f'<ul class="related-bullets">'
            + "".join(f'<li><a href="articles/{esc(bs)}.html">{esc(ba["title"])}</a></li>' for ba, bs in bullets)
            + '</ul>'
        )
    right_html = "".join(
        f'<article class="text-story"><h3><a href="articles/{esc(rs)}.html">{esc(ra["title"])}</a></h3>'
        f'<p>{esc(ra.get("summary") or "")}</p>'
        f'<div class="meta-row"><span class="meta-cat">{esc(ra["category"])}</span></div></article>'
        for ra, rs in right_four
    )
    hero_ssr = (
        f'<div class="hero-left">{"".join(ssr_card(a, s) for a, s in left_two)}</div>'
        f'<div class="hero-center">{lead_html}</div>'
        f'<div class="hero-right">{right_html}</div>'
    )
    most_read_ssr = "".join(
        f'<li class="most-read-item"><span class="mr-num">{n + 1}</span>'
        f'<a class="mr-title" href="articles/{esc(s)}.html">{esc(a["title"])}</a></li>'
        for n, (a, s) in enumerate(selected[:10])
    )
    readiness_posts = [(a, s) for a, s in selected if (a.get("category") or "").strip().lower() == "readiness"][:4]
    readiness_ssr = (
        f'<div class="strip-head"><h2>Readiness</h2><a class="strip-more" href="readiness.html">All Readiness &amp; Guides →</a></div>'
        f'<div class="grid-4">{"".join(ssr_card(a, s) for a, s in readiness_posts)}</div>'
    )
    guides_ssr = (
        f'<div class="strip-head"><h2>Emergency Gear Guides</h2><a class="strip-more" href="readiness.html">Readiness Hub →</a></div>'
        f'<div class="grid-4" style="grid-template-columns:repeat(auto-fit,minmax(220px,1fr));">'
        + "".join(
            f'<article class="card"><span class="orig-tag">GEAR GUIDE</span>'
            f'<h3><a href="{esc(c["guide"].lstrip("/"))}">{esc(c["guide_title"])}</a></h3>'
            f'<p>{esc(c["desc"])}</p>'
            f'<div class="meta-row"><a href="{esc(c["guide"].lstrip("/"))}">Read Guide →</a></div></article>'
            for c in READINESS_CLUSTERS
        )
        + '</div>'
    )
    html_txt = re.sub(
        r"<!-- MWN_SSR_START -->.*?<!-- MWN_SSR_END -->",
        lambda _: f"<!-- MWN_SSR_START -->{hero_ssr}<!-- MWN_SSR_END -->",
        html_txt,
        flags=re.DOTALL,
    )
    html_txt = re.sub(
        r"<!-- MWN_MOST_READ_START -->.*?<!-- MWN_MOST_READ_END -->",
        lambda _: f"<!-- MWN_MOST_READ_START -->{most_read_ssr}<!-- MWN_MOST_READ_END -->",
        html_txt,
        flags=re.DOTALL,
    )
    html_txt = re.sub(
        r"<!-- MWN_READINESS_SSR_START -->.*?<!-- MWN_READINESS_SSR_END -->",
        lambda _: f"<!-- MWN_READINESS_SSR_START -->{readiness_ssr}<!-- MWN_READINESS_SSR_END -->",
        html_txt,
        flags=re.DOTALL,
    )
    html_txt = re.sub(
        r"<!-- MWN_GUIDES_SSR_START -->.*?<!-- MWN_GUIDES_SSR_END -->",
        lambda _: f"<!-- MWN_GUIDES_SSR_START -->{guides_ssr}<!-- MWN_GUIDES_SSR_END -->",
        html_txt,
        flags=re.DOTALL,
    )
    _write_if_changed(idx_path, html_txt)
    return min(10, len(selected))


if __name__ == "__main__":
    main()

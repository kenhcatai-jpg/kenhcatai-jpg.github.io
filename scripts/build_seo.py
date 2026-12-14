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
GROW_SCRIPT = '<script data-grow-initializer="">!(function(){window.growMe||((window.growMe=function(e){window.growMe._.push(e);}),(window.growMe._=[]));var e=document.createElement("script");(e.type="text/javascript"),(e.src="https://faves.grow.me/main.js"),(e.defer=!0),e.setAttribute("data-grow-faves-site-id","U2l0ZTo0OTdhNTFlZS01M2I0LTQ3YTktYjExYi00ODNlOGYyOWRhZTI=");var t=document.getElementsByTagName("script")[0];t.parentNode.insertBefore(e,t);})();</script>'
DESK_ANCHORS = {"US & Canada": "washington-desk", "Business": "markets-desk", "Innovation": "tech-desk", "Earth": "weather-desk", "Readiness": "readiness-desk"}
NAV_CATEGORIES = ["US & Canada", "World", "Business", "Innovation", "Earth", "Readiness"]
HOME_STRIP_CATEGORIES = ("US & Canada", "World", "Business", "Innovation", "Earth", "Readiness")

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
    s = re.sub(r"-+", "-", s)[:64].strip("-")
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
    r"\[([^\[\]]+)\]\((/(?:alerts(?:/[a-z0-9-]+)?|guides/[a-z0-9-]+|articles/[a-z0-9-]+)\.html)\)"
)


def render_paragraph_html(text: str) -> str:
    """Escape text and safely render allowlisted internal /alerts/, /guides/, and /articles/ links."""
    s = re.sub(r"\[([^\[\]]+)\]\(https?://[^)]+\)", r"\1", text or "")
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


def strip_html_text(s: str) -> str:
    txt = re.sub(r"<[^>]+>", "", s or "")
    return html.unescape(txt).strip()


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


def _credit_has_license(cred_text: str, lic_name: str) -> bool:
    cred_low = (cred_text or "").lower()
    lic_low = (lic_name or "").strip().lower()
    if lic_low and lic_low in cred_low:
        return True
    if re.search(r"\((?:cc\s*by(?:-[a-z]+)*(?:\s+\d+(?:\.\d+)?)?|cc0(?:\s+\d+(?:\.\d+)?)?|public\s+domain)\)", cred_low):
        return True
    return False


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


def build_article_html(a: dict, slug: str, rep: dict | None, related: list[tuple[dict, str]]) -> str:
    url = f"{BASE_URL}/articles/{slug}.html"
    byline = rep.get("byline", "MWN News Desk") if rep else "MWN News Desk"
    read_time = rep.get("read_time", "3 min read") if rep else "1 min briefing"
    paragraphs = rep["paragraphs"] if (rep and rep.get("paragraphs")) else [
        a.get("summary") or a["title"],
        f"This developing story is tracked by the MWN {a['category']} Desk. Full original reporting is available via {a['source']} below, and readers can share analysis in the commentary section.",
    ]
    cat_name = (a.get("category") or "General").strip()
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
    body_html = "\n".join(chunks)
    fig_html = ""
    if a.get("image"):
        cred_text = a.get("image_credit") or (rep or {}).get("image_credit") or "Photo: Wikimedia Commons (Public Domain)"
        src_u = (a.get("image_source_url") or (rep or {}).get("image_source_url") or "").strip()
        lic_u = (a.get("image_license_url") or (rep or {}).get("image_license_url") or "").strip()
        lic_n = (a.get("image_license_name") or (rep or {}).get("image_license_name") or "").strip()
        cap_parts = [sanitize_credit_html(cred_text)]
        if "<a " not in cred_text.lower():
            if src_u.startswith("https://"):
                cap_parts.append(f'<a href="{esc(src_u)}" target="_blank" rel="nofollow noopener">Source</a>')
            if lic_u.startswith("https://") and not _credit_has_license(cred_text, lic_n):
                cap_parts.append(f'<a href="{esc(lic_u)}" target="_blank" rel="nofollow noopener">{esc(lic_n or "License")}</a>')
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

    meta_desc = eg.fit_meta_description(a.get("summary", ""), paragraphs, a.get("title", ""), min_len=140, max_len=155)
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
        "author": {"@type": "Organization", "name": byline, "url": f"{BASE_URL}/about.html#{DESK_ANCHORS.get(a['category'], 'global-desk')}"},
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
    breadcrumb_json = json.dumps({
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": f"{BASE_URL}/"},
            {"@type": "ListItem", "position": 2, "name": a["category"], "item": f"{BASE_URL}/"},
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
    if faq_pairs:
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
    breadcrumb_html = (
        f'<nav class="breadcrumb" aria-label="Breadcrumb">'
        f'<a href="../">Home</a><span aria-hidden="true">›</span>'
        f'<a href="../?cat={quote(a["category"])}">{esc(a["category"])}</a><span aria-hidden="true">›</span>'
        f'<span aria-current="page">{esc(crumb_title)}</span>'
        f'</nav>'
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
        f'<a class="{"nav-link active" if cat_name.lower() == c.lower() else "nav-link"}" href="../?cat={quote(c)}">{esc(c)}</a>'
        for c in NAV_CATEGORIES
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1" />
  <title>{esc(a["title"])} — MWN</title>
  <meta name="description" content="{esc(meta_desc)}" />
  <link rel="canonical" href="{esc(url)}" />
  <meta property="og:type" content="article" />
  <meta property="og:site_name" content="Meridian World News (MWN)" />
  <meta property="og:title" content="{esc(a["title"])}" />
  <meta property="og:description" content="{esc(meta_desc)}" />
  <meta property="og:url" content="{esc(url)}" />
  {og_img}
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{esc(a["title"])}" />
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
  <script src="../promo.js?v=5" defer></script>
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
        <a class="nav-link nav-link-alerts" href="../alerts.html" style="color:#b80000;font-weight:800;">Alerts &amp; Tool</a>
        <a class="nav-link" href="https://elesurvivor.com/?utm_source=mwnwire&amp;utm_medium=article_nav&amp;utm_campaign={esc(a['category'].lower().replace(' ', '_').replace('&', 'and'))}" target="_blank" rel="sponsored noopener noreferrer" style="color:#b80000;">Survival Gear ↗</a>
      </div>
    </nav>
  </header>

  <main class="container article-page">
    <div class="article-layout">
      <article class="article-main">
        {breadcrumb_html}
        {orig_badge}
        <h1>{esc(a["title"])}</h1>
        <div class="art-meta"><strong>{esc(byline)}</strong> · <span>{esc(a["published_at"][:10])}</span> · <span>{esc(read_time)}</span></div>
        {fig_html}
        <div class="art-body">{body_html}</div>{faq_section_html}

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
        <div class="footer-nav"><a href="../">Home</a><a href="../alerts.html">Alerts &amp; Tool</a><a href="https://t.me/mwnwire" target="_blank" rel="noopener noreferrer">Telegram (@mwnwire)</a><a href="../about.html">About MWN</a><a href="../editorial-policy.html">Editorial Policy</a><a href="../dmca.html">DMCA / Copyright</a><a href="../privacy.html">Privacy</a><a href="../feed.xml">RSS Feed</a><a href="../sitemap.xml">Sitemap</a><a href="https://elesurvivor.com/?utm_source=mwnwire&amp;utm_medium=article_footer&amp;utm_campaign={esc(a['category'].lower().replace(' ', '_').replace('&', 'and'))}" target="_blank" rel="sponsored noopener noreferrer">Survival Gear</a></div>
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
            cs = eg.make_meta_description(a.get("summary", ""), rep.get("paragraphs") or [], a.get("title", ""), max_len=155)
            if cs:
                a["card_summary"] = cs
                a["summary"] = cs
                rep["card_summary"] = cs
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

    for a, slug in selected:
        related = [(ra, rslug) for ra, rslug in selected if rslug != slug and ra["category"] == a["category"]][:4]
        if len(related) < 4:
            related += [(ra, rslug) for ra, rslug in selected if rslug != slug and (ra, rslug) not in related][: 4 - len(related)]
        (out_dir / f"{slug}.html").write_text(build_article_html(a, slug, reports.get(a["url"]), related), encoding="utf-8")

    for u, rep in reports.items():
        if isinstance(rep, dict) and rep.get("noindex"):
            rel = slug_map.get(u, "")
            if rel:
                html_path = Path(rel)
                if html_path.exists():
                    txt = html_path.read_text(encoding="utf-8")
                    new_txt = re.sub(
                        r'<meta\s+name="robots"\s+content="[^"]*"\s*/?>',
                        '<meta name="robots" content="noindex, follow" />',
                        txt,
                        count=1,
                        flags=re.IGNORECASE,
                    )
                    if new_txt != txt:
                        html_path.write_text(new_txt, encoding="utf-8")

    Path("data/slugs.json").write_text(json.dumps(slug_map, indent=2), encoding="utf-8")

    now_dt = datetime.now(timezone.utc)
    now_iso = now_dt.strftime("%Y-%m-%dT%H:%M:%S+00:00")
    home_feed = build_home_feed(selected, news.get("updated_at") or now_iso)
    Path("data/home_feed.json").write_text(
        json.dumps(home_feed, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    urls_xml = [
        f"  <url><loc>{BASE_URL}/</loc><lastmod>{now_iso}</lastmod><changefreq>hourly</changefreq><priority>1.0</priority></url>",
        f"  <url><loc>{BASE_URL}/alerts.html</loc><lastmod>{now_iso}</lastmod><changefreq>daily</changefreq><priority>0.9</priority></url>",
        f"  <url><loc>{BASE_URL}/about.html</loc><lastmod>{now_iso}</lastmod><changefreq>monthly</changefreq><priority>0.5</priority></url>",
        f"  <url><loc>{BASE_URL}/editorial-policy.html</loc><lastmod>{now_iso}</lastmod><changefreq>monthly</changefreq><priority>0.5</priority></url>",
        f"  <url><loc>{BASE_URL}/dmca.html</loc><lastmod>{now_iso}</lastmod><changefreq>monthly</changefreq><priority>0.5</priority></url>",
        f"  <url><loc>{BASE_URL}/privacy.html</loc><lastmod>{now_iso}</lastmod><changefreq>monthly</changefreq><priority>0.5</priority></url>",
    ]
    for guide_file in sorted(Path("guides").glob("*.html")) if Path("guides").exists() else []:
        urls_xml.append(
            f"  <url><loc>{BASE_URL}/guides/{esc(guide_file.name)}</loc><lastmod>{now_iso}</lastmod><changefreq>weekly</changefreq><priority>0.85</priority></url>"
        )
    for state_file in sorted(Path("alerts").glob("*.html")) if Path("alerts").exists() else []:
        urls_xml.append(
            f"  <url><loc>{BASE_URL}/alerts/{esc(state_file.name)}</loc><lastmod>{now_iso}</lastmod><changefreq>daily</changefreq><priority>0.8</priority></url>"
        )
    news_urls_xml = []
    for a, slug in selected:
        lastmod = a.get("published_at") or now_iso
        prio = "0.9" if a["url"] in reports else "0.7"
        urls_xml.append(f"  <url><loc>{BASE_URL}/articles/{slug}.html</loc><lastmod>{esc(lastmod)}</lastmod><changefreq>daily</changefreq><priority>{prio}</priority></url>")
        try:
            pub_dt = datetime.fromisoformat(lastmod.replace("Z", "+00:00"))
            age_hours = (now_dt - pub_dt).total_seconds() / 3600.0
        except Exception:
            age_hours = 9999.0
        if age_hours <= 48.0 and len(news_urls_xml) < 1000:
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
    Path("sitemap.xml").write_text(sitemap, encoding="utf-8")
    news_sitemap = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:news="http://www.google.com/schemas/sitemap-news/0.9" '
        'xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n'
        + "\n".join(news_urls_xml) + "\n</urlset>\n"
    )
    Path("news-sitemap.xml").write_text(news_sitemap, encoding="utf-8")
    Path("CNAME").write_text("mwnwire.live\n", encoding="utf-8")
    Path("robots.txt").write_text(
        f"User-agent: *\nAllow: /\nDisallow: /dashboard.html\n\n"
        f"Sitemap: {BASE_URL}/sitemap.xml\n"
        f"Sitemap: {BASE_URL}/news-sitemap.xml\n",
        encoding="utf-8",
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
    Path("feed.xml").write_text(feed_xml, encoding="utf-8")
    Path("llms.txt").write_text(build_llms_txt(selected), encoding="utf-8")
    ssr_count = inject_index_ssr(selected, reports)
    print(f"Built {len(selected)} static SEO HTML pages, data/home_feed.json ({len(home_feed['articles'])} items), sitemap.xml, news-sitemap.xml ({len(news_urls_xml)} URLs), robots.txt, feed.xml, llms.txt, and {ssr_count} SSR links in index.html.")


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
            f'<h1><a href="{lhref}">{esc(la["title"])}</a></h1>'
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
    idx_path.write_text(html_txt, encoding="utf-8")
    return min(10, len(selected))


if __name__ == "__main__":
    main()

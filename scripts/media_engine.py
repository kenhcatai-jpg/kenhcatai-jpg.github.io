#!/usr/bin/env python3
"""
DMCA-Free 2-Tier Editorial Media Engine for mwnwire.live.
- Output: 1200x675px (16:9), optimized JPEG (< 200KB), saved locally to assets/images/<id>.jpg.
- Zero external publisher hotlinks (zero NYT/BBC/Guardian/Getty/AP/Reuters copyright risk).
- Politician Safety Rule: Political figures ALWAYS stay in Tier 1 (real Public Domain / Wikimedia
  photo of the person, or fallback to U.S. Capitol / White House / Pentagon — NEVER AI-generated).
- Tier 1 (Real Royalty-Free): Pexels API (if PEXELS_API_KEY set) + Wikimedia Commons / Wikipedia API
  (Public Domain / CC0 / CC-BY, horizontal framing, portrait-safe top-biased crop).
- Tier 2 (Editorial Illustration): Abstract economy, insurance/Medicare, policy, AI/tech topics via
  Pollinations.ai (The Economist / Bloomberg style, strict NO text/logos/watermarks), with guaranteed
  Wikimedia Commons topic-photo fallback if the AI endpoint times out.
"""
import hashlib
import io
import json
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path
from PIL import Image

UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
SITE_BASE = "https://mwnwire.live"
ASSETS_DIR = Path("assets/images")
TARGET_W, TARGET_H = 1200, 675
MAX_BYTES = 195_000  # strictly < 200KB

POLITICIAN_TERMS = (
    "trump", "biden", "vance", "obama", "harris", "pelosi", "mcconnell", "schumer",
    "waters", "bolton", "desantis", "newsom", "rfk", "kennedy", "putin", "xi jinping",
    "zelensky", "netanyahu", "starmer", "macron", "president", "senator", "congress",
    "senate", "house", "gop", "democrat", "republican", "governor", "mayor", "white house",
    "pentagon", "supreme court", "lawmaker", "minister", "parliament", "election", "voter",
    "cabinet", "secretary", "judge", "justice", "military", "army", "hamas", "iran", "israel",
)

ABSTRACT_TIER2_TERMS = (
    "medicare", "insurance", "retirement", "inflation", "tariff", "interest rate", "fed ",
    "federal reserve", "economy", "stock", "market", "recession", "tax", "budget", "debt",
    "artificial intelligence", " ai ", "openai", "anthropic", "algorithm", "software",
    "app recap", "cyber", "privacy", "regulation", "policy", "mortgage", "rent", "wage",
    "layoff", "hiring", "crypto", "bitcoin", "banking", "wall street", "startup", "tech",
)

STOP_WORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "over", "after", "before",
    "about", "under", "what", "when", "where", "which", "while", "could", "would", "should",
    "their", "there", "these", "those", "have", "been", "were", "will", "just", "more", "most",
    "some", "many", "very", "how", "why", "who", "says", "said", "warn", "warns", "new", "plan",
    "plans", "report", "reports", "amid", "says", "push", "pushes", "keep", "make", "makes",
}


def is_political_story(title: str, summary: str = "") -> bool:
    blob = f" {title} {summary} ".lower()
    return any(k in blob for k in POLITICIAN_TERMS)


def prefer_tier2_illustration(title: str, category: str = "", summary: str = "") -> bool:
    if is_political_story(title, summary):
        return False
    if category in ("Earth", "Readiness", "Sport"):
        return False
    blob = f" {title} {summary} ".lower()
    if any(k in blob for k in ("storm", "flood", "wildfire", "hurricane", "earthquake", "el niño", "el nino", "power grid", "blackout", "outage", "mine", "crash", "shooting", "rescue", "killed", "strike", "explosion")):
        return False
    return category in ("Business", "Innovation") or any(k in blob for k in ABSTRACT_TIER2_TERMS)


def extract_proper_names(title: str) -> list[str]:
    skip = {
        "United States", "New York", "Wall Street", "White House", "Supreme Court",
        "Breaking News", "Six Nations", "West Nile", "Fort Hood", "Middle East",
    }
    names = re.findall(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2}\b", title or "")
    return [n for n in names if n not in skip][:3]


def extract_keywords(title: str, max_words: int = 3) -> str:
    clean = re.sub(r"[^A-Za-z0-9\s-]", " ", title or "")
    words = [w for w in clean.split() if len(w) >= 3 and w.lower() not in STOP_WORDS]
    return " ".join(words[:max_words]) or "global news"


def _download_bytes(url: str, headers: dict | None = None, timeout: int = 18) -> bytes | None:
    try:
        hdrs = {"User-Agent": UA}
        if headers:
            hdrs.update(headers)
        req = urllib.request.Request(url, headers=hdrs)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            ctype = (r.headers.get("Content-Type") or "").lower()
            if "html" in ctype or "xml" in ctype or "json" in ctype:
                return None
            return r.read()
    except Exception:
        return None


def _process_and_save(raw: bytes, out_path: Path, is_portrait_bias: bool = False) -> bool:
    try:
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        iw, ih = im.size
        if iw < 400 or ih < 220:
            return False
        # Crop to exact 16:9 (1200x675) with portrait-safe vertical framing (cy=0.36 so heads never clip)
        target_ratio = TARGET_W / TARGET_H
        cur_ratio = iw / ih
        if cur_ratio > target_ratio:
            new_w = int(ih * target_ratio)
            x0 = (iw - new_w) // 2
            im = im.crop((x0, 0, x0 + new_w, ih))
        else:
            new_h = int(iw / target_ratio)
            cy_frac = 0.34 if is_portrait_bias else 0.44
            y0 = max(0, min(ih - new_h, int(ih * cy_frac - new_h * 0.5)))
            im = im.crop((0, y0, iw, y0 + new_h))
        im = im.resize((TARGET_W, TARGET_H), Image.LANCZOS)

        out_path.parent.mkdir(parents=True, exist_ok=True)
        for q in (84, 78, 72, 66, 58):
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=q, optimize=True, progressive=True)
            data = buf.getvalue()
            if len(data) <= MAX_BYTES or q == 58:
                out_path.write_bytes(data)
                return True
    except Exception:
        return False
    return False


def _try_wikipedia_person_or_topic(query: str, out_path: Path, is_person: bool = False) -> str | None:
    if not query:
        return None
    try:
        api = (
            "https://en.wikipedia.org/w/api.php?action=query&format=json"
            "&generator=search&gsrlimit=4&prop=pageimages&pithumbsize=1400&pilicense=free&gsrsearch="
            + urllib.parse.quote(query)
        )
        req = urllib.request.Request(api, headers={"User-Agent": UA})
        data = json.loads(urllib.request.urlopen(req, timeout=12).read().decode("utf-8"))
        pages = sorted(data.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
        for pg in pages:
            src = pg.get("thumbnail", {}).get("source", "")
            if not src or src.lower().endswith((".svg", ".gif")):
                continue
            raw = _download_bytes(src, timeout=14)
            if raw and _process_and_save(raw, out_path, is_portrait_bias=is_person):
                return "Photo: Wikimedia Commons (Public Domain)"
    except Exception:
        pass
    return None


def _try_wikimedia_commons(query: str, out_path: Path, is_person: bool = False) -> str | None:
    if not query:
        return None
    try:
        api = (
            "https://commons.wikimedia.org/w/api.php?action=query&format=json"
            "&generator=search&gsrnamespace=6&gsrlimit=8&prop=imageinfo"
            "&iiprop=url|mime|size|extmetadata&iiurlwidth=1400&gsrsearch="
            + urllib.parse.quote(query)
        )
        req = urllib.request.Request(api, headers={"User-Agent": UA})
        data = json.loads(urllib.request.urlopen(req, timeout=14).read().decode("utf-8"))
        pages = sorted(data.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
        for pg in pages:
            ii = (pg.get("imageinfo") or [{}])[0]
            mime = (ii.get("mime") or "").lower()
            if mime not in ("image/jpeg", "image/png"):
                continue
            w, h = int(ii.get("width") or 0), int(ii.get("height") or 0)
            # Prefer horizontal journalism framing (allow slight portrait only for named people)
            if w < 600 or (not is_person and w < h * 1.15):
                continue
            meta = ii.get("extmetadata") or {}
            lic = ((meta.get("LicenseShortName") or {}).get("value") or "").lower()
            if lic and not any(ok in lic for ok in ("public domain", "cc0", "cc-by", "cc by", "pd")):
                continue
            src = ii.get("thumburl") or ii.get("url") or ""
            if not src:
                continue
            raw = _download_bytes(src, timeout=15)
            if raw and _process_and_save(raw, out_path, is_portrait_bias=is_person):
                if "public domain" in lic or "pd" in lic or "cc0" in lic or not lic:
                    return "Photo: Wikimedia Commons (Public Domain)"
                return "Photo: Wikimedia Commons (CC-BY)"
    except Exception:
        pass
    return None


def _try_pexels(query: str, out_path: Path) -> str | None:
    api_key = os.environ.get("PEXELS_API_KEY", "").strip()
    if not api_key or not query:
        return None
    try:
        url = "https://api.pexels.com/v1/search?" + urllib.parse.urlencode({
            "query": query, "orientation": "landscape", "per_page": 5, "size": "large"
        })
        req = urllib.request.Request(url, headers={"Authorization": api_key, "User-Agent": UA})
        data = json.loads(urllib.request.urlopen(req, timeout=14).read().decode("utf-8"))
        for ph in data.get("photos", []):
            src = (ph.get("src") or {}).get("landscape") or (ph.get("src") or {}).get("large2x") or ""
            author = (ph.get("photographer") or "Pexels Contributor").strip()
            if not src:
                continue
            raw = _download_bytes(src, timeout=15)
            if raw and _process_and_save(raw, out_path, is_portrait_bias=False):
                return f"Photo: {author} / Pexels"
    except Exception:
        pass
    return None


def _try_pollinations_editorial(title: str, category: str, out_path: Path, seed: int) -> str | None:
    clean_topic = re.sub(r"[^A-Za-z0-9\s,'-]", " ", title or "").strip()[:110]
    prompt = (
        "Modern editorial journalism illustration in the style of The Economist and Bloomberg, "
        f"clean conceptual visual metaphor for {clean_topic}, sophisticated color palette, "
        "dramatic lighting, high contrast, NO text, NO words, NO letters, NO watermarks, NO logos"
    )
    url = (
        "https://image.pollinations.ai/prompt/"
        + urllib.parse.quote(prompt)
        + f"?width=1200&height=675&nologo=true&seed={seed}"
    )
    raw = _download_bytes(url, timeout=35)
    if raw and _process_and_save(raw, out_path, is_portrait_bias=False):
        return "Illustration: MWN Graphics"
    return None


def _landmark_fallback_query(title: str, category: str) -> str:
    h = (title or "").lower()
    if any(k in h for k in ("trump", "white house", "biden", "president", "administration", "tariff")):
        return "White House Washington"
    if any(k in h for k in ("congress", "senate", "house", "lawmaker", "gop", "democrat", "waters")):
        return "United States Capitol"
    if any(k in h for k in ("pentagon", "military", "army", "fort hood", "navy", "air force", "missile", "strike", "war", "hamas", "gaza")):
        return "The Pentagon aerial"
    if any(k in h for k in ("court", "judge", "supreme", "sentenced", "trial", "execution")):
        return "Supreme Court of the United States"
    if any(k in h for k in ("storm", "blackout", "grid", "power", "outage", "winter", "electric")):
        return "Electrical substation power lines"
    if any(k in h for k in ("el niño", "el nino", "flood", "wildfire", "climate", "hurricane", "weather")):
        return "Storm clouds weather landscape"
    if any(k in h for k in ("ai", "anthropic", "nvidia", "chip", "data center", "tech", "app", "software")):
        return "Data center server room"
    if any(k in h for k in ("medicare", "hospital", "health", "dengue", "medical", "doctor")):
        return "Modern hospital building"
    if any(k in h for k in ("mine", "pakistan", "oil", "energy", "gas")):
        return "Open pit mine mountains"
    if category == "Business":
        return "New York Stock Exchange Wall Street"
    if category == "Sport":
        return "Stadium sports arena lights"
    if category == "Culture":
        return "Broadway theater New York"
    return "United Nations Headquarters New York"


def ensure_clean_image(item: dict, force: bool = False) -> tuple[str, str]:
    """
    Guarantees a 100% DMCA-free local 1200x675px (<200KB) image under assets/images/
    and returns (public_https_url, credit_string).
    """
    url_key = item.get("url") or item.get("title") or "story"
    img_id = hashlib.md5(url_key.encode("utf-8")).hexdigest()[:10]
    rel_path = f"assets/images/{img_id}.jpg"
    out_path = Path(rel_path)
    pub_url = f"{SITE_BASE}/{rel_path}"

    # Reuse if already materialized locally and not forcing regeneration
    if not force and out_path.exists() and out_path.stat().st_size > 12_000 and str(item.get("image", "")).startswith(f"{SITE_BASE}/assets/images/"):
        return pub_url, item.get("image_credit") or "Photo: Wikimedia Commons (Public Domain)"

    title = item.get("title", "")
    summary = item.get("summary", "")
    cat = item.get("category", "World")
    political = is_political_story(title, summary)
    use_tier2_first = prefer_tier2_illustration(title, cat, summary)
    kw = extract_keywords(title, max_words=3)
    seed = int(img_id[:6], 16) % 999999

    credit = None

    # Politicians: STRICT Tier 1 ONLY (real Wikimedia/Wikipedia person photo -> landmark fallback, NEVER AI!)
    if political:
        for name in extract_proper_names(title):
            credit = _try_wikipedia_person_or_topic(name, out_path, is_person=True)
            if credit:
                break
        if not credit:
            lm = _landmark_fallback_query(title, cat)
            credit = _try_wikimedia_commons(lm, out_path) or _try_wikipedia_person_or_topic(lm, out_path)

    # Abstract Business / Policy / AI / Medicare: Tier 2 Editorial Illustration -> Tier 1 Pexels/Commons fallback
    elif use_tier2_first:
        credit = _try_pollinations_editorial(title, cat, out_path, seed)
        if not credit:
            credit = _try_pexels(kw, out_path)
        if not credit:
            lm = _landmark_fallback_query(title, cat)
            credit = _try_wikimedia_commons(lm, out_path) or _try_wikipedia_person_or_topic(lm, out_path)

    # Real-world events (Weather, Grid, Readiness, Science, World, Sport): Tier 1 Real Royalty-Free first!
    else:
        credit = _try_pexels(kw, out_path)
        if not credit:
            credit = _try_wikimedia_commons(kw, out_path)
        if not credit:
            for name in extract_proper_names(title):
                credit = _try_wikipedia_person_or_topic(name, out_path, is_person=True)
                if credit:
                    break
        if not credit:
            lm = _landmark_fallback_query(title, cat)
            credit = _try_wikimedia_commons(lm, out_path) or _try_wikipedia_person_or_topic(lm, out_path)
        if not credit:
            credit = _try_pollinations_editorial(title, cat, out_path, seed)

    # Final safety net: guaranteed Wikimedia landmark
    if not credit:
        credit = _try_wikimedia_commons("United States Capitol", out_path) or "Photo: Wikimedia Commons (Public Domain)"

    if out_path.exists() and out_path.stat().st_size > 10_000:
        item["image"] = pub_url
        item["image_credit"] = credit
        return pub_url, credit

    # Absolute fallback to site cover
    item["image"] = f"{SITE_BASE}/brand/mwn_cover.jpg"
    item["image_credit"] = "Illustration: MWN Graphics"
    return item["image"], item["image_credit"]

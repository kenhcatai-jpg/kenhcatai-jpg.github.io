#!/usr/bin/env python3
"""
Gemini Vision-Driven 2-Tier DMCA-Free Editorial Media Engine for mwnwire.live (v2.4).
- Step 1 (Gemini Flash JSON): Analyzes article context -> selects route
  ("wikipedia_person" | "wikimedia_entity" | "stock_photo"), exact person_name,
  2-3 concrete English photography search_queries, and fallback ai_prompt.
- Tier 1 (Wikimedia Commons / Wikipedia + Openverse API): For real named persons, landmarks, places, or agencies.
- Tier 2 (6 Real-Photo Sources: Pixabay, Unsplash, Openverse, Wikimedia Commons, DVIDS Public Domain, NASA Image Library):
  Real horizontal photos only with Gemini Vision QC, category-aware priority routing, and deduplication.
- Hold-Until-Image: If no clean real photo passes Vision QC, enqueue in data/image_requests.json (pending)
  so the 6x/day Antigravity schedule fulfills it via scripts/fulfill_image_request.py and promotes the draft.
"""
import base64
import concurrent.futures
import hashlib
import html
import io
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps, ImageStat

UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
SITE_BASE = "https://mwnwire.live"
ASSETS_DIR = Path("assets/images")
USED_MEDIA_PATH = Path("data/used_media_urls.json")
USED_HISTORY_PATH = Path("data/used_media_history.json")
IMAGE_REQUESTS_PATH = Path("data/image_requests.json")
DRAFT_ARTICLES_PATH = Path("data/draft_articles.json")
DEDUP_WINDOW_SEC = 7 * 86400
TARGET_W, TARGET_H = 1200, 675
MAX_BYTES = 195_000

def _load_local_env() -> None:
    """Auto-load local workspace .env when running on desktop (no-op on GitHub Actions)."""
    try:
        for parent in Path(__file__).resolve().parents[:4]:
            env_file = parent / ".env"
            if env_file.is_file():
                for raw_line in env_file.read_text(encoding="utf-8").splitlines():
                    line = raw_line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    k = k.strip()
                    v = v.strip().strip('"').strip("'")
                    if k and v and not os.environ.get(k, "").strip():
                        os.environ[k] = v
                break
    except Exception:
        pass


_load_local_env()

RAW_KEYS = os.environ.get("GEMINI_API_KEYS", "") or os.environ.get("GEMINI_API_KEY", "")
GEMINI_KEYS = list(dict.fromkeys(k.strip() for k in RAW_KEYS.split(",") if k.strip()))
GEMINI_MODELS = [
    os.environ.get("GEMINI_VISION_MODEL", "gemini-3.5-flash-lite"),
    "gemini-2.5-flash-lite",
    "gemini-3.6-flash",
    "gemini-3-flash-preview",
]
KEY_IDX = [0]
_MODEL_COOLDOWN: dict[str, float] = {}

POLITICIAN_TERMS = (
    "trump", "biden", "vance", "obama", "harris", "pelosi", "mcconnell", "schumer",
    "waters", "bolton", "desantis", "newsom", "rfk", "kennedy", "putin", "xi jinping",
    "zelensky", "netanyahu", "starmer", "macron", "president", "senator", "congress",
    "senate", "gop", "g.o.p.", "democrat", "republican", "governor", "mayor", "white house",
    "minister", "parliament", "election", "cabinet", "lawmaker", "capitol",
)

US_LANDMARK_QUERIES = [
    "United States Capitol exterior",
    "White House exterior Washington",
    "Supreme Court of the United States building",
    "Washington Monument National Mall",
    "United States Department of the Treasury building",
    "Pentagon building Arlington",
]


_ASSET_HASH_CACHE: tuple[set[str], list[int]] | None = None


def _compute_sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _scan_asset_hashes(exclude_id: str = "") -> tuple[set[str], list[int]]:
    global _ASSET_HASH_CACHE
    if _ASSET_HASH_CACHE is None:
        sha_set: set[str] = set()
        dhash_list: list[int] = []
        if ASSETS_DIR.exists():
            for fp in (*ASSETS_DIR.glob("*.jpg"), *ASSETS_DIR.glob("*.webp")):
                if exclude_id and fp.stem == exclude_id:
                    continue
                try:
                    data = fp.read_bytes()
                    sha_set.add(_compute_sha256(data))
                    dh = _compute_dhash(data)
                    if dh is not None:
                        dhash_list.append(dh)
                except Exception:
                    pass
        _ASSET_HASH_CACHE = (sha_set, dhash_list)
    return _ASSET_HASH_CACHE


def _canonical_media_key(url: str) -> str:
    if not url:
        return ""
    p = urllib.parse.urlparse(url.strip())
    path = re.sub(r"/thumb/", "/", p.path)
    path = re.sub(r"/\d+px-[^/]+$", "", path)
    return f"{p.netloc.lower()}{path}".rstrip("/")


def _compute_dhash(raw: bytes) -> int | None:
    try:
        im = Image.open(io.BytesIO(raw)).convert("L").resize((9, 8), Image.LANCZOS)
        px = list(im.getdata())
        h = 0
        for row in range(8):
            off = row * 9
            for col in range(8):
                if px[off + col] > px[off + col + 1]:
                    h |= 1 << (row * 8 + col)
        return h
    except Exception:
        return None


def _hamming_dist(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def _load_used_history() -> list[dict]:
    if not USED_HISTORY_PATH.exists():
        return []
    try:
        items = json.loads(USED_HISTORY_PATH.read_text(encoding="utf-8"))
        cutoff = time.time() - DEDUP_WINDOW_SEC
        return [e for e in items if isinstance(e, dict) and float(e.get("ts", 0)) >= cutoff]
    except Exception:
        return []


def _is_duplicate_media(url: str, raw: bytes | None, history: list[dict], used_urls: set[str], exclude_id: str = "") -> bool:
    if url and url in used_urls:
        return True
    ckey = _canonical_media_key(url)
    if ckey and any(e.get("key") == ckey for e in history):
        return True
    if raw:
        sha = _compute_sha256(raw)
        if any(e.get("sha256") == sha or e.get("out_sha256") == sha for e in history):
            return True
        disk_shas, disk_dhashes = _scan_asset_hashes(exclude_id=exclude_id)
        if sha in disk_shas:
            return True
        dh = _compute_dhash(raw)
        if dh is not None:
            for e in history:
                ed = e.get("dhash")
                if ed is not None and _hamming_dist(dh, int(ed)) <= 8:
                    return True
            for dd in disk_dhashes:
                if _hamming_dist(dh, dd) <= 8:
                    return True
    return False


def _record_used_media(url: str, raw: bytes | None, article_id: str = "", out_raw: bytes | None = None):
    if not url:
        return
    global _ASSET_HASH_CACHE
    history = _load_used_history()
    ckey = _canonical_media_key(url)
    dh = _compute_dhash(raw) if raw else None
    sha = _compute_sha256(raw) if raw else ""
    out_sha = _compute_sha256(out_raw) if out_raw else ""
    out_dh = _compute_dhash(out_raw) if out_raw else None
    if _ASSET_HASH_CACHE is not None:
        if sha:
            _ASSET_HASH_CACHE[0].add(sha)
        if out_sha:
            _ASSET_HASH_CACHE[0].add(out_sha)
        if dh is not None:
            _ASSET_HASH_CACHE[1].append(dh)
        if out_dh is not None:
            _ASSET_HASH_CACHE[1].append(out_dh)
    history = [e for e in history if e.get("key") != ckey]
    history.append({
        "url": url,
        "key": ckey,
        "sha256": sha,
        "out_sha256": out_sha,
        "dhash": dh,
        "ts": int(time.time()),
        "article_id": article_id,
    })
    try:
        from cleanup_storage import prune_id_list, prune_timestamped_records
        history = prune_timestamped_records(history, ts_keys=("ts",), retention_days=90, max_items=1000)
    except Exception:
        history = history[-2500:]
    USED_HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    USED_HISTORY_PATH.write_text(json.dumps(history, indent=2), encoding="utf-8")

    used = _load_used_urls()
    used.add(url)
    used_list = sorted(used)
    try:
        from cleanup_storage import prune_id_list
        used_list = prune_id_list(used_list, max_items=1000)
    except Exception:
        used_list = used_list[-1000:]
    USED_MEDIA_PATH.parent.mkdir(parents=True, exist_ok=True)
    USED_MEDIA_PATH.write_text(json.dumps(used_list, indent=2), encoding="utf-8")


def _load_used_urls() -> set[str]:
    if USED_MEDIA_PATH.exists():
        try:
            return set(json.loads(USED_MEDIA_PATH.read_text(encoding="utf-8")))
        except Exception:
            pass
    return set()


def _save_used_url(url: str):
    _record_used_media(url, None)


def _enqueue_image_request(
    item: dict,
    img_id: str,
    rel_path: str,
    ai_prompt: str,
    reason: str,
    search_queries: list[str] | None = None,
    context_queries: list[str] | None = None,
):
    try:
        items = []
        if IMAGE_REQUESTS_PATH.exists():
            loaded = json.loads(IMAGE_REQUESTS_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                items = loaded
        title = item.get("title", "")
        summary = item.get("summary") or ""
        category = item.get("category", "World")
        must_real = requires_real_photo(title, summary, category)
        ai_ok = allows_ai_illustration(title, summary, category)
        items = [e for e in items if isinstance(e, dict) and e.get("img_id") != img_id]
        items.append({
            "img_id": img_id,
            "url": item.get("url", ""),
            "title": title,
            "category": category,
            "summary": summary[:240],
            "requires_real_photo": must_real,
            "allows_ai_illustration": ai_ok,
            "search_queries": list(search_queries or [])[:3],
            "context_queries": list(context_queries or [])[:3],
            "ai_prompt": ai_prompt if ai_ok else "",
            "target_path": rel_path,
            "status": "pending",
            "reason": (reason or "")[:140],
            "requested_at": int(time.time()),
        })
        IMAGE_REQUESTS_PATH.parent.mkdir(parents=True, exist_ok=True)
        IMAGE_REQUESTS_PATH.write_text(json.dumps(items[-100:], indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def _mark_image_request_resolved(img_id: str):
    if not IMAGE_REQUESTS_PATH.exists():
        return
    try:
        items = json.loads(IMAGE_REQUESTS_PATH.read_text(encoding="utf-8"))
        if not isinstance(items, list):
            return
        changed = False
        for e in items:
            if isinstance(e, dict) and e.get("img_id") == img_id and e.get("status") == "pending":
                e["status"] = "resolved"
                e["resolved_at"] = int(time.time())
                changed = True
        if changed:
            IMAGE_REQUESTS_PATH.write_text(json.dumps(items[-100:], indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def is_political_story(title: str, summary: str = "") -> bool:
    blob = f" {title} {summary} ".lower()
    return any(k in blob for k in POLITICIAN_TERMS)


_REAL_PHOTO_REQUIRED_RE = re.compile(
    r"\b(?:"
    r"flood\w*|flash\s+flood\w*|floodwater\w*|storm\w*|hurricane\w*|tornado\w*|cyclone\w*|typhoon\w*|"
    r"blizzard\w*|wildfire\w*|earthquake\w*|tsunami\w*|landslide\w*|mudslide\w*|avalanche\w*|"
    r"drought\w*|heat\s*wave\w*|hailstorm\w*|snowstorm\w*|ice\s+storm\w*|monsoon\w*|volcan\w*|eruption\w*|"
    r"severe\s+weather|extreme\s+weather|weather\s+(?:alert|warning|watch)|"
    r"rescu\w*|evacuat\w*|crash\w*|derail\w*|collision\w*|pileup\w*|shipwreck\w*|capsiz\w*|"
    r"firefighter\w*|house\s+fire|building\s+collapse|bridge\s+collapse|search\s+and\s+rescue|"
    r"emergency\s+(?:crew|crews|responders?)|coast\s+guard|paramedic\w*|"
    r"power\s+outage\w*|blackout\w*|power\s+grid|electrical\s+grid|grid\s+failure|"
    r"water\s+main|highway\s+closure|bridge\s+closure|levee\w*|pipeline\w*|substation\w*|sinkhole\w*|roadway\w*|infrastructure|"
    r"delivery\s+robot\w*|robot\w*\s+deliver\w*|robotaxi\w*|self-driving|sidewalk\w*|street\w*|traffic|transit|subway|bus\s+stop\w*|airport\w*|airline\w*|"
    r"police|arrest\w*|protest\w*|strike\w*"
    r")\b",
    re.IGNORECASE,
)

_ABSTRACT_OR_ENTERTAINMENT_RE = re.compile(
    r"\b(?:"
    r"economy|economic|inflation|recession|tariff\w*|interest\s+rate\w*|federal\s+reserve|wall\s+street|"
    r"stock\s+market|gdp|policy|policies|regulation\w*|antitrust|ai\s+(?:law|bill|act|rule|rules)|"
    r"legislation|insurance|mortgage\w*|banking|finance|financial|crypto\w*|bitcoin|tax(?:es)?|budget|"
    r"startup\w*|valuation|software|algorithm\w*|cybersecurity|privacy|copyright|lawsuit\w*|"
    r"actor|actress|star|singer|movie|film|trailer|series|celebrity|musician|album|box\s+office|tv\s+show"
    r")\b",
    re.IGNORECASE,
)


def requires_real_photo(title: str, summary: str = "", category: str = "") -> bool:
    """Strictly True for politics, Earth/Readiness/Sport, and real-world weather, disasters, accidents, rescue, urban streets, and infrastructure."""
    if is_political_story(title, summary):
        return True
    cat_l = (category or "").strip().lower()
    if cat_l in ("earth", "readiness", "sport", "sports", "weather"):
        return True
    blob = f"{title} {summary}"
    return bool(_REAL_PHOTO_REQUIRED_RE.search(blob))


def allows_ai_illustration(title: str, summary: str = "", category: str = "") -> bool:
    """Allow AI editorial art ONLY for abstract/policy/finance/tech or entertainment topics, never real-world disasters/weather."""
    if requires_real_photo(title, summary, category):
        return False
    cat_l = (category or "").strip().lower()
    if cat_l in ("business", "economy", "finance", "innovation", "tech", "technology", "culture", "entertainment", "arts"):
        return True
    return bool(_ABSTRACT_OR_ENTERTAINMENT_RE.search(f"{title} {summary}"))


def _build_fallback_context_queries(title: str, summary: str, category: str) -> list[str]:
    blob = f" {title} {summary} ".lower()
    if any(k in blob for k in ("flood", "floodwater", "flash flood")):
        return ["flash flood roadway", "flood water street", "heavy rain storm road"]
    if any(k in blob for k in ("hurricane", "tornado", "storm", "blizzard", "snowstorm", "ice storm", "weather")):
        return ["severe storm clouds", "heavy rain street", "winter storm road"]
    if any(k in blob for k in ("wildfire", "firefighter", "house fire")):
        return ["wildfire smoke forest", "firefighter emergency truck"]
    if any(k in blob for k in ("rescue", "crash", "accident", "derail", "collision")):
        return ["emergency rescue vehicle", "ambulance fire truck"]
    if any(k in blob for k in ("power outage", "blackout", "power grid", "electrical grid", "substation")):
        return ["electrical power lines", "power substation utility"]
    if any(k in blob for k in ("delivery robot", "delivering food", "sidewalk", "los angeles")):
        return ["los angeles street", "urban city sidewalk", "downtown los angeles"]
    if any(k in blob for k in ("chicago med", "chicago")):
        return ["chicago skyline river", "chicago downtown buildings", "modern hospital exterior"]
    if any(k in blob for k in ("shortage", "supermarket", "grocery", "uncrustables", "retail")):
        return ["supermarket freezer aisle", "grocery store shelves", "retail food aisle"]
    if any(k in blob for k in ("trailer", "movie", "film", "spider-verse", "cinema", "box office")):
        return ["movie theater cinema", "cinema screen seats", "new york skyline night"]
    if any(k in blob for k in ("airport", "flight", "plane", "airline")):
        return ["commercial airport terminal", "airplane runway tarmac"]
    if any(k in blob for k in ("ai ", "app builder", "coding", "chip", "tech", "startup", "cyber", "software")):
        return ["software coding laptop", "data center servers", "modern tech office"]
    if any(k in blob for k in ("economy", "finance", "insurance", "market", "bank", "fed ")):
        return ["financial district skyline", "modern office building"]
    cat_map = {
        "earth": ["nature landscape weather", "coastal ocean storm"],
        "business": ["modern business office", "retail store interior"],
        "us & canada": ["american city street", "highway traffic bridge"],
        "innovation": ["modern technology lab", "server room computers"],
        "culture": ["cinema theater stage", "television studio camera"],
    }
    return cat_map.get((category or "").strip().lower(), ["city skyline architecture", "urban street scene"])


def _extract_json_obj(raw_txt: str) -> dict | None:
    txt = (raw_txt or "").strip()
    if txt.startswith("```"):
        txt = re.sub(r"^```(?:json)?\s*", "", txt)
        txt = re.sub(r"\s*```$", "", txt)
    try:
        obj = json.loads(txt)
        return obj if isinstance(obj, dict) else None
    except Exception:
        m = re.search(r"\{[\s\S]*\}", txt)
        if m:
            try:
                obj = json.loads(m.group(0))
                return obj if isinstance(obj, dict) else None
            except Exception:
                return None
    return None


def _gemini_json_call(system_prompt: str, parts: list[dict], max_tokens: int = 1536, temperature: float = 0.15) -> dict | None:
    if not GEMINI_KEYS:
        return None
    now = time.time()
    for model_name in GEMINI_MODELS:
        if now < _MODEL_COOLDOWN.get(model_name, 0.0):
            continue
        gen_cfg: dict = {
            "temperature": temperature,
            "responseMimeType": "application/json",
            "maxOutputTokens": max_tokens,
        }

        payload = json.dumps({
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": gen_cfg,
        }).encode("utf-8")

        max_attempts = max(1, len(GEMINI_KEYS))
        attempts = 0
        rate_limited = True
        while attempts < max_attempts:
            idx = KEY_IDX[0] % len(GEMINI_KEYS)
            key = GEMINI_KEYS[idx]
            KEY_IDX[0] = (idx + 1) % len(GEMINI_KEYS)
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={key}"
            req = urllib.request.Request(
                url,
                data=payload,
                method="POST",
                headers={"Content-Type": "application/json", "User-Agent": UA},
            )
            try:
                with urllib.request.urlopen(req, timeout=25) as r:
                    data = json.loads(r.read().decode("utf-8"))
                txt = data["candidates"][0]["content"]["parts"][0]["text"]
                parsed = _extract_json_obj(txt)
                if parsed is not None:
                    return parsed
                rate_limited = False
                attempts += 1
            except urllib.error.HTTPError as e:
                if e.code in (400, 404):
                    rate_limited = False
                    break  # Model retired or rejects schema -> try next model
                if e.code in (429, 403, 500, 503):
                    attempts += 1
                    time.sleep(0.35)
                    continue
                rate_limited = False
                attempts += 1
            except Exception:
                rate_limited = False
                attempts += 1
        if rate_limited:
            _MODEL_COOLDOWN[model_name] = time.time() + 60.0
    return None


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


def _make_thumb_b64(raw: bytes, max_w: int = 768) -> str | None:
    try:
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        if im.width < 260 or im.height < 160:
            return None
        if im.width > max_w:
            scale = max_w / im.width
            im = im.resize((max_w, max(1, int(im.height * scale))), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=72)
        return base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return None


COMMONS_UA = "MWNWireEditorialBot/1.0 (https://mwnwire.live)"


def _clean_html_text(val: str) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", val or ""))
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt.strip(" ,;:-|/")


def _is_commercial_derivative_license(lic: str) -> bool:
    low = (lic or "").strip().lower()
    if not low:
        return False
    if re.search(
        r"(?:\bnc\b|non-?commercial|\bnd\b|no-?derivs|by-nc|by-nd|cc-by-nc|cc-by-nd|fair\s*use|copyrighted|all\s*rights\s*reserved|restricted)",
        low,
    ):
        return False
    return low == "pd" or any(ok in low for ok in ("public domain", "cc0", "pdm", "pd-", "pd ", "cc by", "cc-by"))


def _resolve_license_url(lic_short: str, meta: dict | None = None) -> str:
    raw_url = _clean_html_text(((meta or {}).get("LicenseUrl") or {}).get("value") or "")
    if raw_url.startswith(("http://", "https://")):
        return raw_url.replace("http://", "https://", 1)
    low = (lic_short or "").strip().lower()
    if "cc0" in low:
        return "https://creativecommons.org/publicdomain/zero/1.0/"
    if any(k in low for k in ("public domain", "pdm", "pd-", "pd ")) or low == "pd":
        return "https://creativecommons.org/publicdomain/mark/1.0/"
    ver_m = re.search(r"\b(4\.0|3\.0|2\.5|2\.0)\b", low)
    ver = ver_m.group(1) if ver_m else "4.0"
    if "by-sa" in low:
        return f"https://creativecommons.org/licenses/by-sa/{ver}/"
    if "cc by" in low or "cc-by" in low:
        return f"https://creativecommons.org/licenses/by/{ver}/"
    return ""


def _extract_wikimedia_tasl(meta: dict, page_title: str = "", fallback_desc_url: str = "") -> dict:
    lic_clean = _clean_html_text((meta.get("LicenseShortName") or {}).get("value") or "")
    artist_raw = _clean_html_text((meta.get("Artist") or {}).get("value") or "")
    artist = ""
    if artist_raw:
        seg = re.split(r"[\r\n|]+", artist_raw)[0].strip()
        seg = re.sub(r"^(?:User:|Original uploader was\s+)", "", seg, flags=re.IGNORECASE)
        seg = re.sub(r"\s*\((?:talk|Own work)\)\s*", " ", seg, flags=re.IGNORECASE)
        seg = re.sub(r"\s+", " ", seg).strip(" ,;:-|/")
        if seg and seg.lower() not in ("unknown", "anonymous", "none", "n/a", "see below", "various", "not provided"):
            artist = seg[:42].rstrip()

    low_lic = lic_clean.lower()
    allowed = _is_commercial_derivative_license(lic_clean)
    is_pd = (not lic_clean) or any(k in low_lic for k in ("public domain", "cc0", "pd-", "pd ")) or low_lic == "pd"
    license_name = "Public Domain" if is_pd else lic_clean
    if is_pd:
        credit = (f"Photo: {artist} / Wikimedia Commons (Public Domain)" if artist else "Photo: Wikimedia Commons (Public Domain)")[:100]
    else:
        credit = (f"Photo: {artist} / Wikimedia Commons ({lic_clean})" if artist else f"Photo: Wikimedia Commons ({lic_clean})")[:100]

    source_url = (fallback_desc_url or "").strip()
    if not source_url and page_title:
        norm_title = page_title.replace(" ", "_")
        if not norm_title.startswith("File:"):
            norm_title = f"File:{norm_title}"
        source_url = f"https://commons.wikimedia.org/wiki/{urllib.parse.quote(norm_title, safe=':/()')}"
    return {
        "allowed": allowed,
        "credit": credit,
        "source_url": source_url,
        "license_name": license_name,
        "license_url": _resolve_license_url(lic_clean, meta) if allowed else "",
    }


def _format_wikimedia_credit(meta: dict) -> str:
    return _extract_wikimedia_tasl(meta)["credit"]


def _lookup_commons_file_meta(image_url: str) -> dict | None:
    try:
        path = urllib.parse.urlparse(image_url).path
        parts = [p for p in path.split("/") if p]
        fname = ""
        if "thumb" in parts:
            idx = parts.index("thumb")
            if idx + 3 < len(parts):
                fname = parts[idx + 3]
        elif parts:
            fname = parts[-1]
        fname = urllib.parse.unquote(fname).strip()
        if not fname:
            return None
        api = (
            "https://commons.wikimedia.org/w/api.php?action=query&format=json"
            "&prop=imageinfo&iiprop=url|extmetadata&titles="
            + urllib.parse.quote(f"File:{fname}")
        )
        req = urllib.request.Request(api, headers={"User-Agent": COMMONS_UA})
        with urllib.request.urlopen(req, timeout=5) as r:
            data = json.loads(r.read().decode("utf-8"))
        for pg in (data.get("query", {}).get("pages", {}) or {}).values():
            ii = (pg.get("imageinfo") or [{}])[0]
            meta = ii.get("extmetadata") or {}
            if meta:
                tasl = _extract_wikimedia_tasl(meta, f"File:{fname}", ii.get("descriptionurl") or "")
                if tasl.get("allowed"):
                    return tasl
                return None
    except Exception:
        pass
    return None


def _lookup_commons_file_credit(image_url: str) -> str:
    tasl = _lookup_commons_file_meta(image_url)
    return tasl["credit"] if tasl else "Photo: Wikimedia Commons (CC BY-SA)"


def _is_acceptable_editorial_photo(raw: bytes, allow_portrait: bool = False, allow_monochrome: bool = False) -> bool:
    try:
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        if im.width < 260 or im.height < 160:
            return False
        if not allow_portrait and im.height > im.width * 1.1:
            return False
        stat = ImageStat.Stat(im.convert("L"))
        mean_l = stat.mean[0]
        std_l = stat.stddev[0]
        if mean_l < 42.0 or mean_l > 238.0 or std_l < 18.0:
            return False
        if not allow_monochrome:
            sat_mean = ImageStat.Stat(im.convert("HSV")).mean[1]
            if sat_mean < 10.0:
                return False
        return True
    except Exception:
        return False


def _compute_portrait_crop_y0(im: Image.Image, new_h: int, is_portrait_bias: bool = False) -> int:
    iw, ih = im.size
    if ih <= new_h:
        return 0
    is_portrait = is_portrait_bias or (iw / max(ih, 1) < 0.95)
    if not is_portrait:
        return max(0, min(ih - new_h, int(ih * 0.44 - new_h * 0.5)))

    try:
        sw = 120
        sh = max(1, int(ih * sw / iw))
        small = im.resize((sw, sh), Image.BILINEAR).convert("YCbCr")
        px = small.load()
        x0, x1 = int(sw * 0.20), int(sw * 0.80)
        band_w = max(1, x1 - x0)
        max_scan_y = int(sh * 0.80)
        row_hits = []
        thresh = max(3, int(band_w * 0.12))
        for y in range(max_scan_y):
            cnt = 0
            for x in range(x0, x1):
                yy, cb, cr = px[x, y]
                if yy >= 60 and 77 <= cb <= 127 and 133 <= cr <= 173:
                    cnt += 1
            if cnt >= thresh:
                row_hits.append(y)

        if row_hits:
            clusters = []
            cur_start = cur_end = row_hits[0]
            for r in row_hits[1:]:
                if r - cur_end <= 3:
                    cur_end = r
                else:
                    clusters.append((cur_start, cur_end))
                    cur_start = cur_end = r
            clusters.append((cur_start, cur_end))

            upper_clusters = [c for c in clusters if c[0] <= int(sh * 0.60)]
            if upper_clusters:
                r_top, r_bot = max(upper_clusters, key=lambda c: c[1] - c[0])
                face_top = r_top * ih / sh
                face_bot = (r_bot + 1) * ih / sh
                face_h = face_bot - face_top
                if 0.08 * ih <= face_h <= 0.65 * ih and face_top <= 0.55 * ih:
                    head_pad = max(new_h * 0.28, face_h * 0.45)
                    chin_pad = max(new_h * 0.14, face_h * 0.20)
                    if face_h + head_pad + chin_pad <= new_h:
                        y0 = face_top - head_pad
                        if y0 + new_h < face_bot + chin_pad:
                            y0 = (face_bot + chin_pad) - new_h
                    else:
                        return -1
                    return max(0, min(ih - new_h, int(round(y0))))
    except Exception:
        pass

    return max(0, min(ih - new_h, int(ih * 0.35 - new_h * 0.5)))


def _is_solid_border_color(rgb: tuple[int, int, int]) -> bool:
    r, g, b = rgb
    mn, mx = min(r, g, b), max(r, g, b)
    # Cream / white / off-white / paper
    if mn >= 195 and (mx - mn) <= 45:
        return True
    # Black / near-black
    if mx <= 38 and (mx - mn) <= 25:
        return True
    return False


def _colors_close(c1: tuple[int, int, int], c2: tuple[int, int, int], tol: int = 35) -> bool:
    return max(abs(a - b) for a, b in zip(c1, c2)) <= tol


def _scan_edge_trim(
    px, iw: int, ih: int, edge: str, max_trim: int, tol: int = 24, match_ratio: float = 0.92
) -> tuple[int, tuple[int, int, int] | None]:
    samples = 64
    if edge in ("top", "bottom"):
        coords = [min(iw - 1, (i * iw) // samples) for i in range(samples)]
        y0 = 0 if edge == "top" else ih - 1
        line = [px[x, y0] for x in coords]
    else:
        coords = [min(ih - 1, (i * ih) // samples) for i in range(samples)]
        x0 = 0 if edge == "left" else iw - 1
        line = [px[x0, y] for y in coords]

    rs = sorted(c[0] for c in line)
    gs = sorted(c[1] for c in line)
    bs = sorted(c[2] for c in line)
    mid = len(line) // 2
    med = (rs[mid], gs[mid], bs[mid])
    if not _is_solid_border_color(med):
        return 0, None

    mr, mg, mb = med
    trim = 0
    for offset in range(max_trim):
        if edge == "top":
            pts = (px[x, offset] for x in coords)
        elif edge == "bottom":
            pts = (px[x, ih - 1 - offset] for x in coords)
        elif edge == "left":
            pts = (px[offset, y] for y in coords)
        else:
            pts = (px[iw - 1 - offset, y] for y in coords)
        matches = sum(1 for r, g, b in pts if max(abs(r - mr), abs(g - mg), abs(b - mb)) <= tol)
        if matches / len(coords) >= match_ratio:
            trim = offset + 1
        else:
            break
    return trim, med


def _trim_solid_borders(im: Image.Image) -> Image.Image:
    iw, ih = im.size
    if iw < 380 or ih < 220:
        return im
    px = im.load()
    max_x = int(iw * 0.20)
    max_y = int(ih * 0.20)

    top, c_top = _scan_edge_trim(px, iw, ih, "top", max_y)
    bottom, c_bot = _scan_edge_trim(px, iw, ih, "bottom", max_y)
    left, c_left = _scan_edge_trim(px, iw, ih, "left", max_x)
    right, c_right = _scan_edge_trim(px, iw, ih, "right", max_x)

    ct = cb = cl = cr = 0
    if (
        top >= 2
        and bottom >= 2
        and left >= 2
        and right >= 2
        and c_top
        and c_bot
        and c_left
        and c_right
        and _colors_close(c_top, c_bot)
        and _colors_close(c_top, c_left)
        and _colors_close(c_top, c_right)
    ):
        shave = 2
        ct, cb, cl, cr = top + shave, bottom + shave, left + shave, right + shave
    else:
        if top >= 4 and bottom >= 4 and c_top and c_bot and _colors_close(c_top, c_bot):
            ct, cb = top + 2, bottom + 2
        if left >= 4 and right >= 4 and c_left and c_right and _colors_close(c_left, c_right):
            cl, cr = left + 2, right + 2

    if ct == cb == cl == cr == 0:
        return im

    new_w = iw - cl - cr
    new_h = ih - ct - cb
    if new_w < max(380, int(iw * 0.60)) or new_h < max(220, int(ih * 0.60)):
        return im
    return im.crop((cl, ct, iw - cr, ih - cb))


def _frame_portrait_on_blur(im: Image.Image) -> Image.Image:
    iw, ih = im.size
    bg = im.resize((TARGET_W, TARGET_H), Image.BILINEAR)
    bg = bg.filter(ImageFilter.GaussianBlur(radius=28))
    bg = ImageEnhance.Brightness(bg).enhance(0.45)
    scale = min((TARGET_H * 0.94) / max(ih, 1), (TARGET_W * 0.72) / max(iw, 1))
    pw = max(1, int(round(iw * scale)))
    ph = max(1, int(round(ih * scale)))
    fg = im.resize((pw, ph), Image.LANCZOS)
    x0 = (TARGET_W - pw) // 2
    y0 = max(0, (TARGET_H - ph) // 2)
    bg.paste(fg, (x0, y0))
    return bg


def _process_and_save(raw: bytes, out_path: Path, is_portrait_bias: bool = False, apply_grade: bool = True) -> bool:
    try:
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        im = _trim_solid_borders(im)
        iw, ih = im.size
        if iw < 380 or ih < 220:
            return False
        target_ratio = TARGET_W / TARGET_H
        cur_ratio = iw / ih
        if cur_ratio > target_ratio:
            new_w = int(ih * target_ratio)
            x0 = (iw - new_w) // 2
            im = im.crop((x0, 0, x0 + new_w, ih))
            im = im.resize((TARGET_W, TARGET_H), Image.LANCZOS)
        else:
            new_h = int(iw / target_ratio)
            y0 = _compute_portrait_crop_y0(im, new_h, is_portrait_bias)
            if (is_portrait_bias or cur_ratio < 1.15) and (cur_ratio < 1.05 or y0 < 0):
                im = _frame_portrait_on_blur(im)
            else:
                y0 = max(0, min(ih - new_h, y0))
                im = im.crop((0, y0, iw, y0 + new_h))
                im = im.resize((TARGET_W, TARGET_H), Image.LANCZOS)
        if apply_grade:
            mean_l = ImageStat.Stat(im.convert("L")).mean[0]
            im = ImageOps.autocontrast(im, cutoff=0.5)
            if mean_l < 95.0:
                lift = min(1.22, 1.0 + (95.0 - mean_l) / 220.0)
                im = ImageEnhance.Brightness(im).enhance(lift)
            im = ImageEnhance.Contrast(im).enhance(1.06)
            im = ImageEnhance.Color(im).enhance(1.05)
            im = ImageEnhance.Sharpness(im).enhance(1.08)

        out_path.parent.mkdir(parents=True, exist_ok=True)
        if out_path.suffix.lower() == ".webp":
            for q in (80, 74, 68, 60, 52, 44):
                buf = io.BytesIO()
                im.save(buf, format="WEBP", quality=q, method=6)
                data = buf.getvalue()
                if len(data) <= MAX_BYTES or q == 44:
                    out_path.write_bytes(data)
                    return True
        else:
            for q in (84, 78, 72, 66, 58, 52, 46, 40, 34):
                buf = io.BytesIO()
                save_kw = {"format": "JPEG", "quality": q, "optimize": True, "progressive": True}
                if q <= 66:
                    save_kw["subsampling"] = "4:2:0"
                im.save(buf, **save_kw)
                data = buf.getvalue()
                if len(data) <= MAX_BYTES or q == 34:
                    out_path.write_bytes(data)
                    return True
    except Exception:
        return False
    return False


# =====================================================================
# STEP 1: Gemini Context Router
# =====================================================================
def step1_plan_media(title: str, summary: str, category: str) -> dict:
    political = is_political_story(title, summary)
    must_real = requires_real_photo(title, summary, category)
    fb_context = _build_fallback_context_queries(title, summary, category)
    sys_prompt = (
        "You are the Photo Director at an elite American digital newsroom (The Economist / Wall Street Journal).\n"
        "Analyze the article title, summary, and category, then choose the best DMCA-free 3-tier visual strategy.\n"
        "STRICT ROUTING RULES:\n"
        "1. TIER 1 (Wikimedia Commons / Wikipedia):\n"
        "   - If the story focuses on a specific well-known real person (politician, CEO, athlete, actor, public figure) -> "
        "route = 'wikipedia_person' and set exact full Wikipedia name in 'person_name' (e.g., 'Chuck Schumer', 'Donald Trump', 'Jensen Huang', 'Rory McIlroy').\n"
        "   - If the story focuses on a specific named landmark, place, or concrete institution/agency (e.g., White House, Pentagon, US Capitol, NASA, UN, Supreme Court, specific named city/venue) -> "
        "route = 'wikimedia_entity'.\n"
        "2. REAL-WORLD NEWS GUARD: Weather, storms, floods, disasters, accidents, rescues, and physical infrastructure MUST use real photos ('stock_photo' or 'wikimedia_entity'), NEVER AI illustration.\n"
        "3. TIER 2 (Pixabay / Unsplash / Openverse / Wikimedia): For all other topics (tech, startups, AI, cybersecurity, business, economy, finance, jobs, healthcare, weather, energy, infrastructure, consumer tech, culture, sport) -> route = 'stock_photo'.\n"
        "4. POLITICIAN GUARD: NEVER choose AI illustration for real politicians or elections — use 'wikipedia_person' or 'wikimedia_entity' (or 'stock_photo' with White House / US Capitol).\n"
        "5. 'search_queries' (Round 1 - specific): 2-3 concrete English photography search phrases (2-4 words each) for the specific event/location/subject.\n"
        "6. 'context_queries' (Round 2 - broader visual context): 2-3 short (2-3 word) concrete visual-context noun phrases if Round 1 fails Vision QC or returns 0 results "
        "(e.g., Arizona flood -> 'flash flood roadway', 'flood water street'; Uncrustables shortage -> 'supermarket freezer aisle', 'grocery store shelves'). "
        "NEVER use abstract buzzwords, brand names, or full headlines.\n"
        "7. 'ai_prompt': Fallback conceptual editorial illustration prompt for Antigravity pending fulfillment ONLY for abstract/entertainment topics when real photo search fails — "
        "in the style of The Economist and Bloomberg, full-bleed edge-to-edge composition filling the entire 16:9 canvas, strictly NO borders, NO frames, NO margins, NO paper edges, NO text, NO words, NO letters, NO logos, NO watermarks.\n"
        "Return ONLY valid JSON:\n"
        '{"route": "wikipedia_person"|"wikimedia_entity"|"stock_photo", "person_name": string|null, '
        '"search_queries": ["query 1", "query 2", "query 3"], "context_queries": ["context 1", "context 2"], "ai_prompt": "..."}'
    )
    user_txt = f"Title: {title}\nCategory: {category}\nSummary: {(summary or '')[:300]}"
    plan = _gemini_json_call(sys_prompt, [{"text": user_txt}], max_tokens=1024, temperature=0.1)
    if plan and plan.get("route") in ("wikipedia_person", "wikimedia_entity", "stock_photo", "ai_illustration"):
        if (political or must_real) and plan["route"] == "ai_illustration":
            plan["route"] = "wikipedia_person" if plan.get("person_name") else ("wikimedia_entity" if political else "stock_photo")
        raw_ctx = [q.strip() for q in (plan.get("context_queries") or []) if isinstance(q, str) and q.strip()]
        merged_ctx: list[str] = []
        seen_ctx: set[str] = set()
        for q in raw_ctx + fb_context:
            ql = q.lower()
            if ql not in seen_ctx:
                seen_ctx.add(ql)
                merged_ctx.append(q)
        plan["context_queries"] = merged_ctx[:3]
        return plan

    clean_topic = re.sub(r"[^A-Za-z0-9\s,'-]", " ", title or "").strip()[:100]
    return {
        "route": "stock_photo",
        "person_name": None,
        "search_queries": [clean_topic[:35], f"{category} photography"],
        "context_queries": fb_context[:3],
        "ai_prompt": (
            "Modern editorial journalism illustration in the style of The Economist and Bloomberg, "
            f"clean conceptual visual metaphor for {clean_topic}, sophisticated color palette, "
            "full-bleed edge-to-edge composition filling the entire 16:9 canvas, "
            "strictly NO borders, NO frames, NO margins, NO paper edges, "
            "dramatic lighting, high contrast, NO text, NO words, NO letters, NO watermarks, NO logos"
        ),
    }


# =====================================================================
# STEP 2: Candidate Fetching (Wikipedia / Pexels / Wikimedia) + Vision Review
# =====================================================================
def _fetch_wikipedia_candidates(query: str, used: set[str], limit: int = 2, is_person: bool = True) -> list[dict]:
    out = []
    if not query:
        return out
    try:
        api = (
            "https://en.wikipedia.org/w/api.php?action=query&format=json"
            "&generator=search&gsrlimit=5&prop=pageimages&pithumbsize=1200&pilicense=free&gsrsearch="
            + urllib.parse.quote(query)
        )
        data = json.loads(urllib.request.urlopen(urllib.request.Request(api, headers={"User-Agent": COMMONS_UA}), timeout=6).read().decode("utf-8"))
        pages = sorted(data.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
        for pg in pages:
            src = pg.get("thumbnail", {}).get("source", "")
            low = src.lower()
            if not src or src in used or low.endswith((".svg", ".gif")) or any(bt in low for bt in ("logo", "flag_of", "coat_of_arms", "seal_of", "map", "chart", "diagram", "locator")):
                continue
            thumb_url = re.sub(r"/\d+px-", "/512px-", src)
            raw = _download_bytes(thumb_url, timeout=6) or _download_bytes(src, timeout=6)
            if not raw or not _is_acceptable_editorial_photo(raw, allow_portrait=is_person):
                continue
            tasl = _lookup_commons_file_meta(src)
            if not tasl:
                continue
            b64 = _make_thumb_b64(raw)
            if b64:
                out.append({
                    "full_url": src,
                    "thumb_b64": b64,
                    "credit": tasl["credit"],
                    "source_url": tasl["source_url"],
                    "license_name": tasl["license_name"],
                    "license_url": tasl["license_url"],
                    "source_type": "wikipedia",
                    "is_person": is_person,
                })
                if len(out) >= limit:
                    break
    except Exception as exc:
        print(f"  [media_engine] _fetch_wikipedia_candidates error: {exc}", file=sys.stderr)
    return out


def _fetch_pixabay_candidates(query: str, used: set[str], limit: int = 3) -> list[dict]:
    api_key = os.environ.get("PIXABAY_API_KEY", "").strip()
    out = []
    if not api_key or not query:
        return out
    try:
        url = "https://pixabay.com/api/?" + urllib.parse.urlencode({
            "key": api_key,
            "q": query.strip()[:100],
            "image_type": "photo",
            "orientation": "horizontal",
            "safesearch": "true",
            "min_width": 1200,
            "per_page": 10,
        })
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=8) as r:
            data = json.loads(r.read().decode("utf-8"))
        history = _load_used_history()
        for hit in data.get("hits", []):
            if (hit.get("type") or "").strip().lower() != "photo":
                continue
            iw = int(hit.get("imageWidth") or 0)
            ih = int(hit.get("imageHeight") or 0)
            if iw < 1200 or ih < 600 or iw <= ih:
                continue
            hit_id = hit.get("id")
            page_url = (hit.get("pageURL") or "").strip()
            full_u = (hit.get("largeImageURL") or hit.get("webformatURL") or "").strip()
            thumb_u = (hit.get("webformatURL") or hit.get("previewURL") or full_u).strip()
            dedup_key = page_url or (f"pixabay:{hit_id}" if hit_id else full_u)
            if not full_u or full_u in used or (page_url and page_url in used) or (hit_id and f"pixabay:{hit_id}" in used):
                continue
            if _is_duplicate_media(dedup_key, None, history, used):
                continue
            raw = _download_bytes(thumb_u, timeout=6)
            if not raw or not _is_acceptable_editorial_photo(raw, allow_portrait=False):
                continue
            if _is_duplicate_media(dedup_key, raw, history, used):
                continue
            b64 = _make_thumb_b64(raw)
            if b64:
                author = (hit.get("user") or "Pixabay Contributor").strip()
                out.append({
                    "full_url": full_u,
                    "fallback_url": thumb_u,
                    "dedup_key": dedup_key,
                    "thumb_b64": b64,
                    "credit": f"Photo: {author} / Pixabay",
                    "source_url": page_url,
                    "license_name": "Pixabay Content License",
                    "license_url": "https://pixabay.com/service/license-summary/",
                    "source_type": "pixabay",
                    "is_person": False,
                })
                if len(out) >= limit:
                    break
    except Exception as exc:
        print(f"  [media_engine] _fetch_pixabay_candidates error: {type(exc).__name__}", file=sys.stderr)
    return out


def _fetch_commons_candidates(query: str, used: set[str], limit: int = 3, allow_portrait: bool = False) -> list[dict]:
    out = []
    if not query:
        return out
    try:
        api = (
            "https://commons.wikimedia.org/w/api.php?action=query&format=json"
            "&generator=search&gsrnamespace=6&gsrlimit=10&prop=imageinfo"
            "&iiprop=url|mime|size|extmetadata&iiurlwidth=1280&gsrsearch="
            + urllib.parse.quote(query)
        )
        data = json.loads(urllib.request.urlopen(urllib.request.Request(api, headers={"User-Agent": COMMONS_UA}), timeout=6).read().decode("utf-8"))
        pages = sorted(data.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
        if allow_portrait:
            def _is_landscape(pg_obj):
                ii_obj = (pg_obj.get("imageinfo") or [{}])[0]
                pw, ph = int(ii_obj.get("width") or 0), int(ii_obj.get("height") or 0)
                return pw >= ph * 1.15
            landscapes = [p for p in pages if _is_landscape(p)]
            portraits = [p for p in pages if not _is_landscape(p)]
            interleaved = []
            for i in range(max(len(landscapes), len(portraits))):
                if i < len(landscapes):
                    interleaved.append(landscapes[i])
                if i < len(portraits):
                    interleaved.append(portraits[i])
            pages = interleaved
        bad_tokens = (
            "satellite", "earth_from_space", "blue_marble", "map", "flag_of", "logo",
            "icon", "diagram", "chart", "coat_of_arms", "seal_of", "signature", "svg", "locator",
            "screenshot", "graph", "table", "poster", "infographic", "emblem", "stamp",
            "postcard", "newspaper", "frontpage", "djvu", "silhouette", "blason", "wappen", "escudo",
        )
        for pg in pages:
            pg_title = (pg.get("title") or "").lower()
            if any(bt in pg_title for bt in bad_tokens):
                continue
            ii = (pg.get("imageinfo") or [{}])[0]
            mime = (ii.get("mime") or "").lower()
            if mime not in ("image/jpeg", "image/png"):
                continue
            w, h = int(ii.get("width") or 0), int(ii.get("height") or 0)
            if allow_portrait:
                if w < 600 or h < 400:
                    continue
            elif w < 1000 or h < 560 or w < h * 1.2:
                continue
            meta = ii.get("extmetadata") or {}
            tasl = _extract_wikimedia_tasl(meta, pg.get("title") or "", ii.get("descriptionurl") or "")
            if not tasl.get("allowed"):
                continue
            full_u = ii.get("thumburl") or ii.get("url") or ""
            if not full_u or full_u in used:
                continue
            thumb_u = re.sub(r"/\d+px-", "/512px-", full_u)
            raw = _download_bytes(thumb_u, timeout=6) or _download_bytes(full_u, timeout=6)
            if not raw or not _is_acceptable_editorial_photo(raw, allow_portrait=allow_portrait):
                continue
            b64 = _make_thumb_b64(raw)
            if b64:
                out.append({
                    "full_url": full_u,
                    "thumb_b64": b64,
                    "credit": tasl["credit"],
                    "source_url": tasl["source_url"],
                    "license_name": tasl["license_name"],
                    "license_url": tasl["license_url"],
                    "source_type": "wikimedia",
                    "is_person": allow_portrait,
                })
                if len(out) >= limit:
                    break
    except Exception as exc:
        print(f"  [media_engine] _fetch_wikipedia_candidates error: {exc}", file=sys.stderr)
    return out


_OPENVERSE_DOWN = [False]
_POLLINATIONS_FAILS = [0]
UNSPLASH_ACCESS_KEY = os.environ.get("UNSPLASH_ACCESS_KEY", "").strip()
_UNSPLASH_LOCK = threading.Lock()
_UNSPLASH_DOWN = [False]
_UNSPLASH_REQS = [0]
UNSPLASH_MAX_REQS_PER_RUN = 35


def _unsplash_can_request() -> bool:
    if not UNSPLASH_ACCESS_KEY:
        return False
    with _UNSPLASH_LOCK:
        if _UNSPLASH_DOWN[0] or _UNSPLASH_REQS[0] >= UNSPLASH_MAX_REQS_PER_RUN:
            return False
        _UNSPLASH_REQS[0] += 1
        return True


def _unsplash_update_ratelimit(headers) -> None:
    if not headers:
        return
    rem = headers.get("X-Ratelimit-Remaining")
    if rem is not None:
        try:
            if int(rem) <= 5:
                with _UNSPLASH_LOCK:
                    _UNSPLASH_DOWN[0] = True
        except Exception:
            pass


def _trigger_unsplash_download(download_location: str) -> bool:
    dl = (download_location or "").strip()
    if not dl or not UNSPLASH_ACCESS_KEY or not dl.startswith("https://api.unsplash.com/"):
        return False
    try:
        req = urllib.request.Request(
            dl,
            headers={
                "Authorization": f"Client-ID {UNSPLASH_ACCESS_KEY}",
                "Accept-Version": "v1",
                "User-Agent": "mwn-newsroom/1.0 (+https://mwnwire.live)",
            },
        )
        with urllib.request.urlopen(req, timeout=6) as r:
            _unsplash_update_ratelimit(r.headers)
            r.read(256)
        return True
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):
            with _UNSPLASH_LOCK:
                _UNSPLASH_DOWN[0] = True
        print(f"  [media_engine] _trigger_unsplash_download HTTP {e.code}", file=sys.stderr)
    except Exception as exc:
        print(f"  [media_engine] _trigger_unsplash_download error: {type(exc).__name__}", file=sys.stderr)
    return False


def _fetch_unsplash_candidates(query: str, used: set[str], limit: int = 3) -> list[dict]:
    out: list[dict] = []
    if not query or not _unsplash_can_request():
        return out
    try:
        api = "https://api.unsplash.com/search/photos?" + urllib.parse.urlencode({
            "query": query.strip()[:100],
            "orientation": "landscape",
            "per_page": 6,
            "content_filter": "high",
        })
        req = urllib.request.Request(
            api,
            headers={
                "Authorization": f"Client-ID {UNSPLASH_ACCESS_KEY}",
                "Accept-Version": "v1",
                "User-Agent": "mwn-newsroom/1.0 (+https://mwnwire.live)",
            },
        )
        with urllib.request.urlopen(req, timeout=8) as r:
            _unsplash_update_ratelimit(r.headers)
            data = json.loads(r.read().decode("utf-8"))
        bad_tokens = (
            "logo", "icon", "mockup", "wireframe", "vector", "clipart",
            "infographic", "poster", "text overlay", "banner",
        )
        history = _load_used_history()
        for res in data.get("results", []):
            urls = res.get("urls") or {}
            links = res.get("links") or {}
            user = res.get("user") or {}
            raw_u = (urls.get("raw") or "").strip()
            reg_u = (urls.get("regular") or "").strip()
            full_u = f"{raw_u}&w=1400&fit=max&q=85&fm=jpg" if raw_u else reg_u
            thumb_u = (urls.get("small") or reg_u).strip()
            dl_loc = (links.get("download_location") or "").strip()
            html_u = (links.get("html") or full_u).strip()
            dedup_key = html_u or full_u
            if not full_u or not thumb_u or not dl_loc:
                continue
            if full_u in used or dedup_key in used:
                continue
            if _is_duplicate_media(dedup_key, None, history, used) or _is_duplicate_media(full_u, None, history, used):
                continue
            desc = f"{res.get('description') or ''} {res.get('alt_description') or ''}".lower()
            if any(bt in desc for bt in bad_tokens):
                continue
            w = int(res.get("width") or 0)
            h = int(res.get("height") or 0)
            if w and h and (w < 1000 or h < 560 or w <= h):
                continue
            raw = _download_bytes(thumb_u, timeout=6)
            if not raw or not _is_acceptable_editorial_photo(raw, allow_portrait=False):
                continue
            if _is_duplicate_media(dedup_key, raw, history, used):
                continue
            b64 = _make_thumb_b64(raw)
            if b64:
                u_username = urllib.parse.quote((user.get("username") or "unsplash").strip(), safe="")
                u_name = html.escape((user.get("name") or u_username or "Unsplash Photographer").strip())
                cred = (
                    f'Photo by <a href="https://unsplash.com/@{u_username}?utm_source=mwn_news&utm_medium=referral" '
                    f'target="_blank" rel="noopener">{u_name}</a> on '
                    f'<a href="https://unsplash.com/?utm_source=mwn_news&utm_medium=referral" '
                    f'target="_blank" rel="noopener">Unsplash</a>'
                )
                out.append({
                    "full_url": full_u,
                    "fallback_url": reg_u or thumb_u,
                    "dedup_key": dedup_key,
                    "thumb_b64": b64,
                    "credit": cred,
                    "source_url": "",
                    "license_name": "",
                    "license_url": "",
                    "download_location": dl_loc,
                    "source_type": "unsplash",
                    "is_person": False,
                })
                if len(out) >= limit:
                    break
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):
            with _UNSPLASH_LOCK:
                _UNSPLASH_DOWN[0] = True
        print(f"  [media_engine] _fetch_unsplash_candidates HTTP {e.code}", file=sys.stderr)
    except Exception as exc:
        print(f"  [media_engine] _fetch_unsplash_candidates error: {type(exc).__name__}", file=sys.stderr)
    return out


def _fetch_openverse_candidates(query: str, used: set[str], limit: int = 3) -> list[dict]:
    out = []
    if _OPENVERSE_DOWN[0] or not query:
        return out
    try:
        api = "https://api.openverse.org/v1/images/?" + urllib.parse.urlencode({
            "q": query.strip()[:100],
            "license": "cc0,pdm,by,by-sa",
            "aspect_ratio": "wide",
            "page_size": 6,
        })
        req = urllib.request.Request(api, headers={"User-Agent": "mwn-newsroom/1.0 (+https://mwnwire.live)"})
        with urllib.request.urlopen(req, timeout=8) as r:
            data = json.loads(r.read().decode("utf-8"))
        bad_tokens = (
            "logo", "icon", "map", "chart", "diagram", "screenshot", "flag",
            "vector", "clipart", "infographic", "poster", "coat_of_arms",
        )
        history = _load_used_history()
        for res in data.get("results", []):
            title_l = (res.get("title") or "").lower()
            full_u = (res.get("url") or "").strip()
            thumb_u = (res.get("thumbnail") or full_u).strip()
            landing_u = (res.get("foreign_landing_url") or full_u).strip()
            dedup_key = landing_u or full_u
            if not full_u or full_u in used or landing_u in used:
                continue
            if _is_duplicate_media(dedup_key, None, history, used) or _is_duplicate_media(full_u, None, history, used):
                continue
            low_u = full_u.lower()
            if low_u.endswith((".svg", ".gif")) or any(bt in title_l or bt in low_u for bt in bad_tokens):
                continue
            w = int(res.get("width") or 0)
            h = int(res.get("height") or 0)
            if w and h and (w < 800 or h < 420 or w <= h):
                continue
            lic_raw = (res.get("license") or "").strip().lower()
            if lic_raw not in ("cc0", "pdm", "by", "by-sa"):
                continue
            lic_check = lic_raw if lic_raw in ("cc0", "pdm") else f"cc-{lic_raw}"
            if not _is_commercial_derivative_license(lic_check):
                continue
            raw = _download_bytes(thumb_u, timeout=6) or _download_bytes(full_u, timeout=6)
            if not raw or not _is_acceptable_editorial_photo(raw, allow_portrait=False):
                continue
            if _is_duplicate_media(dedup_key, raw, history, used):
                continue
            b64 = _make_thumb_b64(raw)
            if b64:
                lic = lic_raw.upper() or "BY"
                creator = (res.get("creator") or "").strip()
                if not creator:
                    attr_txt = (res.get("attribution") or "").strip()
                    m_cr = re.search(r"by\s+([^.(]+)", attr_txt, re.I)
                    creator = m_cr.group(1).strip() if m_cr else "Openverse Contributor"
                cred = (
                    f"Photo: {creator} / Openverse ({lic})"
                    if lic in ("CC0", "PDM")
                    else f"Photo: {creator} / Openverse (CC {lic})"
                )
                lic_name = "Public Domain" if lic in ("CC0", "PDM") else f"CC {lic}"
                lic_url = (res.get("license_url") or "").strip() or _resolve_license_url(lic_check)
                out.append({
                    "full_url": full_u,
                    "fallback_url": thumb_u,
                    "dedup_key": dedup_key,
                    "thumb_b64": b64,
                    "credit": cred[:90],
                    "source_url": landing_u,
                    "license_name": lic_name,
                    "license_url": lic_url,
                    "source_type": "openverse",
                    "is_person": False,
                })
                if len(out) >= limit:
                    break
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):
            _OPENVERSE_DOWN[0] = True
        print(f"  [media_engine] _fetch_openverse_candidates HTTP {e.code}", file=sys.stderr)
    except Exception as exc:
        print(f"  [media_engine] _fetch_openverse_candidates error: {type(exc).__name__}", file=sys.stderr)
    return out


def step2_vision_select(
    title: str,
    summary: str,
    candidates: list[dict],
    is_landmark_fallback: bool = False,
    is_context_round: bool = False,
) -> tuple[int, str]:
    if not candidates:
        return -1, "No candidates found"
    if not GEMINI_KEYS:
        return -1, "No Gemini key for Vision QC"

    if is_landmark_fallback:
        sys_prompt = (
            "You are a Senior Photo Editor at an American newspaper selecting a U.S. government landmark fallback photo.\n"
            "Pick the cleanest, high-resolution architectural photograph (White House, U.S. Capitol, Supreme Court, Pentagon, Treasury) fitting this U.S. political article.\n"
            "REJECT (-1) only if ALL candidates are maps, diagrams, blurry images, watermarks, or completely unrelated interiors/text.\n"
            'Return ONLY valid JSON: {"selected_index": <int -1..N-1>, "reason": "short 5-12 word reason"}'
        )
    else:
        ctx_rule = (
            "- ROUND 2 CONTEXT FALLBACK MODE: Exact breaking/portrait archival photos were unavailable in Round 1. "
            "ACCEPT a clean, modern, FULL-COLOR, text-free real-world city skyline, street/venue setting, hospital/theater exterior, cinema auditorium, or industry workspace photograph that fits the article's setting "
            "(e.g., modern color Chicago skyline or hospital exterior for a Chicago Med TV star story; Los Angeles street/sidewalk for an LA delivery robot story; movie theater cinema screen/seats or New York skyline for a film trailer story — NEVER an audio mixing board or music drum studio; coding laptop/tech office/servers for an AI startup story). "
            "In Round 2 context mode for a named person story, STRICTLY REJECT any photo showing visible human presenters, actors, or people who could be mistaken for the subject, and STRICTLY REJECT any vintage or black-and-white historical photo.\n"
            if is_context_round
            else ""
        )
        sys_prompt = (
            "You are a strict Senior Photo Editor at an American newspaper (The New York Times / Wall Street Journal).\n"
            "Review the candidate images (indexed 0 to N-1) for the news article below and pick the ONE photo that genuinely fits.\n"
            "ACCEPTED EDITORIAL STANDARD:\n"
            "- For a named person story, ONLY accept an authentic photo of that named person OR their real city/institution/venue/industry setting (never a different person's portrait face).\n"
            "- DEFAMATION & IDENTITY RULE: For any named real person story, ONLY accept a human portrait if you are 100% certain it depicts that exact named individual. If a candidate shows a close-up portrait of some other person, REJECT that candidate.\n"
            + ctx_rule
            + "- For events/policies/science/weather/sports/business/entertainment where an exact breaking photo isn't in free archives, clean modern THEMATIC editorial photos "
            "depicting the real subject, city, venue, or setting (e.g., ocean coast for coastal incident, NFL stadium for NFL spending, power grid/storm for blackout prep, chip cleanroom/servers for AI race, cinema auditorium for film trailer) ARE good fits.\n"
            "STRICT REJECTION RULES — Return selected_index = -1 if ALL candidates have ANY of these defects:\n"
            "- Wrong person's portrait or wrong country completely unrelated to the story.\n"
            "- Unrelated historical archival photos or unrelated tragedies (e.g., 9/11, vintage B&W photos).\n"
            "- Charts, maps, diagrams, PDFs, screenshots, clip-art, or documents.\n"
            "- Heavy text overlays, ANY red-carpet / press-wall / step-and-repeat background with sponsor logos, brand names, festival text, letters, or numbers behind the subject (even if it is the only candidate showing that celebrity), watermarks, or blurry/badly-cropped faces.\n"
            "- Tight headshots, passport/ID photos, or close-ups where cropping to 16:9 would cut off hair, forehead, or chin.\n"
            "- Raw, amateur, dark/underexposed night snapshots, messy everyday phone photos, or clinical/gloved-hand macro close-ups that lack polished U.S. newspaper photojournalism quality.\n"
            'Return ONLY valid JSON: {"selected_index": <int -1..N-1>, "reason": "short 5-12 word reason"}'
        )
    parts: list[dict] = [{"text": f"Article Title: {title}\nSummary: {(summary or '')[:260]}\nCandidates count: {len(candidates)}"}]
    for i, c in enumerate(candidates):
        parts.append({"text": f"Candidate [{i}] ({c['source_type']}):"})
        parts.append({"inlineData": {"mimeType": "image/jpeg", "data": c["thumb_b64"]}})

    res = _gemini_json_call(sys_prompt, parts, max_tokens=1024, temperature=0.1)
    if res is None:
        time.sleep(3.5)
        res = _gemini_json_call(sys_prompt, parts, max_tokens=1024, temperature=0.1)
    if res is not None:
        idx = int(res.get("selected_index", -1))
        reason = str(res.get("reason", "evaluated"))[:90]
        if 0 <= idx < len(candidates):
            return idx, reason
        return -1, reason
    return -1, "Vision API unavailable"


# =====================================================================
# STEP 3: AI Editorial Illustration + Vision QC
# =====================================================================
def _vision_qc_ai_image(title: str, raw: bytes) -> tuple[bool, str]:
    b64 = _make_thumb_b64(raw, max_w=640)
    if not b64:
        return False, "Invalid image bytes"
    if not GEMINI_KEYS:
        return False, "No Vision key for AI QC"
    sys_prompt = (
        "You are a Photo Editor checking an AI-generated conceptual editorial illustration for a U.S. newspaper.\n"
        "REJECT (ok=false) if the image contains garbled/gibberish text, letters, numbers, logos, watermarks, "
        "grotesque/deformed faces/hands, or is completely off-topic for the headline.\n"
        "ACCEPT (ok=true) ONLY if it is a clean, tasteful, text-free conceptual illustration matching the topic.\n"
        'Return ONLY valid JSON: {"ok": true|false, "reason": "short reason"}'
    )
    parts = [
        {"text": f"Article: {title}"},
        {"inlineData": {"mimeType": "image/jpeg", "data": b64}},
    ]
    res = _gemini_json_call(sys_prompt, parts, max_tokens=1024, temperature=0.1)
    if res is None:
        time.sleep(3.5)
        res = _gemini_json_call(sys_prompt, parts, max_tokens=1024, temperature=0.1)
    if res is not None:
        return bool(res.get("ok", False)), str(res.get("reason", "checked"))[:70]
    return False, "QC skipped (Vision busy)"


def _extract_image_bytes(data: dict) -> bytes | None:
    b64_candidates: list[str] = []
    out_img = data.get("output_image")
    if isinstance(out_img, dict) and out_img.get("data"):
        b64_candidates.append(out_img["data"])
    for item in data.get("outputs") or []:
        if isinstance(item, dict) and item.get("type") == "image" and item.get("data"):
            b64_candidates.append(item["data"])
    for step in data.get("steps") or []:
        if isinstance(step, dict):
            for c in step.get("content") or []:
                if isinstance(c, dict) and c.get("type") == "image" and c.get("data"):
                    b64_candidates.append(c["data"])
    for cand in data.get("candidates") or []:
        parts = ((cand.get("content") or {}).get("parts") or []) if isinstance(cand, dict) else []
        for part in parts:
            if not isinstance(part, dict):
                continue
            inl = part.get("inlineData") or part.get("inline_data") or {}
            if isinstance(inl, dict) and inl.get("data"):
                b64_candidates.append(inl["data"])
    for b64 in b64_candidates:
        try:
            raw = base64.b64decode(b64)
            if len(raw) >= 12_000:
                return raw
        except Exception:
            continue
    return None


def _dedup_candidates(cands: list[dict], max_cands: int) -> list[dict]:
    dedup, seen = [], set()
    for c in cands:
        key = c.get("dedup_key") or c["full_url"]
        ckey = _canonical_media_key(c["full_url"])
        if key in seen or (ckey and ckey in seen):
            continue
        seen.add(key)
        if ckey:
            seen.add(ckey)
        dedup.append(c)
        if len(dedup) >= max_cands:
            break
    return dedup


def _gather_tier1_wikimedia_candidates(
    queries: list[str], route: str, person_name: str | None, used: set[str], max_cands: int = 4
) -> list[dict]:
    cands: list[dict] = []
    effective_max = max(max_cands, 6)
    if route == "wikipedia_person" and person_name:
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            f_wiki = pool.submit(_fetch_wikipedia_candidates, person_name, used, 3, True)
            f_comm = pool.submit(_fetch_commons_candidates, person_name, used, 3, True)
            f_open = pool.submit(_fetch_openverse_candidates, person_name, used, 2)
            for fut in (f_wiki, f_comm, f_open):
                try:
                    cands.extend(fut.result())
                except Exception:
                    pass
    elif route == "wikimedia_entity" and queries:
        with concurrent.futures.ThreadPoolExecutor(max_workers=7) as pool:
            tasks = []
            for idx_q, q in enumerate(queries[:2]):
                tasks.append(pool.submit(_fetch_commons_candidates, q, used, 2, False))
                tasks.append(pool.submit(_fetch_wikipedia_candidates, q, used, 2, False))
                tasks.append(pool.submit(_fetch_openverse_candidates, q, used, 2))
                if idx_q == 0:
                    tasks.append(pool.submit(_fetch_unsplash_candidates, q, used, 2))
            for fut in concurrent.futures.as_completed(tasks):
                try:
                    cands.extend(fut.result())
                except Exception:
                    pass
                if len(cands) >= effective_max + 2:
                    break
    return _dedup_candidates(cands, effective_max)


_DVIDS_DOWN = [False]
_NASA_DOWN = [False]


def _fetch_dvids_candidates(query: str, used: set[str], limit: int = 3) -> list[dict]:
    """Fetch high-res landscape Public Domain photos from DVIDS API (requires DVIDS_API_KEY)."""
    out: list[dict] = []
    api_key = (os.environ.get("DVIDS_API_KEY") or "").strip()
    if not api_key or _DVIDS_DOWN[0] or not query:
        return out
    bad_tokens = (
        "logo", "icon", "graphic", "infographic", "poster", "flyer",
        "seal", "badge", "chart", "map", "diagram", "patch",
    )
    req_headers = {"User-Agent": "mwn-newsroom/1.0 (+https://mwnwire.live)"}

    def _search_dvids(q_str: str) -> list[dict]:
        api = "https://api.dvidshub.net/search?" + urllib.parse.urlencode([
            ("api_key", api_key),
            ("q", q_str.strip()[:100]),
            ("type[]", "image"),
            ("max_results", "10"),
        ])
        req = urllib.request.Request(api, headers=req_headers)
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read().decode("utf-8")).get("results") or []

    try:
        results = _search_dvids(query)
        words = query.strip().split()
        if not results and len(words) > 2:
            results = _search_dvids(" ".join(words[:2]))
        if not results:
            return out

        history = _load_used_history()
        checked = 0
        for res in results:
            if checked >= limit + 4:
                break
            if (res.get("aspect_ratio") or "").lower() != "landscape":
                continue
            w = int(res.get("width") or 0)
            h = int(res.get("height") or 0)
            if w < 1000 or h < 550 or w <= h:
                continue
            title_l = (res.get("title") or "").lower()
            landing_u = (res.get("url") or "").strip()
            if any(bt in title_l or bt in landing_u.lower() for bt in bad_tokens):
                continue
            if landing_u and (landing_u in used or _is_duplicate_media(landing_u, None, history, used)):
                continue

            aid = (res.get("id") or "").strip()
            if not aid:
                continue
            checked += 1
            asset_api = "https://api.dvidshub.net/asset?" + urllib.parse.urlencode({
                "api_key": api_key,
                "id": aid,
            })
            with urllib.request.urlopen(urllib.request.Request(asset_api, headers=req_headers), timeout=8) as ar:
                asset_res = json.loads(ar.read().decode("utf-8")).get("results") or {}
            full_u = (asset_res.get("image") or "").strip()
            if not full_u or full_u in used or _is_duplicate_media(full_u, None, history, used):
                continue

            raw = _download_bytes(full_u, timeout=10)
            if not raw or not _is_acceptable_editorial_photo(raw, allow_portrait=False):
                continue
            dedup_key = landing_u or full_u
            if _is_duplicate_media(dedup_key, raw, history, used):
                continue

            b64 = _make_thumb_b64(raw)
            if not b64:
                continue

            author = (res.get("credit") or "").strip()
            unit_name = (res.get("unit_name") or "").strip()
            if author:
                cred = f"Photo: {author} / U.S. DoD / DVIDS"
            elif unit_name:
                cred = f"Photo: {unit_name} / U.S. DoD / DVIDS"
            else:
                cred = "Photo: U.S. DoD / DVIDS"
            if len(cred) > 90:
                cred = f"Photo: {author[:45]} / U.S. DoD / DVIDS" if author else "Photo: U.S. DoD / DVIDS"

            out.append({
                "full_url": full_u,
                "fallback_url": (res.get("thumbnail") or full_u).strip(),
                "dedup_key": dedup_key,
                "thumb_b64": b64,
                "credit": cred[:90],
                "source_url": landing_u or full_u,
                "license_name": "Public Domain (U.S. DoD)",
                "license_url": "https://www.dvidshub.net/about/copyright",
                "source_type": "dvids",
                "is_person": False,
                "width": w,
                "height": h,
            })
            if len(out) >= limit:
                break
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 429):
            _DVIDS_DOWN[0] = True
        print(f"  [media_engine] _fetch_dvids_candidates HTTP {e.code}", file=sys.stderr)
    except Exception as exc:
        print(f"  [media_engine] _fetch_dvids_candidates error: {type(exc).__name__}", file=sys.stderr)
    return out


def _fetch_nasa_candidates(query: str, used: set[str], limit: int = 3) -> list[dict]:
    """Fetch high-res landscape Public Domain photos from NASA Image & Video Library API."""
    out: list[dict] = []
    if _NASA_DOWN[0] or not query:
        return out
    bad_tokens = (
        "logo", "icon", "diagram", "chart", "graph", "infographic",
        "poster", "patch", "emblem", "insignia", "blueprint", "slide",
    )
    try:
        api = "https://images-api.nasa.gov/search?" + urllib.parse.urlencode({
            "q": query.strip()[:100],
            "media_type": "image",
            "year_start": "2015",
            "page_size": "10",
        })
        req = urllib.request.Request(api, headers={"User-Agent": "mwn-newsroom/1.0 (+https://mwnwire.live)"})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode("utf-8"))
        items = (data.get("collection") or {}).get("items") or []
        history = _load_used_history()
        for item in items:
            meta = (item.get("data") or [{}])[0] or {}
            links = item.get("links") or []
            nasa_id = (meta.get("nasa_id") or "").strip()
            title_l = (meta.get("title") or "").lower()
            if any(bt in title_l for bt in bad_tokens):
                continue

            land_links: list[dict] = []
            for lk in links:
                if (lk.get("render") or "").lower() != "image":
                    continue
                href = (lk.get("href") or "").strip()
                if href.startswith("http://"):
                    href = "https://" + href[7:]
                low_h = href.lower()
                if "~thumb." in low_h:
                    continue
                if not low_h.endswith((".jpg", ".jpeg", ".png")):
                    continue
                w = int(lk.get("width") or 0)
                h = int(lk.get("height") or 0)
                if w >= 800 and h >= 450 and w > h:
                    land_links.append({
                        "href": href,
                        "w": w,
                        "h": h,
                        "size": int(lk.get("size") or 0),
                    })
            if not land_links:
                continue

            large = [x for x in land_links if "~large." in x["href"].lower()]
            medium = [x for x in land_links if "~medium." in x["href"].lower()]
            if large:
                best = large[0]
            elif medium:
                best = medium[0]
            else:
                under_limit = [x for x in land_links if x["size"] == 0 or x["size"] <= 8_000_000]
                pool_links = under_limit or land_links
                best = max(pool_links, key=lambda x: x["w"])
            preview = medium[0] if medium else best

            full_u = best["href"]
            preview_u = preview["href"]
            source_url = f"https://images.nasa.gov/details/{nasa_id}" if nasa_id else full_u
            if source_url in used or full_u in used:
                continue
            if _is_duplicate_media(source_url, None, history, used) or _is_duplicate_media(full_u, None, history, used):
                continue

            raw = _download_bytes(preview_u, timeout=10) or _download_bytes(full_u, timeout=10)
            if not raw or not _is_acceptable_editorial_photo(raw, allow_portrait=False):
                continue
            if _is_duplicate_media(source_url, raw, history, used):
                continue

            b64 = _make_thumb_b64(raw)
            if not b64:
                continue

            photographer = (meta.get("photographer") or "").strip()
            center = (meta.get("center") or "").strip()
            if photographer and photographer.lower() != "nasa":
                cred = f"Photo: {photographer} / NASA"
            elif center:
                cred = f"Photo: NASA ({center})"
            else:
                cred = "Photo: NASA"

            out.append({
                "full_url": full_u,
                "fallback_url": preview_u,
                "dedup_key": source_url,
                "thumb_b64": b64,
                "credit": cred[:90],
                "source_url": source_url,
                "license_name": "Public Domain (NASA)",
                "license_url": "https://www.nasa.gov/nasa-brand-center/images-and-media/",
                "source_type": "nasa",
                "is_person": False,
                "width": best["w"],
                "height": best["h"],
            })
            if len(out) >= limit:
                break
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):
            _NASA_DOWN[0] = True
        print(f"  [media_engine] _fetch_nasa_candidates HTTP {e.code}", file=sys.stderr)
    except Exception as exc:
        print(f"  [media_engine] _fetch_nasa_candidates error: {type(exc).__name__}", file=sys.stderr)
    return out


def _gather_4source_real_candidates(
    queries: list[str],
    used: set[str],
    max_cands: int = 10,
    allow_portrait: bool = False,
    category: str = "",
) -> list[dict]:
    if not queries:
        return []
    cat_l = (category or "").strip().lower()
    dvids_priority = cat_l in ("readiness", "us & canada", "world", "earth")
    nasa_priority = cat_l in ("earth", "innovation")

    px_cands: list[dict] = []
    un_cands: list[dict] = []
    ov_cands: list[dict] = []
    wm_cands: list[dict] = []
    dv_cands: list[dict] = []
    na_cands: list[dict] = []

    dv_queries = queries[:2] if dvids_priority else queries[:1]
    dv_lim = 3 if dvids_priority else 2
    na_queries = queries[:2] if nasa_priority else queries[:1]
    na_lim = 3 if nasa_priority else 1

    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        px_futs = [pool.submit(_fetch_pixabay_candidates, q, used, 2) for q in queries[:2]]
        un_futs = [pool.submit(_fetch_unsplash_candidates, q, used, 2) for q in queries[:2]]
        ov_futs = [pool.submit(_fetch_openverse_candidates, q, used, 2) for q in queries[:2]]
        wm_futs = [pool.submit(_fetch_commons_candidates, q, used, 2, allow_portrait) for q in queries[:2]]
        dv_futs = [pool.submit(_fetch_dvids_candidates, q, used, dv_lim) for q in dv_queries]
        na_futs = [pool.submit(_fetch_nasa_candidates, q, used, na_lim) for q in na_queries]
        for futs, bucket in (
            (px_futs, px_cands),
            (un_futs, un_cands),
            (ov_futs, ov_cands),
            (wm_futs, wm_cands),
            (dv_futs, dv_cands),
            (na_futs, na_cands),
        ):
            for fut in futs:
                try:
                    bucket.extend(fut.result())
                except Exception:
                    pass

    if cat_l == "earth":
        order = (na_cands, dv_cands, px_cands, un_cands, ov_cands, wm_cands)
    elif dvids_priority:
        order = (dv_cands, px_cands, un_cands, ov_cands, wm_cands, na_cands)
    elif nasa_priority:
        order = (na_cands, px_cands, un_cands, ov_cands, wm_cands, dv_cands)
    else:
        order = (px_cands, un_cands, ov_cands, wm_cands, dv_cands, na_cands)

    interleaved: list[dict] = []
    max_len = max((len(b) for b in order), default=0)
    for i in range(max_len):
        for bucket in order:
            if i < len(bucket):
                interleaved.append(bucket[i])
    return _dedup_candidates(interleaved, max_cands)


def _gather_tier2_pixabay_candidates(queries: list[str], used: set[str], max_cands: int = 6) -> list[dict]:
    return _gather_4source_real_candidates(queries, used, max_cands=max_cands, allow_portrait=False)


def _try_stock_with_vision(
    title: str,
    summary: str,
    candidates: list[dict],
    out_path: Path,
    is_landmark_fallback: bool = False,
    is_context_round: bool = False,
) -> tuple[str | None, dict, str]:
    if not candidates:
        return None, {}, "REJECTED ALL (No candidates found)"
    remaining = list(candidates)
    last_reason = "REJECTED ALL"
    for _attempt in range(3):
        if not remaining:
            break
        sel_idx, reason = step2_vision_select(
            title,
            summary,
            remaining,
            is_landmark_fallback=is_landmark_fallback,
            is_context_round=is_context_round,
        )
        last_reason = reason
        if sel_idx < 0:
            break
        win = remaining[sel_idx]
        raw_hi = _download_bytes(win["full_url"], timeout=12)
        if (not raw_hi or len(raw_hi) < 12_000) and win.get("fallback_url"):
            raw_hi = _download_bytes(win["fallback_url"], timeout=12)
        history = _load_used_history()
        used = _load_used_urls()
        dedup_url = (win.get("dedup_key") or win["full_url"]).strip()
        if raw_hi and (_is_duplicate_media(dedup_url, raw_hi, history, used, exclude_id=out_path.stem) or _is_duplicate_media(win["full_url"], raw_hi, history, used, exclude_id=out_path.stem)):
            remaining.pop(sel_idx)
            last_reason = f"skipped duplicate [{sel_idx}]"
            continue
        if raw_hi and _process_and_save(raw_hi, out_path, is_portrait_bias=win["is_person"]):
            if win.get("source_type") == "unsplash" and win.get("download_location"):
                _trigger_unsplash_download(win["download_location"])
            out_bytes = out_path.read_bytes() if out_path.exists() else None
            _record_used_media(dedup_url, raw_hi, out_path.stem, out_raw=out_bytes)
            if win["full_url"] != dedup_url:
                _save_used_url(win["full_url"])
            credit_meta = {
                "image_source_url": (win.get("source_url") or "").strip(),
                "image_license_name": (win.get("license_name") or "").strip(),
                "image_license_url": (win.get("license_url") or "").strip(),
            }
            return win["credit"], credit_meta, f"PASS [{sel_idx}] ({reason})"
        remaining.pop(sel_idx)
        last_reason = f"Download/process fail [{sel_idx}]"
    return None, {}, f"REJECTED ALL ({last_reason})"


def search_real_photo_2_rounds(
    title: str,
    summary: str,
    category: str,
    out_path: Path,
    plan: dict | None = None,
    used: set[str] | None = None,
) -> tuple[str | None, dict, str, dict]:
    """
    2-round real-photo search across Pixabay, Unsplash, Openverse (cc0,pdm,by,by-sa), and Wikimedia Commons:
      - Round 1: Specific event/location/person queries
      - Round 2: Broader 2-3 word visual-context noun queries (if Round 1 fails Vision QC or returns 0)
    Returns (credit_or_none, credit_meta, vision_note, plan).
    """
    if used is None:
        used = _load_used_urls()
    if plan is None:
        plan = step1_plan_media(title, summary, category)

    route = plan.get("route", "stock_photo")
    person_name = plan.get("person_name")
    queries = [q for q in (plan.get("search_queries") or []) if isinstance(q, str) and q.strip()][:3]
    context_queries = [q for q in (plan.get("context_queries") or []) if isinstance(q, str) and q.strip()][:3]
    if not context_queries:
        context_queries = _build_fallback_context_queries(title, summary, category)

    political = is_political_story(title, summary)
    us_blob = f" {title} {summary} {category} ".lower()
    us_political = political and any(
        k in us_blob for k in (
            "u.s.", "us ", "united states", "america", "american", "trump", "biden",
            "congress", "senate", "white house", "washington", "pentagon", "supreme court",
            "federal", "usaid", "ice ", "capitol",
        )
    )

    vision_note = ""
    credit = None
    credit_meta: dict = {}

    # ROUND 1: Specific queries (Tier 1 person/entity -> 4-source real photo pool)
    if route in ("wikipedia_person", "wikimedia_entity"):
        t1_cands = _gather_tier1_wikimedia_candidates(queries, route, person_name, used, max_cands=6)
        if t1_cands:
            credit, credit_meta, vision_note = _try_stock_with_vision(title, summary, t1_cands, out_path)
            vision_note = f"Round1-Tier1 {vision_note}"

    if not credit and queries:
        r1_cands = _gather_4source_real_candidates(queries, used, max_cands=10, allow_portrait=False, category=category)
        if r1_cands:
            credit, credit_meta, r1_note = _try_stock_with_vision(title, summary, r1_cands, out_path)
            vision_note = f"{vision_note} -> Round1-6Src {r1_note}".strip(" ->")

    # ROUND 2: Broader 2-3 word visual context queries across all 6 sources
    if not credit and context_queries:
        q1_low = {q.lower() for q in queries}
        fb_ctx = _build_fallback_context_queries(title, summary, category)
        merged_r2: list[str] = []
        seen_r2: set[str] = set()
        for q in fb_ctx + context_queries:
            ql = q.lower()
            if ql not in q1_low and ql not in seen_r2:
                seen_r2.add(ql)
                merged_r2.append(q)
        r2_queries = merged_r2[:3] or context_queries
        r2_cands = _gather_4source_real_candidates(r2_queries, used, max_cands=10, allow_portrait=False, category=category)
        if r2_cands:
            credit, credit_meta, r2_note = _try_stock_with_vision(
                title, summary, r2_cands, out_path, is_context_round=True
            )
            vision_note = f"{vision_note} -> Round2-Context-6Src {r2_note}".strip(" ->")
        rem_r2 = [q for q in merged_r2[3:6] if q]
        if not credit and rem_r2:
            r2b_cands = _gather_4source_real_candidates(rem_r2, used, max_cands=10, allow_portrait=False, category=category)
            if r2b_cands:
                credit, credit_meta, r2b_note = _try_stock_with_vision(
                    title, summary, r2b_cands, out_path, is_context_round=True
                )
                vision_note = f"{vision_note} -> Round2B-FallbackCtx {r2b_note}".strip(" ->")

    if not credit and us_political:
        base_seed = int(hashlib.md5((title or "story").encode("utf-8")).hexdigest()[:6], 16) % 999999
        lm_idx = base_seed % len(US_LANDMARK_QUERIES)
        ordered_lm = US_LANDMARK_QUERIES[lm_idx:] + US_LANDMARK_QUERIES[:lm_idx]
        lm_cands: list[dict] = []
        for lm_q in ordered_lm[:3]:
            lm_cands.extend(_fetch_commons_candidates(lm_q, used, limit=2, allow_portrait=False))
            if len(lm_cands) >= 4:
                break
        if not lm_cands:
            lm_cands = _fetch_commons_candidates(ordered_lm[0], set(), limit=3, allow_portrait=False)
        credit, credit_meta, lm_note = _try_stock_with_vision(title, summary, lm_cands[:4], out_path, is_landmark_fallback=True)
        vision_note = f"{vision_note} -> Landmark {lm_note}".strip(" ->")

    return credit, credit_meta, vision_note, plan


def ensure_clean_image(
    item: dict,
    force: bool = False,
    allow_fallback_card: bool = False,
    enqueue_on_miss: bool = True,
) -> tuple[str, str, dict]:
    """
    Executes the full 2-round 4-source Gemini Vision DMCA-Free image pipeline.
    Returns (public_https_url, credit_string, audit_info_dict).
    NEVER saves an unverified Wikimedia Commons or un-QC'd AI fallback.
    """
    url_key = item.get("url") or item.get("title") or "story"
    img_id = hashlib.md5(url_key.encode("utf-8")).hexdigest()[:10]
    rel_path = f"assets/images/{img_id}.webp"
    out_path = Path(rel_path)
    legacy_path = Path(f"assets/images/{img_id}.jpg")
    pub_url = f"{SITE_BASE}/{rel_path}"

    cred = (item.get("image_credit") or "").strip()
    cur_img = str(item.get("image", ""))
    is_graphic_cred = "graphic:" in cred.lower() or "mwn editorial desk" in cred.lower()
    if not force and not is_graphic_cred and cur_img.startswith(f"{SITE_BASE}/assets/images/"):
        if out_path.exists() and out_path.stat().st_size > 4_000:
            return cur_img, cred or "Photo: Wikimedia Commons (Public Domain)", {"route": "cached", "vision": "reused local", "final_source": cred or "Photo: Wikimedia Commons (Public Domain)", "is_fallback": False, "img_id": img_id}
        if legacy_path.exists() and legacy_path.stat().st_size > 12_000:
            return cur_img, cred or "Photo: Wikimedia Commons (Public Domain)", {"route": "cached", "vision": "reused local", "final_source": cred or "Photo: Wikimedia Commons (Public Domain)", "is_fallback": False, "img_id": img_id}

    title = item.get("title", "")
    summary = item.get("summary", "")
    cat = item.get("category", "World")
    used = _load_used_urls()

    credit, credit_meta, vision_note, plan = search_real_photo_2_rounds(
        title, summary, cat, out_path, plan=None, used=used
    )
    route = plan.get("route", "stock_photo")
    queries = [q for q in (plan.get("search_queries") or []) if isinstance(q, str) and q.strip()][:3]
    context_queries = [q for q in (plan.get("context_queries") or []) if isinstance(q, str) and q.strip()][:3]
    ai_prompt = plan.get("ai_prompt") or title

    if credit and out_path.exists() and out_path.stat().st_size > 4_000:
        _mark_image_request_resolved(img_id)
        v_hash = hashlib.md5(out_path.read_bytes()).hexdigest()[:8]
        pub_url = f"{SITE_BASE}/{rel_path}?v={v_hash}"
        item["image"] = pub_url
        item["image_credit"] = credit
        for k in ("image_source_url", "image_license_name", "image_license_url"):
            val = (credit_meta or {}).get(k, "")
            if val:
                item[k] = val
            else:
                item.pop(k, None)
        audit_info = {"route": route, "vision": vision_note, "final_source": credit, "is_fallback": False, "img_id": img_id}
        audit_info.update({k: v for k, v in (credit_meta or {}).items() if v})
        return pub_url, credit, audit_info

    if enqueue_on_miss:
        _enqueue_image_request(
            item,
            img_id,
            rel_path,
            ai_prompt,
            vision_note or "held awaiting image",
            search_queries=queries,
            context_queries=context_queries,
        )
    return "", "", {"route": route, "vision": vision_note or "held awaiting image", "final_source": "HELD_PENDING_IMAGE", "is_fallback": True, "img_id": img_id}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="MWN Media Engine CLI (--dry-run for safe testing)")
    parser.add_argument("--dry-run", action="store_true", help="Query sources without writing any files")
    parser.add_argument("--source", choices=["dvids", "nasa", "all"], default="all", help="Source to query")
    parser.add_argument("--query", required=True, help="Search query")
    parser.add_argument("--category", default="Readiness", help="Article category")
    args = parser.parse_args()

    if not args.dry_run:
        print("Use --dry-run for standalone CLI testing.", file=sys.stderr)
        sys.exit(1)

    used_urls = _load_used_urls()
    if args.source == "dvids":
        results = _fetch_dvids_candidates(args.query, used_urls, limit=3)
    elif args.source == "nasa":
        results = _fetch_nasa_candidates(args.query, used_urls, limit=3)
    else:
        results = _gather_4source_real_candidates([args.query], used_urls, max_cands=10, category=args.category)

    summary = [
        {
            "source_type": c.get("source_type"),
            "full_url": c.get("full_url"),
            "width": c.get("width"),
            "height": c.get("height"),
            "credit": c.get("credit"),
            "license_name": c.get("license_name"),
            "source_url": c.get("source_url"),
        }
        for c in results
    ]
    print(json.dumps({"count": len(summary), "candidates": summary}, indent=2))

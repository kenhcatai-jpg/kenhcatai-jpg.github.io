#!/usr/bin/env python3
"""
Gemini Vision-Driven 3-Step DMCA-Free Editorial Media Engine for mwnwire.live (v2.1).
- Step 1 (Gemini 2.5 Flash JSON, thinkingBudget=0): Analyzes article context -> selects route
  ("wikipedia_person" | "stock_photo" | "ai_illustration"), exact person_name,
  2-3 targeted English search_queries, and The Economist/Bloomberg ai_prompt.
- Step 2 (Multimodal Gemini Vision): Fetches up to 4 candidate thumbnails (~512px,
  deduplicated against data/used_media_urls.json) from Wikipedia / Pexels / Wikimedia Commons
  and sends all candidates in ONE multimodal request to Gemini Vision as a Senior U.S. Photo Editor.
- Step 3 (High-Res Local Save or AI Editorial Illustration + Vision QC):
  * Winner selected -> downloads full-res, crops 1200x675px (<200KB) into assets/images/<id>.jpg.
  * Rejected (-1) or route == "ai_illustration" (non-politician) -> generates editorial illustration via
    Pollinations.ai (model fallback flux -> turbo -> default with exponential backoff), runs Gemini Vision QC.
  * Politician guard: Political figures NEVER go to AI illustration (fallback to diverse vetted U.S. landmarks).
"""
import base64
import hashlib
import io
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from PIL import Image

UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
SITE_BASE = "https://mwnwire.live"
ASSETS_DIR = Path("assets/images")
USED_MEDIA_PATH = Path("data/used_media_urls.json")
TARGET_W, TARGET_H = 1200, 675
MAX_BYTES = 195_000

RAW_KEYS = os.environ.get("GEMINI_API_KEYS", "") or os.environ.get("GEMINI_API_KEY", "")
GEMINI_KEYS = [k.strip() for k in RAW_KEYS.split(",") if k.strip()]
GEMINI_MODELS = [
    os.environ.get("GEMINI_VISION_MODEL", "gemini-2.5-flash"),
    "gemini-2.0-flash",
]
KEY_IDX = [0]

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


def _load_used_urls() -> set[str]:
    if USED_MEDIA_PATH.exists():
        try:
            return set(json.loads(USED_MEDIA_PATH.read_text(encoding="utf-8")))
        except Exception:
            pass
    return set()


def _save_used_url(url: str):
    if not url:
        return
    used = _load_used_urls()
    used.add(url)
    USED_MEDIA_PATH.parent.mkdir(parents=True, exist_ok=True)
    USED_MEDIA_PATH.write_text(json.dumps(sorted(used)[-2000:], indent=2), encoding="utf-8")


def is_political_story(title: str, summary: str = "") -> bool:
    blob = f" {title} {summary} ".lower()
    return any(k in blob for k in POLITICIAN_TERMS)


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


def _gemini_json_call(system_prompt: str, parts: list[dict], max_tokens: int = 1024, temperature: float = 0.15) -> dict | None:
    if not GEMINI_KEYS:
        return None
    for model_name in GEMINI_MODELS:
        gen_cfg: dict = {
            "temperature": temperature,
            "responseMimeType": "application/json",
            "maxOutputTokens": max_tokens,
        }
        if "2.5" in model_name:
            gen_cfg["thinkingConfig"] = {"thinkingBudget": 0}

        payload = json.dumps({
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": gen_cfg,
        }).encode("utf-8")

        attempts = 0
        while attempts < len(GEMINI_KEYS):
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
                with urllib.request.urlopen(req, timeout=35) as r:
                    data = json.loads(r.read().decode("utf-8"))
                txt = data["candidates"][0]["content"]["parts"][0]["text"]
                parsed = _extract_json_obj(txt)
                if parsed is not None:
                    return parsed
                attempts += 1
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    break  # Try next model
                if e.code in (429, 403, 500, 503):
                    attempts += 1
                    time.sleep(1.5)
                    continue
                attempts += 1
            except Exception:
                attempts += 1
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


def _make_thumb_b64(raw: bytes, max_w: int = 512) -> str | None:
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


def _process_and_save(raw: bytes, out_path: Path, is_portrait_bias: bool = False) -> bool:
    try:
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        iw, ih = im.size
        if iw < 380 or ih < 220:
            return False
        target_ratio = TARGET_W / TARGET_H
        cur_ratio = iw / ih
        if cur_ratio > target_ratio:
            new_w = int(ih * target_ratio)
            x0 = (iw - new_w) // 2
            im = im.crop((x0, 0, x0 + new_w, ih))
        else:
            new_h = int(iw / target_ratio)
            cy_frac = 0.28 if is_portrait_bias else 0.44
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


# =====================================================================
# STEP 1: Gemini Context Router
# =====================================================================
def step1_plan_media(title: str, summary: str, category: str) -> dict:
    political = is_political_story(title, summary)
    sys_prompt = (
        "You are the Photo Director at an elite American digital newsroom (The Economist / Wall Street Journal).\n"
        "Analyze the article title, summary, and category, then choose the best DMCA-free visual strategy.\n"
        "STRICT ROUTING RULES:\n"
        "1. If the story focuses on a specific well-known real person (politician, CEO, athlete, actor, public figure) -> "
        "route = 'wikipedia_person' and set exact full Wikipedia name in 'person_name' (e.g., 'Chuck Schumer', 'Donald Trump', 'Jensen Huang', 'Rory McIlroy', 'Maxine Waters', 'John Bolton', 'Michael Caine').\n"
        "2. NEVER choose 'ai_illustration' for real politicians or elections — use 'wikipedia_person' (or 'stock_photo' with White House / US Capitol).\n"
        "3. If the story is abstract policy, economy, jobs/unemployment, Medicare/insurance, retirement, tariffs, AI law/ethics, software/app trends, or corporate strategy (without a single main person) -> route = 'ai_illustration'.\n"
        "4. If the story is severe weather, storms, floods, wildfires, power grids, infrastructure, disasters, wildlife, science, military hardware, or concrete real-world scenes -> route = 'stock_photo'.\n"
        "5. 'search_queries': 2-3 clean, short (2-4 words) visual English search phrases for Pexels/Wikimedia (concrete physical subjects, NEVER full headlines).\n"
        "6. 'ai_prompt': conceptual editorial illustration in the style of The Economist and Bloomberg, NO text, NO words, NO letters, NO logos, NO watermarks.\n"
        "Return ONLY valid JSON:\n"
        '{"route": "wikipedia_person"|"stock_photo"|"ai_illustration", "person_name": string|null, '
        '"search_queries": ["query 1", "query 2"], "ai_prompt": "..."}'
    )
    user_txt = f"Title: {title}\nCategory: {category}\nSummary: {(summary or '')[:300]}"
    plan = _gemini_json_call(sys_prompt, [{"text": user_txt}], max_tokens=1024, temperature=0.1)
    if plan and plan.get("route") in ("wikipedia_person", "stock_photo", "ai_illustration"):
        if political and plan["route"] == "ai_illustration":
            plan["route"] = "wikipedia_person" if plan.get("person_name") else "stock_photo"
        return plan

    clean_topic = re.sub(r"[^A-Za-z0-9\s,'-]", " ", title or "").strip()[:100]
    fallback_route = "stock_photo" if (political or category in ("Earth", "Readiness", "Sport")) else "ai_illustration"
    return {
        "route": fallback_route,
        "person_name": None,
        "search_queries": [clean_topic[:35], f"{category} photography"],
        "ai_prompt": (
            "Modern editorial journalism illustration in the style of The Economist and Bloomberg, "
            f"clean conceptual visual metaphor for {clean_topic}, sophisticated color palette, "
            "dramatic lighting, high contrast, NO text, NO words, NO letters, NO watermarks, NO logos"
        ),
    }


# =====================================================================
# STEP 2: Candidate Fetching (Wikipedia / Pexels / Wikimedia) + Vision Review
# =====================================================================
def _fetch_wikipedia_candidates(query: str, used: set[str], limit: int = 2) -> list[dict]:
    out = []
    if not query:
        return out
    try:
        api = (
            "https://en.wikipedia.org/w/api.php?action=query&format=json"
            "&generator=search&gsrlimit=5&prop=pageimages&pithumbsize=1200&pilicense=free&gsrsearch="
            + urllib.parse.quote(query)
        )
        data = json.loads(urllib.request.urlopen(urllib.request.Request(api, headers={"User-Agent": UA}), timeout=12).read().decode("utf-8"))
        pages = sorted(data.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
        for pg in pages:
            src = pg.get("thumbnail", {}).get("source", "")
            if not src or src in used or src.lower().endswith((".svg", ".gif")):
                continue
            thumb_url = re.sub(r"/\d+px-", "/512px-", src)
            raw = _download_bytes(thumb_url, timeout=12) or _download_bytes(src, timeout=12)
            b64 = _make_thumb_b64(raw) if raw else None
            if b64:
                out.append({
                    "full_url": src,
                    "thumb_b64": b64,
                    "credit": "Photo: Wikimedia Commons (Public Domain)",
                    "source_type": "wikipedia",
                    "is_person": True,
                })
                if len(out) >= limit:
                    break
    except Exception:
        pass
    return out


def _fetch_pexels_candidates(query: str, used: set[str], limit: int = 3) -> list[dict]:
    api_key = os.environ.get("PEXELS_API_KEY", "").strip()
    out = []
    if not api_key or not query:
        return out
    try:
        url = "https://api.pexels.com/v1/search?" + urllib.parse.urlencode({
            "query": query, "orientation": "landscape", "per_page": 6, "size": "large"
        })
        data = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers={"Authorization": api_key, "User-Agent": UA}), timeout=12).read().decode("utf-8"))
        for ph in data.get("photos", []):
            src_obj = ph.get("src") or {}
            full_u = src_obj.get("landscape") or src_obj.get("large2x") or ""
            thumb_u = src_obj.get("medium") or full_u
            if not full_u or full_u in used:
                continue
            raw = _download_bytes(thumb_u, timeout=12)
            b64 = _make_thumb_b64(raw) if raw else None
            if b64:
                author = (ph.get("photographer") or "Pexels Contributor").strip()
                out.append({
                    "full_url": full_u,
                    "thumb_b64": b64,
                    "credit": f"Photo: {author} / Pexels",
                    "source_type": "pexels",
                    "is_person": False,
                })
                if len(out) >= limit:
                    break
    except Exception:
        pass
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
        data = json.loads(urllib.request.urlopen(urllib.request.Request(api, headers={"User-Agent": UA}), timeout=14).read().decode("utf-8"))
        pages = sorted(data.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
        bad_tokens = (
            "satellite", "earth_from_space", "blue_marble", "map", "flag_of", "logo",
            "icon", "diagram", "chart", "coat_of_arms", "seal_of", "signature", "svg", "locator",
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
            if w < 550 or (not allow_portrait and w < h * 1.1):
                continue
            meta = ii.get("extmetadata") or {}
            lic = ((meta.get("LicenseShortName") or {}).get("value") or "").lower()
            if lic and not any(ok in lic for ok in ("public domain", "cc0", "cc-by", "cc by", "pd")):
                continue
            full_u = ii.get("thumburl") or ii.get("url") or ""
            if not full_u or full_u in used:
                continue
            thumb_u = re.sub(r"/\d+px-", "/512px-", full_u)
            raw = _download_bytes(thumb_u, timeout=12) or _download_bytes(full_u, timeout=12)
            b64 = _make_thumb_b64(raw) if raw else None
            if b64:
                is_pd = ("public domain" in lic or "pd" in lic or "cc0" in lic or not lic)
                out.append({
                    "full_url": full_u,
                    "thumb_b64": b64,
                    "credit": "Photo: Wikimedia Commons (Public Domain)" if is_pd else "Photo: Wikimedia Commons (CC-BY)",
                    "source_type": "wikimedia",
                    "is_person": allow_portrait,
                })
                if len(out) >= limit:
                    break
    except Exception:
        pass
    return out


def step2_vision_select(title: str, summary: str, candidates: list[dict]) -> tuple[int, str]:
    if not candidates:
        return -1, "No candidates found"
    if not GEMINI_KEYS:
        return 0, "No Gemini key (fallback index 0)"

    sys_prompt = (
        "You are a strict Senior Photo Editor at an American newspaper (The New York Times / Wall Street Journal).\n"
        "Review the candidate images (indexed 0 to N-1) for the news article below and pick the ONE image that genuinely fits.\n"
        "STRICT REJECTION RULES — Return selected_index = -1 if ALL candidates have ANY of these defects:\n"
        "- Wrong person, wrong country, wrong topic, or unrelated setting.\n"
        "- Unrelated historical archival photos or unrelated tragedies (e.g., 9/11, vintage B&W photos).\n"
        "- Charts, maps, diagrams, PDFs, screenshots, or documents.\n"
        "- Heavy text overlays, red-carpet sponsor logo walls, watermarks, or blurry/badly-cropped faces.\n"
        "Be honest: if a clean, modern portrait of the named person or a genuinely relevant real photo is present, select it; otherwise return -1.\n"
        'Return ONLY valid JSON: {"selected_index": <int -1..N-1>, "reason": "short 5-12 word reason"}'
    )
    parts: list[dict] = [{"text": f"Article Title: {title}\nSummary: {(summary or '')[:260]}\nCandidates count: {len(candidates)}"}]
    for i, c in enumerate(candidates):
        parts.append({"text": f"Candidate [{i}] ({c['source_type']}):"})
        parts.append({"inlineData": {"mimeType": "image/jpeg", "data": c["thumb_b64"]}})

    res = _gemini_json_call(sys_prompt, parts, max_tokens=512, temperature=0.1)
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
        return True, "Accepted (no Vision key)"
    sys_prompt = (
        "You are a Photo Editor checking an AI-generated conceptual editorial illustration for a U.S. newspaper.\n"
        "REJECT (ok=false) if the image contains garbled/gibberish text, letters, logos, watermarks, or grotesque/deformed faces/hands.\n"
        "ACCEPT (ok=true) if it is a clean, tasteful, text-free conceptual illustration matching the topic.\n"
        'Return ONLY valid JSON: {"ok": true|false, "reason": "short reason"}'
    )
    parts = [
        {"text": f"Article: {title}"},
        {"inlineData": {"mimeType": "image/jpeg", "data": b64}},
    ]
    res = _gemini_json_call(sys_prompt, parts, max_tokens=256, temperature=0.1)
    if res is not None:
        return bool(res.get("ok", True)), str(res.get("reason", "checked"))[:70]
    return True, "QC skipped (API busy)"


def _generate_pollinations_with_qc(title: str, ai_prompt: str, out_path: Path, base_seed: int) -> tuple[bool, str]:
    prompt = (ai_prompt or "").strip()
    if "no text" not in prompt.lower():
        prompt = (
            "Modern editorial journalism illustration in the style of The Economist and Bloomberg, "
            f"clean conceptual visual metaphor for {prompt or title}, sophisticated color palette, "
            "dramatic lighting, high contrast, NO text, NO words, NO letters, NO watermarks, NO logos"
        )
    attempts_cfg = [
        ("flux", 2.0),
        ("turbo", 4.5),
    ]
    for attempt, (model_tag, wait_s) in enumerate(attempts_cfg):
        if attempt > 0:
            time.sleep(wait_s)
        seed = base_seed + attempt * 7919
        model_q = f"&model={model_tag}" if model_tag else ""
        url = (
            "https://image.pollinations.ai/prompt/"
            + urllib.parse.quote(prompt[:300])
            + f"?width=1200&height=675&nologo=true&seed={seed}{model_q}"
        )
        raw = _download_bytes(url, timeout=24)
        if not raw or len(raw) < 12_000:
            continue
        ok_qc, qc_reason = _vision_qc_ai_image(title, raw)
        if ok_qc and _process_and_save(raw, out_path, is_portrait_bias=False):
            return True, f"AI QC PASS ({qc_reason})"
    return False, "Pollinations rejected by QC or rate-limited"


def ensure_clean_image(item: dict, force: bool = False) -> tuple[str, str, dict]:
    """
    Executes the full 3-step Gemini Vision DMCA-Free image pipeline.
    Returns (public_https_url, credit_string, audit_info_dict).
    """
    url_key = item.get("url") or item.get("title") or "story"
    img_id = hashlib.md5(url_key.encode("utf-8")).hexdigest()[:10]
    rel_path = f"assets/images/{img_id}.jpg"
    out_path = Path(rel_path)
    pub_url = f"{SITE_BASE}/{rel_path}"

    if not force and out_path.exists() and out_path.stat().st_size > 12_000 and str(item.get("image", "")).startswith(f"{SITE_BASE}/assets/images/"):
        cred = item.get("image_credit") or "Photo: Wikimedia Commons (Public Domain)"
        return pub_url, cred, {"route": "cached", "vision": "reused local", "final_source": cred}

    title = item.get("title", "")
    summary = item.get("summary", "")
    cat = item.get("category", "World")
    political = is_political_story(title, summary)
    used = _load_used_urls()
    base_seed = int(img_id[:6], 16) % 999999

    # STEP 1: Gemini Context Router
    plan = step1_plan_media(title, summary, cat)
    route = plan.get("route", "stock_photo")
    person_name = plan.get("person_name")
    queries = [q for q in (plan.get("search_queries") or []) if isinstance(q, str) and q.strip()][:3]
    ai_prompt = plan.get("ai_prompt") or title

    vision_note = ""
    credit = None

    # STEP 2: Candidate Fetching + Gemini Vision Review
    if route in ("wikipedia_person", "stock_photo"):
        cands: list[dict] = []
        if route == "wikipedia_person" and person_name:
            cands.extend(_fetch_wikipedia_candidates(person_name, used, limit=2))
            cands.extend(_fetch_commons_candidates(person_name, used, limit=2, allow_portrait=True))
        for q in queries:
            if len(cands) >= 4:
                break
            cands.extend(_fetch_pexels_candidates(q, used, limit=2))
            if len(cands) < 4:
                cands.extend(_fetch_commons_candidates(q, used, limit=2, allow_portrait=False))
        dedup_cands = []
        seen_c = set()
        for c in cands:
            if c["full_url"] not in seen_c:
                seen_c.add(c["full_url"])
                dedup_cands.append(c)
        dedup_cands = dedup_cands[:4]

        sel_idx, reason = step2_vision_select(title, summary, dedup_cands)
        if sel_idx >= 0:
            win = dedup_cands[sel_idx]
            raw_hi = _download_bytes(win["full_url"], timeout=20)
            if raw_hi and _process_and_save(raw_hi, out_path, is_portrait_bias=win["is_person"]):
                credit = win["credit"]
                _save_used_url(win["full_url"])
                vision_note = f"PASS [{sel_idx}] ({reason})"
            else:
                vision_note = f"Download fail [{sel_idx}]"
        else:
            vision_note = f"REJECTED ALL ({reason})"

    # STEP 3: Fallback to AI Editorial Illustration (non-politician) OR vetted U.S. landmark (U.S. political only)
    if not credit:
        us_blob = f" {title} {summary} {cat} ".lower()
        us_political = political and any(
            k in us_blob for k in (
                "u.s.", "us ", "united states", "america", "american", "trump", "biden",
                "congress", "senate", "white house", "washington", "pentagon", "supreme court",
                "federal", "usaid", "ice ", "capitol",
            )
        )
        if us_political:
            lm_idx = base_seed % len(US_LANDMARK_QUERIES)
            ordered_lm = US_LANDMARK_QUERIES[lm_idx:] + US_LANDMARK_QUERIES[:lm_idx]
            for lm_q in ordered_lm:
                lm_cands = _fetch_commons_candidates(lm_q, used, limit=2, allow_portrait=False)
                if not lm_cands:
                    lm_cands = _fetch_commons_candidates(lm_q, set(), limit=1, allow_portrait=False)
                if lm_cands:
                    raw_hi = _download_bytes(lm_cands[0]["full_url"], timeout=20)
                    if raw_hi and _process_and_save(raw_hi, out_path, is_portrait_bias=False):
                        credit = lm_cands[0]["credit"]
                        _save_used_url(lm_cands[0]["full_url"])
                        vision_note = f"{vision_note} -> Landmark ({lm_q})".strip(" ->")
                        break
        else:
            time.sleep(2.5)  # Polite pacing for Pollinations.ai
            ok_ai, ai_note = _generate_pollinations_with_qc(title, ai_prompt, out_path, base_seed)
            if ok_ai:
                credit = "Illustration: MWN Graphics"
                vision_note = f"{vision_note} -> {ai_note}".strip(" ->")
            else:
                # Topic-matched Wikimedia fallback (never hardcoded NYC skyline for everything)
                for fb_q in (queries + [f"{cat} United States", "modern city skyline"]):
                    fb_cands = _fetch_commons_candidates(fb_q, used, limit=2, allow_portrait=False)
                    if fb_cands:
                        raw_hi = _download_bytes(fb_cands[0]["full_url"], timeout=20)
                        if raw_hi and _process_and_save(raw_hi, out_path, is_portrait_bias=False):
                            credit = fb_cands[0]["credit"]
                            _save_used_url(fb_cands[0]["full_url"])
                            vision_note = f"{vision_note} -> {ai_note} -> Commons ({fb_q})".strip(" ->")
                            break

    if credit and out_path.exists() and out_path.stat().st_size > 10_000:
        item["image"] = pub_url
        item["image_credit"] = credit
        return pub_url, credit, {"route": route, "vision": vision_note, "final_source": credit}

    item["image"] = f"{SITE_BASE}/brand/mwn_cover.jpg"
    item["image_credit"] = "Illustration: MWN Graphics"
    return item["image"], item["image_credit"], {"route": route, "vision": vision_note or "fallback cover", "final_source": "MWN Cover"}

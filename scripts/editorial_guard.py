#!/usr/bin/env python3
"""Shared editorial quality gate, anti-AI-slop filter, 72-hour topic dedup, and Gemini JSON rotation."""
import json
import re
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

BANNED_AI_PHRASES = (
    "delve", "delves", "delving", "tapestry", "testament", "pivotal",
    "underscore", "underscores", "underscoring", "landscape", "crucial",
    "game-changer", "game changer", "in conclusion", "it is worth noting",
    "it is important to note", "remains to be seen", "a stark reminder",
    "navigating the complexities", "navigate the complexities",
    "raises important questions", "ever-evolving", "moreover", "furthermore",
    "paramount", "beacon of", "foster a sense", "comprehensive guide",
    "realm", "empower", "empowering", "in today's fast-paced",
)

_BANNED_PATTERNS = [
    (phrase, re.compile(r"\b" + re.escape(phrase) + r"\b", re.IGNORECASE))
    for phrase in BANNED_AI_PHRASES
]

PLACEHOLDER_PATTERNS = (
    re.compile(r"\[(?:insert|source|citation|link|internal\s+link|name|date|tbd|todo|placeholder|your [^\]]+)[^\]]*\]", re.IGNORECASE),
    re.compile(r"\[https?://[^\]]+\]", re.IGNORECASE),
    re.compile(r"\b(?:mwnews|mwn|mwn-news|mwnewsroom)\.com\b", re.IGNORECASE),
    re.compile(r"\[[A-Z][^\[\]]{18,}\](?!\()"),
    re.compile(r"\blorem ipsum\b", re.IGNORECASE),
    re.compile(r"\bTBD\b"),
    re.compile(r"\bTODO\b"),
    re.compile(r"\{\{[^}]+\}\}"),
)

_THROAT_CLEARING_PREFIXES = (
    "in recent years",
    "in today's",
    "as the world",
    "throughout history",
    "it is no secret",
)

_STUB_TITLE_RE = re.compile(
    r"^(?:"
    r"here's the latest|"
    r"the latest|"
    r"live updates?:?|"
    r"what to know|"
    r"what we know|"
    r"latest updates?:?|"
    r"watch live|"
    r"breaking news|"
    r"(?:morning|evening)\s+briefing|"
    r"\d{1,2}/\d{1,2}\s*:\s*(?:cbs\s+evening\s+news|face\s+the\s+nation|nbc\s+nightly\s+news|abc\s+world\s+news|60\s+minutes|pbs\s+newshour|sunday\s+morning).*|"
    r"(?:watch|listen|video|audio|podcast|photos?|in\s+pictures|gallery)\s*:.*|"
    r"\[(?:watch|listen|video|audio|podcast|photos?|gallery)\]\s*.*"
    r")\.?$",
    re.IGNORECASE,
)

_BANNED_CLOSING_PATTERNS = (
    ("Watch for...", re.compile(r"\bwatch\s+for\b", re.IGNORECASE)),
    ("Attention now turns/shifts...", re.compile(r"\battention\s+now\s+(?:turns|shifts)\b", re.IGNORECASE)),
    ("All eyes...", re.compile(r"\ball\s+eyes\b", re.IGNORECASE)),
    ("The focus shifts...", re.compile(r"\b(?:the\s+)?focus\s+(?:now\s+|will\s+(?:likely\s+)?)?shifts?\b", re.IGNORECASE)),
)

_TITLE_STOPWORDS = {
    "that", "this", "with", "from", "into", "over", "after", "before", "about",
    "amid", "under", "what", "when", "where", "which", "while", "will", "would",
    "could", "should", "have", "has", "been", "being", "their", "there", "they",
    "them", "more", "most", "some", "such", "than", "then", "very", "just", "says",
    "said", "report", "reports", "news", "breaking", "update", "live", "watch",
}

_ENTITY_SKIP = {
    "The", "This", "That", "After", "Before", "Amid", "Over", "Under", "How",
    "Why", "What", "When", "Where", "Who", "Will", "New", "More", "First", "Last",
    "Breaking", "Report", "Reports", "Watch", "Live", "Inside", "Could", "Should",
}


def strip_markdown(text: str) -> str:
    """Strip inline markdown artifacts while preserving leading '### ', '## ', '- ', '* '."""
    s = (text or "").strip()
    prefix = ""
    for pfx in ("### ", "## ", "- ", "* "):
        if s.startswith(pfx):
            prefix = pfx
            s = s[len(pfx):]
            break
    s = re.sub(r"\*\*(.+?)\*\*", r"\1", s)
    s = re.sub(r"__(.+?)__", r"\1", s)
    s = re.sub(r"`([^`]+)`", r"\1", s)
    s = re.sub(r"\[([^\[\]]+)\]\(https?://[^)]+\)", r"\1", s)
    s = re.sub(
        r"\[([^\[\]]+)\]\((?!/(?:readiness|alerts(?:/[a-z0-9-]+)?|guides/[a-z0-9-]+|articles/[a-z0-9-]+)\.html\))[^)]+\)",
        r"\1",
        s,
    )
    s = re.sub(r"\[(?:internal\s+link[^\]]*|https?://[^\]]+)\]", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\[([A-Z][^\[\]]{18,})\](?!\()", r"\1", s)
    s = re.sub(r"[ \t]{2,}", " ", s)
    return prefix + s.strip()


def is_stub_title(title: str) -> bool:
    """Return True if headline is a generic live-blog stub or too short."""
    t = re.sub(r"[\u2018\u2019`]", "'", (title or "").strip())
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) < 20 or len(t.split()) < 4:
        return True
    return bool(_STUB_TITLE_RE.match(t))


def _source_mentioned(text: str, source_name: str) -> bool:
    low = text.lower()
    src = (source_name or "").strip().lower()
    if not src:
        return True
    if src in low:
        return True
    for tok in re.findall(r"[a-z0-9]{2,}", src):
        if tok in {"the", "news", "wire", "via", "and", "of", "com"}:
            continue
        if re.search(r"\b" + re.escape(tok) + r"\b", low):
            return True
    return False


_FACT_NUMBER_WHITELIST = {
    "0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10",
    "12", "24", "30", "32", "40", "48", "60", "72", "100", "911",
    "2024", "2025", "2026", "2027",
}


def _extract_numeric_tokens(text: str) -> set[str]:
    nums: set[str] = set()
    for m in re.finditer(r"\b\d[\d,]*(?:\.\d+)?\b", text or ""):
        norm = m.group(0).replace(",", "").rstrip(".")
        if norm:
            nums.add(norm)
    return nums


def check_factual_grounding(paragraphs: list[str], source_text: str) -> list[str]:
    """Verify no fabricated long quotes or unverified numbers in Lead / What Happened."""
    reasons: list[str] = []
    src = source_text or ""
    src_low = re.sub(r"\s+", " ", src).lower()

    # Rule A: No fabricated direct quotes (>= 5 words)
    full_text = " ".join(paragraphs or [])
    for qm in re.finditer(r'["\u201c]([^"\u201d]{12,})["\u201d]', full_text):
        quote_str = re.sub(r"\s+", " ", qm.group(1)).strip()
        q_words = re.findall(r"[a-z0-9]+", quote_str.lower())
        if len(q_words) < 5:
            continue
        if quote_str.lower() in src_low:
            continue
        sig_q = [w for w in q_words if len(w) >= 4]
        if sig_q:
            hits = sum(1 for w in sig_q if re.search(r"\b" + re.escape(w) + r"\b", src_low))
            if hits / len(sig_q) >= 0.75:
                continue
        reasons.append(f'fabricated direct quote not found in source: "{quote_str[:60]}"')
        break

    # Rule B: Numeric grounding in Lead + ## What Happened only
    factual_slice: list[str] = []
    for p in paragraphs or []:
        s = p.strip()
        if re.match(r"^##\s+(?:Why It Matters|Key Takeaways)", s, re.I):
            break
        if s.startswith(("## ", "### ")):
            continue
        factual_slice.append(s)

    if factual_slice:
        factual_text = " ".join(factual_slice)
        src_nums = _extract_numeric_tokens(src)
        unverified: list[str] = []
        for m in re.finditer(r"(?:\$\s*)?\b\d[\d,]*(?:\.\d+)?(?:\s*%|(?:\s+percent))?", factual_text, re.I):
            raw_tok = m.group(0).strip()
            norm = re.sub(r"[\s$,%a-zA-Z]+", "", raw_tok).rstrip(".")
            if not norm:
                continue
            if norm in _FACT_NUMBER_WHITELIST or norm in src_nums:
                continue
            if raw_tok not in unverified:
                unverified.append(raw_tok)
        if unverified:
            reasons.append(
                f"unverified number(s) in Lead/What Happened not present in source: {', '.join(unverified[:5])}"
            )

    return reasons


def check_article_quality(
    paragraphs: list[str],
    *,
    min_words: int,
    require_source: str | None = None,
    extra_sources: list[str] | None = None,
    min_paragraphs: int = 3,
    source_text: str | None = None,
) -> list[str]:
    """Return list of quality-gate failure reasons; empty list means PASS."""
    reasons: list[str] = []
    clean_paras = [p.strip() for p in (paragraphs or []) if p and p.strip()]
    if len(clean_paras) < min_paragraphs:
        reasons.append(f"too few paragraphs ({len(clean_paras)} < {min_paragraphs})")
        return reasons

    readable_parts = [re.sub(r"^(?:###?\s+|[-*]\s+)", "", p).strip() for p in clean_paras]
    joined = " ".join(readable_parts)
    words = len(joined.split())
    if words < min_words:
        reasons.append(f"too short ({words} words < {min_words})")

    cliches = [phrase for phrase, pat in _BANNED_PATTERNS if pat.search(joined)]
    if cliches:
        reasons.append(f"banned AI clichés: {', '.join(cliches[:5])}")

    for pat in PLACEHOLDER_PATTERNS:
        m = pat.search(joined)
        if m:
            reasons.append(f"placeholder/template artifact: {m.group(0)}")
            break

    if "**" in joined or "__" in joined or "```" in joined:
        reasons.append("raw markdown formatting found")

    if re.search(r"rel\s*=\s*[\"']sponsored|</?code>|<a\s+href=|<script\b", joined, re.I):
        reasons.append("raw HTML code/attribute leak found in prose")

    prose_paras = [p for p in clean_paras if not p.startswith(("## ", "### ", "- ", "* "))]
    if prose_paras:
        lead_low = prose_paras[0].lower()
        if any(lead_low.startswith(pfx) for pfx in _THROAT_CLEARING_PREFIXES):
            reasons.append("vague throat-clearing lead in paragraph 1")

        if require_source:
            first_two = " ".join(prose_paras[:2])
            candidates = [require_source] + list(extra_sources or [])
            if not any(_source_mentioned(first_two, s) for s in candidates if s):
                reasons.append(f"missing source attribution ({require_source}) in paragraphs 1-2")

        last_para = prose_paras[-1]
        matched_closings = [label for label, pat in _BANNED_CLOSING_PATTERNS if pat.search(last_para)]
        if matched_closings:
            reasons.append(
                f"formulaic closing cliché in final paragraph: {', '.join(matched_closings[:3])} "
                "(end with a concrete fact, stakeholder reaction, or specific upcoming date/decision instead)"
            )

    if source_text:
        reasons.extend(check_factual_grounding(clean_paras, source_text))

    return reasons


def parse_iso_ts(val: str) -> float | None:
    if not val:
        return None
    try:
        return datetime.fromisoformat(val.replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def sig_tokens(title: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", (title or "").lower())
    return {w for w in words if len(w) >= 4 and w not in _TITLE_STOPWORDS}


def entity_tokens(title: str) -> set[str]:
    words = re.findall(r"\b[A-Z][A-Za-z0-9'-]{2,}\b", title or "")
    return {w.lower() for w in words if w not in _ENTITY_SKIP}


def is_duplicate_topic(
    candidate_title: str,
    candidate_ts: float | None,
    existing_records: list[tuple[str, float | None]],
    window_hours: float = 72.0,
) -> tuple[bool, str]:
    """Check if candidate_title duplicates any existing topic within window_hours."""
    sig_c = sig_tokens(candidate_title)
    ent_c = entity_tokens(candidate_title)
    if len(sig_c) < 2:
        return False, ""

    window_sec = window_hours * 3600.0
    for ex_title, ex_ts in existing_records:
        if not ex_title:
            continue
        if candidate_ts is not None and ex_ts is not None:
            if abs(candidate_ts - ex_ts) > window_sec:
                continue
        sig_e = sig_tokens(ex_title)
        if len(sig_e) < 2:
            continue
        shared_sig = sig_c & sig_e
        union_sig = sig_c | sig_e
        jaccard = len(shared_sig) / len(union_sig) if union_sig else 0.0
        min_len = min(len(sig_c), len(sig_e))
        overlap_ratio = len(shared_sig) / min_len if min_len else 0.0
        shared_ent = ent_c & entity_tokens(ex_title)

        if (
            jaccard >= 0.35
            or (len(shared_sig) >= 3 and overlap_ratio >= 0.55)
            or (len(shared_ent) >= 2 and jaccard >= 0.25)
        ):
            return True, ex_title

    return False, ""


DEFAULT_GEMINI_MODELS = (
    "gemini-4-hydrogen",
    "gemini-3.8-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash-lite",
)


def build_model_chain(primary_model: str) -> list[str]:
    """Return deduplicated Gemini model fallback chain starting with primary_model."""
    return list(dict.fromkeys([m for m in (primary_model, *DEFAULT_GEMINI_MODELS) if m]))


def _extract_gemini_text(data: dict) -> str:
    """Extract non-thought text parts from a generateContent response."""
    parts = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
    non_thought = [p.get("text", "") for p in parts if not p.get("thought") and isinstance(p.get("text"), str)]
    if non_thought:
        return "".join(non_thought)
    if parts and isinstance(parts[0].get("text"), str):
        return parts[0]["text"]
    return ""


def _adapt_payload_for_model(payload_bytes: bytes, model: str) -> bytes:
    """Adapt generationConfig (thinkingLevel / sampling params) for Gemini 4 and 3.8 compatibility."""
    try:
        obj = json.loads(payload_bytes.decode("utf-8"))
    except Exception:
        return payload_bytes
    if not isinstance(obj, dict):
        return payload_bytes
    gen_cfg = dict(obj.get("generationConfig") or {})
    if model.startswith("gemini-4-"):
        for k in ("temperature", "topP", "topK"):
            gen_cfg.pop(k, None)
        tc = dict(gen_cfg.get("thinkingConfig") or {})
        lvl = str(tc.get("thinkingLevel") or "").strip().upper()
        if not lvl:
            tc["thinkingLevel"] = "MEDIUM"
        elif lvl == "MINIMAL":
            tc["thinkingLevel"] = "LOW"
        gen_cfg["thinkingConfig"] = tc
    elif "3.8" in model:
        tc = dict(gen_cfg.get("thinkingConfig") or {})
        if str(tc.get("thinkingLevel") or "").strip().upper() == "MINIMAL":
            tc["thinkingLevel"] = "LOW"
            gen_cfg["thinkingConfig"] = tc
    obj["generationConfig"] = gen_cfg
    return json.dumps(obj).encode("utf-8")


def call_gemini_json(
    payload_bytes: bytes,
    api_keys: list[str],
    models: list[str],
    state: list[int],
    timeout: int = 35,
    log_prefix: str = "",
) -> dict | None:
    """Call Gemini generateContent rotating across keys and falling back across models on 429/403/404, with 5xx backoff."""
    ua = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
    pfx = f"{log_prefix} " if log_prefix else ""
    temp_model_idx = state[0]
    while temp_model_idx < len(models):
        model = models[temp_model_idx]
        model_payload = _adapt_payload_for_model(payload_bytes, model)
        start_key = state[1] if temp_model_idx == state[0] else 0
        key_idx = start_key
        overloaded_5xx = False
        while key_idx < len(api_keys):
            key = api_keys[key_idx]
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
            req = urllib.request.Request(
                url,
                data=model_payload,
                method="POST",
                headers={"Content-Type": "application/json", "User-Agent": ua},
            )
            hit_5xx = False
            for attempt in range(1, 4):
                try:
                    with urllib.request.urlopen(req, timeout=timeout) as resp:
                        data = json.loads(resp.read().decode("utf-8"))
                    raw = _extract_gemini_text(data)
                    try:
                        return json.loads(raw)
                    except json.JSONDecodeError as je:
                        if attempt < 3:
                            print(f"[{pfx}RETRY-JSON] {model} Key #{key_idx + 1} truncated/invalid JSON ({je}), retrying...")
                            time.sleep(2 * attempt)
                            continue
                        print(f"[{pfx}JSON-ERR] {model} Key #{key_idx + 1} invalid JSON after 3 attempts, trying next model...")
                        hit_5xx = True
                        overloaded_5xx = True
                        break
                except urllib.error.HTTPError as e:
                    if e.code in (500, 502, 503, 504):
                        if attempt < 3:
                            wait_s = 3 * attempt
                            print(f"[{pfx}RETRY-5XX] {model} Key #{key_idx + 1} hit HTTP {e.code}, retrying in {wait_s}s ({attempt}/3)...")
                            time.sleep(wait_s)
                            continue
                        print(f"[{pfx}OVERLOAD-5XX] {model} still HTTP {e.code} after 3 attempts, trying next model...")
                        hit_5xx = True
                        overloaded_5xx = True
                        break
                    if e.code in (429, 403):
                        print(f"[{pfx}ROTATE] {model} Key #{key_idx + 1} hit HTTP {e.code}, switching to next key...")
                        key_idx += 1
                        if temp_model_idx == state[0]:
                            state[1] = key_idx
                        break
                    if e.code in (400, 404):
                        err_body = ""
                        try:
                            err_body = e.read().decode("utf-8", errors="ignore").lower()
                        except Exception:
                            pass
                        if e.code == 400 and ("api_key_invalid" in err_body or "api key not valid" in err_body or "permission" in err_body):
                            print(f"[{pfx}ROTATE-400] {model} Key #{key_idx + 1} invalid/denied, switching to next key...")
                            key_idx += 1
                            if temp_model_idx == state[0]:
                                state[1] = key_idx
                            break
                        print(f"[{pfx}MODEL-SKIP] {model} returned HTTP {e.code}, falling back...")
                        key_idx = len(api_keys)
                        break
                    raise
                except (TimeoutError, urllib.error.URLError, OSError) as e:
                    print(f"[{pfx}TIMEOUT/NET] {model} Key #{key_idx + 1} failed ({type(e).__name__}: {e}), trying next model...")
                    hit_5xx = True
                    overloaded_5xx = True
                    break
            if hit_5xx:
                break
        if overloaded_5xx:
            temp_model_idx += 1
            continue
        state[0] += 1
        state[1] = 0
        temp_model_idx = state[0]
        if state[0] < len(models):
            print(f"[{pfx}MODEL-FALLBACK] Exhausted keys on {model}, switching to {models[state[0]]}...")
    return None


_CARD_LEAK_RE = re.compile(
    r"\s*(?:"
    r"This is The Stepback\b|"
    r"a weekly newsletter\b|"
    r"PLUS:\s*|"
    r"follow [A-Z][a-z]+ [A-Z][a-z]+\b|"
    r"Get our breaking news email\b|"
    r"Sign up (?:for|to)\b|"
    r"Continue reading\b|"
    r"Subscribe (?:to|for|now)\b"
    r").*$",
    re.I,
)


_ABBREV_RE = re.compile(
    r"(?:[A-Za-z]\.){2,}"
    r"|\b(?:Mr|Mrs|Ms|Dr|Jr|Sr|St|Mt|Gov|Sen|Rep|Pres|Gen|Col|Lt|Sgt|Adm|Maj|Capt|Rev|Prof|Inc|Corp|Ltd|Co|vs|No|Dept|Est|Fig|Jan|Feb|Mar|Apr|Aug|Sep|Sept|Oct|Nov|Dec)\."
    r"|\bPh\.D\."
    r"|\b[ap]\.m\."
    r"|\b[A-Z]\.",
    re.IGNORECASE,
)

_BROKEN_ABBREV_END_RE = re.compile(
    r"(?:(?:[A-Za-z]\.){2,}|\b(?:Mr|Mrs|Ms|Dr|Jr|Sr|St|Mt|Gov|Sen|Rep|Pres|Gen|Col|Lt|Sgt|Adm|Maj|Capt|Rev|Prof|Inc|Corp|Ltd|Co|vs|No|Dept|Est|Fig|Ph\.D|[A-Z])\.)\s*$",
    re.IGNORECASE,
)


def _split_sentences(text: str) -> list[str]:
    txt = (text or "").strip()
    if not txt:
        return []
    dot = "\x00"
    protected = _ABBREV_RE.sub(lambda m: m.group(0).replace(".", dot), txt)
    protected = re.sub(r"(?<=\d)\.(?=\d)", dot, protected)
    return [
        s.replace(dot, ".").strip()
        for s in re.split(r'(?:(?<=[.!?])|(?<=[.!?]["”’\)\]]))\s+', protected)
        if s.strip()
    ]


def sanitize_card_summary(text: str) -> str:
    s = strip_markdown(text or "")
    s = re.sub(r"\[([^\]]+)\]\((?:/(?:alerts|guides)/[^)]+)\)", r"\1", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\btells The Reg\b", "reported", s, flags=re.I)
    s = _CARD_LEAK_RE.sub("", s).strip(" ,;|-–—")
    s = re.sub(r"([.!?])\s*\.", r"\1", s)
    return s


def _trim_at_clause(text: str, max_len: int, min_prefix: int = 85) -> str:
    """Trim over-length text at a clean clause boundary ending with a period."""
    if len(text) <= max_len:
        return text
    window = text[:max_len]
    dangling_re = re.compile(r"\b(?:a|an|the|and|or|but|for|nor|of|in|on|at|to|from|by|with|as|into|onto|upon|per|via|than|that|which|who|whom|whose|where|when|while|after|before|during|under|over|between|among|through|about|around|against|without|within)\s*$", re.I)
    best = ""
    for sep in ("; ", " — ", " – ", ": ", ", "):
        idx = window.rfind(sep)
        if idx >= min_prefix:
            cand = window[:idx].rstrip(" ,;:-–—")
            if len(cand) >= min_prefix and not dangling_re.search(cand) and not _BROKEN_ABBREV_END_RE.search(cand + "."):
                if len(cand) > len(best):
                    best = cand
    if best:
        return best if best[-1] in ".!?" else best + "."
    return ""


def make_card_summary(paragraphs: list[str], fallback: str = "", title: str = "", max_len: int = 155) -> str:
    lead = ""
    for p in paragraphs or []:
        t = sanitize_card_summary(str(p or ""))
        if t and not t.startswith(("## ", "### ")) and len(t) >= 35:
            lead = t
            break
    if not lead:
        lead = sanitize_card_summary(fallback) or sanitize_card_summary(title)
    if not lead:
        return ""
    sents = _split_sentences(lead)
    out = ""
    for sent in sents:
        sent = sent.strip()
        if not sent:
            continue
        cand = f"{out} {sent}".strip() if out else sent
        if len(cand) <= max_len:
            out = cand
            if len(out) >= 105:
                break
        else:
            break
    if not out:
        for p in paragraphs or []:
            t = sanitize_card_summary(str(p or ""))
            if not t or t.startswith(("## ", "### ")):
                continue
            for sent in _split_sentences(t):
                s = sent.strip()
                if 80 <= len(s) <= max_len:
                    out = s
                    break
            if out:
                break
    if not out:
        if len(lead) <= max_len:
            out = lead
        else:
            out = _trim_at_clause(lead, max_len) or (lead[: max_len - 1].rsplit(" ", 1)[0].rstrip(" ,;:-") + "…")
    if out and out[-1] not in ".!?…":
        if len(out) < max_len:
            out += "."
        else:
            out = _trim_at_clause(out, max_len) or (out[: max_len - 1].rsplit(" ", 1)[0].rstrip(" ,;:-") + "…")
    return out


def make_meta_description(preferred: str = "", paragraphs: list[str] | None = None, title: str = "", max_len: int = 155) -> str:
    """Return a clean, complete meta description strictly <= max_len characters."""
    pref = sanitize_card_summary(preferred)
    if pref and not pref.endswith(("…", "...")) and 50 <= len(pref) <= max_len and not (paragraphs and _BROKEN_ABBREV_END_RE.search(pref)):
        if pref[-1] not in ".!?…":
            if len(pref) < max_len:
                pref += "."
            else:
                pref = _trim_at_clause(pref, max_len) or (pref[: max_len - 1].rsplit(" ", 1)[0].rstrip(" ,;:-") + "…")
        return pref
    return make_card_summary(paragraphs or [], pref, title, max_len=max_len)


_META_BOILERPLATE_RE = re.compile(
    r"^(?:affected residents can monitor\b|for step-by-step kit sizing,\s*review our\b|see also our related readiness guide:)",
    re.IGNORECASE,
)


def fit_meta_description(
    preferred: str = "",
    paragraphs: list[str] | None = None,
    title: str = "",
    min_len: int = 140,
    max_len: int = 155,
) -> str:
    """Fit a clean meta description into [min_len, max_len] (140-155 chars) without unnecessary ellipsis."""
    text = sanitize_card_summary(preferred)
    if text and _META_BOILERPLATE_RE.search(text):
        text = ""
    body_pool: list[str] = []
    for p in paragraphs or []:
        clean = sanitize_card_summary(str(p or ""))
        if not clean or clean.startswith(("## ", "### ")):
            continue
        for sent in _split_sentences(clean):
            s = sent.strip()
            if len(s) >= 20 and not _META_BOILERPLATE_RE.search(s):
                body_pool.append(s)

    impact_pats = re.compile(r"(\$[\d,.]+|\d+(?:\.\d+)?%|\b\d{2,}\b|\bU\.S\.|\bAmerican|\bhousehold|\bgrid|\bpower|\bbill|\bfamil)", re.I)

    if (not text or len(text) < 40 or text.endswith(("…", "..."))) and body_pool:
        fitting_impact = [s for s in body_pool if 80 <= len(s) <= max_len and impact_pats.search(s)]
        fitting_any = [s for s in body_pool if 80 <= len(s) <= max_len]
        if fitting_impact:
            text = fitting_impact[0]
        elif fitting_any:
            text = fitting_any[0]
        else:
            impact_sents = [s for s in body_pool if impact_pats.search(s)]
            text = impact_sents[0] if impact_sents else body_pool[0]
    elif not text:
        text = sanitize_card_summary(title)

    if len(text) < min_len:
        for sent in body_pool:
            if sent in text:
                continue
            cand = f"{text.rstrip('.')} — {sent}" if text and text[-1] not in ".!?" else f"{text} {sent}".strip()
            if len(cand) <= max_len:
                text = cand
                if len(text) >= min_len:
                    break

    if len(text) < 95:
        suffix = " Practical U.S. household steps, power and safety baselines."
        if len(text) + len(suffix) <= max_len:
            text = text.rstrip(".") + "." + suffix if text and text[-1] not in ".!?" else text + suffix

    if len(text) > max_len:
        fitting_impact = [s for s in body_pool if 80 <= len(s) <= max_len and impact_pats.search(s)]
        fitting_any = [s for s in body_pool if 80 <= len(s) <= max_len]
        if fitting_impact:
            text = fitting_impact[0]
        elif fitting_any:
            text = fitting_any[0]
        else:
            clause_cut = _trim_at_clause(text, max_len)
            if clause_cut:
                text = clause_cut
            else:
                trimmed = text[: max_len - 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
                text = (trimmed + "…") if trimmed else text[: max_len - 1] + "…"
    elif text and text[-1] not in ".!?…" and len(text) < max_len:
        text += "."
    return text[:max_len]


def _compile_patterns(patterns: tuple[str, ...]) -> tuple[re.Pattern, ...]:
    return tuple(re.compile(p, re.IGNORECASE) for p in patterns)


PRIORITY_US_MILITARY_PATTERNS = _compile_patterns((
    r"\bu\.?s\.?\s+(?:military|army|navy|air\s+force|marine\s+corps|marines|coast\s+guard|space\s+force|national\s+guard|troops|forces|defense)\b",
    r"\bpentagon\b",
    r"\bdepartment\s+of\s+defense\b",
    r"\bdod\b",
    r"\bveterans?\b",
    r"\bveterans\s+affairs\b",
    r"\bva\s+(?:benefits|hospital|healthcare|clinic|disability)\b",
    r"\bjoint\s+chiefs\b",
    r"\bcentcom\b",
    r"\bindopacom\b",
    r"\bnorad\b",
    r"\buss\s+[a-z]+\b",
    r"\baircraft\s+carrier\b",
    r"\bfighter\s+jet\b",
    r"\bf-(?:16|22|35)\b",
    r"\bb-(?:2|52)\b",
    r"\bstealth\s+bomber\b",
    r"\bnavy\s+(?:ship|destroyer|submarine|fleet)\b",
    r"\bmilitary\s+(?:base|history|aid|strike|operation|budget)\b",
    r"\bactive\s+duty\b",
    r"\bservice\s+members?\b",
    r"\bmedal\s+of\s+honor\b",
    r"\bpurple\s+heart\b",
    r"\barlington\s+national\s+cemetery\b",
    r"\bmemorial\s+day\b",
    r"\bveterans\s+day\b",
    r"\bpearl\s+harbor\b",
    r"\bd-day\b",
    r"\bworld\s+war\s+(?:ii|2|i|1)\b",
    r"\bvietnam\s+war\b",
    r"\bkorean\s+war\b",
    r"\bcold\s+war\b",
    r"\bairstrike\b",
    r"\bmissile\s+defense\b",
    r"\bndaa\b",
    r"\bwest\s+point\b",
    r"\bfort\s+(?:liberty|bragg|cavazos|hood|campbell|moore|benning)\b",
))

PRIORITY_US_POLITICS_LEGAL_PATTERNS = _compile_patterns((
    r"\bwhite\s+house\b",
    r"\boval\s+office\b",
    r"\bu\.?s\.?\s+(?:senate|house|congress|supreme\s+court|justice\s+department|attorney\s+general|constitution)\b",
    r"\bsenate\b",
    r"\bcongress\b",
    r"\bcongressional\b",
    r"\bcapitol\s+hill\b",
    r"\blawmakers?\b",
    r"\bsenators?\b",
    r"\bhouse\s+speaker\b",
    r"\bdoj\b",
    r"\bdepartment\s+of\s+justice\b",
    r"\bsupreme\s+court\b",
    r"\bscotus\b",
    r"\bfederal\s+(?:court|judge|prosecutors?|indictment|ruling|appeals?|law|agency|government|shutdown|reserve)\b",
    r"\battorney\s+general\b",
    r"\bfbi\b",
    r"\bdhs\b",
    r"\bhomeland\s+security\b",
    r"\bice\s+(?:raids?|agents?|enforcement)\b",
    r"\bborder\s+(?:patrol|security|bill|wall)\b",
    r"\bexecutive\s+order\b",
    r"\bimpeach(?:ment)?\b",
    r"\bsubpoena\b",
    r"\bindict(?:ed|ment)\b",
    r"\bconstitutional\b",
    r"\bfirst\s+amendment\b",
    r"\bsecond\s+amendment\b",
    r"\btariff(?:s)?\b",
    r"\bsanctions?\b",
    r"\btrump\b",
    r"\bbiden\b",
    r"\bvance\b",
    r"\bgop\b",
    r"\brepublicans?\b",
    r"\bdemocrats?\b",
    r"\bmidterm\b",
    r"\bpresidential\s+(?:race|election|order|campaign)\b",
))

PRIORITY_SEVERE_WEATHER_GRID_PATTERNS = _compile_patterns((
    r"\bsevere\s+weather\b",
    r"\bwinter\s+storm\b",
    r"\bblizzard\b",
    r"\bice\s+storm\b",
    r"\bsnowstorm\b",
    r"\bnor'?easter\b",
    r"\barctic\s+blast\b",
    r"\bpolar\s+vortex\b",
    r"\bfreeze\s+warning\b",
    r"\bwind\s+chill\b",
    r"\btornado(?:es)?\b",
    r"\btwister\b",
    r"\bhurricane\b",
    r"\btropical\s+storm\b",
    r"\bstorm\s+surge\b",
    r"\bflash\s+flood(?:ing|s)?\b",
    r"\bflood\s+warning\b",
    r"\bwildfire(?:s)?\b",
    r"\bred\s+flag\s+warning\b",
    r"\bheat\s*wave\b",
    r"\bexcessive\s+heat\b",
    r"\bearthquake\b",
    r"\btsunami\b",
    r"\bhailstorm\b",
    r"\bderecho\b",
    r"\bpower\s+outage(?:s)?\b",
    r"\bblackout(?:s)?\b",
    r"\brolling\s+blackout(?:s)?\b",
    r"\bpower\s+grid\b",
    r"\belectric\s+grid\b",
    r"\bgrid\s+(?:failure|strain|emergency|collapse|reliability|operator)\b",
    r"\bercot\b",
    r"\bnerc\b",
    r"\bferc\b",
    r"\bnoaa\b",
    r"\bnational\s+weather\s+service\b",
    r"\bnws\b",
    r"\bfema\b",
    r"\bevacuation(?:s)?\b",
    r"\bstate\s+of\s+emergency\b",
    r"\bboil\s+water\b",
    r"\bsubstation\b",
    r"\bwithout\s+power\b",
    r"\butility\s+(?:rate|bills?|outage|emergency)\b",
))

DEMOTE_SPORT_ENTERTAINMENT_PATTERNS = _compile_patterns((
    r"\bnfl\b",
    r"\bnba\b",
    r"\bmlb\b",
    r"\bnhl\b",
    r"\bmls\b",
    r"\bncaa\b",
    r"\bufc\b",
    r"\bpga\b",
    r"\bfifa\b",
    r"\bpremier\s+league\b",
    r"\bchampions\s+league\b",
    r"\bworld\s+cup\b",
    r"\bolympics?\b",
    r"\bsuper\s+bowl\b",
    r"\bworld\s+series\b",
    r"\bplayoffs?\b",
    r"\bquarterback\b",
    r"\bpitcher(?:s)?\b",
    r"\btouchdown\b",
    r"\bhome\s+run\b",
    r"\bgoalkeeper\b",
    r"\btransfer\s+window\b",
    r"\btennis\b",
    r"\bwimbledon\b",
    r"\bgolf\b",
    r"\bcricket\b",
    r"\brugby\b",
    r"\bformula\s+1\b",
    r"\bf1\s+race\b",
    r"\bcelebrity\b",
    r"\bhollywood\b",
    r"\bbox\s+office\b",
    r"\boscars?\b",
    r"\bgrammys?\b",
    r"\bemmys?\b",
    r"\bred\s+carpet\b",
    r"\balbum\s+review\b",
    r"\bmovie\s+review\b",
    r"\btv\s+review\b",
    r"\bconcert\s+tour\b",
    r"\bpop\s+star\b",
    r"\breality\s+tv\b",
    r"\bkardashian\b",
    r"\btaylor\s+swift\b",
    r"\bbroadway\b",
    r"\bfashion\s+week\b",
    r"\bmet\s+gala\b",
    r"\bbook\s+review\b",
    r"\bvideo\s+game\s+review\b",
    r"\bstreaming\s+guide\b",
))

DEMOTE_MINOR_LOCAL_PATTERNS = _compile_patterns((
    r"\blocal\s+(?:council|bakery|restaurant|cafe|park|library|museum|festival|parade|fair)\b",
    r"\bcity\s+council\b",
    r"\btown\s+hall\b",
    r"\bschool\s+board\b",
    r"\bpta\b",
    r"\bribbon\s+cutting\b",
    r"\bcharity\s+run\b",
    r"\bbake\s+sale\b",
    r"\bpet\s+adoption\b",
    r"\bdog\s+show\b",
    r"\bcat\s+video\b",
    r"\brecipes?\b",
    r"\bkids['’]?\s+meals?\b",
    r"\bgift\s+guide\b",
    r"\bhoroscope\b",
    r"\bcrossword\b",
    r"\bwordle\b",
    r"\bdaily\s+quiz\b",
    r"\bretirement\s+party\b",
    r"\bhigh\s+school\s+(?:band|prom|team)\b",
    r"\bcounty\s+fair\b",
    r"\bfarmers['’]?\s+market\b",
    r"\bparking\s+meter\b",
    r"\bpothole\b",
    r"\bhoa\b",
    r"\bhomeowners\s+association\b",
    r"faces\s+a\s+new\s+challenge:\s+retirement",
))

DEMOTE_FOREIGN_LOCAL_PATTERNS = _compile_patterns((
    r"\bcornwall\b",
    r"\byorkshire\b",
    r"\bmanchester\b",
    r"\bbirmingham\b",
    r"\bscotland\b",
    r"\bwales\b",
    r"\bnhs\s+trust\b",
    r"\bcouncil\s+tax\b",
    r"\btube\s+strike\b",
    r"\brail\s+strike\s+in\s+uk\b",
))

_CATEGORY_BASELINES = {
    "US & Canada": 4.0,
    "Earth": 4.0,
    "Business": 1.0,
    "World": 1.0,
    "Innovation": 0.0,
    "Culture": -20.0,
    "Sport": -20.0,
    "Sports": -20.0,
    "Entertainment": -20.0,
    "Lifestyle": -20.0,
}

_SECONDARY_CATS = {"Culture", "Sport", "Sports", "Entertainment", "Lifestyle"}

PILLAR_US_WEATHER_EMERGENCY_PATTERNS = _compile_patterns((
    r"\bsevere\s+weather\b", r"\bwinter\s+storm\b", r"\bblizzard\b", r"\bice\s+storm\b",
    r"\bsnowstorm\b", r"\bnor'?easter\b", r"\barctic\s+blast\b", r"\bpolar\s+vortex\b",
    r"\bfreeze\s+warning\b", r"\bwind\s+chill\b", r"\btornado(?:es)?\b", r"\btwister\b",
    r"\bhurricane\b", r"\btropical\s+storm\b", r"\bstorm\s+surge\b", r"\bflash\s+flood(?:ing|s)?\b",
    r"\bflood\s+warning\b", r"\bwildfire(?:s)?\b", r"\bred\s+flag\s+warning\b",
    r"\bheat\s*wave\b", r"\bexcessive\s+heat\b", r"\bearthquake\b", r"\btsunami\b",
    r"\bderecho\b", r"\bnoaa\b", r"\bnational\s+weather\s+service\b", r"\bnws\b",
    r"\bfema\b", r"\bevacuation(?:s)?\b", r"\bstate\s+of\s+emergency\b", r"\bboil\s+water\b",
    r"\bpreparedness\b", r"\b72-hour\b", r"\breadiness\b",
))

PILLAR_POWER_GRID_INFRA_PATTERNS = _compile_patterns((
    r"\bpower\s+outage(?:s)?\b", r"\bblackout(?:s)?\b", r"\brolling\s+blackout(?:s)?\b",
    r"\bpower\s+grid\b", r"\belectric\s+grid\b", r"\bgrid\s+(?:failure|strain|emergency|collapse|reliability|operator)\b",
    r"\bercot\b", r"\bnerc\b", r"\bferc\b", r"\bpjm\b", r"\bcaiso\b", r"\bsubstation\b",
    r"\btransformer\b", r"\butility\s+(?:rate|bills?|outage|emergency)\b",
    r"\btransmission\s+line\b", r"\benergy\s+storage\b", r"\bbattery\s+storage\b",
    r"\bpower\s+plant\b", r"\beia\b", r"\bdoe\b", r"\bpipeline\b", r"\bwater\s+main\b",
    r"\bbridge\s+(?:collapse|repair|closure)\b", r"\brail\s+infrastructure\b", r"\bwithout\s+power\b",
))

PILLAR_US_ECONOMY_HOUSEHOLD_PATTERNS = _compile_patterns((
    r"\binflation\b", r"\bcpi\b", r"\bfederal\s+reserve\b", r"\bfed\s+(?:rate|chair|cut|hike|meeting)\b",
    r"\binterest\s+rate(?:s)?\b", r"\bmortgage\s+rate(?:s)?\b", r"\bhousing\s+(?:prices?|market|costs?)\b",
    r"\bhome\s+prices?\b", r"\brent\s+(?:prices?|increase|hike)\b",
    r"\b(?:grocery|food|gas|fuel|energy|electricity)\s+prices?\b", r"\bcost\s+of\s+living\b",
    r"\bhousehold\s+(?:budget|debt|income|spending)\b", r"\btariff(?:s)?\b",
    r"\bjobs\s+report\b", r"\bunemployment\b", r"\blayoffs?\b", r"\bwages?\b",
    r"\bsocial\s+security\b", r"\bmedicare\b", r"\bmedicaid\b", r"\birs\b",
    r"\btax(?:es)?\b", r"\bcredit\s+card\s+debt\b", r"\bconsumer\s+spending\b",
    r"\brecession\b", r"\bwall\s+street\b", r"\bs&p\s+500\b", r"\btreasury\s+yield\b",
    r"\bu\.?s\.?\s+economy\b",
))

PILLAR_US_TECH_AI_CYBER_PATTERNS = _compile_patterns((
    r"\bartificial\s+intelligence\b", r"\bai\s+(?:model|regulation|safety|chip|agent|boom|datacenter|data\s+center)\b",
    r"\bopenai\b", r"\banthropic\b", r"\bgoogle\b", r"\bmeta\b", r"\bmicrosoft\b",
    r"\bapple\b", r"\bnvidia\b", r"\bamazon\b", r"\bsemiconductor(?:s)?\b", r"\bchip\s+export\b",
    r"\bdata\s+center(?:s)?\b", r"\bcybersecurity\b", r"\bcyberattack(?:s)?\b", r"\bransomware\b",
    r"\bdata\s+breach\b", r"\bzero-day\b", r"\bcisa\b", r"\bfcc\b", r"\bftc\b",
    r"\bantitrust\b", r"\bprivacy\b", r"\bcloud\s+outage\b", r"\bautonomous\s+vehicle(?:s)?\b",
    r"\bspacex\b", r"\bnasa\b", r"\bquantum\s+computing\b",
))

HARD_REJECT_OFFTOPIC_PATTERNS = (
    DEMOTE_SPORT_ENTERTAINMENT_PATTERNS
    + DEMOTE_MINOR_LOCAL_PATTERNS
    + DEMOTE_FOREIGN_LOCAL_PATTERNS
    + _compile_patterns((
        r"\bzoo\b", r"\bpanda\b", r"\bkoala\b", r"\bkangaroo\b", r"\bpenguin\b",
        r"\bsnails?\b", r"\btigers?\b", r"\belephants?\b", r"\bdormouse\b", r"\botters?\b",
        r"\bsalmon\b", r"\bbison\b", r"\bwolves\b", r"\bwolf\b", r"\biguanas?\b",
        r"\bdolphins?\b", r"\bwhales?\b", r"\bseabirds?\b", r"\bchicks\b", r"\bwildlife\b",
        r"\bcoralsweek\b", r"\bseafood\b", r"\brecreational\s+fishing\b",
        r"\bdavid\s+attenborough\b", r"\bchildren['’]?s\s+book\b", r"\bsea\s+creatures\b",
        r"\bskeletons?\b", r"\barchaeolog\w*\b", r"\bfossils?\b", r"\bdinosaurs?\b",
        r"\btower\s+of\s+london\b", r"\bmeteor\s+shower\b", r"\blife\s+beyond\s+earth\b",
        r"\bghost\s+particles\b", r"\bspace\s+telescope\b", r"\bearly\s+humans\b",
        r"\bndis\b", r"\bmyefo\b", r"\bjim\s+chalmers\b", r"\baustralia(?:n)?\b",
        r"\btasmania\w*\b", r"\bbom\s+website\b", r"\bgreat\s+britain\b",
        r"\briver\s+thames\b", r"\bholyhead\b", r"\bmet\s+office\b", r"\bengland\b",
        r"\buk\s+(?:temperate|climate)\b", r"\biceland\b", r"\bpoland\b",
        r"\bnepal\b", r"\bindia(?:n)?\b", r"\bguardian\s+readers\b",
        r"\bcharity\s+appeal\b", r"\bbaaja\s+law\b", r"\btest\s+noaa\b",
        r"\bviral\s+video\b", r"\btiktok\s+trend\b", r"\broyal\s+family\b",
        r"\bprince\s+harry\b", r"\bmeghan\s+markle\b", r"\bkate\s+middleton\b",
        r"\beurovision\b", r"\blove\s+island\b", r"\bdating\b",
        r"\bcomedian\b", r"\btv\s+hoax\b", r"\bprank\b", r"\btruman\s+show\b",
        r"\bshark\s+attack\b", r"\bbutchery\b", r"\buntitled\s+goose\b", r"\bspider-verse\b",
    ))
)

US_GEO_ENTITY_PATTERNS = _compile_patterns((
    r"\bu\.?s\.?\b", r"\bunited\s+states\b", r"\bamerican(?:s)?\b", r"\bwashington\b",
    r"\bcongress\b", r"\bsenate\b", r"\bwhite\s+house\b", r"\bfederal\b", r"\bfed\b",
    r"\bnoaa\b", r"\bnws\b", r"\bfema\b", r"\bdoe\b", r"\beia\b", r"\bcisa\b",
    r"\bfcc\b", r"\bftc\b", r"\bnasa\b", r"\birs\b", r"\bpentagon\b", r"\bercot\b",
    r"\bcaiso\b", r"\bpjm\b", r"\bcalifornia\b", r"\btexas\b", r"\bflorida\b",
    r"\bnew\s+york\b", r"\bwall\s+street\b", r"\bopenai\b", r"\bnvidia\b",
    r"\bapple\b", r"\bgoogle\b", r"\bmicrosoft\b", r"\bamazon\b", r"\bmeta\b", r"\bspacex\b",
))

_NON_US_SOURCES = {"BBC World", "BBC Business", "BBC Science", "The Guardian", "The Register"}


def _count_pattern_hits(text: str, patterns: tuple[re.Pattern, ...]) -> int:
    if not text:
        return 0
    return sum(1 for pat in patterns if pat.search(text))


def is_eligible_core_niche(item: dict) -> tuple[bool, list[str], str]:
    """Hard niche gate: only allow the 4 core U.S. pillars; reject off-topic fluff."""
    cat = str(item.get("category") or "World").strip()
    if cat in _SECONDARY_CATS:
        return False, [], "secondary_category"
    title = str(item.get("title") or "")
    summary = str(item.get("summary") or "")
    combined = f"{title} {summary}".strip()
    if _count_pattern_hits(combined, HARD_REJECT_OFFTOPIC_PATTERNS) > 0:
        return False, [], "offtopic_fluff"

    matched_pillars: list[str] = []
    for name, pats in (
        ("us_weather_emergency", PILLAR_US_WEATHER_EMERGENCY_PATTERNS),
        ("power_grid_infra", PILLAR_POWER_GRID_INFRA_PATTERNS),
        ("us_economy_household", PILLAR_US_ECONOMY_HOUSEHOLD_PATTERNS),
        ("us_tech_ai_cyber", PILLAR_US_TECH_AI_CYBER_PATTERNS),
    ):
        if _count_pattern_hits(combined, pats) > 0:
            matched_pillars.append(name)

    if not matched_pillars:
        return False, [], "no_core_pillar"

    src = str(item.get("source") or "").strip()
    if src in _NON_US_SOURCES and cat in ("World", "Earth"):
        has_us = _count_pattern_hits(combined, US_GEO_ENTITY_PATTERNS) > 0
        if cat == "Earth":
            has_us_weather = bool(re.search(r"\b(?:el\s+ni[nñ]o|hurricane|tornado|wildfire|power\s+grid|blackout|atlantic|pacific)\b", combined, re.I))
            if not (has_us or has_us_weather):
                return False, [], "non_us_scope"
        elif not has_us:
            return False, [], "non_us_scope"

    return True, matched_pillars, "ok"


def is_offtopic_earth_junk(item: dict) -> bool:
    """Return True if an Earth item is wildlife/archaeology/foreign-politics fluff."""
    if str(item.get("category") or "").strip() != "Earth":
        return False
    title = str(item.get("title") or "")
    summary = str(item.get("summary") or "")
    combined = f"{title} {summary}".strip()
    if _count_pattern_hits(combined, HARD_REJECT_OFFTOPIC_PATTERNS) > 0:
        return True
    src = str(item.get("source") or "").strip()
    if src in _NON_US_SOURCES:
        has_us = _count_pattern_hits(combined, US_GEO_ENTITY_PATTERNS) > 0
        has_us_weather = bool(re.search(r"\b(?:el\s+ni[nñ]o|hurricane|tornado|wildfire|power\s+grid|blackout|atlantic|pacific)\b", combined, re.I))
        if not (has_us or has_us_weather):
            return True
    return False


UNIVERSAL_JUNK_PATTERNS = _compile_patterns((
    # Animals / wildlife fluff / archaeology / fossils
    r"\belephants?\b",
    r"\belephant\s+butchery\b",
    r"\bbutchery\b",
    r"\bzoo\b",
    r"\bpanda\b",
    r"\bkoala\b",
    r"\bkangaroo\b",
    r"\bpenguin\b",
    r"\bsnails?\b",
    r"\btigers?\b",
    r"\bdormouse\b",
    r"\botters?\b",
    r"\bdolphins?\b",
    r"\bwhales?\b",
    r"\bseabirds?\b",
    r"\bshark\s+attack\b",
    r"\bdinosaurs?\b",
    r"\bfossils?\b",
    r"\barchaeolog\w*\b",
    r"\bearly\s+humans\b",
    r"\bancient\s+skeletons?\b",
    # Entertainment / comedy / hoax / celebrity / games / lifestyle magazine
    r"\bcomedian\b",
    r"\btv\s+hoax\b",
    r"\bprank\b",
    r"\btruman\s+show\b",
    r"\bcelebrity\b",
    r"\bcelebrities\b",
    r"\bmichael\s+caine\b",
    r"\bhollywood\b",
    r"\bemmys?\b",
    r"\boscars?\b",
    r"\blove\s+island\b",
    r"\beurovision\b",
    r"\bkids['’]?\s+meals?\b",
    r"\buntitled\s+goose(?:\s+game)?\b",
    r"\bspider-verse\b",
    r"\bnew\s+movie\s+supervillain\b",
    r"faces\s+a\s+new\s+challenge:\s+retirement",
    r"\bwork\s+socials?\b",
    r"\bchristmas\s+part(?:y|ies)\b",
    r"\bpackaging\s+is\s+becoming\s+collectable\b",
    # Pure sports
    r"\bpremier\s+league\b",
    r"\bsix\s+nations\b",
    r"\baustralian\s+open\b",
    r"\bman\s+city\b",
    r"\bmanchester\s+(?:united|city)\b",
    r"\barteta\b",
    r"\bpochettino\b",
    r"\bfernandes\b",
    r"\bmcilroy\b",
    r"\bguardians\s+pitchers?\b",
    r"\bnfl\s+game\b",
))

_UNIVERSAL_EXEMPT_PATTERNS = _compile_patterns((
    # US national security / defense
    r"\bnational\s+security\b",
    r"\bpentagon\b",
    r"\bu\.?s\.?\s+(?:military|army|navy|air\s+force|defense|intelligence)\b",
    r"\bdepartment\s+of\s+defense\b",
    r"\bhomeland\s+security\b",
    # Cyber breach / cybersecurity
    r"\bcyber\s*attack\w*\b",
    r"\bcyber\s*breach\w*\b",
    r"\bcybersecurity\b",
    r"\bdata\s+breach\b",
    r"\bransomware\b",
    r"\bzero-day\b",
    r"\bhack\s+exposes\b",
    r"\bbreached\b",
    r"\bsecurity\s+researcher\b",
    r"\bcisa\b",
    # Power grid
    r"\bpower\s+grid\b",
    r"\belectric\s+grid\b",
    r"\bpower\s+outage(?:s)?\b",
    r"\bblackout(?:s)?\b",
    r"\bercot\b",
    r"\bnerc\b",
    r"\bferc\b",
    # Severe weather
    r"\bsevere\s+weather\b",
    r"\bwinter\s+storm\b",
    r"\bblizzard\b",
    r"\btornado(?:es)?\b",
    r"\bhurricane\b",
    r"\bwildfire(?:s)?\b",
    r"\bflash\s+flood(?:ing|s)?\b",
    r"\bfema\b",
    r"\bnoaa\b",
    r"\bnational\s+weather\s+service\b",
    # SpaceX
    r"\bspacex\b",
))


def is_universal_offtopic_junk(item: dict) -> bool:
    """Return True if an item is off-topic junk across any category, unless exempt."""
    cat = str(item.get("category") or "").strip()
    title = str(item.get("title") or "")
    summary = str(item.get("summary") or "")
    combined = f"{title} {summary}".strip()
    if _count_pattern_hits(combined, _UNIVERSAL_EXEMPT_PATTERNS) > 0:
        return False
    if cat in {"Sport", "Culture"}:
        return True
    if _count_pattern_hits(combined, UNIVERSAL_JUNK_PATTERNS) > 0:
        return True
    return False


def score_article_priority(item: dict, now_ts: float | None = None) -> dict:
    """Score an article candidate across the 4 core U.S. pillars."""
    title = str(item.get("title") or "")
    summary = str(item.get("summary") or "")
    category = str(item.get("category") or "World")
    combined = f"{title} {summary}".strip()

    total_score = _CATEGORY_BASELINES.get(category, 0.0)
    matched_pillars: list[str] = []
    demote_tags: list[str] = []

    pillar_specs = (
        ("us_weather_emergency", PILLAR_US_WEATHER_EMERGENCY_PATTERNS, 30.0, 6.0, 48.0),
        ("power_grid_infra", PILLAR_POWER_GRID_INFRA_PATTERNS, 30.0, 6.0, 48.0),
        ("us_economy_household", PILLAR_US_ECONOMY_HOUSEHOLD_PATTERNS, 28.0, 5.0, 44.0),
        ("us_tech_ai_cyber", PILLAR_US_TECH_AI_CYBER_PATTERNS, 26.0, 5.0, 42.0),
    )
    for name, patterns, base_w, step_w, cap_w in pillar_specs:
        title_hits = _count_pattern_hits(title, patterns)
        total_hits = _count_pattern_hits(combined, patterns)
        if total_hits > 0:
            matched_pillars.append(name)
            pillar_score = min(cap_w, base_w + (total_hits - 1) * step_w)
            if title_hits > 0:
                pillar_score += 4.0
            total_score += pillar_score

    sport_hits = _count_pattern_hits(combined, DEMOTE_SPORT_ENTERTAINMENT_PATTERNS)
    if category in _SECONDARY_CATS or sport_hits > 0:
        demote_tags.append("sport_entertainment")
        if sport_hits > 0:
            kw_pen = min(36.0, 22.0 + (sport_hits - 1) * 5.0)
            if category in _SECONDARY_CATS:
                # Category baseline already applies -20.0; cap combined penalty at -48.0.
                kw_pen = min(kw_pen, 28.0)
            total_score -= kw_pen

    local_hits = _count_pattern_hits(combined, DEMOTE_MINOR_LOCAL_PATTERNS)
    if local_hits > 0:
        demote_tags.append("minor_local_fluff")
        local_pen = min(28.0, 18.0 + (local_hits - 1) * 4.0)
        if matched_pillars:
            local_pen *= 0.5
        total_score -= local_pen

    if not matched_pillars:
        foreign_hits = _count_pattern_hits(combined, DEMOTE_FOREIGN_LOCAL_PATTERNS)
        if foreign_hits > 0:
            demote_tags.append("foreign_local")
            total_score -= 12.0

    ts = parse_iso_ts(str(item.get("published_at") or ""))
    if ts is not None:
        ref_ts = now_ts if now_ts is not None else time.time()
        age_hours = max(0.0, (ref_ts - ts) / 3600.0)
        recency_bonus = max(0.0, 12.0 - age_hours * 0.35)
    else:
        recency_bonus = 6.0
    total_score += recency_bonus

    return {
        "score": round(total_score, 2),
        "is_priority": bool(matched_pillars),
        "is_demoted": bool(demote_tags) and not bool(matched_pillars),
        "pillars": matched_pillars,
        "demotions": demote_tags,
    }


def is_core_pillar_article(article: dict | None, rep: dict | None = None) -> bool:
    """Return True if an article belongs to MWN's 4 core U.S. editorial pillars."""
    art = article if isinstance(article, dict) else {}
    rep_obj = rep if isinstance(rep, dict) else {}
    if rep_obj.get("evergreen_seo") or rep_obj.get("niche_seo"):
        return True
    cat = str(art.get("category") or rep_obj.get("category") or "").strip()
    if cat in {"Readiness", "Personal Finance"}:
        return True
    title = str(art.get("title") or rep_obj.get("seo_title") or "")
    summary = str(art.get("summary") or rep_obj.get("meta_description") or "")
    paras = rep_obj.get("paragraphs") or []
    body_sample = " ".join(str(p or "") for p in paras[:3])
    combined = f"{title} {summary} {body_sample}".strip()
    if is_universal_offtopic_junk({"category": cat, "title": title, "summary": summary}):
        # Allow household-budget / grid stories even if a secondary keyword appears.
        household_hits = _count_pattern_hits(
            combined,
            PILLAR_US_ECONOMY_HOUSEHOLD_PATTERNS + PILLAR_POWER_GRID_INFRA_PATTERNS,
        )
        if household_hits == 0:
            return False
    pillar_patterns = (
        PILLAR_US_WEATHER_EMERGENCY_PATTERNS
        + PILLAR_POWER_GRID_INFRA_PATTERNS
        + PILLAR_US_ECONOMY_HOUSEHOLD_PATTERNS
        + PILLAR_US_TECH_AI_CYBER_PATTERNS
    )
    return _count_pattern_hits(combined, pillar_patterns) > 0


def _lookup_gsc_page_row(
    path_or_url: str,
    gsc_pages_map: dict[str, dict] | None,
) -> dict | None:
    if not gsc_pages_map or not path_or_url:
        return None
    raw = str(path_or_url).strip()
    candidates = [raw]
    if raw.startswith("https://") or raw.startswith("http://"):
        parsed_path = "/" + raw.split("://", 1)[1].split("/", 1)[-1] if "/" in raw.split("://", 1)[1] else "/"
        candidates.append(parsed_path)
    else:
        norm = "/" + raw.lstrip("/")
        candidates.append(norm)
        candidates.append(f"https://mwnwire.live{norm}")
    for key in candidates:
        row = gsc_pages_map.get(key)
        if isinstance(row, dict):
            return row
    return None


def should_protect_from_noindex(
    path_or_url: str,
    article: dict | None,
    rep: dict | None,
    gsc_pages_map: dict[str, dict] | None,
) -> tuple[bool, str]:
    """Block automatic noindex pruning when a core-pillar page has active GSC performance."""
    if not is_core_pillar_article(article, rep):
        return False, ""
    row = _lookup_gsc_page_row(path_or_url, gsc_pages_map)
    if not row:
        return False, ""
    clicks = int(row.get("clicks") or 0)
    impressions = int(row.get("impressions") or 0)
    position = float(row.get("position") or 999.0)
    if clicks >= 1 or (impressions >= 10 and position <= 15.0):
        return True, "core_pillar_gsc_active"
    return False, ""


def mark_article_noindex(
    articles_map: dict,
    url: str,
    reason: str,
    *,
    article_meta: dict | None = None,
    path: str = "",
    gsc_pages_map: dict[str, dict] | None = None,
) -> bool:
    """Set noindex=True on an article record unless protected by core-pillar GSC guardrail."""
    rep = articles_map.get(url)
    if not isinstance(rep, dict):
        return False
    protected, _ = should_protect_from_noindex(path or url, article_meta, rep, gsc_pages_map)
    if protected:
        return False
    rep["noindex"] = True
    rep["noindex_reason"] = str(reason or "pruned")
    return True


DEFAULT_SEO_INDEX_WHITELIST_PATH = Path("data/seo_index_whitelist.json")
_LOCAL_ANTI_ORIGINS = frozenset({"local_anti", "evergreen_seo", "niche_seo", "pillar"})


def normalize_article_path(path_or_url: str) -> str:
    """Normalize a local or absolute article URL/path to '/articles/<slug>.html'."""
    raw = str(path_or_url or "").strip()
    if not raw:
        return ""
    if "://" in raw:
        after_scheme = raw.split("://", 1)[1]
        raw = "/" + after_scheme.split("/", 1)[1] if "/" in after_scheme else "/"
    raw = raw.split("?", 1)[0].split("#", 1)[0].strip()
    if not raw:
        return ""
    return "/" + raw.lstrip("/")


def load_seo_index_whitelist(path: Path | None = None) -> set[str]:
    """Load static GSC-active /articles/*.html whitelist paths without cross-repo or API calls."""
    target = path or DEFAULT_SEO_INDEX_WHITELIST_PATH
    if not target.exists():
        return set()
    try:
        data = json.loads(target.read_text(encoding="utf-8-sig"))
    except Exception:
        return set()
    raw_items = data.get("paths") if isinstance(data, dict) else data
    if not isinstance(raw_items, list):
        return set()
    out: set[str] = set()
    for item in raw_items:
        norm = normalize_article_path(str(item or ""))
        if norm.startswith("/articles/") and norm.endswith(".html"):
            out.add(norm)
    return out


def is_pillar_or_evergreen_article(article: dict | None, rep: dict | None = None) -> tuple[bool, str]:
    """Return (True, reason) for Evergreen/Niche/Readiness/local-Anti pillar articles."""
    art = article if isinstance(article, dict) else {}
    rep_obj = rep if isinstance(rep, dict) else {}
    if rep_obj.get("evergreen_seo"):
        return True, "evergreen_seo"
    if rep_obj.get("niche_seo"):
        return True, "niche_seo"
    if str(rep_obj.get("schema_type") or "").strip() == "Article":
        return True, "schema_article"
    cat = str(art.get("category") or rep_obj.get("category") or "").strip().lower()
    if cat == "readiness":
        return True, "readiness_pillar"
    art_url = str(art.get("url") or "").strip().lower()
    if art_url.startswith("https://mwnwire.live/") or art_url.startswith("http://mwnwire.live/"):
        return True, "local_anti_seo"
    origin = str(rep_obj.get("article_origin") or "").strip().lower()
    if origin in _LOCAL_ANTI_ORIGINS:
        return True, "local_anti_origin"
    return False, ""


def classify_article_indexability(
    article: dict | None,
    rep: dict | None,
    rel_path: str = "",
    whitelist_paths: set[str] | None = None,
) -> tuple[bool, str]:
    """Classify whether an article gets 'index, follow' + sitemap inclusion or 'noindex, follow'."""
    rep_obj = rep if isinstance(rep, dict) else {}
    if rep_obj.get("noindex"):
        return False, "legacy_noindex"
    is_pillar, reason = is_pillar_or_evergreen_article(article, rep_obj)
    if is_pillar:
        return True, reason
    norm_path = normalize_article_path(rel_path)
    if whitelist_paths and norm_path and norm_path in whitelist_paths:
        return True, "gsc_whitelist"
    if rep_obj.get("seo_indexable") is True:
        return True, "explicit_indexable"
    return False, "wire_summary_noindex"

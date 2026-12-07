#!/usr/bin/env python3
"""Shared editorial quality gate, anti-AI-slop filter, 72-hour topic dedup, and Gemini JSON rotation."""
import json
import re
import time
import urllib.error
import urllib.request
from datetime import datetime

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
    re.compile(r"\[(?:insert|source|citation|link|name|date|tbd|todo|placeholder|your [^\]]+)[^\]]*\]", re.IGNORECASE),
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
    """Strip inline markdown artifacts while preserving leading '## ', '- ', '* '."""
    s = (text or "").strip()
    prefix = ""
    for pfx in ("## ", "- ", "* "):
        if s.startswith(pfx):
            prefix = pfx
            s = s[len(pfx):]
            break
    s = re.sub(r"\*\*(.+?)\*\*", r"\1", s)
    s = re.sub(r"__(.+?)__", r"\1", s)
    s = re.sub(r"`([^`]+)`", r"\1", s)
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


def check_article_quality(
    paragraphs: list[str],
    *,
    min_words: int,
    require_source: str | None = None,
    extra_sources: list[str] | None = None,
    min_paragraphs: int = 3,
) -> list[str]:
    """Return list of quality-gate failure reasons; empty list means PASS."""
    reasons: list[str] = []
    clean_paras = [p.strip() for p in (paragraphs or []) if p and p.strip()]
    if len(clean_paras) < min_paragraphs:
        reasons.append(f"too few paragraphs ({len(clean_paras)} < {min_paragraphs})")
        return reasons

    joined = " ".join(clean_paras)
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

    lead_low = clean_paras[0].lower()
    if any(lead_low.startswith(pfx) for pfx in _THROAT_CLEARING_PREFIXES):
        reasons.append("vague throat-clearing lead in paragraph 1")

    if require_source:
        first_two = " ".join(clean_paras[:2])
        candidates = [require_source] + list(extra_sources or [])
        if not any(_source_mentioned(first_two, s) for s in candidates if s):
            reasons.append(f"missing source attribution ({require_source}) in paragraphs 1-2")

    last_para = clean_paras[-1]
    matched_closings = [label for label, pat in _BANNED_CLOSING_PATTERNS if pat.search(last_para)]
    if matched_closings:
        reasons.append(
            f"formulaic closing cliché in final paragraph: {', '.join(matched_closings[:3])} "
            "(end with a concrete fact, stakeholder reaction, or specific upcoming date/decision instead)"
        )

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


DEFAULT_GEMINI_MODELS = ("gemini-3-flash-preview", "gemini-2.5-flash", "gemini-2.5-flash-lite")


def build_model_chain(primary_model: str) -> list[str]:
    """Return deduplicated Gemini model fallback chain starting with primary_model."""
    return list(dict.fromkeys([m for m in (primary_model, *DEFAULT_GEMINI_MODELS) if m]))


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
        start_key = state[1] if temp_model_idx == state[0] else 0
        key_idx = start_key
        overloaded_5xx = False
        while key_idx < len(api_keys):
            key = api_keys[key_idx]
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
            req = urllib.request.Request(
                url,
                data=payload_bytes,
                method="POST",
                headers={"Content-Type": "application/json", "User-Agent": ua},
            )
            hit_5xx = False
            for attempt in range(1, 4):
                try:
                    with urllib.request.urlopen(req, timeout=timeout) as resp:
                        data = json.loads(resp.read().decode("utf-8"))
                    raw = data["candidates"][0]["content"]["parts"][0]["text"]
                    return json.loads(raw)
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
                        print(f"[{pfx}MODEL-SKIP] {model} returned HTTP {e.code}, falling back...")
                        key_idx = len(api_keys)
                        break
                    raise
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


def sanitize_card_summary(text: str) -> str:
    s = strip_markdown(text or "")
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\btells The Reg\b", "reported", s, flags=re.I)
    s = _CARD_LEAK_RE.sub("", s).strip(" ,;|-–—")
    s = re.sub(r"([.!?])\s*\.", r"\1", s)
    return s


def make_card_summary(paragraphs: list[str], fallback: str = "", title: str = "", max_len: int = 190) -> str:
    lead = ""
    for p in paragraphs or []:
        t = sanitize_card_summary(str(p or ""))
        if t and not t.startswith("## ") and len(t) >= 35:
            lead = t
            break
    if not lead:
        lead = sanitize_card_summary(fallback) or sanitize_card_summary(title)
    if not lead:
        return ""
    sents = re.split(r"(?<=[.!?])\s+", lead)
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
        if len(lead) <= max_len:
            out = lead
        else:
            out = lead[: max_len - 1].rsplit(" ", 1)[0].rstrip(" ,;:-") + "…"
    if out and out[-1] not in ".!?…":
        out += "."
    return out

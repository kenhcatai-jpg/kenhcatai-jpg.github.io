#!/usr/bin/env python3
"""
Automated Newsroom Article Writer for MWN (runs in GitHub Actions).
- 7 distinct human journalist personas by category (no robotic cookie-cutter template)
- Dynamic 3-5 paragraph structure with "Why it matters" U.S. reader angle
- Strict anti-AI cliché rules + 100% factual grounding (never invents quotes/stats)
- Permanent article archive (no 120-article cap)
- Multi-key rotation via GEMINI_API_KEYS on gemini-4-hydrogen (fallback 3.8-flash -> 3.6-flash -> 3.5-flash-lite)
"""
import argparse
import json
import os
import random
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
import editorial_guard as eg
import ga4_learning
import media_engine

RAW_KEYS = os.environ.get("GEMINI_API_KEYS", "") or os.environ.get("GEMINI_API_KEY", "")
API_KEYS = list(dict.fromkeys(k.strip() for k in RAW_KEYS.split(",") if k.strip()))
MODEL = os.environ.get("GEMINI_MODEL", "gemini-4-hydrogen")
MODEL_CHAIN = eg.build_model_chain(MODEL)
MAX_NEW_PER_RUN = int(os.environ.get("MAX_NEW_ARTICLES", "2"))
MAX_DAILY_ARTICLES = int(os.environ.get("MAX_DAILY_ARTICLES", "18"))
MAX_SECONDARY_PER_RUN = int(os.environ.get("MAX_SECONDARY_ARTICLES", "0"))
CORE_CATEGORIES = ("Readiness", "Personal Finance", "Earth", "US & Canada", "Business", "Innovation", "World")
SECONDARY_CATEGORIES = ()
WEB_HEALTH_URL = "https://raw.githubusercontent.com/kenhcatai-jpg/mwn-reels-studio/main/data/web_health.json"
WINNING_STRATEGY_URL = "https://raw.githubusercontent.com/kenhcatai-jpg/mwn-reels-studio/main/data/winning_strategy.json"

_DEFAULT_OPS_RULES = {
    "seo_rules": {"internal_links_per_article": 2},
    "gemini_prompt_directives": {
        "article_structure": (
            "Lead with concrete U.S. impact, include state/household specifics, "
            "write plain prose without raw markdown links or bracket placeholders (internal links are injected programmatically), "
            "and never fabricate statistics or quotes."
        ),
    },
}


def load_ops_rules() -> dict:
    for cand in (
        Path("data/web_ops_rules.json"),
        Path(__file__).resolve().parent.parent / "data" / "web_ops_rules.json",
    ):
        try:
            if cand.exists():
                data = json.loads(cand.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
        except Exception:
            continue
    return dict(_DEFAULT_OPS_RULES)


OPS_RULES = load_ops_rules()
ARTICLE_STRUCTURE_DIRECTIVE = str(
    (OPS_RULES.get("gemini_prompt_directives") or {}).get("article_structure")
    or _DEFAULT_OPS_RULES["gemini_prompt_directives"]["article_structure"]
).strip()
INTERNAL_LINKS_PER_ARTICLE = max(
    0,
    int((OPS_RULES.get("seo_rules") or {}).get("internal_links_per_article", 2)),
)

PERSONAS = {
    "US & Canada": (
        "Hannah Caldwell · MWN National Policy Desk",
        "Write like a veteran Washington political & national correspondent. Lead with the sharpest concrete development, "
        "cut out bureaucratic jargon, and explain plainly what this means for ordinary Americans or the political balance in Congress."
    ),
    "Personal Finance": (
        "Claire Vance · MWN Personal Finance & Economy Desk",
        "Write like a trusted U.S. consumer finance editor. Focus on household utility bills, homeowners/flood insurance deductibles, "
        "emergency savings buffers, and concrete dollar impacts for American families without hype."
    ),
    "Business": (
        "Claire Vance · MWN Personal Finance & Economy Desk",
        "Write like a Wall Street Journal / Bloomberg markets reporter. Focus on money flows, corporate pressure, and how "
        "the shift hits everyday U.S. households, jobs, or investors. Keep sentences tight and grounded."
    ),
    "Innovation": (
        "Marcus Lin · MWN Tech & Security Desk",
        "Write like a sharp Silicon Valley tech & privacy reporter. Cut through corporate PR spin, highlight the real trade-off "
        "for consumers, engineers, or national security, and use concrete, plainspoken verbs."
    ),
    "Earth": (
        "Daniel Mercer · MWN Readiness & Infrastructure Desk",
        "Write like a calm, authoritative U.S. weather, energy, and infrastructure reporter. Explain the real-world physical stakes—"
        "power grids, roads, supply chains, and household preparedness—without sensationalism."
    ),
    "Readiness": (
        "Daniel Mercer · MWN Readiness & Infrastructure Desk",
        "Write like a senior U.S. grid and emergency-preparedness editor grounded in FEMA, NWS, CDC, and DOE/EIA standards."
    ),
    "World": (
        "David Kowalski · MWN Global Affairs Desk",
        "Write like a seasoned international correspondent. Connect the breaking event to the broader "
        "geopolitical chessboard and U.S. energy/market stakes in clear, understated prose."
    ),
}



def fetch_top_read_signals() -> list[str]:
    """Pull Top-3 most-read live article titles (>= 10 views, non-stub) from GoatCounter web_health.json."""
    try:
        req = urllib.request.Request(WEB_HEALTH_URL, headers={"User-Agent": "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"})
        with urllib.request.urlopen(req, timeout=10) as r:
            d = json.loads(r.read().decode("utf-8"))
        pages = d.get("traffic", {}).get("top_pages", [])
        clean_titles: list[str] = []
        for p in pages:
            if "/articles/" not in p.get("path", ""):
                continue
            if int(p.get("views") or 0) < 10:
                continue
            raw_title = (p.get("title") or "").strip()
            clean_title = re.sub(r"\s*[\u2014\-]\s*MWN\s*$", "", raw_title).strip()
            if clean_title and not eg.is_stub_title(clean_title):
                clean_titles.append(clean_title)
            if len(clean_titles) >= 3:
                break
        return clean_titles
    except Exception:
        return []


def fetch_reels_winning_signals() -> dict:
    """Pull winning Reels hooks/categories from mwn-reels-studio winning_strategy.json."""
    try:
        req = urllib.request.Request(WINNING_STRATEGY_URL, headers={"User-Agent": "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"})
        with urllib.request.urlopen(req, timeout=10) as r:
            d = json.loads(r.read().decode("utf-8"))
        hooks = [
            h.strip() for h in (d.get("top_hooks") or [])
            if isinstance(h, str) and h.strip() and not eg.is_stub_title(h.strip())
        ][:3]
        cats = [c.strip() for c in (d.get("top_categories") or []) if isinstance(c, str) and c.strip()][:3]
        style = str(d.get("top_caption_style") or "").strip()
        return {"top_hooks": hooks, "top_categories": cats, "top_caption_style": style}
    except Exception:
        return {}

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


def _clean_source_name(src: str) -> str:
    s = (src or "").strip()
    if "· via " in s:
        s = s.split("· via ")[-1].strip()
    return s or "the reporting outlet"


def _parse_iso_ts(val: str) -> float | None:
    if not val:
        return None
    try:
        return datetime.fromisoformat(val.replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def _sig_tokens(title: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", (title or "").lower())
    return {w for w in words if len(w) >= 4 and w not in _TITLE_STOPWORDS}


def _entity_tokens(title: str) -> set[str]:
    words = re.findall(r"\b[A-Z][A-Za-z0-9'-]{2,}\b", title or "")
    return {w.lower() for w in words if w not in _ENTITY_SKIP}


def find_corroborating_sources(target: dict, all_articles: list[dict], max_extra: int = 2) -> list[dict]:
    """Conservatively find up to max_extra other outlets covering the exact same event."""
    t_url = target.get("url") or ""
    t_src = _clean_source_name(target.get("source", "")).lower()
    t_ts = _parse_iso_ts(target.get("published_at", ""))
    sig_t = _sig_tokens(target.get("title", ""))
    ent_t = _entity_tokens(target.get("title", ""))
    if len(sig_t) < 3 or t_ts is None:
        return []

    matches: list[tuple[tuple[float, int, int], dict]] = []
    seen_sources = {t_src}
    for cand in all_articles:
        c_url = cand.get("url") or ""
        if not c_url or c_url == t_url:
            continue
        c_src = _clean_source_name(cand.get("source", "")).lower()
        if not c_src or c_src in seen_sources:
            continue
        c_ts = _parse_iso_ts(cand.get("published_at", ""))
        if c_ts is None or abs(t_ts - c_ts) > 36 * 3600:
            continue
        sig_o = _sig_tokens(cand.get("title", ""))
        if len(sig_o) < 3:
            continue
        shared_sig = sig_t & sig_o
        union_sig = sig_t | sig_o
        jaccard = len(shared_sig) / len(union_sig) if union_sig else 0.0
        min_len = min(len(sig_t), len(sig_o))
        overlap_ratio = len(shared_sig) / min_len if min_len else 0.0
        if not (jaccard >= 0.42 or (len(shared_sig) >= 4 and overlap_ratio >= 0.55)):
            continue
        ent_o = _entity_tokens(cand.get("title", ""))
        shared_ent = ent_t & ent_o
        if ent_t and ent_o:
            if not shared_ent:
                continue
            if len(ent_t) >= 2 and len(shared_ent) < 2 and jaccard < 0.50:
                continue
        seen_sources.add(c_src)
        matches.append(((jaccard, len(shared_ent), len(shared_sig)), cand))

    matches.sort(key=lambda x: x[0], reverse=True)
    return [m[1] for m in matches[:max_extra]]


def build_system_prompt(
    category: str,
    target_paras: int,
    primary_source: str,
    extra_source_names: list[str] | None = None,
    top_signals: list[str] | None = None,
    reels_signals: dict | None = None,
    ga4_style_hint: str = "",
    word_range: tuple[int, int] = (480, 650),
) -> str:
    byline_hint, voice_guide = PERSONAS.get(category, PERSONAS["World"])
    sig_parts: list[str] = []
    if top_signals:
        sig_parts.append("Reader Interest Signal (high-traffic articles on MWN — match this clarity and practical angle): " + "; ".join(top_signals))
    if reels_signals and reels_signals.get("top_hooks"):
        sig_parts.append("Social Reels Winning Hooks (angles driving strong U.S. engagement): " + "; ".join(reels_signals["top_hooks"]))
    if ga4_style_hint:
        sig_parts.append(ga4_style_hint)
    sig_line = ("\n".join(sig_parts) + "\n") if sig_parts else ""
    if extra_source_names:
        all_outlets = ", ".join([primary_source] + extra_source_names)
        attr_rule = (
            f"2. Synthesize ONLY overlapping, verified facts across the provided outlets ({all_outlets}) in your own original voice. "
            f'Include natural in-text attribution in paragraph 1 or 2 (e.g., "according to {primary_source} and {extra_source_names[0]}"). '
            "Never blend uncertain details or invent facts not present in the input."
        )
    else:
        attr_rule = (
            f'2. Include natural in-text attribution to the primary outlet in paragraph 1 or 2 '
            f'(e.g., "according to {primary_source}" or "as reported by {primary_source}").'
        )
    return f"""You are a senior human journalist at an independent American newsroom ({byline_hint}).
Voice & Angle: {voice_guide}
{f"Ops Structure Directive: {ARTICLE_STRUCTURE_DIRECTIVE}" if ARTICLE_STRUCTURE_DIRECTIVE else ""}
{sig_line}
Write an in-depth, original U.S. newsroom report ({word_range[0]} to {word_range[1]} words total) based ONLY on the provided headline, source, category, and Source Context.

REQUIRED STRUCTURE (use exact "## " section headings as separate strings in the "paragraphs" array):
- Element 1 (Lead paragraph, NO heading): A crisp 1-2 sentence American newsroom lead (~35-45 words) stating the sharpest concrete development, named entity/number, and source attribution immediately.
- Element 2: "## What Happened"
- Elements 3-4 (or 3-5): 2 to 3 grounded factual paragraphs detailing what occurred, who is involved, and verified context strictly from the input.
- Next: "## Why It Matters for U.S. Households"
- Next 2 elements: 2 substantive analytical paragraphs explaining practical implications for U.S. households, wallets, power grids, safety, or technology using accurate general context without inventing any numbers.
- Next: "## Key Takeaways & Practical Checklist"
- Next 3-4 elements: 3 to 4 concrete bullet strings starting with "- " giving actionable takeaways or checklist steps for U.S. readers.
- Final element: 1 concise closing paragraph ending with a concrete next milestone, policy/market trade-off, or stakeholder decision—NEVER open the final paragraph with "Watch for...", "Attention now turns/shifts...", "All eyes...", or "The focus shifts...".

STRICT EDITORIAL RULES:
1. NEVER invent quotes, statistics, dates, polling numbers, or names not present in the input. NEVER use direct quotation marks ("...") unless quoting exact words from the input. NEVER introduce numbers, dollar amounts, or percentages in the Lead or "What Happened" section that are not in the input. You may add accurate, concise general context that helps a U.S. reader understand why the story matters.
{attr_rule}
3. Mix short punchy sentences (8-12 words) with fuller analytical ones, using active voice and concrete verbs. No inline markdown (**bold**, __italic__, `code`) inside paragraphs. Never write markdown links ([text](url)), URLs, or bracket placeholders ([internal link], [Title]).
4. Strictly BANNED AI clichés: never use "delve", "tapestry", "landscape", "underscore", "testament", "pivotal", "crucial", "game-changer", "moreover", "furthermore", "paramount", "realm", "empower", "in conclusion", "in today's fast-paced world", "it is worth noting", "remains to be seen", "a stark reminder", "navigating the complexities", or "raises important questions".
5. Return ONLY valid JSON with keys: "byline" (use "{byline_hint}"), "read_time" (e.g. "3 min read" or "4 min read"), "paragraphs" (array of strings matching the structure above, totaling {word_range[0]}-{word_range[1]} words), and optional "faqs" (an array of exactly 2 objects {{"q": "...", "a": "..."}} containing realistic questions U.S. readers search about this story and concise 1-2 sentence answers strictly grounded in the input with no invented statistics or numbers).
"""


def generate_article(
    item: dict,
    key_idx: list[int],
    top_signals: list[str] | None = None,
    extra_sources: list[dict] | None = None,
    reels_signals: dict | None = None,
    status_out: dict | None = None,
    ga4_style_hint: str = "",
) -> dict | None:
    target_paras = random.choice([4, 4, 5])
    primary_source = _clean_source_name(item.get("source", ""))
    extra_names = [_clean_source_name(s.get("source", "")) for s in (extra_sources or [])]
    primary_context = (item.get("raw_context") or item.get("summary") or "").strip()
    is_rich = len(extra_sources or []) >= 1 or len(primary_context) >= 320
    word_range = (480, 650) if is_rich else (360, 460)
    tier_label = "rich" if is_rich else "standard"
    if status_out is not None:
        status_out["tier"] = tier_label
        status_out["context_len"] = len(primary_context)

    sys_prompt = build_system_prompt(
        item.get("category", "World"),
        target_paras,
        primary_source,
        extra_names,
        top_signals,
        reels_signals,
        ga4_style_hint=ga4_style_hint,
        word_range=word_range,
    )
    base_user_text = (
        f"Category: {item['category']}\n"
        f"Source: {primary_source}\n"
        f"Headline: {item['title']}\n"
        f"Source Context: {primary_context}\n"
    )
    for idx, ex in enumerate(extra_sources or [], 1):
        ex_ctx = (ex.get("raw_context") or ex.get("summary") or "").strip()
        base_user_text += (
            f"\nCorroborating Source {idx}: {_clean_source_name(ex.get('source', ''))}\n"
            f"Headline {idx}: {ex.get('title', '')}\n"
            f"Source Context {idx}: {ex_ctx}\n"
        )

    retry_feedback = ""
    for attempt in range(2):
        user_text = base_user_text if not retry_feedback else (
            base_user_text + f"\nREVISION REQUIRED — fix these issues from the previous draft: {retry_feedback}\n"
        )
        payload = json.dumps({
            "systemInstruction": {"parts": [{"text": sys_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_text}]}],
            "generationConfig": {"temperature": 0.72, "maxOutputTokens": 16384, "responseMimeType": "application/json"},
        }).encode("utf-8")

        parsed = eg.call_gemini_json(payload, API_KEYS, MODEL_CHAIN, key_idx, timeout=50)

        if not parsed or not isinstance(parsed.get("paragraphs"), list):
            if status_out is not None:
                status_out["reason"] = "quota_exhausted" if key_idx[0] >= len(MODEL_CHAIN) else "empty_or_invalid_json"
            return None

        paras = [eg.strip_markdown(str(p)) for p in parsed["paragraphs"] if str(p).strip()]
        target_min = (450 if is_rich else 350) if attempt == 0 else (380 if is_rich else 350)
        failures = eg.check_article_quality(
            paras,
            min_words=target_min,
            require_source=primary_source,
            extra_sources=extra_names,
            min_paragraphs=6,
            source_text=base_user_text,
        )
        if not failures:
            word_count = sum(len(re.sub(r"^(?:###?\s+|[-*]\s+)", "", p).split()) for p in paras)
            if status_out is not None:
                status_out["attempts"] = attempt + 1
                status_out["word_count"] = word_count
            byline_default = PERSONAS.get(item.get("category", "World"), PERSONAS["World"])[0]
            clean_faqs: list[dict[str, str]] = []
            raw_faqs = parsed.get("faqs")
            if isinstance(raw_faqs, list):
                for fq in raw_faqs:
                    if not isinstance(fq, dict):
                        continue
                    q_txt = eg.strip_markdown(str(fq.get("q") or fq.get("question") or "")).strip()
                    a_txt = eg.strip_markdown(str(fq.get("a") or fq.get("answer") or "")).strip()
                    if q_txt and a_txt:
                        clean_faqs.append({"q": q_txt, "a": a_txt})
                    if len(clean_faqs) >= 2:
                        break
            return {
                "byline": str(parsed.get("byline") or byline_default),
                "read_time": f"{max(3, round(word_count / 200))} min read",
                "paragraphs": paras,
                "faqs": clean_faqs,
                "written_at": datetime.now(timezone.utc).isoformat(),
            }
        if status_out is not None and any("quote" in f or "unverified number" in f for f in failures):
            status_out["fact_check_hit"] = True
            status_out["fact_check_reasons"] = [f for f in failures if "quote" in f or "unverified number" in f]
        if attempt == 0:
            retry_feedback = "; ".join(failures)
            print(f"[QUALITY-RETRY] {item['title'][:55]} | {retry_feedback}")
        else:
            print(f"[QUALITY-REJECT] {item['title'][:55]} | {'; '.join(failures)}")
            if status_out is not None:
                status_out["reason"] = "quality_reject"
            return None
    return None


def get_secondary_rotation(news_articles: list[dict], articles_map: dict, drafts: dict) -> tuple[str, ...]:
    """Alternate between Culture and Sport based on the most recently written/held secondary item."""
    latest_ts = -1.0
    latest_cat = ""
    by_url = {a.get("url"): a for a in news_articles if a.get("url")}
    for url, rep in articles_map.items():
        if not isinstance(rep, dict):
            continue
        item = by_url.get(url)
        if not item:
            continue
        cat = item.get("category", "")
        if cat not in SECONDARY_CATEGORIES:
            continue
        ts = eg.parse_iso_ts(rep.get("written_at") or item.get("published_at") or "")
        if ts is not None and ts > latest_ts:
            latest_ts = ts
            latest_cat = cat
    for d in drafts.values():
        if not isinstance(d, dict) or not isinstance(d.get("item"), dict):
            continue
        cat = d["item"].get("category", "")
        if cat not in SECONDARY_CATEGORIES:
            continue
        ts = float(d.get("held_at") or 0)
        if ts > latest_ts:
            latest_ts = ts
            latest_cat = cat
    if latest_cat == "Culture":
        return ("Sport", "Culture")
    return ("Culture", "Sport")


def prioritize_unwritten(
    unwritten: list[dict],
    secondary_order: tuple[str, ...] = SECONDARY_CATEGORIES,
    reserve_secondary: int = MAX_SECONDARY_PER_RUN,
    ga4_ctx: dict | None = None,
    max_slots: int = MAX_NEW_PER_RUN,
) -> list[dict]:
    """Rank unwritten candidates: Tier 1 U.S. priority pillars -> Tier 2 core round-robin -> Tier 3 demoted/secondary."""
    now_ts = time.time()
    scored_pairs: list[tuple[dict, dict]] = []
    for item in unwritten:
        sc = eg.score_article_priority(item, now_ts=now_ts)
        if ga4_ctx:
            sc["base_score"] = sc["score"]
            sc["score"] = ga4_learning.apply_ga4_score_adjustment(
                sc["score"], item.get("category", "World"), ga4_ctx
            )
        scored_pairs.append((item, sc))

    priority_tier: list[tuple[dict, dict]] = []
    core_buckets: dict[str, list[tuple[dict, dict]]] = {}
    demoted_core: list[tuple[dict, dict]] = []
    secondary_buckets: dict[str, list[tuple[dict, dict]]] = {}
    other_items: list[tuple[dict, dict]] = []

    for item, sc in scored_pairs:
        cat = item.get("category", "World")
        is_sec = cat in SECONDARY_CATEGORIES
        if sc["is_priority"] and ((not is_sec and sc["score"] >= 22.0) or (is_sec and sc["score"] >= 28.0)):
            priority_tier.append((item, sc))
        elif cat in CORE_CATEGORIES:
            if sc["is_demoted"]:
                demoted_core.append((item, sc))
            else:
                core_buckets.setdefault(cat, []).append((item, sc))
        elif is_sec:
            secondary_buckets.setdefault(cat, []).append((item, sc))
        else:
            other_items.append((item, sc))

    sort_key = lambda pair: (pair[1]["score"], pair[0].get("published_at") or "")
    priority_tier.sort(key=sort_key, reverse=True)
    for lst in core_buckets.values():
        lst.sort(key=sort_key, reverse=True)
    demoted_core.sort(key=sort_key, reverse=True)
    for lst in secondary_buckets.values():
        lst.sort(key=sort_key, reverse=True)
    other_items.sort(key=sort_key, reverse=True)

    ordered: list[dict] = [item for item, _ in priority_tier]

    core_queues = [core_buckets.get(c, []) for c in CORE_CATEGORIES]
    idx = 0
    while True:
        added = False
        for q in core_queues:
            if idx < len(q):
                ordered.append(q[idx][0])
                added = True
        if not added:
            break
        idx += 1

    ordered.extend(item for item, _ in demoted_core)
    for c in secondary_order:
        ordered.extend(item for item, _ in secondary_buckets.get(c, []))
    ordered.extend(item for item, _ in other_items)
    if ga4_ctx:
        ordered = ga4_learning.apply_learning_slot_policy(ordered, ga4_ctx, max_slots=max_slots)
    return ordered


def _select_related_article_link(
    item: dict,
    news_articles: list[dict],
    articles_map: dict,
    slugs_map: dict,
) -> dict | None:
    """Pick 1 latest published related article in the same category (or newest overall)."""
    cur_url = str(item.get("url") or "")
    cur_cat = str(item.get("category") or "").strip()
    cur_tokens = _sig_tokens(item.get("title", ""))

    same_cat: list[tuple[str, int, str, str]] = []
    any_cat: list[tuple[str, int, str, str]] = []

    for cand in news_articles or []:
        if not isinstance(cand, dict):
            continue
        c_url = str(cand.get("url") or "")
        if not c_url or c_url == cur_url or c_url not in articles_map:
            continue
        rel_slug = str(slugs_map.get(c_url) or "").strip().lstrip("/")
        if not (rel_slug.startswith("articles/") and rel_slug.endswith(".html")):
            continue
        c_title = str(cand.get("title") or "").strip()
        if not c_title or eg.is_stub_title(c_title):
            continue
        ts = str(cand.get("published_at") or (articles_map.get(c_url) or {}).get("written_at") or "")
        overlap = len(cur_tokens & _sig_tokens(c_title)) if cur_tokens else 0
        entry = (ts, overlap, "/" + rel_slug, c_title)
        if str(cand.get("category") or "").strip() == cur_cat:
            same_cat.append(entry)
        any_cat.append(entry)

    pool = same_cat or any_cat
    if not pool:
        return None
    pool.sort(key=lambda x: x[0], reverse=True)
    top_pool = pool[:10]
    best = max(top_pool, key=lambda x: (1 if x[1] > 0 else 0, x[1], x[0]))
    clean_title = re.sub(r"[\[\]]", "", best[3]).strip().rstrip(".!?")
    if len(clean_title) > 95:
        clean_title = clean_title[:92].rsplit(" ", 1)[0].rstrip(",;:-") + "…"
    return {
        "kind": "related_article",
        "href": best[2],
        "anchor": clean_title,
    }


def _select_alert_or_guide_link(item: dict, paragraphs: list[str]) -> dict | None:
    """Pick Readiness guide/hub/state alert ONLY for weather/grid/readiness stories; never force /alerts.html on unrelated news."""
    cat = str(item.get("category") or "").strip()
    full_text = " ".join([
        str(item.get("title") or ""),
        str(item.get("summary") or ""),
        " ".join(str(p or "") for p in (paragraphs or [])),
    ])
    has_emergency_ctx = bool(ga4_learning._LOCAL_EMERGENCY_CONTEXT_RE.search(full_text))

    # For unrelated AI / Business / World stories without weather/grid/emergency context, skip readiness/alerts links
    if cat not in ("Earth", "Readiness") and not has_emergency_ctx:
        return None

    # For Earth / US & Canada weather & grid stories, prioritize relevant /guides/*.html or Readiness Hub before generic alerts
    for guide_key, href, anchor, pat in ga4_learning.GUIDE_TARGETS:
        if pat.search(full_text):
            return {
                "kind": "guide",
                "matched": guide_key,
                "href": href,
                "anchor": anchor,
            }
    if cat in ("Earth", "Readiness", "US & Canada") and has_emergency_ctx:
        for state_name, href, pat in ga4_learning.US_STATE_ALERTS:
            if pat.search(full_text):
                return {
                    "kind": "state_alert",
                    "matched": state_name,
                    "href": href,
                    "anchor": f"live {state_name} weather alerts and 72-hour blackout checklist",
                }
        return {
            "kind": "readiness_hub",
            "matched": "readiness_hub",
            "href": "/readiness.html",
            "anchor": "U.S. household emergency readiness and blackout hub",
        }
    return None


def inject_contextual_internal_links(
    item: dict,
    paragraphs: list[str],
    news_articles: list[dict],
    articles_map: dict,
    slugs_map: dict,
    max_links: int = INTERNAL_LINKS_PER_ARTICLE,
) -> tuple[list[str], list[dict]]:
    """Inject up to max_links contextual internal links into prose body paragraphs without breaking structure."""
    if not paragraphs or max_links <= 0:
        return paragraphs, []
    prose_idxs = [
        i for i, p in enumerate(paragraphs)
        if i > 0 and str(p).strip() and not str(p).strip().startswith(("## ", "### ", "- ", "* ", "|"))
    ]
    if not prose_idxs:
        return paragraphs, []

    joined = " ".join(str(p) for p in paragraphs)
    candidates: list[dict] = []
    rel_link = _select_related_article_link(item, news_articles, articles_map, slugs_map)
    if rel_link and rel_link["href"] not in joined:
        candidates.append(rel_link)
    alert_link = _select_alert_or_guide_link(item, paragraphs)
    if alert_link and alert_link["href"] not in joined:
        candidates.append(alert_link)

    if not candidates:
        return paragraphs, []

    updated = list(paragraphs)
    inserted: list[dict] = []
    idx1 = prose_idxs[max(0, len(prose_idxs) // 2 - 1)]
    idx2 = prose_idxs[-1]
    if len(prose_idxs) >= 2 and idx2 == idx1:
        idx2 = prose_idxs[0] if idx1 != prose_idxs[0] else prose_idxs[-1]
    slot_indices = [idx1, idx2] if len(prose_idxs) >= 2 else [idx1]

    for slot_i, link_info in zip(slot_indices[:max_links], candidates[:max_links]):
        kind = link_info["kind"]
        anchor = link_info["anchor"]
        href = link_info["href"]
        if kind == "related_article":
            sentence = f"For related coverage, read our report on [{anchor}]({href})."
        elif kind == "state_alert":
            sentence = f"Affected residents can track local updates via our [{anchor}]({href})."
        elif kind == "guide":
            sentence = f"Households preparing for service disruptions can review our [{anchor}]({href})."
        elif kind == "readiness_hub":
            sentence = f"Readers preparing for grid or severe-weather disruptions can browse our [{anchor}]({href})."
        else:
            sentence = f"Readers nationwide can monitor federal advisories via our [{anchor}]({href})."
        updated[slot_i] = str(updated[slot_i]).rstrip() + " " + sentence
        inserted.append(link_info)

    return updated, inserted


def main():
    parser = argparse.ArgumentParser(description="MWN Automated Newsroom Article Writer")
    parser.add_argument("--dry-run", action="store_true", help="Generate sample article(s) without writing files")
    parser.add_argument("--dry-run-count", type=int, default=1, help="Number of articles to test in --dry-run mode")
    args = parser.parse_args()

    if not API_KEYS:
        print("No GEMINI_API_KEYS configured — skipping auto-article generation.")
        return
    print(f"[GEMINI] Loaded {len(API_KEYS)} unique Gemini API key(s) | models={MODEL_CHAIN}")

    news = json.loads(Path("data/news.json").read_text(encoding="utf-8"))
    art_path = Path("data/articles.json")
    articles_map = json.loads(art_path.read_text(encoding="utf-8")) if art_path.exists() else {}
    now_ts = time.time()
    written_last_24h = sum(
        1 for rep in articles_map.values()
        if isinstance(rep, dict) and (eg.parse_iso_ts(rep.get("written_at", "")) or 0) >= (now_ts - 86400)
    )
    effective_run_cap = min(MAX_NEW_PER_RUN, max(0, MAX_DAILY_ARTICLES - written_last_24h))
    print(f"[DAILY-CAP] written_24h={written_last_24h}/{MAX_DAILY_ARTICLES} | run_cap={effective_run_cap}")
    if not args.dry_run and effective_run_cap <= 0:
        print("[DAILY-CAP] Daily article cap reached — skipping generation.")
        return
    draft_path = media_engine.DRAFT_ARTICLES_PATH
    drafts: dict = {}
    if draft_path.exists():
        try:
            loaded_d = json.loads(draft_path.read_text(encoding="utf-8"))
            if isinstance(loaded_d, dict):
                drafts = loaded_d
        except Exception:
            drafts = {}
    now_ts = time.time()
    pruned_drafts = {
        k: v for k, v in drafts.items()
        if isinstance(v, dict) and (now_ts - float(v.get("held_at", now_ts))) <= 7 * 86400
    }
    drafts_changed = len(pruned_drafts) != len(drafts)
    drafts = pruned_drafts
    held_urls = {
        d.get("item", {}).get("url")
        for d in drafts.values()
        if isinstance(d.get("item"), dict) and d["item"].get("url")
    }

    top_signals = fetch_top_read_signals()
    if top_signals:
        print(f"[FEEDBACK] Loaded {len(top_signals)} high-traffic GoatCounter signals.")
    reels_signals = fetch_reels_winning_signals()
    if reels_signals.get("top_hooks"):
        print(f"[FEEDBACK] Loaded {len(reels_signals['top_hooks'])} Reels winning hooks.")
    slugs_path = Path("data/slugs.json")
    slugs_map = json.loads(slugs_path.read_text(encoding="utf-8")) if slugs_path.exists() else {}
    ga4_ctx = ga4_learning.load_ga4_learning_context(
        news.get("articles", []), articles_map, slugs_map
    )
    ga4_style_hint = ga4_learning.format_ga4_style_hint(ga4_ctx)
    print(
        f"[GA4-LEARN] mode={ga4_ctx['mode']} sessions_7d={ga4_ctx['total_sessions_7d']} "
        f"top_samples={len(ga4_ctx['top_duration_samples'])} avoid_bounce={len(ga4_ctx['avoid_bounce_samples'])}"
    )
    key_idx = [0, 0]
    written = 0
    held_count = 0
    internal_links_inserted = 0
    secondary_written = 0
    secondary_held = 0
    skipped_stub = 0
    skipped_dup_72h = 0
    skipped_secondary_cap = 0
    quality_rejected = 0
    api_errors = 0
    newly_held_urls: set[str] = set()
    covered_urls: set[str] = set()

    recent_topics: list[tuple[str, float | None]] = []
    for a in news.get("articles", []):
        u = a.get("url", "")
        if u in articles_map:
            ts = eg.parse_iso_ts(a.get("published_at") or articles_map[u].get("written_at", ""))
            recent_topics.append((a.get("title", ""), ts))
    for d in drafts.values():
        if isinstance(d, dict) and isinstance(d.get("item"), dict):
            it = d["item"]
            recent_topics.append((it.get("title", ""), eg.parse_iso_ts(it.get("published_at", "")) or float(d.get("held_at", now_ts))))

    sec_order = get_secondary_rotation(news.get("articles", []), articles_map, drafts)
    print(f"[SECONDARY-ROTATION] order={sec_order}")
    raw_unwritten = [a for a in news.get("articles", []) if a["url"] not in articles_map and a["url"] not in held_urls]
    eligible_unwritten = []
    skipped_offtopic = 0
    for cand in raw_unwritten:
        ok_niche, _, _ = eg.is_eligible_core_niche(cand)
        if ok_niche:
            eligible_unwritten.append(cand)
        else:
            skipped_offtopic += 1
    print(f"[NICHE-FILTER] eligible={len(eligible_unwritten)} skipped_offtopic={skipped_offtopic}")
    unwritten = prioritize_unwritten(
        eligible_unwritten,
        secondary_order=sec_order,
        reserve_secondary=MAX_SECONDARY_PER_RUN,
        ga4_ctx=ga4_ctx,
        max_slots=effective_run_cap or MAX_NEW_PER_RUN,
    )
    if args.dry_run:
        if not unwritten:
            print("[DRY-RUN] No eligible candidates found.")
            return
        sample_cands = unwritten[: max(1, args.dry_run_count)]
        passed_1st, passed_retry, rejected, fc_hits = 0, 0, 0, 0
        sample_printed = False
        for i, cand in enumerate(sample_cands, 1):
            _, pillars, _ = eg.is_eligible_core_niche(cand)
            extra_sources = find_corroborating_sources(cand, news.get("articles", []))
            st: dict = {}
            rep = generate_article(cand, key_idx, top_signals, extra_sources=extra_sources, reels_signals=reels_signals, status_out=st, ga4_style_hint=ga4_style_hint)
            if st.get("fact_check_hit"):
                fc_hits += 1
            if not rep:
                rejected += 1
                print(f"[DRY-RUN #{i}] REJECTED | tier={st.get('tier')} ctx={st.get('context_len')} | reason={st.get('reason')} | {cand.get('title', '')[:65]}")
                continue
            att = st.get("attempts", 1)
            if att == 1:
                passed_1st += 1
            else:
                passed_retry += 1
            wc = st.get("word_count", 0)
            print(f"[DRY-RUN #{i}] PASS (attempt={att}, fc_hit={bool(st.get('fact_check_hit'))}) | tier={st.get('tier')} ctx={st.get('context_len')} | words={wc} | pillars={pillars} | {cand.get('title', '')[:60]}")
            if not sample_printed:
                sample_printed = True
                print("\n--- SAMPLE ARTICLE EXCERPT ---")
                print(f"Title: {cand.get('title')}\nSource: {cand.get('source')} | Words: {wc}")
                for p in rep["paragraphs"]:
                    print(p)
                print("--- END SAMPLE ---\n")
        print(f"[DRY-RUN-STATS] total={len(sample_cands)} pass_1st={passed_1st} pass_retry={passed_retry} rejected={rejected} fact_check_hits={fc_hits}")
        return
    for rank_i, cand in enumerate(unwritten[:6], 1):
        sc = eg.score_article_priority(cand, now_ts=now_ts)
        tag = f"pillars={sc['pillars']}" if sc["pillars"] else (f"demoted={sc['demotions']}" if sc["demotions"] else "standard")
        print(f"[PRIORITY-RANK] #{rank_i} score={sc['score']} {tag} ({cand.get('category', 'World')}) {cand.get('title', '')[:60]}")
    for item in unwritten:
        if written >= effective_run_cap:
            break
        if key_idx[0] >= len(MODEL_CHAIN):
            print(f"[QUOTA-EXHAUSTED] All {len(API_KEYS)} Gemini API key(s) exhausted across {len(MODEL_CHAIN)} models.")
            break
        if item["url"] in covered_urls:
            continue
        cat = item.get("category", "World")
        if cat in SECONDARY_CATEGORIES and (secondary_written + secondary_held) >= MAX_SECONDARY_PER_RUN:
            skipped_secondary_cap += 1
            continue
        if eg.is_stub_title(item.get("title", "")):
            skipped_stub += 1
            print(f"[SKIP-STUB] {item.get('title', '')[:65]}")
            continue
        item_ts = eg.parse_iso_ts(item.get("published_at", ""))
        is_dup, matched = eg.is_duplicate_topic(item.get("title", ""), item_ts, recent_topics, window_hours=72.0)
        if is_dup:
            skipped_dup_72h += 1
            print(f"[SKIP-DUP-72H] {item['title'][:55]} ~ {matched[:55]}")
            continue
        try:
            extra_sources = find_corroborating_sources(item, news.get("articles", []))
            gen_status: dict = {}
            rep = generate_article(
                item,
                key_idx,
                top_signals,
                extra_sources=extra_sources,
                reels_signals=reels_signals,
                status_out=gen_status,
                ga4_style_hint=ga4_style_hint,
            )
            if not rep:
                if gen_status.get("reason") == "quality_reject":
                    quality_rejected += 1
                elif gen_status.get("reason") != "quota_exhausted":
                    api_errors += 1
            if rep:
                rep["article_origin"] = "wire_auto"
                rep["seo_indexable"] = False
                rep["paragraphs"], inserted_links = inject_contextual_internal_links(
                    item,
                    rep.get("paragraphs") or [],
                    news.get("articles", []),
                    articles_map,
                    slugs_map,
                )
                if inserted_links:
                    rep["internal_links"] = inserted_links
                    rep["internal_link"] = inserted_links[0]
                    internal_links_inserted += len(inserted_links)
                if extra_sources:
                    rep["corroborating_sources"] = [
                        {"source": _clean_source_name(s.get("source", "")), "url": s.get("url", "")}
                        for s in extra_sources
                        if s.get("url")
                    ]
                pub_img, credit, info = media_engine.ensure_clean_image(item, allow_fallback_card=False)
                cs = eg.make_card_summary(rep.get("paragraphs") or [], item.get("summary", ""), item.get("title", ""))
                if cs:
                    rep["card_summary"] = cs
                    item["card_summary"] = cs
                    item["summary"] = cs
                if info.get("is_fallback") or not pub_img or "graphic:" in (credit or "").lower() or "mwn editorial desk" in (credit or "").lower():
                    img_id = info.get("img_id") or ""
                    if img_id:
                        drafts[img_id] = {
                            "img_id": img_id,
                            "kind": "news",
                            "item": dict(item, image=""),
                            "report": rep,
                            "held_at": int(time.time()),
                            "reason": str(info.get("vision", "awaiting image"))[:160],
                        }
                        drafts_changed = True
                    newly_held_urls.add(item["url"])
                    held_count += 1
                    if cat in SECONDARY_CATEGORIES:
                        secondary_held += 1
                    print(f"[HELD-DRAFT] ({item['category']}) {item['title'][:65]} | awaiting image ({img_id})")
                else:
                    rep["image"] = pub_img
                    rep["image_credit"] = credit
                    for k in ("image_source_url", "image_license_name", "image_license_url"):
                        if info.get(k):
                            rep[k] = info[k]
                    articles_map[item["url"]] = rep
                    written += 1
                    if cat in SECONDARY_CATEGORIES:
                        secondary_written += 1
                    print(f"[WROTE] ({item['category']}) {item['title'][:65]} | {credit}")
                recent_topics.append((item["title"], item_ts))
                for ex in extra_sources:
                    if ex.get("url"):
                        covered_urls.add(ex["url"])
        except Exception as e:
            api_errors += 1
            print(f"[WARN] Failed {item['title'][:50]}: {e}")

    if drafts_changed or held_count > 0:
        draft_path.parent.mkdir(parents=True, exist_ok=True)
        draft_path.write_text(json.dumps(drafts, indent=2, ensure_ascii=False), encoding="utf-8")

    if written or held_count:
        if written:
            # Permanent archive: never drop older published SEO articles
            art_path.write_text(json.dumps(articles_map, indent=2, ensure_ascii=False), encoding="utf-8")
        # Immediately bubble newly written articles to the top of news.json sorted newest-first, excluding held drafts
        all_held = held_urls | newly_held_urls
        all_items = [x for x in news.get("articles", []) if x.get("url") not in all_held]
        written_items = [x for x in all_items if x.get("url") in articles_map]
        fresh_items = [x for x in all_items if x.get("url") not in articles_map]
        written_items.sort(key=lambda x: x.get("published_at") or "", reverse=True)
        fresh_items.sort(key=lambda x: (1 if x.get("image") else 0, x.get("published_at") or ""), reverse=True)
        news["articles"] = written_items + fresh_items
        Path("data/news.json").write_text(json.dumps(news, indent=2, ensure_ascii=False), encoding="utf-8")
    ga4_learning.write_learning_state(
        ga4_ctx,
        run_summary={
            "wrote": written,
            "held": held_count,
            "internal_links_inserted": internal_links_inserted,
            "candidates": len(unwritten),
        },
    )
    print(
        f"[SUMMARY] wrote={written} held={held_count} internal_links={internal_links_inserted} skip_stub={skipped_stub} "
        f"skip_dup72h={skipped_dup_72h} skip_sec_cap={skipped_secondary_cap} "
        f"quality_reject={quality_rejected} api_err={api_errors} "
        f"quota_exhausted={key_idx[0] >= len(MODEL_CHAIN)} | "
        f"archive={len(articles_map)} drafts={len(drafts)}"
    )
    if written == 0 and held_count == 0 and len(unwritten) > 0:
        print(f"[WARN] Zero articles written or held despite {len(unwritten)} unwritten candidates.")


if __name__ == "__main__":
    main()

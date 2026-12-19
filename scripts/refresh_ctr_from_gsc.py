#!/usr/bin/env python3
"""
Weekly GSC CTR Refresh for mwnwire.live.

Reads GSC metrics (local `data/gsc_metrics.json`, sibling
`../mwn-reels-studio/data/gsc_metrics.json`, or remote raw GitHub),
selects up to 3-5 qualifying near-page-1 low-CTR articles
(position 3.0..15.0, impressions >= 15, ctr < 1.5%, not refreshed
within the last 21 days via `data/ctr_refresh_log.json`),
generates cleaner search-intent `seo_title` (<= 60 chars) and
`meta_description` (<= 155 chars) aligned to top GSC queries without
altering slugs/URLs or article facts, updates `data/articles.json`,
and rebuilds static HTML cleanly via `build_seo.py`.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import build_seo as bs  # noqa: E402
import editorial_guard as eg  # noqa: E402

GSC_METRICS_URL = "https://raw.githubusercontent.com/kenhcatai-jpg/mwn-reels-studio/main/data/gsc_metrics.json"
LOCAL_GSC_PATH = Path("data/gsc_metrics.json")
SIBLING_GSC_PATH = Path("../mwn-reels-studio/data/gsc_metrics.json")
GSC_STRIKING_URL = "https://raw.githubusercontent.com/kenhcatai-jpg/mwn-reels-studio/main/data/gsc_striking_distance.json"
LOCAL_GSC_STRIKING_PATH = Path("data/gsc_striking_distance.json")
SIBLING_GSC_STRIKING_PATH = Path("../mwn-reels-studio/data/gsc_striking_distance.json")
ARTICLES_PATH = Path("data/articles.json")
NEWS_PATH = Path("data/news.json")
SLUGS_PATH = Path("data/slugs.json")
CTR_LOG_PATH = Path("data/ctr_refresh_log.json")

MIN_POSITION = 3.0
MAX_POSITION = 15.0
MIN_IMPRESSIONS = 15
MAX_CTR_PCT = 1.5
COOLDOWN_DAYS = 21
DEFAULT_MAX_PER_RUN = 5
MAX_SEO_TITLE_LEN = 60
MAX_META_DESC_LEN = 155

_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "over", "after",
    "amid", "says", "said", "will", "new", "more", "than", "about", "what", "when",
    "where", "why", "how", "who", "are", "was", "were", "has", "have", "had",
    "its", "their", "his", "her", "you", "your", "out", "now", "just", "here",
    "can", "could", "should", "would", "not", "but", "all", "one", "two",
    "mwn", "news", "report", "latest", "us", "u.s",
}

_SMALL_TITLE_WORDS = {"a", "an", "and", "as", "at", "but", "by", "for", "in", "of", "on", "or", "the", "to", "vs", "via"}


def _read_json_safe(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def _fetch_remote_json(url: str, timeout: int = 12) -> dict | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "MWN-CTR-Refresh/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def load_gsc_metrics(
    gsc_path: Path | None = None,
    fetch_remote: bool = True,
) -> dict | None:
    """Load the freshest valid GSC metrics payload from local, sibling, or remote source."""
    if gsc_path is not None:
        loaded = _read_json_safe(gsc_path, None)
        return loaded if isinstance(loaded, dict) else None

    candidates: list[dict] = []
    for p in (LOCAL_GSC_PATH, SIBLING_GSC_PATH):
        obj = _read_json_safe(p, None)
        if isinstance(obj, dict) and obj:
            candidates.append(obj)
    if fetch_remote:
        remote = _fetch_remote_json(GSC_METRICS_URL)
        if isinstance(remote, dict) and remote:
            candidates.append(remote)

    if not candidates:
        return None
    return max(
        candidates,
        key=lambda d: eg.parse_iso_ts(str(d.get("updated_at") or "")) or 0.0,
    )


def load_gsc_striking_distance(
    striking_path: Path | None = None,
    fetch_remote: bool = True,
) -> dict | None:
    """Load the freshest valid paired GSC striking-distance payload."""
    if striking_path is not None:
        loaded = _read_json_safe(striking_path, None)
        return loaded if isinstance(loaded, dict) else None

    candidates: list[dict] = []
    for p in (LOCAL_GSC_STRIKING_PATH, SIBLING_GSC_STRIKING_PATH):
        obj = _read_json_safe(p, None)
        if isinstance(obj, dict) and obj:
            candidates.append(obj)
    if fetch_remote:
        remote = _fetch_remote_json(GSC_STRIKING_URL)
        if isinstance(remote, dict) and remote:
            candidates.append(remote)

    if not candidates:
        return None
    return max(
        candidates,
        key=lambda d: eg.parse_iso_ts(str(d.get("updated_at") or "")) or 0.0,
    )


def extract_paired_queries_for_path(
    striking_data: dict | None,
    rel_path: str,
    top_k: int = 5,
) -> list[dict]:
    """Return exact paired GSC queries for a given article path, ordered by impressions then position."""
    if not isinstance(striking_data, dict):
        return []
    norm_target = "/" + str(rel_path or "").strip().lstrip("/")
    windows = striking_data.get("windows") if isinstance(striking_data.get("windows"), dict) else {}
    by_query: dict[str, dict] = {}
    for win_name in ("28d", "90d"):
        win_obj = windows.get(win_name)
        if not isinstance(win_obj, dict):
            continue
        for row in win_obj.get("pairs") or []:
            if not isinstance(row, dict):
                continue
            raw_p = str(row.get("path") or urllib.parse.urlparse(str(row.get("page") or "")).path or "").strip()
            norm_p = "/" + raw_p.lstrip("/")
            if norm_p != norm_target:
                continue
            q = re.sub(r"\s+", " ", str(row.get("query") or "").strip())
            if not q:
                continue
            key = q.lower()
            impr = int(row.get("impressions") or 0)
            pos = float(row.get("position") or 99.0)
            if key not in by_query or (win_name == "28d" and impr >= int(by_query[key].get("impressions") or 0)):
                by_query[key] = {
                    "query": q,
                    "impressions": impr,
                    "clicks": int(row.get("clicks") or 0),
                    "ctr": float(row.get("ctr") or 0.0),
                    "position": pos,
                    "window": win_name,
                }
    ranked = sorted(by_query.values(), key=lambda r: (-int(r.get("impressions") or 0), float(r.get("position") or 99.0)))
    return ranked[:top_k]


def extract_slug_from_path(raw_path: str) -> str:
    """Extract article slug from `/articles/<slug>.html` or full URL; return '' otherwise."""
    p = str(raw_path or "").strip()
    if not p:
        return ""
    m = re.search(r"/articles/([A-Za-z0-9_-]+)\.html(?:[?#].*)?$", p)
    return m.group(1) if m else ""


def load_recent_refreshed_slugs(
    log_path: Path = CTR_LOG_PATH,
    now_dt: datetime | None = None,
    cooldown_days: int = COOLDOWN_DAYS,
) -> set[str]:
    """Return slugs refreshed within `cooldown_days` according to `ctr_refresh_log.json`."""
    now = now_dt or datetime.now(timezone.utc)
    cutoff_ts = (now - timedelta(days=cooldown_days)).timestamp()
    raw = _read_json_safe(log_path, {})
    rows = raw.get("refreshes", []) if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
    recent: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        slug = str(row.get("slug") or "").strip()
        if not slug:
            continue
        ts = eg.parse_iso_ts(str(row.get("refreshed_at") or ""))
        if ts is not None and ts >= cutoff_ts:
            recent.add(slug)
    return recent


def _tokenize_meaningful(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9]{3,}", (text or "").lower())
    return {t for t in tokens if t not in _STOPWORDS and not t.isdigit()}


def match_top_queries_for_article(
    queries: list[dict],
    slug: str,
    title: str,
    paragraphs: list[str],
    top_k: int = 5,
) -> list[dict]:
    """Return up to `top_k` GSC queries matching an article's topic by keyword overlap."""
    title_tokens = _tokenize_meaningful(f"{slug.replace('-', ' ')} {title}")
    body_tokens = _tokenize_meaningful(" ".join(str(p or "") for p in paragraphs[:2]))
    all_tokens = title_tokens | body_tokens
    if not all_tokens:
        return []

    scored: list[tuple[float, dict]] = []
    seen_q: set[str] = set()
    for row in queries or []:
        if not isinstance(row, dict):
            continue
        q = re.sub(r"\s+", " ", str(row.get("query") or "").strip())
        ql = q.lower()
        if not ql or ql in seen_q:
            continue
        seen_q.add(ql)
        q_tokens = _tokenize_meaningful(ql)
        if not q_tokens:
            continue
        title_hits = len(q_tokens & title_tokens)
        all_hits = len(q_tokens & all_tokens)
        if all_hits < 2 and not (title_hits >= 1 and len(q_tokens) <= 2):
            continue
        ratio = all_hits / max(1, len(q_tokens))
        if ratio < 0.34 and title_hits < 2:
            continue
        impr = float(row.get("impressions") or 0)
        clicks = float(row.get("clicks") or 0)
        score = title_hits * 3.0 + all_hits * 1.5 + ratio * 2.0 + min(impr, 100.0) * 0.05 + clicks * 0.5
        scored.append((score, row))

    scored.sort(key=lambda item: (-item[0], -float(item[1].get("impressions") or 0)))
    return [row for _, row in scored[:top_k]]


def _collect_gsc_pages_and_queries(gsc_data: dict) -> tuple[list[dict], list[dict]]:
    windows = gsc_data.get("windows") if isinstance(gsc_data.get("windows"), dict) else {}
    pages: list[dict] = []
    queries: list[dict] = []

    for win_name in ("28d", "7d"):
        w = windows.get(win_name)
        if isinstance(w, dict):
            if not pages:
                pages = [p for p in (w.get("top_pages") or []) if isinstance(p, dict)]
            queries.extend([q for q in (w.get("top_queries") or []) if isinstance(q, dict)])

    if not pages and isinstance(gsc_data.get("top_pages"), list):
        pages = [p for p in gsc_data["top_pages"] if isinstance(p, dict)]
    if not queries and isinstance(gsc_data.get("top_queries"), list):
        queries = [q for q in gsc_data["top_queries"] if isinstance(q, dict)]
    return pages, queries


def select_ctr_candidates(
    gsc_data: dict,
    slugs_map: dict[str, str],
    articles_map: dict[str, dict],
    news_by_url: dict[str, dict],
    recently_refreshed: set[str],
    limit: int = DEFAULT_MAX_PER_RUN,
    min_impressions: int = MIN_IMPRESSIONS,
    striking_data: dict | None = None,
) -> list[dict]:
    """Select up to `limit` qualifying near-page-1 low-CTR articles eligible for refresh."""
    has_gsc = isinstance(gsc_data, dict) and bool(gsc_data.get("has_data"))
    has_striking = isinstance(striking_data, dict) and bool(striking_data.get("has_data"))
    if not has_gsc and not has_striking:
        return []

    pages, queries = _collect_gsc_pages_and_queries(gsc_data) if has_gsc else ([], [])
    if has_striking:
        s_pages = ((striking_data.get("windows") or {}).get("28d") or {}).get("pages") or []
        seen_paths = {
            "/" + str(p.get("path") or urllib.parse.urlparse(str(p.get("page") or "")).path or "").strip().lstrip("/")
            for p in pages
            if isinstance(p, dict)
        }
        for sp in s_pages:
            if not isinstance(sp, dict):
                continue
            sp_path = "/" + str(sp.get("path") or urllib.parse.urlparse(str(sp.get("page") or "")).path or "").strip().lstrip("/")
            if sp_path not in seen_paths:
                pages.append(sp)
                seen_paths.add(sp_path)

    rev_slugs = {str(v).strip(): str(k).strip() for k, v in slugs_map.items() if isinstance(v, str)}

    candidates: list[dict] = []
    seen_slugs: set[str] = set()
    for row in pages:
        raw_path = str(row.get("path") or row.get("page") or "").strip()
        slug = extract_slug_from_path(raw_path)
        if not slug or slug in seen_slugs or slug in recently_refreshed:
            continue
        rel = f"articles/{slug}.html"
        url = rev_slugs.get(rel)
        if not url:
            continue
        rep = articles_map.get(url)
        if not isinstance(rep, dict) or rep.get("noindex"):
            continue
        news_item = news_by_url.get(url)
        if not isinstance(news_item, dict):
            continue

        try:
            pos = float(row.get("position", 99.0))
            impr = int(row.get("impressions", 0))
            ctr = float(row.get("ctr", 100.0))
        except (TypeError, ValueError):
            continue

        if not (MIN_POSITION <= pos <= MAX_POSITION):
            continue
        if impr < min_impressions:
            continue
        if ctr >= MAX_CTR_PCT:
            continue

        seen_slugs.add(slug)
        matched = extract_paired_queries_for_path(striking_data, f"/{rel}", top_k=5) if striking_data else []
        if not matched:
            matched = match_top_queries_for_article(
                queries,
                slug=slug,
                title=str(news_item.get("title") or ""),
                paragraphs=rep.get("paragraphs") or [],
            )
        candidates.append({
            "slug": slug,
            "path": f"/{rel}",
            "url": url,
            "position": pos,
            "impressions": impr,
            "ctr": ctr,
            "matched_queries": matched,
        })

    candidates.sort(key=lambda c: (-c["impressions"], c["ctr"], c["position"]))
    return candidates[: max(1, min(limit, 5))]


def _smart_title_case(phrase: str) -> str:
    words = re.sub(r"\s+", " ", phrase.strip()).split(" ")
    out: list[str] = []
    for idx, w in enumerate(words):
        if w.isupper() and len(w) >= 2:
            out.append(w)
        elif idx > 0 and idx < len(words) - 1 and w.lower() in _SMALL_TITLE_WORDS:
            out.append(w.lower())
        else:
            out.append(w[:1].upper() + w[1:])
    return " ".join(out)


def _clean_candidate_title(raw: str, max_len: int = MAX_SEO_TITLE_LEN) -> str:
    txt = re.sub(r"\s+", " ", str(raw or "").strip())
    txt = re.sub(r"\s*[—–|-]\s*MWN\s*$", "", txt, flags=re.IGNORECASE).strip()
    return bs.fit_seo_title(txt, max_len=max_len)


def _build_deterministic_ctr_metadata(
    article_title: str,
    paragraphs: list[str],
    matched_queries: list[dict],
    used_titles: set[str],
    used_descs: set[str],
) -> tuple[str, str]:
    base_title = _clean_candidate_title(article_title, max_len=MAX_SEO_TITLE_LEN)
    seo_title = base_title

    for q_row in matched_queries:
        q = re.sub(r"\s+", " ", str(q_row.get("query") or "").strip()).rstrip("?.!→ ")
        if len(q) < 10:
            continue
        q_title = _clean_candidate_title(_smart_title_case(q), max_len=MAX_SEO_TITLE_LEN)
        if 20 <= len(q_title) <= MAX_SEO_TITLE_LEN and q_title.lower() not in used_titles:
            if q_title.lower() != base_title.lower():
                seo_title = q_title
                break

    if seo_title.lower() in used_titles or len(seo_title) < 18:
        seo_title = base_title

    meta_desc = eg.fit_meta_description("", paragraphs, seo_title, min_len=140, max_len=MAX_META_DESC_LEN)
    if meta_desc.lower() in used_descs:
        meta_desc = eg.fit_meta_description(
            "",
            paragraphs[1:] or paragraphs,
            seo_title,
            min_len=130,
            max_len=MAX_META_DESC_LEN,
        )
    return seo_title, meta_desc


def _parse_api_keys() -> list[str]:
    raw = os.environ.get("GEMINI_API_KEYS", "") or os.environ.get("GEMINI_API_KEY", "")
    return [k.strip() for k in raw.split(",") if k.strip()]


def generate_ctr_metadata(
    article_title: str,
    existing_meta: str,
    paragraphs: list[str],
    matched_queries: list[dict],
    used_titles: set[str],
    used_descs: set[str],
    api_keys: list[str] | None = None,
    gemini_caller: Callable[..., dict | None] | None = None,
) -> tuple[str, str]:
    """Generate grounded, unique search-intent `seo_title` (<= 60 chars) and `meta_description` (<= 155 chars)."""
    keys = _parse_api_keys() if api_keys is None else api_keys
    caller = gemini_caller or eg.call_gemini_json

    if keys and paragraphs:
        q_lines = "\n".join(
            f"- {q.get('query')} (impr={q.get('impressions')}, pos={q.get('position')})"
            for q in matched_queries[:5]
        ) or "- (No specific query rows; align tightly with primary U.S. reader search intent)"
        excerpt = "\n".join(str(p) for p in paragraphs[:4])[:2200]
        prompt = (
            "You are an American SEO news editor improving Google Search CTR without altering any facts.\n"
            f"Original Headline: {article_title}\n"
            f"Current Meta Description: {existing_meta}\n"
            f"Top GSC Search Queries:\n{q_lines}\n\n"
            f"Article Text:\n{excerpt}\n\n"
            "Return ONLY valid JSON with exact keys:\n"
            '{"seo_title": "...", "meta_description": "..."}\n'
            "Strict constraints:\n"
            "1. seo_title: <= 60 characters, clear plain-English search-intent phrasing matching top GSC queries when relevant, no clickbait, no '| MWN' suffix.\n"
            "2. meta_description: 140 to 155 characters, complete sentence(s), concrete numbers/stakes from the article only, no ellipsis ('...' or '…').\n"
            "3. Zero fabricated numbers, quotes, or claims not present in the article text."
        )
        payload = json.dumps({
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "thinkingConfig": {"thinkingLevel": "LOW"},
                "maxOutputTokens": 1024,
            },
        }).encode("utf-8")
        try:
            res = caller(payload, keys, list(eg.DEFAULT_GEMINI_MODELS), [0, 0], log_prefix="CTR-REFRESH")
            if isinstance(res, dict):
                cand_title = _clean_candidate_title(str(res.get("seo_title") or ""), max_len=MAX_SEO_TITLE_LEN)
                cand_meta = eg.fit_meta_description(
                    str(res.get("meta_description") or ""),
                    paragraphs,
                    cand_title or article_title,
                    min_len=140,
                    max_len=MAX_META_DESC_LEN,
                )
                if (
                    18 <= len(cand_title) <= MAX_SEO_TITLE_LEN
                    and cand_title.lower() not in used_titles
                    and 100 <= len(cand_meta) <= MAX_META_DESC_LEN
                    and not cand_meta.endswith(("...", "…"))
                    and cand_meta.lower() not in used_descs
                ):
                    return cand_title, cand_meta
        except Exception as exc:
            print(f"[CTR-REFRESH WARN] Gemini generation fell back to deterministic builder: {exc}")

    return _build_deterministic_ctr_metadata(
        article_title=article_title,
        paragraphs=paragraphs,
        matched_queries=matched_queries,
        used_titles=used_titles,
        used_descs=used_descs,
    )


def _collect_used_metadata(news_list: list[dict], articles_map: dict[str, dict]) -> tuple[set[str], set[str]]:
    used_titles: set[str] = set()
    used_descs: set[str] = set()
    for a in news_list:
        if isinstance(a, dict):
            for tk in ("seo_title", "title"):
                val = str(a.get(tk) or "").strip().lower()
                if val:
                    used_titles.add(val)
            for dk in ("meta_description", "card_summary", "summary"):
                val = str(a.get(dk) or "").strip().lower()
                if val:
                    used_descs.add(val)
    for rep in articles_map.values():
        if isinstance(rep, dict):
            val = str(rep.get("seo_title") or "").strip().lower()
            if val:
                used_titles.add(val)
            for dk in ("meta_description", "card_summary"):
                val = str(rep.get(dk) or "").strip().lower()
                if val:
                    used_descs.add(val)
    return used_titles, used_descs


def _parse_overrides_payload(raw_overrides: Any) -> dict[str, dict[str, str]]:
    """Normalize local Anti CTR overrides from dict{slug: {...}} or list[{slug, ...}]."""
    out: dict[str, dict[str, str]] = {}
    if isinstance(raw_overrides, dict):
        items = raw_overrides.get("overrides") if isinstance(raw_overrides.get("overrides"), (dict, list)) else raw_overrides
        if isinstance(items, dict):
            for slug, val in items.items():
                if isinstance(val, dict):
                    out[str(slug).strip()] = {
                        "seo_title": str(val.get("seo_title") or "").strip(),
                        "meta_description": str(val.get("meta_description") or "").strip(),
                    }
            return out
        raw_overrides = items
    if isinstance(raw_overrides, list):
        for row in raw_overrides:
            if not isinstance(row, dict):
                continue
            slug = str(row.get("slug") or "").strip()
            if slug:
                out[slug] = {
                    "seo_title": str(row.get("seo_title") or "").strip(),
                    "meta_description": str(row.get("meta_description") or "").strip(),
                }
    return out


def list_ctr_candidates(
    articles_path: Path = ARTICLES_PATH,
    news_path: Path = NEWS_PATH,
    slugs_path: Path = SLUGS_PATH,
    log_path: Path = CTR_LOG_PATH,
    gsc_path: Path | None = None,
    limit: int = DEFAULT_MAX_PER_RUN,
    cooldown_days: int = COOLDOWN_DAYS,
    min_impressions: int = MIN_IMPRESSIONS,
    fetch_remote: bool = True,
    now_dt: datetime | None = None,
) -> dict[str, Any]:
    """Return qualifying CTR refresh candidates with article excerpts for local Anti review."""
    now = now_dt or datetime.now(timezone.utc)
    gsc_data = load_gsc_metrics(gsc_path=gsc_path, fetch_remote=fetch_remote)
    if not gsc_data or not gsc_data.get("has_data"):
        return {"status": "skipped_no_gsc_data", "candidate_count": 0, "candidates": []}

    articles_map = _read_json_safe(articles_path, {})
    news_obj = _read_json_safe(news_path, {})
    slugs_map = _read_json_safe(slugs_path, {})
    if not isinstance(articles_map, dict) or not isinstance(news_obj, dict) or not isinstance(slugs_map, dict):
        return {"status": "skipped_invalid_data", "candidate_count": 0, "candidates": []}

    news_list = news_obj.get("articles") or []
    news_by_url = {str(a.get("url") or ""): a for a in news_list if isinstance(a, dict) and a.get("url")}
    recent_slugs = load_recent_refreshed_slugs(log_path=log_path, now_dt=now, cooldown_days=cooldown_days)
    striking_data = load_gsc_striking_distance(fetch_remote=fetch_remote) if gsc_path is None else None
    candidates = select_ctr_candidates(
        gsc_data=gsc_data,
        slugs_map=slugs_map,
        articles_map=articles_map,
        news_by_url=news_by_url,
        recently_refreshed=recent_slugs,
        limit=limit,
        min_impressions=min_impressions,
        striking_data=striking_data,
    )
    enriched: list[dict[str, Any]] = []
    for cand in candidates:
        url = cand["url"]
        rep = articles_map[url]
        news_item = news_by_url[url]
        orig_title = str(news_item.get("title") or "").strip()
        old_seo_title = str(rep.get("seo_title") or news_item.get("seo_title") or orig_title).strip()
        old_meta = str(rep.get("meta_description") or rep.get("card_summary") or news_item.get("summary") or "").strip()
        enriched.append({
            **cand,
            "headline": orig_title,
            "current_seo_title": old_seo_title,
            "current_meta_description": old_meta,
            "paragraphs_excerpt": [str(p) for p in (rep.get("paragraphs") or [])[:4]],
        })
    return {
        "status": "candidates_ready" if enriched else "idle_no_candidates",
        "min_impressions": min_impressions,
        "candidate_count": len(enriched),
        "candidates": enriched,
    }


def run_ctr_refresh(
    articles_path: Path = ARTICLES_PATH,
    news_path: Path = NEWS_PATH,
    slugs_path: Path = SLUGS_PATH,
    log_path: Path = CTR_LOG_PATH,
    gsc_path: Path | None = None,
    limit: int = DEFAULT_MAX_PER_RUN,
    cooldown_days: int = COOLDOWN_DAYS,
    min_impressions: int = MIN_IMPRESSIONS,
    dry_run: bool = False,
    skip_build: bool = False,
    fetch_remote: bool = True,
    now_dt: datetime | None = None,
    api_keys: list[str] | None = None,
    gemini_caller: Callable[..., dict | None] | None = None,
    overrides: Any = None,
) -> dict[str, Any]:
    """Run one idempotent GSC CTR refresh pass and return a structured summary."""
    now = now_dt or datetime.now(timezone.utc)
    now_iso = now.isoformat()

    gsc_data = load_gsc_metrics(gsc_path=gsc_path, fetch_remote=fetch_remote)
    if not gsc_data or not gsc_data.get("has_data"):
        print("[CTR REFRESH SKIP] No valid GSC data available.")
        return {"status": "skipped_no_gsc_data", "updated_count": 0, "updated": []}

    articles_map = _read_json_safe(articles_path, {})
    news_obj = _read_json_safe(news_path, {})
    slugs_map = _read_json_safe(slugs_path, {})
    if not isinstance(articles_map, dict) or not isinstance(news_obj, dict) or not isinstance(slugs_map, dict):
        print("[CTR REFRESH SKIP] Invalid articles/news/slugs JSON.")
        return {"status": "skipped_invalid_data", "updated_count": 0, "updated": []}

    news_list = news_obj.get("articles") or []
    news_by_url = {str(a.get("url") or ""): a for a in news_list if isinstance(a, dict) and a.get("url")}
    recent_slugs = load_recent_refreshed_slugs(log_path=log_path, now_dt=now, cooldown_days=cooldown_days)
    striking_data = load_gsc_striking_distance(fetch_remote=fetch_remote) if gsc_path is None else None

    candidates = select_ctr_candidates(
        gsc_data=gsc_data,
        slugs_map=slugs_map,
        articles_map=articles_map,
        news_by_url=news_by_url,
        recently_refreshed=recent_slugs,
        limit=limit,
        min_impressions=min_impressions,
        striking_data=striking_data,
    )
    if not candidates:
        print("[CTR REFRESH] No qualifying near-page-1 low-CTR articles outside 21-day cooldown.")
        return {"status": "idle_no_candidates", "updated_count": 0, "updated": []}

    used_titles, used_descs = _collect_used_metadata(news_list, articles_map)
    parsed_overrides = _parse_overrides_payload(overrides) if overrides is not None else {}

    updated_entries: list[dict[str, Any]] = []
    for cand in candidates:
        url = cand["url"]
        rep = articles_map[url]
        news_item = news_by_url[url]
        orig_title = str(news_item.get("title") or "").strip()
        old_seo_title = str(rep.get("seo_title") or news_item.get("seo_title") or orig_title).strip()
        old_meta = str(rep.get("meta_description") or rep.get("card_summary") or news_item.get("summary") or "").strip()

        override = parsed_overrides.get(cand["slug"])
        source_tag = "weekly_gsc_ctr_refresh"
        if override:
            cand_title = _clean_candidate_title(override.get("seo_title", ""), max_len=MAX_SEO_TITLE_LEN)
            cand_meta = eg.fit_meta_description(
                override.get("meta_description", ""),
                rep.get("paragraphs") or [],
                cand_title or orig_title,
                min_len=140,
                max_len=MAX_META_DESC_LEN,
            )
            if not (18 <= len(cand_title) <= MAX_SEO_TITLE_LEN) or cand_title.lower() in used_titles:
                raise ValueError(f"Invalid or duplicate override seo_title for {cand['slug']}: {cand_title!r}")
            if not (100 <= len(cand_meta) <= MAX_META_DESC_LEN) or cand_meta.endswith(("...", "…")) or cand_meta.lower() in used_descs:
                raise ValueError(f"Invalid or duplicate override meta_description for {cand['slug']}: {cand_meta!r}")
            new_seo_title, new_meta = cand_title, cand_meta
            source_tag = "local_anti_gsc_ctr_refresh"
        else:
            if overrides is not None:
                continue
            new_seo_title, new_meta = generate_ctr_metadata(
                article_title=orig_title,
                existing_meta=old_meta,
                paragraphs=rep.get("paragraphs") or [],
                matched_queries=cand["matched_queries"],
                used_titles=used_titles,
                used_descs=used_descs,
                api_keys=api_keys,
                gemini_caller=gemini_caller,
            )
        used_titles.add(new_seo_title.lower())
        used_descs.add(new_meta.lower())

        entry = {
            "slug": cand["slug"],
            "path": cand["path"],
            "url": url,
            "refreshed_at": now_iso,
            "source": source_tag,
            "gsc_position": cand["position"],
            "gsc_impressions": cand["impressions"],
            "gsc_ctr": cand["ctr"],
            "matched_queries": [str(q.get("query") or "") for q in cand["matched_queries"]],
            "old_seo_title": old_seo_title,
            "new_seo_title": new_seo_title,
            "old_meta_description": old_meta,
            "new_meta_description": new_meta,
        }
        updated_entries.append(entry)

        if not dry_run:
            rep["seo_title"] = new_seo_title
            rep["meta_description"] = new_meta
            rep["card_summary"] = new_meta
            rep["ctr_refreshed_at"] = now_iso
            news_item["seo_title"] = new_seo_title
            news_item["meta_description"] = new_meta
            news_item["card_summary"] = new_meta
            news_item["summary"] = new_meta

    if not updated_entries:
        print("[CTR REFRESH] No matching overrides applied.")
        return {"status": "idle_no_updates", "updated_count": 0, "updated": []}

    if dry_run:
        return {"status": "dry_run_ok", "updated_count": len(updated_entries), "updated": updated_entries}

    articles_path.write_text(json.dumps(articles_map, indent=2, ensure_ascii=False), encoding="utf-8")
    news_path.write_text(json.dumps(news_obj, indent=2, ensure_ascii=False), encoding="utf-8")

    existing_log = _read_json_safe(log_path, {})
    prev_rows = (
        existing_log.get("refreshes", [])
        if isinstance(existing_log, dict)
        else (existing_log if isinstance(existing_log, list) else [])
    )
    new_log = {
        "schema_version": "1.0.0",
        "updated_at": now_iso,
        "refreshes": prev_rows + updated_entries,
    }
    log_path.write_text(json.dumps(new_log, indent=2, ensure_ascii=False), encoding="utf-8")

    if not skip_build:
        bs.main()

    return {"status": "updated", "updated_count": len(updated_entries), "updated": updated_entries}


def main() -> int:
    ap = argparse.ArgumentParser(description="Weekly GSC CTR refresh for mwnwire.live articles")
    ap.add_argument("--dry-run", action="store_true", help="Preview selected pages and metadata without saving")
    ap.add_argument("--candidates", action="store_true", help="Print qualifying candidates + excerpts for local Anti review")
    ap.add_argument("--apply-json", type=str, default="", help="Apply local Anti reviewed seo_title/meta_description JSON")
    ap.add_argument("--limit", type=int, default=DEFAULT_MAX_PER_RUN, help="Max qualifying articles per run (1-5)")
    ap.add_argument("--min-impressions", type=int, default=MIN_IMPRESSIONS, help="Minimum 28d impressions (default 15)")
    ap.add_argument("--cooldown-days", type=int, default=COOLDOWN_DAYS, help="Cooldown window in days (default 21)")
    ap.add_argument("--gsc-path", type=str, default="", help="Optional path to gsc_metrics.json")
    ap.add_argument("--skip-build", action="store_true", help="Skip build_seo.main() rebuild")
    args = ap.parse_args()

    gsc_path = Path(args.gsc_path) if args.gsc_path else None
    if args.candidates:
        res = list_ctr_candidates(
            gsc_path=gsc_path,
            limit=args.limit,
            cooldown_days=args.cooldown_days,
            min_impressions=args.min_impressions,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    overrides = None
    if args.apply_json:
        overrides = json.loads(Path(args.apply_json).read_text(encoding="utf-8-sig"))

    res = run_ctr_refresh(
        gsc_path=gsc_path,
        limit=args.limit,
        cooldown_days=args.cooldown_days,
        min_impressions=args.min_impressions,
        dry_run=args.dry_run,
        skip_build=args.skip_build,
        overrides=overrides,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

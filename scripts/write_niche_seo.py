#!/usr/bin/env python3
"""
Daily Grounded U.S. Niche SEO Desk Writer (Category: Readiness).
- Strictly publishes AT MOST 1 deep, practical, human-grade U.S. household/infrastructure
  impact article per day, anchored 100% to a real breaking U.S. or global news event in data/news.json.
- Avoids competing head-on with NYT/CNN on generic breaking headlines by targeting high-intent,
  low-competition U.S. long-tail queries (power bills, grid outages, storm readiness, supply costs).
- Enforces strict anti-AI cliché rules, varied human journalism rhythm, and 100% real event photography.
"""
import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
import editorial_guard as eg
import media_engine

UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
RAW_KEYS = os.environ.get("GEMINI_API_KEYS", "") or os.environ.get("GEMINI_API_KEY", "")
API_KEYS = [k.strip() for k in RAW_KEYS.split(",") if k.strip()]
MODEL = os.environ.get("GEMINI_MODEL", "gemini-3-flash-preview")

BANNED_AI_PHRASES = (
    "delve", "tapestry", "pivotal", "underscore", "landscape", "game-changer",
    "in today's fast-paced", "it is important to note", "comprehensive guide",
    "testament to", "navigate the complexities", "beacon of", "ever-evolving",
    "furthermore", "moreover", "in conclusion", "paramount", "foster a sense",
)

NICHE_WEIGHTS = {
    "blackout": 6, "outage": 6, "power grid": 6, "grid": 5, "electric": 4,
    "winter storm": 6, "storm": 5, "hurricane": 6, "wildfire": 6, "flood": 5,
    "el niño": 5, "el nino": 5, "heat wave": 5, "drought": 4, "freeze": 5,
    "energy": 4, "data center": 5, "utility": 5, "oil": 4, "gas": 4,
    "tariff": 5, "shortage": 5, "supply chain": 5, "inflation": 4, "grocery": 5,
    "water": 4, "evacuation": 6, "emergency": 5, "cyberattack": 5, "strike": 3,
    "war": 3, "sanction": 3, "earthquake": 6, "infrastructure": 5,
}


def score_story(item: dict) -> int:
    blob = (item.get("title", "") + " " + item.get("summary", "") + " " + item.get("category", "")).lower()
    score = 0
    for kw, w in NICHE_WEIGHTS.items():
        if kw in blob:
            score += w
    if item.get("image"):
        score += 3
    if item.get("category") in ("Earth", "US & Canada", "Business", "Innovation"):
        score += 2
    return score


def pick_best_event(
    news_articles: list[dict],
    used_source_urls: set[str],
    recent_readiness_topics: list[tuple[str, float | None]] | None = None,
) -> dict | None:
    candidates = []
    recent = recent_readiness_topics or []
    for a in news_articles:
        url = a.get("url", "")
        title = a.get("title", "")
        if not url or url in used_source_urls or "mwnwire.live" in url.lower() or a.get("category") == "Readiness":
            continue
        if eg.is_stub_title(title):
            continue
        is_dup, _ = eg.is_duplicate_topic(title, eg.parse_iso_ts(a.get("published_at", "")), recent, window_hours=72.0)
        if is_dup:
            continue
        sc = score_story(a)
        if sc >= 5:
            candidates.append((sc, a))
    if not candidates:
        # Fallback to top fresh U.S./Earth/Business story with real photo
        for a in news_articles[:25]:
            url = a.get("url", "")
            title = a.get("title", "")
            if url and url not in used_source_urls and "mwnwire.live" not in url.lower() and a.get("category") != "Readiness" and a.get("image"):
                if eg.is_stub_title(title):
                    continue
                is_dup, _ = eg.is_duplicate_topic(title, eg.parse_iso_ts(a.get("published_at", "")), recent, window_hours=72.0)
                if not is_dup:
                    return a
        return None
    candidates.sort(key=lambda x: x[0], reverse=True)
    return candidates[0][1]


def generate_niche_article(event: dict, full_report: dict | None, key_idx: list[int]) -> dict | None:
    event_body = "\n".join((full_report or {}).get("paragraphs", [])) or event.get("summary", "")
    sys_prompt = (
        "You are a veteran U.S. consumer infrastructure and preparedness journalist writing for "
        "Meridian World News (MWN) — U.S. Readiness Desk.\n"
        "Your job: take a REAL breaking U.S. or global news development and write a grounded, practical "
        "long-tail explainer answering what ordinary American households should understand and do right now.\n"
        "STRICT JOURNALISM & ANTI-AI RULES:\n"
        "- Base the opening and stakes strictly on the REAL news facts provided below (never invent fake statistics, fake quotes, or fake official warnings).\n"
        "- Write like a sharp, plain-spoken American newspaper reporter (Wall Street Journal Personal Finance / Texas Tribune tone).\n"
        "- Vary sentence length naturally: mix crisp 7–11 word sentences with clear 16–22 word explanations.\n"
        "- ZERO AI clichés. Strictly forbidden words/phrases: delve, tapestry, pivotal, underscore, landscape, "
        "crucial, navigate, game-changer, comprehensive guide, realm, testament, beacon, foster, empower, "
        "moreover, furthermore, in conclusion, it is important to note, in today's fast-paced world.\n"
        "- Target length: 800 to 1,050 words (4–5 min read) formatted for easy mobile scanning with H2 subheadings and crisp checklists:\n"
        "  * Start with 2 tight opening paragraphs leading directly with the real news development and why it hits home for U.S. households.\n"
        "  * Include 3 clear section subheadings prefixed with '## ' (e.g., '## What Is Driving the Risk Right Now', '## How It Hits U.S. Households and Utility Bills', '## Practical Steps Families Can Check This Week').\n"
        "  * Under the practical steps section, include 4–5 concrete checklist items prefixed with '- ' (1–2 crisp sentences each, tailored strictly to THIS real event — backup power, utility alerts, water/heating safety, or budget buffers; never generic fear-mongering and NEVER mentioning store brand names).\n"
        "  * Close with 1–2 short paragraphs on the exact timeline, agency update, or market signal readers should watch next.\n"
        "- Headline: clear, specific U.S. search-friendly headline (55–82 chars) that captures the real event + practical household angle (not generic clickbait).\n"
        "- Return ONLY valid JSON with exact keys:\n"
        '  {"headline": "...", "summary": "1-2 crisp sentences <= 155 chars for meta description", '
        '"byline": "MWN U.S. Readiness Desk", "paragraphs": ["p1", "p2", "p3", "p4", "p5", "p6"]}'
    )
    base_user_txt = (
        f"Real Breaking Event Title: {event.get('title', '')}\n"
        f"Category: {event.get('category', '')} | Original Wire Source: {event.get('source', '')}\n"
        f"Summary: {event.get('summary', '')}\n"
        f"Additional Verified Reporting:\n{event_body[:1800]}"
    )

    retry_feedback = ""
    for attempt in range(2):
        user_txt = base_user_txt if not retry_feedback else (
            base_user_txt + f"\n\nREVISION REQUIRED — fix these issues from the previous draft: {retry_feedback}\n"
        )
        payload = json.dumps({
            "systemInstruction": {"parts": [{"text": sys_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_txt}]}],
            "generationConfig": {"temperature": 0.68, "responseMimeType": "application/json", "maxOutputTokens": 3200},
        }).encode("utf-8")

        parsed = None
        while key_idx[0] < len(API_KEYS):
            key = API_KEYS[key_idx[0]]
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent?key={key}"
            req = urllib.request.Request(url, data=payload, method="POST", headers={"Content-Type": "application/json", "User-Agent": UA})
            try:
                with urllib.request.urlopen(req, timeout=40) as r:
                    data = json.loads(r.read().decode("utf-8"))
                txt = data["candidates"][0]["content"]["parts"][0]["text"]
                parsed = json.loads(txt)
                break
            except urllib.error.HTTPError as e:
                if e.code in (429, 403):
                    print(f"[NICHE SEO ROTATE] Key #{key_idx[0] + 1} hit HTTP {e.code}, switching...")
                    key_idx[0] += 1
                    continue
                print(f"[NICHE SEO ERR] HTTP {e.code}")
                return None
            except Exception as e:
                print(f"[NICHE SEO ERR] {e}")
                return None

        if not parsed or not parsed.get("headline"):
            return None
        paras = [eg.strip_markdown(p) for p in parsed.get("paragraphs", []) if isinstance(p, str) and len(p.strip()) > 10]
        failures = eg.check_article_quality(paras, min_words=650, min_paragraphs=6)
        if not failures:
            return {
                "headline": parsed["headline"].strip()[:110],
                "summary": parsed.get("summary", paras[0][:155]).strip()[:165],
                "byline": parsed.get("byline", "MWN U.S. Readiness Desk").strip(),
                "paragraphs": paras[:22],
            }
        if attempt == 0:
            retry_feedback = "; ".join(failures)
            print(f"[NICHE SEO RETRY] {retry_feedback}")
        else:
            print(f"[NICHE SEO REJECT] {'; '.join(failures)}")
            return None
    return None


def main():
    if not API_KEYS:
        print("[NICHE SEO] No GEMINI_API_KEYS configured — skipping.")
        return

    today_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    log_path = Path("data/niche_seo_log.json")
    log = json.loads(log_path.read_text(encoding="utf-8")) if log_path.exists() else []

    draft_path = media_engine.DRAFT_ARTICLES_PATH
    drafts: dict = {}
    if draft_path.exists():
        try:
            loaded_d = json.loads(draft_path.read_text(encoding="utf-8"))
            if isinstance(loaded_d, dict):
                drafts = loaded_d
        except Exception:
            drafts = {}

    if any(x.get("date") == today_utc for x in log) or any(
        isinstance(d, dict) and d.get("kind") == "niche_seo" and (d.get("niche_log_entry") or {}).get("date") == today_utc
        for d in drafts.values()
    ):
        print(f"[NICHE SEO] Already published or queued today's Readiness SEO analysis ({today_utc}) — skipping.")
        return

    news_path = Path("data/news.json")
    arts_path = Path("data/articles.json")
    if not news_path.exists() or not arts_path.exists():
        return

    news = json.loads(news_path.read_text(encoding="utf-8"))
    articles_map = json.loads(arts_path.read_text(encoding="utf-8"))
    used_sources = {x.get("source_url") for x in log if x.get("source_url")}
    recent_readiness_topics: list[tuple[str, float | None]] = []
    for x in log:
        ts = eg.parse_iso_ts(f"{x.get('date', '')}T12:00:00+00:00") if x.get("date") else None
        for t in (x.get("event_title", ""), x.get("headline", "")):
            if t:
                recent_readiness_topics.append((t, ts))
    for d in drafts.values():
        if isinstance(d, dict) and d.get("kind") == "niche_seo":
            nle = d.get("niche_log_entry") or {}
            ts = float(d["held_at"]) if d.get("held_at") else None
            for t in (nle.get("event_title", ""), nle.get("headline", "")):
                if t:
                    recent_readiness_topics.append((t, ts))

    event = pick_best_event(news.get("articles", []), used_sources, recent_readiness_topics)
    if not event:
        print("[NICHE SEO] No eligible breaking event found today.")
        return

    print(f"[NICHE SEO] Selected real event: ({event.get('category')}) {event.get('title', '')[:75]}")
    key_idx = [0]
    res = generate_niche_article(event, articles_map.get(event["url"]), key_idx)
    if not res:
        print("[NICHE SEO] Generation failed or skipped.")
        return

    now_iso = datetime.now(timezone.utc).isoformat()
    uid = hashlib.md5(f"{today_utc}:{event['url']}".encode("utf-8")).hexdigest()[:8]
    synthetic_url = f"https://mwnwire.live/readiness/{today_utc}-{uid}"

    new_entry = {
        "title": res["headline"],
        "summary": res["summary"],
        "url": synthetic_url,
        "source": event.get("source", "MWN Wire"),
        "category": "Readiness",
        "published_at": now_iso,
        "image": "",
    }
    pub_img, credit, info = media_engine.ensure_clean_image(new_entry, allow_fallback_card=False)

    word_cnt = sum(len(p.split()) for p in res["paragraphs"])
    report_obj = {
        "byline": res["byline"],
        "read_time": f"{max(2, round(word_cnt / 200))} min read",
        "paragraphs": res["paragraphs"],
        "written_at": now_iso,
        "image": pub_img,
        "image_credit": credit,
        "niche_source_url": event["url"],
    }
    for k in ("image_source_url", "image_license_name", "image_license_url"):
        if info.get(k):
            report_obj[k] = info[k]
            new_entry[k] = info[k]
    log_entry = {
        "date": today_utc,
        "url": synthetic_url,
        "source_url": event["url"],
        "headline": res["headline"],
        "event_title": event.get("title", ""),
    }

    if info.get("is_fallback") or not pub_img:
        img_id = info.get("img_id") or uid
        drafts[img_id] = {
            "img_id": img_id,
            "kind": "niche_seo",
            "item": dict(new_entry, image=""),
            "report": report_obj,
            "niche_log_entry": log_entry,
            "held_at": int(time.time()),
            "reason": str(info.get("vision", "awaiting image"))[:160],
        }
        draft_path.parent.mkdir(parents=True, exist_ok=True)
        draft_path.write_text(json.dumps(drafts, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[NICHE SEO HELD] Queued Readiness draft awaiting image ({img_id}): {res['headline']}")
        return

    # Insert near top of news.json (after lead story so homepage keeps breaking lead fresh)
    arr = news.get("articles", [])
    arr.insert(min(3, len(arr)), new_entry)
    news["articles"] = arr
    news_path.write_text(json.dumps(news, indent=2, ensure_ascii=False), encoding="utf-8")

    articles_map[synthetic_url] = report_obj
    arts_path.write_text(json.dumps(articles_map, indent=2, ensure_ascii=False), encoding="utf-8")

    log.append(log_entry)
    log_path.write_text(json.dumps(log[-365:], indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[NICHE SEO OK] Published daily Readiness article: {res['headline']}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
Automated Newsroom Article Writer for MWN (runs in GitHub Actions).
- 5 distinct human journalist personas by category (no robotic cookie-cutter template)
- Dynamic 3-5 paragraph structure with "Why it matters" U.S. reader angle
- Strict anti-AI cliché rules + 100% factual grounding (never invents quotes/stats)
- Permanent article archive (no 120-article cap)
- Multi-key rotation via GEMINI_API_KEYS on gemini-3-flash-preview
"""
import json
import os
import random
import time
import urllib.error
import urllib.request
from pathlib import Path
import media_engine

RAW_KEYS = os.environ.get("GEMINI_API_KEYS", "") or os.environ.get("GEMINI_API_KEY", "")
API_KEYS = [k.strip() for k in RAW_KEYS.split(",") if k.strip()]
MODEL = os.environ.get("GEMINI_MODEL", "gemini-3-flash-preview")
MAX_NEW_PER_RUN = int(os.environ.get("MAX_NEW_ARTICLES", "6"))
WEB_HEALTH_URL = "https://raw.githubusercontent.com/kenhcatai-jpg/mwn-reels-studio/main/data/web_health.json"

PERSONAS = {
    "US & Canada": (
        "MWN Washington & National Desk",
        "Write like a veteran Washington political & national correspondent. Lead with the sharpest concrete development, "
        "cut out bureaucratic jargon, and explain plainly what this means for ordinary Americans or the political balance in Congress."
    ),
    "Business": (
        "MWN Markets & Economy Desk",
        "Write like a Wall Street Journal / Bloomberg markets reporter. Focus on money flows, corporate pressure, and how "
        "the shift hits everyday U.S. households, jobs, or investors. Keep sentences tight and grounded."
    ),
    "Innovation": (
        "MWN Tech & Silicon Valley Desk",
        "Write like a sharp Silicon Valley tech & privacy reporter. Cut through corporate PR spin, highlight the real trade-off "
        "for consumers, engineers, or national security, and use concrete, plainspoken verbs."
    ),
    "Earth": (
        "MWN Weather & Infrastructure Desk",
        "Write like a calm, authoritative U.S. weather, energy, and infrastructure reporter. Explain the real-world physical stakes—"
        "power grids, roads, supply chains, and household preparedness—without sensationalism."
    ),
    "World": (
        "MWN Global Affairs Desk",
        "Write like a seasoned international correspondent (Reuters/BBC style). Connect the breaking event to the broader "
        "geopolitical chessboard in clear, understated prose."
    ),
    "Culture": (
        "MWN Culture & Media Desk",
        "Write like a crisp magazine culture writer. Give the story narrative rhythm and wit without sounding forced or academic."
    ),
    "Sport": (
        "MWN Sports Desk",
        "Write like a punchy sports columnist. Lead with the decisive moment or stakes and keep the pace brisk."
    ),
}



def fetch_top_read_signals() -> list[str]:
    """Pull Top-3 most-read live article titles from GoatCounter web_health.json as reader-interest feedback."""
    try:
        req = urllib.request.Request(WEB_HEALTH_URL, headers={"User-Agent": "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"})
        with urllib.request.urlopen(req, timeout=10) as r:
            d = json.loads(r.read().decode("utf-8"))
        pages = d.get("traffic", {}).get("top_pages", [])
        return [p.get("title", "") for p in pages if p.get("title") and "/articles/" in p.get("path", "")][:3]
    except Exception:
        return []

def build_system_prompt(category: str, target_paras: int, top_signals: list[str] | None = None) -> str:
    byline_hint, voice_guide = PERSONAS.get(category, PERSONAS["World"])
    sig_line = ("Reader Interest Signal (recent top-clicked articles on MWN — match this clarity and practical angle): " + "; ".join(top_signals) + "\n") if top_signals else ""
    return f"""You are a senior human journalist at an independent American newsroom ({byline_hint}).
Voice & Angle: {voice_guide}
{sig_line}
Write an original {target_paras}-paragraph news briefing based ONLY on the provided headline, source, category, and RSS summary.

STRICT EDITORIAL RULES:
1. NEVER invent quotes, statistics, dates, polling numbers, or names not present in the input. You may add accurate, concise general context that helps a U.S. reader understand why the story matters.
2. Sound unmistakably human: lead with the sharpest fact (no throat-clearing), mix short punchy sentences (8-12 words) with fuller analytical ones, use active voice and concrete verbs.
3. End with a sharp forward-looking observation or "what to watch next" angle—never a generic summary sentence.
4. Strictly BANNED AI clichés: never use "delve", "tapestry", "landscape", "underscore", "testament", "pivotal", "in today's fast-paced world", "it is worth noting", "remains to be seen", "a stark reminder", "navigating the complexities", or "raises important questions".
5. Return ONLY valid JSON with keys: "byline" (use "{byline_hint}"), "read_time" (e.g. "2 min read" or "3 min read"), and "paragraphs" (array of {target_paras} strings).
"""


def generate_article(item: dict, key_idx: list[int], top_signals: list[str] | None = None) -> dict | None:
    target_paras = random.choice([3, 4, 4, 5])
    sys_prompt = build_system_prompt(item.get("category", "World"), target_paras, top_signals)
    user_text = (
        f"Category: {item['category']}\n"
        f"Source: {item['source']}\n"
        f"Headline: {item['title']}\n"
        f"RSS Summary: {item.get('summary', '')}\n"
    )
    payload = json.dumps({
        "systemInstruction": {"parts": [{"text": sys_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_text}]}],
        "generationConfig": {"temperature": 0.72, "responseMimeType": "application/json"},
    }).encode("utf-8")

    while key_idx[0] < len(API_KEYS):
        key = API_KEYS[key_idx[0]]
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent?key={key}"
        req = urllib.request.Request(
            url,
            data=payload,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "User-Agent": "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            raw = data["candidates"][0]["content"]["parts"][0]["text"]
            parsed = json.loads(raw)
            if isinstance(parsed.get("paragraphs"), list) and len(parsed["paragraphs"]) >= 3:
                byline_default = PERSONAS.get(item.get("category", "World"), PERSONAS["World"])[0]
                return {
                    "byline": str(parsed.get("byline") or byline_default),
                    "read_time": str(parsed.get("read_time") or f"{max(2, len(parsed['paragraphs']) - 1)} min read"),
                    "paragraphs": [str(p).strip() for p in parsed["paragraphs"] if str(p).strip()],
                }
            return None
        except urllib.error.HTTPError as e:
            if e.code in (429, 403):
                print(f"[ROTATE] Key #{key_idx[0] + 1} hit HTTP {e.code}, switching to next key...")
                key_idx[0] += 1
                continue
            raise
    return None


def main():
    if not API_KEYS:
        print("No GEMINI_API_KEYS configured — skipping auto-article generation.")
        return

    news = json.loads(Path("data/news.json").read_text(encoding="utf-8"))
    art_path = Path("data/articles.json")
    articles_map = json.loads(art_path.read_text(encoding="utf-8")) if art_path.exists() else {}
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
        print(f"[FEEDBACK] Loaded {len(top_signals)} top-read GoatCounter signals.")
    key_idx = [0]
    written = 0
    held_count = 0
    newly_held_urls: set[str] = set()
    unwritten = [a for a in news.get("articles", []) if a["url"] not in articles_map and a["url"] not in held_urls]
    unwritten.sort(key=lambda a: a.get("published_at") or "", reverse=True)
    for item in unwritten:
        if written >= MAX_NEW_PER_RUN or key_idx[0] >= len(API_KEYS):
            break
        try:
            rep = generate_article(item, key_idx, top_signals)
            if rep:
                pub_img, credit, info = media_engine.ensure_clean_image(item, allow_fallback_card=False)
                if info.get("is_fallback") or not pub_img:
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
                    print(f"[HELD-DRAFT] ({item['category']}) {item['title'][:65]} | awaiting image ({img_id})")
                else:
                    rep["image"] = pub_img
                    rep["image_credit"] = credit
                    articles_map[item["url"]] = rep
                    written += 1
                    print(f"[WROTE] ({item['category']}) {item['title'][:65]} | {credit}")
        except Exception as e:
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
    print(f"Auto-writer finished: wrote {written} new full report(s), held {held_count} draft(s) | Total archive: {len(articles_map)} | Total drafts: {len(drafts)}.")


if __name__ == "__main__":
    main()

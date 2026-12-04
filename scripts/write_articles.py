#!/usr/bin/env python3
"""
Automated Newsroom Article Writer for MWN (runs in GitHub Actions).
Supports multi-key rotation via GEMINI_API_KEYS (comma-separated) or GEMINI_API_KEY.
Automatically rotates to the next key if one hits rate/quota limits (HTTP 429/403).
"""
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

RAW_KEYS = os.environ.get("GEMINI_API_KEYS", "") or os.environ.get("GEMINI_API_KEY", "")
API_KEYS = [k.strip() for k in RAW_KEYS.split(",") if k.strip()]
MODEL = os.environ.get("GEMINI_MODEL", "gemini-3-flash-preview")
MAX_NEW_PER_RUN = int(os.environ.get("MAX_NEW_ARTICLES", "8"))

SYSTEM_PROMPT = """You are a senior wire editor at an American broadsheet newsroom.
Write a crisp, natural, 4-paragraph original news briefing based ONLY on the provided headline, source, category, and RSS summary.

STRICT RULES:
1. Never invent quotes, statistics, dates, or names not present in the input. You may provide accurate general background context relevant to the topic.
2. Write like a real human journalist: active voice, concrete verbs, varied sentence rhythm (mix short punchy sentences with longer explanatory ones).
3. Strictly avoid AI clichés: never use "delve", "tapestry", "landscape", "underscore", "testament", "in today's fast-paced world", "it is worth noting", "remains to be seen", or "pivotal".
4. Return ONLY valid JSON with keys: "byline" (e.g. "MWN Innovation Desk"), "read_time" (e.g. "2 min read"), and "paragraphs" (array of 4 strings).
"""


def generate_article(item: dict, key_idx: list[int]) -> dict | None:
    user_text = (
        f"Category: {item['category']}\n"
        f"Source: {item['source']}\n"
        f"Headline: {item['title']}\n"
        f"RSS Summary: {item.get('summary', '')}\n"
    )
    payload = json.dumps({
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": user_text}]}],
        "generationConfig": {"temperature": 0.65, "responseMimeType": "application/json"},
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
                return {
                    "byline": str(parsed.get("byline") or f"MWN {item['category']} Desk"),
                    "read_time": str(parsed.get("read_time") or "2 min read"),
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

    key_idx = [0]
    written = 0
    for item in news.get("articles", [])[:35]:
        if written >= MAX_NEW_PER_RUN or key_idx[0] >= len(API_KEYS):
            break
        if item["url"] in articles_map or not item.get("image"):
            continue
        try:
            rep = generate_article(item, key_idx)
            if rep:
                articles_map[item["url"]] = rep
                written += 1
                print(f"[WROTE] {item['title'][:70]}")
        except Exception as e:
            print(f"[WARN] Failed {item['title'][:50]}: {e}")

    if written:
        if len(articles_map) > 120:
            keys = list(articles_map.keys())[-120:]
            articles_map = {k: articles_map[k] for k in keys}
        art_path.write_text(json.dumps(articles_map, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Auto-writer finished: wrote {written} new full report(s).")


if __name__ == "__main__":
    main()

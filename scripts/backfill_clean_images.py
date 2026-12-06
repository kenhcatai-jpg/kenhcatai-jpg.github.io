#!/usr/bin/env python3
"""
Full Gemini Vision Backfill Script:
Re-processes ALL published articles in data/news.json & data/articles.json through the
3-step Gemini Vision Photo Editor (media_engine.py), deduplicates every image URL,
and outputs a clean Markdown verification table to stdout + data/media_backfill_report.md.
"""
import json
import time
from pathlib import Path
import media_engine


def main():
    news_path = Path("data/news.json")
    arts_path = Path("data/articles.json")
    news = json.loads(news_path.read_text(encoding="utf-8"))
    arts = json.loads(arts_path.read_text(encoding="utf-8"))

    # Reset used_media_urls.json for a clean, deduplicated full backfill
    if media_engine.USED_MEDIA_PATH.exists():
        media_engine.USED_MEDIA_PATH.unlink()

    rows = [
        "| # | Tiêu đề | Route | Kết quả Gemini Vision duyệt / Lý do | Nguồn ảnh cuối cùng |",
        "|---|---|---|---|---|",
    ]
    processed = 0
    cleared_wire = 0

    for item in news.get("articles", []):
        u = item.get("url", "")
        if u in arts:
            processed += 1
            pub_url, credit, info = media_engine.ensure_clean_image(item, force=True)
            arts[u]["image"] = pub_url
            arts[u]["image_credit"] = credit
            title_short = (item.get("title") or "").replace("|", "-")[:58]
            route = info.get("route", "")
            vision = (info.get("vision") or "").replace("|", "-")[:80]
            src = (info.get("final_source") or credit).replace("|", "-")
            line = f"| {processed} | {title_short} | `{route}` | {vision} | {src} |"
            rows.append(line)
            print(line, flush=True)
            # Polite delay to respect Gemini RPM and Pollinations.ai rate limits
            time.sleep(2.5)
        else:
            cur_img = str(item.get("image") or "")
            if cur_img and not cur_img.startswith("https://mwnwire.live/"):
                item["image"] = ""
                cleared_wire += 1

    news_path.write_text(json.dumps(news, indent=2, ensure_ascii=False), encoding="utf-8")
    arts_path.write_text(json.dumps(arts, indent=2, ensure_ascii=False), encoding="utf-8")
    report_path = Path("data/media_backfill_report.md")
    report_path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"\nBACKFILL COMPLETE: {processed} published articles vetted by Gemini Vision, {cleared_wire} wire hotlinks cleared.")


if __name__ == "__main__":
    main()

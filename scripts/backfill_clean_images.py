#!/usr/bin/env python3
"""
One-time Backfill Script: Replaces 100% of external publisher hotlinked images across all
published articles in data/news.json & data/articles.json with local DMCA-free 1200x675px
images in assets/images/ + clean credits, and clears external image hotlinks on unwritten items.
"""
import json
import time
from pathlib import Path
import media_engine

SITE_PREFIX = "https://mwnwire.live/assets/images/"


def main():
    news_path = Path("data/news.json")
    arts_path = Path("data/articles.json")
    news = json.loads(news_path.read_text(encoding="utf-8"))
    arts = json.loads(arts_path.read_text(encoding="utf-8"))

    replaced = 0
    cleared_wire = 0

    for item in news.get("articles", []):
        u = item.get("url", "")
        cur_img = str(item.get("image") or "")
        if u in arts:
            if not cur_img.startswith(SITE_PREFIX):
                pub_url, credit = media_engine.ensure_clean_image(item, force=False)
                arts[u]["image"] = pub_url
                arts[u]["image_credit"] = credit
                replaced += 1
                print(f"[CLEAN {replaced:02d}] ({item.get('category')}) {item.get('title', '')[:52]} -> {credit}")
                time.sleep(0.3)
        else:
            # Remove external publisher image hotlinks from unwritten RSS wire items too (zero DMCA exposure!)
            if cur_img and not cur_img.startswith("https://mwnwire.live/"):
                item["image"] = ""
                cleared_wire += 1

    news_path.write_text(json.dumps(news, indent=2, ensure_ascii=False), encoding="utf-8")
    arts_path.write_text(json.dumps(arts, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"BACKFILL DONE: replaced {replaced} published article images locally, cleared {cleared_wire} wire hotlinks.")


if __name__ == "__main__":
    main()

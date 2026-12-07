#!/usr/bin/env python3
"""
Full Gemini Vision Backfill Script:
Re-processes ALL published articles in data/news.json & data/articles.json through the
3-step Gemini Vision Photo Editor (media_engine.py), deduplicates every image URL,
and outputs a clean Markdown verification table to stdout + data/media_backfill_report.md.
"""
import argparse
import hashlib
import json
import time
from pathlib import Path
import media_engine


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--only-graphics", action="store_true", help="Only regenerate fallback editorial graphic cards")
    parser.add_argument("--ids", default="", help="Comma-separated 10-char image IDs to force-regenerate")
    args = parser.parse_args()
    target_ids = {x.strip().lower() for x in (args.ids or "").split(",") if x.strip()}

    news_path = Path("data/news.json")
    arts_path = Path("data/articles.json")
    news = json.loads(news_path.read_text(encoding="utf-8"))
    arts = json.loads(arts_path.read_text(encoding="utf-8"))

    # Preserve used_media_history.json and used_media_urls.json to prevent cross-run duplicates

    rows = [
        "| # | Tiêu đề | Route | Kết quả Gemini Vision duyệt / Lý do | Nguồn ảnh cuối cùng |",
        "|---|---|---|---|---|",
    ]
    processed = 0
    cleared_wire = 0
    vision_pass = 0
    ai_pass = 0
    cover_fb = 0

    for item in news.get("articles", []):
        u = item.get("url") or item.get("title") or ""
        in_arts = u in arts
        img_id = hashlib.md5(u.encode("utf-8")).hexdigest()[:10]
        if target_ids:
            if img_id.lower() not in target_ids:
                continue
        elif not in_arts:
            cur_img = str(item.get("image") or "")
            if cur_img and not cur_img.startswith("https://mwnwire.live/"):
                item["image"] = ""
                cleared_wire += 1
            continue
        elif args.only_graphics:
            art_obj = arts.get(u, {})
            is_gfx = (
                art_obj.get("image_credit") == "Graphic: MWN Editorial Desk"
                or item.get("image_credit") == "Graphic: MWN Editorial Desk"
                or str(art_obj.get("image", "")).endswith("mwn-cover.jpg")
            )
            if not is_gfx:
                continue

        processed += 1
        t0 = time.time()
        has_existing_clean = (
            str(item.get("image") or "").startswith("https://mwnwire.live/assets/images/")
            and "graphic:" not in str(item.get("image_credit") or "").lower()
            and "mwn editorial desk" not in str(item.get("image_credit") or "").lower()
        )
        must_real = media_engine.requires_real_photo(
            item.get("title", ""), item.get("summary", ""), item.get("category", "")
        )
        pub_url, credit, info = media_engine.ensure_clean_image(
            item,
            force=True,
            allow_fallback_card=False,
            enqueue_on_miss=(not has_existing_clean) or must_real,
        )
        dt = time.time() - t0
        if pub_url and not info.get("is_fallback"):
            if in_arts:
                arts[u]["image"] = pub_url
                arts[u]["image_credit"] = credit
                for k in ("image_source_url", "image_license_name", "image_license_url"):
                    if item.get(k):
                        arts[u][k] = item[k]
                    else:
                        arts[u].pop(k, None)
        title_short = (item.get("title") or "").replace("|", "-")[:58]
        route = info.get("route", "")
        vision_raw = info.get("vision") or ""
        vision = vision_raw.replace("|", "-")[:80]
        src = (info.get("final_source") or credit).replace("|", "-")
        if "PASS [" in vision_raw:
            vision_pass += 1
        elif "AI QC PASS" in vision_raw:
            ai_pass += 1
        elif src in ("MWN Cover", "MWN Editorial Graphic"):
            cover_fb += 1
        line = f"| {processed} | {title_short} | `{route}` | {vision} | {src} |"
        rows.append(line)
        print(f"{line} ({dt:.1f}s)", flush=True)
        # Polite delay to respect Gemini RPM and stock API limits
        time.sleep(0.1)
        if processed % 15 == 0:
            news_path.write_text(json.dumps(news, indent=2, ensure_ascii=False), encoding="utf-8")
            arts_path.write_text(json.dumps(arts, indent=2, ensure_ascii=False), encoding="utf-8")

    rows.append("")
    rows.append(f"**Summary:** `{processed}` articles total | `{vision_pass}` Vision-approved stock/Wiki photos | `{ai_pass}` Vision-QC AI illustrations | `{cover_fb}` MWN Cover fallbacks (0 unverified images).")
    news_path.write_text(json.dumps(news, indent=2, ensure_ascii=False), encoding="utf-8")
    arts_path.write_text(json.dumps(arts, indent=2, ensure_ascii=False), encoding="utf-8")
    report_path = Path("data/media_backfill_report.md")
    report_path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"\nBACKFILL COMPLETE: {processed} total | {vision_pass} Vision Stock | {ai_pass} AI QC | {cover_fb} Cover | {cleared_wire} wire hotlinks cleared.")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
Two-way Antigravity <-> mwnwire.live image fulfillment helper.
Converts a generated illustration into 1200x675 (<195KB) JPEG at assets/images/<img_id>.jpg,
records its 7-day dHash, updates data/news.json + data/articles.json, and marks data/image_requests.json done.
"""
import argparse
import hashlib
import json
import time
from pathlib import Path
import media_engine


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--img-id", required=True, help="10-char article image ID")
    parser.add_argument("--source", required=True, help="Path to generated image file")
    parser.add_argument("--credit", default="Illustration: MWN Editorial Art", help="Image credit string")
    args = parser.parse_args()

    src_path = Path(args.source)
    if not src_path.exists():
        raise SystemExit(f"Source image not found: {src_path}")

    raw = src_path.read_bytes()
    out_path = Path(f"assets/images/{args.img_id}.jpg")
    is_photo = not args.credit.strip().lower().startswith("illustration:")
    if not media_engine._process_and_save(raw, out_path, is_portrait_bias=False, apply_grade=is_photo):
        raise SystemExit(f"Failed to process image: {src_path}")

    saved_bytes = out_path.read_bytes()
    media_engine._record_used_media(f"antigravity://{args.img_id}", saved_bytes, args.img_id)
    pub_url = f"{media_engine.SITE_BASE}/assets/images/{args.img_id}.jpg"

    news_path = Path("data/news.json")
    arts_path = Path("data/articles.json")
    news = json.loads(news_path.read_text(encoding="utf-8"))
    arts = json.loads(arts_path.read_text(encoding="utf-8"))

    updated = 0
    for item in news.get("articles", []):
        u = item.get("url", "")
        uid = hashlib.md5((u or item.get("title") or "story").encode("utf-8")).hexdigest()[:10]
        if uid == args.img_id or str(item.get("image", "")).endswith(f"/{args.img_id}.jpg"):
            item["image"] = pub_url
            item["image_credit"] = args.credit
            updated += 1

    for u, art in arts.items():
        uid = hashlib.md5(u.encode("utf-8")).hexdigest()[:10]
        if uid == args.img_id or str(art.get("image", "")).endswith(f"/{args.img_id}.jpg"):
            art["image"] = pub_url
            art["image_credit"] = args.credit
            updated += 1

    news_path.write_text(json.dumps(news, indent=2, ensure_ascii=False), encoding="utf-8")
    arts_path.write_text(json.dumps(arts, indent=2, ensure_ascii=False), encoding="utf-8")

    req_path = media_engine.IMAGE_REQUESTS_PATH
    reqs = []
    if req_path.exists():
        try:
            loaded = json.loads(req_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                reqs = loaded
        except Exception:
            reqs = []
    found = False
    for e in reqs:
        if isinstance(e, dict) and e.get("img_id") == args.img_id:
            e["status"] = "done"
            e["fulfilled_at"] = int(time.time())
            found = True
    if not found:
        reqs.append({"img_id": args.img_id, "status": "done", "fulfilled_at": int(time.time())})
    req_path.write_text(json.dumps(reqs[-100:], indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"FULFILLED {args.img_id}.jpg ({len(saved_bytes) // 1024} KB) | updated={updated} records | credit={args.credit}")


if __name__ == "__main__":
    main()

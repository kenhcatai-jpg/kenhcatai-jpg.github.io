#!/usr/bin/env python3
"""
Two-way Antigravity <-> mwnwire.live image fulfillment helper.
Converts a generated illustration into 1200x675 (<195KB) WebP at assets/images/<img_id>.webp,
records its 7-day dHash, updates data/news.json + data/articles.json, and marks data/image_requests.json done.
"""
import argparse
import hashlib
import json
import time
from pathlib import Path
import media_engine


def _lookup_article_context(img_id: str, news: dict, arts: dict, drafts: dict, reqs: list) -> tuple[str, str, str]:
    if img_id in drafts:
        d_item = drafts[img_id].get("item") or {}
        if d_item.get("title"):
            return d_item.get("title", ""), d_item.get("summary", ""), d_item.get("category", "World")
    for e in reqs:
        if isinstance(e, dict) and e.get("img_id") == img_id and e.get("title"):
            return e.get("title", ""), e.get("summary", ""), e.get("category", "World")
    for item in news.get("articles", []):
        u = item.get("url", "")
        uid = hashlib.md5((u or item.get("title") or "story").encode("utf-8")).hexdigest()[:10]
        if uid == img_id or any(f"/{img_id}.{ext}" in str(item.get("image", "")) for ext in ("webp", "jpg")):
            return item.get("title", ""), item.get("summary", ""), item.get("category", "World")
    for u, art in arts.items():
        uid = hashlib.md5(u.encode("utf-8")).hexdigest()[:10]
        if uid == img_id or any(f"/{img_id}.{ext}" in str(art.get("image", "")) for ext in ("webp", "jpg")):
            return art.get("title", ""), art.get("summary", ""), art.get("category", "World")
    return "", "", "World"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--img-id", required=True, help="10-char article image ID")
    parser.add_argument("--source", default="", help="Path to generated image file")
    parser.add_argument("--credit", default="Illustration: MWN Editorial Art", help="Image credit string")
    parser.add_argument("--source-url", default="", help="Original media source URL (TASL)")
    parser.add_argument("--license-name", default="", help="License short name (TASL)")
    parser.add_argument("--license-url", default="", help="License URL (TASL)")
    parser.add_argument("--portrait", action="store_true", help="Enable face-aware portrait cropping")
    parser.add_argument("--auto-search", action="store_true", help="Run 2-round 4-source real-photo search before failing")
    parser.add_argument("--skip-real-search", action="store_true", help="Skip automatic real-photo search (only when AI illustration is allowed)")
    args = parser.parse_args()

    if not args.source and not args.auto_search:
        raise SystemExit("Either --source or --auto-search is required.")

    out_path = Path(f"assets/images/{args.img_id}.webp")
    news_path = Path("data/news.json")
    arts_path = Path("data/articles.json")
    news = json.loads(news_path.read_text(encoding="utf-8"))
    arts = json.loads(arts_path.read_text(encoding="utf-8"))

    draft_path = media_engine.DRAFT_ARTICLES_PATH
    drafts = {}
    if draft_path.exists():
        try:
            loaded_d = json.loads(draft_path.read_text(encoding="utf-8"))
            if isinstance(loaded_d, dict):
                drafts = loaded_d
        except Exception:
            drafts = {}

    req_path = media_engine.IMAGE_REQUESTS_PATH
    reqs = []
    if req_path.exists():
        try:
            loaded = json.loads(req_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                reqs = loaded
        except Exception:
            reqs = []

    title, summary, category = _lookup_article_context(args.img_id, news, arts, drafts, reqs)
    must_be_real = media_engine.requires_real_photo(title, summary, category)
    ai_allowed = media_engine.allows_ai_illustration(title, summary, category)
    is_ai_credit = args.credit.strip().lower().startswith("illustration:")

    auto_found = False
    if args.auto_search or (is_ai_credit and (must_be_real or not args.skip_real_search)):
        found_credit, found_meta, vision_note = None, {}, ""
        if title:
            try:
                found_credit, found_meta, vision_note, _plan = media_engine.search_real_photo_2_rounds(
                    title, summary, category, out_path
                )
            except Exception as exc:
                vision_note = f"search error: {type(exc).__name__}"
        if found_credit and out_path.exists() and out_path.stat().st_size > 4_000:
            args.credit = found_credit
            args.source_url = (found_meta.get("image_source_url") or "").strip()
            args.license_name = (found_meta.get("image_license_name") or "").strip()
            args.license_url = (found_meta.get("image_license_url") or "").strip()
            auto_found = True
            print(f"[AUTO-REAL-PHOTO] Found verified real photo via 2-round 4-source search ({vision_note})")
        elif args.auto_search:
            raise SystemExit(f"NO_REAL_PHOTO_FOUND for {args.img_id}: {vision_note}")

    if not auto_found and is_ai_credit and (must_be_real or not ai_allowed):
        raise SystemExit(
            f"BLOCKED: '{title}' requires a real photo "
            f"(requires_real_photo={must_be_real}, allows_ai_illustration={ai_allowed}). "
            "AI illustration is forbidden."
        )

    is_photo = not args.credit.strip().lower().startswith("illustration:")
    if not auto_found:
        src_path = Path(args.source)
        if not src_path.exists():
            raise SystemExit(f"Source image not found: {src_path}")
        raw = src_path.read_bytes()
        if not media_engine._process_and_save(raw, out_path, is_portrait_bias=args.portrait, apply_grade=is_photo):
            raise SystemExit(f"Failed to process image: {src_path}")

    saved_bytes = out_path.read_bytes()
    if not auto_found:
        media_engine._record_used_media(f"antigravity://{args.img_id}", saved_bytes, args.img_id)
    v_hash = hashlib.md5(saved_bytes).hexdigest()[:8]
    pub_url = f"{media_engine.SITE_BASE}/assets/images/{args.img_id}.webp?v={v_hash}"

    updated = 0
    promoted = False

    def _apply_tasl(target: dict):
        target["image"] = pub_url
        target["image_credit"] = args.credit
        tasl_pairs = {
            "image_source_url": args.source_url.strip(),
            "image_license_name": args.license_name.strip(),
            "image_license_url": args.license_url.strip(),
        }
        for k, val in tasl_pairs.items():
            if val and is_photo:
                target[k] = val
            else:
                target.pop(k, None)

    if args.img_id in drafts:
        draft = drafts.pop(args.img_id)
        d_item = draft.get("item") or {}
        d_rep = draft.get("report") or {}
        _apply_tasl(d_item)
        _apply_tasl(d_rep)
        d_url = d_item.get("url")
        if d_url:
            arr = [x for x in news.get("articles", []) if x.get("url") != d_url]
            if draft.get("kind") == "niche_seo":
                arr.insert(min(3, len(arr)), d_item)
            else:
                arr.insert(0, d_item)
            news["articles"] = arr
            arts[d_url] = d_rep
            if draft.get("kind") == "niche_seo" and isinstance(draft.get("niche_log_entry"), dict):
                nlog_path = Path("data/niche_seo_log.json")
                nlog = json.loads(nlog_path.read_text(encoding="utf-8")) if nlog_path.exists() else []
                if not any(x.get("url") == d_url for x in nlog):
                    nlog.append(draft["niche_log_entry"])
                    nlog_path.write_text(json.dumps(nlog[-365:], indent=2, ensure_ascii=False), encoding="utf-8")
            updated += 2
            promoted = True
        draft_path.parent.mkdir(parents=True, exist_ok=True)
        draft_path.write_text(json.dumps(drafts, indent=2, ensure_ascii=False), encoding="utf-8")

    if not promoted:
        for item in news.get("articles", []):
            u = item.get("url", "")
            uid = hashlib.md5((u or item.get("title") or "story").encode("utf-8")).hexdigest()[:10]
            if uid == args.img_id or any(f"/{args.img_id}.{ext}" in str(item.get("image", "")) for ext in ("webp", "jpg")):
                _apply_tasl(item)
                updated += 1

        for u, art in arts.items():
            uid = hashlib.md5(u.encode("utf-8")).hexdigest()[:10]
            if uid == args.img_id or any(f"/{args.img_id}.{ext}" in str(art.get("image", "")) for ext in ("webp", "jpg")):
                _apply_tasl(art)
                updated += 1

    news_path.write_text(json.dumps(news, indent=2, ensure_ascii=False), encoding="utf-8")
    arts_path.write_text(json.dumps(arts, indent=2, ensure_ascii=False), encoding="utf-8")

    found = False
    for e in reqs:
        if isinstance(e, dict) and e.get("img_id") == args.img_id:
            e["status"] = "done"
            e["fulfilled_at"] = int(time.time())
            found = True
    if not found:
        reqs.append({"img_id": args.img_id, "status": "done", "fulfilled_at": int(time.time())})
    req_path.write_text(json.dumps(reqs[-100:], indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"FULFILLED {args.img_id}.webp ({len(saved_bytes) // 1024} KB) | updated={updated} records | PROMOTED_DRAFT={promoted} | credit={args.credit}")


if __name__ == "__main__":
    main()

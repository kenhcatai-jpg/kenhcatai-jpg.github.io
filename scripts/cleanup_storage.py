#!/usr/bin/env python3
"""
Storage & Log Auto-Cleanup for kenhcatai-jpg.github.io (mwnwire.live).
- Prunes ONLY non-SEO log/cache/queue JSON files older than retention_days (default: 90 days)
  or trims unbounded URL lists to max_items (default: 1000).
- NEVER touches public HTML articles (articles/*.html), data/articles.json, data/news.json,
  data/slugs.json, or assets/images/.
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_TS_KEYS = ("ts", "date", "published_at", "created_at", "updated_at")


def parse_record_timestamp(rec: dict, ts_keys: tuple[str, ...] = DEFAULT_TS_KEYS) -> float | None:
    if not isinstance(rec, dict):
        return None
    for k in ts_keys:
        val = rec.get(k)
        if val is None or val == "":
            continue
        if isinstance(val, (int, float)):
            ts = float(val)
            if ts > 1e12:
                ts /= 1000.0
            return ts
        if isinstance(val, str):
            s = val.strip()
            if not s:
                continue
            try:
                if len(s) == 10 and s[4] == "-" and s[7] == "-":
                    dt = datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc)
                    return dt.timestamp()
                dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt.timestamp()
            except Exception:
                continue
    return None


def prune_timestamped_records(
    items: list,
    ts_keys: tuple[str, ...] = DEFAULT_TS_KEYS,
    retention_days: int = 90,
    max_items: int = 1000,
    now_ts: float | None = None,
) -> list:
    if not isinstance(items, list):
        return items
    now = now_ts if now_ts is not None else time.time()
    cutoff = now - retention_days * 86400.0

    kept: list = []
    unparsed: list = []
    for item in items:
        ts = parse_record_timestamp(item, ts_keys=ts_keys) if isinstance(item, dict) else None
        if ts is None:
            unparsed.append(item)
        elif ts >= cutoff:
            kept.append(item)

    if unparsed:
        room = max(0, max_items - len(kept))
        if room > 0:
            kept.extend(unparsed[-room:])
    return kept


def prune_id_list(items: list, max_items: int = 1000) -> list:
    if not isinstance(items, list):
        return items
    seen: set = set()
    dedup_rev: list = []
    for item in reversed(items):
        key = item if isinstance(item, (str, int, float)) else json.dumps(item, sort_keys=True)
        if key not in seen:
            seen.add(key)
            dedup_rev.append(item)
    dedup_rev.reverse()
    if len(dedup_rev) > max_items:
        return dedup_rev[-max_items:]
    return dedup_rev


def _save_if_changed(path: Path, data, original_raw: str, dry_run: bool) -> bool:
    new_raw = json.dumps(data, indent=2, ensure_ascii=False)
    if new_raw == original_raw.rstrip("\n"):
        return False
    if not dry_run:
        path.write_text(new_raw, encoding="utf-8")
    return True


def prune_json_targets(root: Path, retention_days: int, max_items: int, dry_run: bool) -> list[str]:
    reports: list[str] = []

    # 1. data/used_media_history.json (list of dicts with `ts`)
    umh_path = root / "data/used_media_history.json"
    if umh_path.exists():
        raw = umh_path.read_text(encoding="utf-8")
        data = json.loads(raw)
        if isinstance(data, list):
            pruned = prune_timestamped_records(data, ts_keys=("ts",), retention_days=retention_days, max_items=max_items)
            changed = _save_if_changed(umh_path, pruned, raw, dry_run)
            reports.append(f"data/used_media_history.json: {len(data)} -> {len(pruned)} (changed={changed})")

    # 2. data/used_media_urls.json (list of strings)
    umu_path = root / "data/used_media_urls.json"
    if umu_path.exists():
        raw = umu_path.read_text(encoding="utf-8")
        data = json.loads(raw)
        if isinstance(data, list):
            pruned = prune_id_list(data, max_items=max_items)
            changed = _save_if_changed(umu_path, pruned, raw, dry_run)
            reports.append(f"data/used_media_urls.json: {len(data)} -> {len(pruned)} (changed={changed})")

    # 3. data/image_requests.json (always keep pending items; prune completed/non-pending > 90d)
    ir_path = root / "data/image_requests.json"
    if ir_path.exists():
        raw = ir_path.read_text(encoding="utf-8")
        data = json.loads(raw)
        if isinstance(data, list):
            pending = [x for x in data if isinstance(x, dict) and x.get("status") == "pending"]
            non_pending = [x for x in data if not (isinstance(x, dict) and x.get("status") == "pending")]
            pruned_done = prune_timestamped_records(
                non_pending, ts_keys=("updated_at", "created_at", "ts"), retention_days=retention_days, max_items=max_items
            )
            pruned = pending + pruned_done
            changed = _save_if_changed(ir_path, pruned, raw, dry_run)
            reports.append(f"data/image_requests.json: {len(data)} -> {len(pruned)} (pending={len(pending)}, changed={changed})")

    # 4. data/niche_seo_log.json
    ns_path = root / "data/niche_seo_log.json"
    if ns_path.exists():
        raw = ns_path.read_text(encoding="utf-8")
        data = json.loads(raw)
        if isinstance(data, list):
            pruned = prune_timestamped_records(
                data, ts_keys=("published_at", "date", "created_at", "ts"), retention_days=retention_days, max_items=max_items
            )
            changed = _save_if_changed(ns_path, pruned, raw, dry_run)
            reports.append(f"data/niche_seo_log.json: {len(data)} -> {len(pruned)} (changed={changed})")

    return reports


def cleanup_temp_dirs(root: Path, temp_max_age_days: int, dry_run: bool) -> list[str]:
    reports: list[str] = []
    cutoff = time.time() - temp_max_age_days * 86400.0
    for dirname in ("tmp", "out"):
        d = root / dirname
        if not d.exists() or not d.is_dir():
            continue
        removed = 0
        for f in d.rglob("*"):
            if not f.is_file() or f.name.startswith("."):
                continue
            try:
                if f.stat().st_mtime < cutoff:
                    if not dry_run:
                        f.unlink(missing_ok=True)
                    removed += 1
            except Exception:
                pass
        reports.append(f"{dirname}/: {removed} file(s) older than {temp_max_age_days}d")
    return reports


def main() -> None:
    ap = argparse.ArgumentParser(description="Auto-prune >90d non-SEO JSON logs in kenhcatai-jpg.github.io.")
    ap.add_argument("--dry-run", action="store_true", help="Preview cleanup without modifying files")
    ap.add_argument("--retention-days", type=int, default=90, help="Days of log history to retain (default: 90)")
    ap.add_argument("--max-items", type=int, default=1000, help="Max items for URL/unparsed lists")
    ap.add_argument("--temp-max-age-days", type=int, default=7, help="Max age in days for tmp/ and out/ files")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent.parent
    mode = "DRY-RUN" if args.dry_run else "APPLY"
    print(f"[CLEANUP:{mode}] retention={args.retention_days}d, max_items={args.max_items}")
    for line in prune_json_targets(root, args.retention_days, args.max_items, args.dry_run):
        print(f"  {line}")
    for line in cleanup_temp_dirs(root, args.temp_max_age_days, args.dry_run):
        print(f"  {line}")


if __name__ == "__main__":
    main()

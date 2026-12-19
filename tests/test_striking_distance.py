import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import build_guides  # noqa: E402
import build_keyword_plan as bkp  # noqa: E402
import build_state_pages as bsp  # noqa: E402
import optimize_striking_distance as osd  # noqa: E402
import write_evergreen_seo as wes  # noqa: E402


class TestStrikingDistanceAndGscGap(unittest.TestCase):
    def test_state_mismatch_not_deduped_and_single_token_tightened(self):
        self.assertFalse(
            bkp._is_same_readiness_topic(
                "florida power outage checklist",
                "Texas Power Outage Checklist",
                query_slug="florida-power-outage-checklist",
                existing_slug="texas-power-outage-checklist",
            )
        )
        self.assertTrue(
            bkp._is_same_readiness_topic(
                "texas power outage checklist",
                "Texas Power Outage Checklist",
                query_slug="texas-power-outage-checklist",
                existing_slug="texas-power-outage-checklist",
            )
        )
        # Single-token query should NOT match a 4-token title
        self.assertFalse(
            bkp._is_same_readiness_topic(
                "generator",
                "How To Use Portable Inverter Generator Safely",
                query_slug="generator",
                existing_slug="portable-inverter-safety",
            )
        )

    def test_weak_ranking_paths(self):
        for weak in ("/", "/index.html", "/readiness.html", "/alerts.html", "/alerts/texas.html"):
            self.assertTrue(bkp._is_weak_ranking_path(weak), msg=weak)
        for strong in ("/articles/texas-blackout-guide-111111.html", "/guides/best-72-hour-blackout-power-outage-kit.html"):
            self.assertFalse(bkp._is_weak_ranking_path(strong), msg=strong)

    def test_refresh_keyword_plan_classifies_gsc_gap_vs_opportunity(self):
        striking = {
            "has_data": True,
            "windows": {
                "90d": {
                    "pairs": [
                        {
                            "query": "how to purify emergency water in florida",
                            "path": "/alerts/florida.html",
                            "impressions": 22,
                            "clicks": 0,
                            "position": 18.5,
                        },
                        {
                            "query": "how to prepare for texas blackout",
                            "path": "/articles/how-to-prepare-for-texas-blackout-abc123.html",
                            "impressions": 30,
                            "clicks": 1,
                            "position": 12.0,
                        },
                    ],
                    "pages": [],
                },
                "28d": {"pairs": [], "pages": []},
            },
        }
        with tempfile.TemporaryDirectory() as td:
            plan_path = Path(td) / "keyword_plan.json"
            with mock.patch.object(bkp, "fetch_google_suggest_us", return_value=[]), \
                 mock.patch.object(bkp, "fetch_google_trends_us", return_value=[]), \
                 mock.patch.object(bkp, "_fetch_json_safe", return_value=None), \
                 mock.patch.object(bkp, "_load_best_gsc_data", return_value=None):
                plan = bkp.refresh_keyword_plan(
                    dry_run=True,
                    path=plan_path,
                    gsc_data_override={"has_data": False},
                    gsc_striking_override=striking,
                )
            kws = {k["primary_keyword"]: k for k in plan.get("keywords") or []}
            self.assertIn("how to purify emergency water in florida", kws)
            self.assertEqual(kws["how to purify emergency water in florida"]["source"], "gsc_gap")
            self.assertEqual(kws["how to purify emergency water in florida"]["status"], "queued")
            self.assertIn("how to prepare for texas blackout", kws)
            self.assertEqual(kws["how to prepare for texas blackout"]["source"], "gsc_opportunity")
            self.assertEqual(kws["how to prepare for texas blackout"]["status"], "update_existing")

    def test_write_evergreen_gsc_only_never_falls_back_to_backlog(self):
        state = {"published": []}
        empty_plan = {"keywords": [{"primary_keyword": "how to prepare for power outage", "status": "queued", "source": "google_suggest_us"}]}
        with mock.patch.object(bkp, "load_keyword_plan", return_value=empty_plan), \
             mock.patch.object(wes, "_niche_locked_clusters", return_value=set()):
            picked = wes.select_topic(state, {"has_data": False}, None, gsc_only=True)
            self.assertIsNone(picked)

    def test_select_gsc_opportunity_skips_dedicated_article_and_commercial(self):
        striking = {
            "has_data": True,
            "windows": {
                "28d": {
                    "pairs": [
                        {
                            "query": "best solar generator jackery",
                            "path": "/",
                            "impressions": 50,
                            "clicks": 0,
                            "position": 10.0,
                        },
                        {
                            "query": "how to prepare for texas blackout",
                            "path": "/articles/how-to-prepare-for-texas-blackout-111111.html",
                            "impressions": 40,
                            "clicks": 0,
                            "position": 9.0,
                        },
                        {
                            "query": "how to keep water safe for hurricane in florida",
                            "path": "/alerts/florida.html",
                            "impressions": 18,
                            "clicks": 0,
                            "position": 14.0,
                        },
                    ]
                }
            },
        }
        picked = wes.select_gsc_opportunity(striking, None, [], {"published": []})
        self.assertIsNotNone(picked)
        self.assertEqual(picked["keyword"], "how to keep water safe for hurricane in florida")

    def test_optimize_striking_candidates_and_apply_updates(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            now = datetime(2026, 12, 20, 12, 0, 0, tzinfo=timezone.utc)
            url_a = "https://example.com/a"
            url_b = "https://example.com/b"
            url_s = "https://example.com/s"
            slug_a = "florida-grid-backup-guide-111111"
            slug_b = "texas-freeze-pipe-prep-222222"
            slug_s = "florida-hurricane-water-prep-333333"

            striking_path = tmp / "gsc_striking_distance.json"
            striking_path.write_text(json.dumps({
                "has_data": True,
                "updated_at": now.isoformat(),
                "windows": {
                    "28d": {
                        "pages": [
                            {"path": f"/articles/{slug_a}.html", "impressions": 45, "clicks": 1, "ctr": 2.2, "position": 11.4},
                            {"path": f"/articles/{slug_b}.html", "impressions": 30, "clicks": 0, "ctr": 0.0, "position": 24.5},
                        ],
                        "pairs": [
                            {"query": "florida backup power checklist", "path": f"/articles/{slug_a}.html", "impressions": 28, "clicks": 1, "position": 10.8},
                        ],
                    },
                    "90d": {"pages": [], "pairs": []},
                },
            }), encoding="utf-8")

            arts_path = tmp / "articles.json"
            arts_path.write_text(json.dumps({
                url_a: {"paragraphs": ["Florida grid outages require backup readiness."], "faqs": []},
                url_b: {"paragraphs": ["Texas freeze readiness steps."], "faqs": []},
                url_s: {"paragraphs": ["Florida hurricane water storage basics."], "faqs": []},
            }), encoding="utf-8")

            news_path = tmp / "news.json"
            news_path.write_text(json.dumps({
                "articles": [
                    {"url": url_a, "title": "Florida Grid Backup Readiness Guide", "summary": "Summary A", "category": "Readiness"},
                    {"url": url_b, "title": "Texas Freeze Pipe Prep", "summary": "Summary B", "category": "Readiness"},
                    {"url": url_s, "title": "Florida Hurricane Water Prep", "summary": "Summary S", "category": "Readiness"},
                ]
            }), encoding="utf-8")

            slugs_path = tmp / "slugs.json"
            slugs_path.write_text(json.dumps({
                url_a: f"articles/{slug_a}.html",
                url_b: f"articles/{slug_b}.html",
                url_s: f"articles/{slug_s}.html",
            }), encoding="utf-8")

            striking_data = json.loads(striking_path.read_text(encoding="utf-8"))
            news_by_url = {a["url"]: a for a in json.loads(news_path.read_text(encoding="utf-8"))["articles"]}
            cands_tier_a = osd.select_striking_candidates(
                striking_data=striking_data,
                slugs_map=json.loads(slugs_path.read_text(encoding="utf-8")),
                articles_map=json.loads(arts_path.read_text(encoding="utf-8")),
                news_by_url=news_by_url,
                deep_recent=set(),
                ctr_recent=set(),
                striking_links={},
                tier_a_only=True,
            )
            self.assertEqual([c["slug"] for c in cands_tier_a], [slug_a])
            self.assertEqual(cands_tier_a[0]["tier"], "A")
            self.assertEqual(cands_tier_a[0]["paired_queries"][0]["query"], "florida backup power checklist")

            apply_file = tmp / "apply.json"
            apply_file.write_text(json.dumps({
                slug_a: {
                    "seo_title": "Florida Backup Power Checklist for Multi-Day Outages",
                    "meta_description": "Use this Florida backup power checklist to size battery stations, protect refrigerators, and keep medical devices running during multi-day grid outages.",
                    "append_sections": [
                        {
                            "heading": "Florida Outage Wattage Checklist",
                            "paragraphs": ["Keep refrigerators under 40 degrees with a 1,000Wh-class battery bank."],
                        }
                    ],
                    "add_faqs": [
                        {"q": "How long does a 1,000Wh power station run a fridge?", "a": "Typically 8 to 14 hours depending on compressor duty cycle."}
                    ],
                    "inbound_from_articles": [{"slug": slug_s, "anchor": "Florida Grid Backup Readiness Guide"}],
                    "boost_from_guides": ["best-72-hour-blackout-power-outage-kit"],
                    "boost_from_alerts": ["florida"],
                }
            }), encoding="utf-8")

            log_path = tmp / "striking_distance_log.json"
            links_path = tmp / "striking_links.json"
            res = osd.apply_striking_updates(
                apply_path=apply_file,
                articles_path=arts_path,
                news_path=news_path,
                slugs_path=slugs_path,
                log_path=log_path,
                links_path=links_path,
                striking_path=striking_path,
                dry_run=False,
                skip_build=True,
                fetch_remote=False,
                now_dt=now,
            )
            self.assertEqual(res["status"], "applied")
            self.assertEqual(res["applied_count"], 1)

            updated_arts = json.loads(arts_path.read_text(encoding="utf-8"))
            self.assertIn("## Florida Outage Wattage Checklist", updated_arts[url_a]["paragraphs"])
            self.assertEqual(len(updated_arts[url_a]["faqs"]), 1)
            self.assertIn(f"/articles/{slug_a}.html", " ".join(updated_arts[url_s]["paragraphs"]))

            links_obj = json.loads(links_path.read_text(encoding="utf-8"))
            self.assertEqual(links_obj["guides"]["best-72-hour-blackout-power-outage-kit"][0]["href"], f"/articles/{slug_a}.html")
            self.assertEqual(links_obj["alerts"]["florida"][0]["href"], f"/articles/{slug_a}.html")

            # Verify 35d cooldown excludes slug_a
            recent = osd._load_recent_deep_slugs(log_path=log_path, now_dt=now + timedelta(days=10), cooldown_days=35)
            self.assertIn(slug_a, recent)

    def test_build_guides_and_state_pages_consume_striking_links(self):
        html_out = build_guides.build_guide_html(
            build_guides.GUIDES[0],
            "2026-12-20T12:00:00+00:00",
            spoke_links=[{"href": "/articles/florida-grid-backup-guide-111111.html", "title": "Florida Grid Backup Readiness Guide"}],
        )
        self.assertIn("Related U.S. Preparedness &amp; Field Reports", html_out)
        self.assertIn("/articles/florida-grid-backup-guide-111111.html", html_out)

        news_idx = [
            ("Texas Grid Update", "ERCOT alert", "/articles/texas-grid-111.html", "2026-12-19"),
            ("Texas Storm Prep", "Texas storm", "/articles/texas-storm-222.html", "2026-12-18"),
            ("Texas Freeze Guide", "Texas freeze", "/articles/texas-freeze-333.html", "2026-12-17"),
            ("Texas Water Safety", "Texas boil water", "/articles/texas-water-444.html", "2026-12-16"),
        ]
        matched = bsp._match_state_articles(
            "Texas",
            "ERCOT",
            news_idx,
            limit=4,
            state_slug="texas",
            striking_links={"alerts": {"texas": ["/articles/texas-freeze-333.html"]}},
            gsc_paths={"/articles/texas-water-444.html"},
        )
        self.assertEqual(len(matched), 4)
        self.assertEqual(matched[0][1], "/articles/texas-freeze-333.html")
        self.assertEqual(matched[1][1], "/articles/texas-water-444.html")


if __name__ == "__main__":
    unittest.main()

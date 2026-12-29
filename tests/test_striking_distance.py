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
        # Single-token query should NOT match a 4-token title or a 2-token distinct topic
        self.assertFalse(
            bkp._is_same_readiness_topic(
                "generator",
                "How To Use Portable Inverter Generator Safely",
                query_slug="generator",
                existing_slug="portable-inverter-safety",
            )
        )
        self.assertFalse(
            bkp._is_same_readiness_topic(
                "rolling blackout preparation tips",
                "ercot rolling blackout tips",
                query_slug="rolling-blackout-preparation-tips",
                existing_slug="ercot-rolling-blackout-tips",
            )
        )
        self.assertTrue(
            bkp._is_same_readiness_topic(
                "rolling blackout preparation tips",
                "rolling blackout checklist",
                query_slug="rolling-blackout-preparation-tips",
                existing_slug="rolling-blackout-checklist",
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

        grid_only = [
            ("PJM Alert 1", "PJM grid", "/articles/pjm-1.html", "2026-12-20"),
            ("PJM Alert 2", "PJM grid", "/articles/pjm-2.html", "2026-12-19"),
            ("PJM Alert 3", "PJM grid", "/articles/pjm-3.html", "2026-12-18"),
        ]
        dc_matched = bsp._match_state_articles("District of Columbia", "PJM / Pepco", grid_only, limit=4, state_slug="district-of-columbia")
        self.assertEqual(len(dc_matched), 2)

    def test_hub_and_spoke_anti_cannibalization_gate_blocks_hub_and_top30(self):
        hubs = [
            {"slug": "best-72-hour-blackout-power-outage-kit", "title": "Best 72-Hour Blackout & Power Outage Kit"},
            {"slug": "emergency-water-filtration-storage-guide", "title": "Emergency Water Filtration & Storage Guide"},
        ]
        top30 = [
            {
                "path": "/articles/how-to-prepare-for-winter-blackout-850a38.html",
                "slug": "how-to-prepare-for-winter-blackout",
                "title": "How to Prepare for Winter Blackout Outages: Heat, Pipes and Backup Power",
                "keyword": "how to prepare for winter blackout",
                "position": 14.0,
                "paired_queries": ["winter power outage preparation checklist"],
            }
        ]
        existing = [
            {
                "slug": "how-to-boil-water-during-power-outage",
                "title": "How to Boil Water During Power Outage: CDC 1-Minute Rule & Safe Options",
                "keyword": "how to boil water during power outage",
            }
        ]

        # 1. Overlaps Hub title/slug -> blocked
        ok_hub, reason_hub, _ = wes.check_anti_cannibalization(
            "best 72 hour blackout power outage kit",
            hub_records=hubs,
            top30_records=top30,
            existing_records=existing,
        )
        self.assertFalse(ok_hub)
        self.assertIn("overlaps_hub", reason_hub)

        # 2. Overlaps Top-30 GSC URL / paired query -> blocked
        ok_top30, reason_top30, _ = wes.check_anti_cannibalization(
            "winter power outage preparation checklist",
            hub_records=hubs,
            top30_records=top30,
            existing_records=existing,
        )
        self.assertFalse(ok_top30)
        self.assertIn("overlaps_top30", reason_top30)

        # 3. Overlaps existing article -> blocked
        ok_ex, reason_ex, _ = wes.check_anti_cannibalization(
            "how to boil water during power outage",
            hub_records=hubs,
            top30_records=top30,
            existing_records=existing,
        )
        self.assertFalse(ok_ex)
        self.assertIn("overlaps_existing", reason_ex)

        # 4. Distinct adjacent spoke angle -> allowed
        ok_spoke, reason_spoke, _ = wes.check_anti_cannibalization(
            "how long does food last in fridge without power",
            hub_records=hubs,
            top30_records=top30,
            existing_records=existing,
        )
        self.assertTrue(ok_spoke, reason_spoke)

    def test_hub_power_injection_and_apply_json_bidirectional_links(self):
        hub = "/guides/best-72-hour-blackout-power-outage-kit.html"
        paras = [
            "An unopened refrigerator keeps perishable food below 40 degrees for about four hours during a power outage.",
            "## USDA Four-Hour Refrigerator Rule",
            "Keep doors shut during outages in South Carolina and track freezer ice crystals before discarding food.",
            "### Freezer & Cooler Thresholds",
            "A full freezer holds safe cold temperatures for roughly 48 hours if the door remains closed.",
            "| Storage Compartment | Safe Hours | Threshold |\n| --- | --- | --- |\n| Closed Fridge | 4 hours | 40 F |\n| Full Freezer | 48 hours | 0 F |",
            "- Check dairy and meat temperatures immediately once utility power returns.",
            "## Household Action Plan",
            "Use a calibrated appliance thermometer so your family never guesses on food safety after a storm.",
        ]
        updated, stats = wes.inject_hub_and_spoke_links(
            paras,
            hub,
            alert_href="/alerts/south-carolina.html",
            alert_state_name="South Carolina",
            headline="How Long Does Food Last in the Fridge Without Power?",
            cluster_id="blackout_72h",
        )
        self.assertGreaterEqual(stats["hub_link_count"], 2)
        self.assertLessEqual(stats["hub_link_count"], 3)
        self.assertEqual(wes.count_hub_links(updated, hub), stats["hub_link_count"])
        self.assertIn("/alerts/south-carolina.html", " ".join(updated))

        # Verify varied anchor texts across the injected Hub links
        anchors = set(
            __import__("re").findall(
                r"\[([^\[\]]+)\]\(/guides/best-72-hour-blackout-power-outage-kit\.html\)",
                " ".join(updated),
            )
        )
        self.assertGreaterEqual(len(anchors), 2)

        # End-to-end apply_spoke_json + build_guides bidirectional link check in temp dir
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            img_path = tmp / "sample.png"
            # Minimal valid 1x1 PNG or test with mocked _process_and_save
            img_path.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")

            long_body = [
                "An unopened refrigerator holds safe food temperatures below 40 degrees for four hours during a utility blackout, while a full freezer stays cold for up to 48 hours.",
                "## How Long Food Lasts Without Power",
                "In South Carolina coastal outages and Texas summer grid events, keeping refrigerator doors closed preserves cold air longest so households avoid preventable spoilage.",
                "Food safety during utility blackouts depends on keeping perishable meat, poultry, milk, and leftovers below 40 degrees Fahrenheit inside an insulated compartment.",
                "### Freezer and Cooler Rules",
                "A half-full freezer holds safe sub-zero temperatures for roughly 24 hours, whereas a tightly packed full freezer retains cold air for up to 48 hours.",
                "| Compartment | Safe Window | Key Threshold |\n| --- | --- | --- |\n| Closed Fridge | 4 hours | 40 F |\n| Full Freezer | 48 hours | 0 F |",
                "- Pack digital appliance thermometers inside both refrigerator and freezer shelves ahead of severe storm watches.",
                "## Cooler Staging & Ice Pack Strategy",
                "Transfer high-priority dairy, infant formula, and meat to insulated hard coolers packed with frozen gel blocks if restoration estimates exceed four hours.",
                "## When to Discard Perishable Food",
                "Never taste questionable meat, poultry, or dairy to judge safety after an extended utility outage because spoilage bacteria may not alter odor.",
            ]
            topics_extra = [
                "insulated cooler staging with frozen gel packs",
                "appliance thermometer placement on the middle shelf",
                "separating raw meats inside sealed leak-proof bins",
                "checking ice crystals before refreezing thawed packages",
                "discarding soft cheeses and opened dairy above forty degrees",
                "keeping dry goods and shelf-stable canned meals accessible",
                "monitoring county utility restoration notices in South Carolina",
                "coordinating backup cooler ice blocks in Texas heatwaves",
                "labeling expiration times when grid power drops overnight",
                "avoiding unnecessary door openings during multi-hour outages",
            ]
            idx_e = 0
            while sum(len(p.split()) for p in long_body) < 820:
                detail = topics_extra[idx_e % len(topics_extra)]
                idx_e += 1
                long_body.append(
                    f"Step {idx_e} for household readiness covers {detail}, ensuring families verify USDA 40-degree storage limits, "
                    f"track cumulative outage duration accurately, protect refrigerated medications in separate coolers, "
                    f"and follow state emergency management food safety guidance without opening main appliance seals."
                )

            spoke_json = tmp / "spoke.json"
            spoke_json.write_text(json.dumps({
                "headline": "How Long Does Food Last in the Fridge Without Power? USDA 4-Hour Rules",
                "seo_title": "How Long Does Food Last in Fridge Without Power?",
                "meta_description": "Learn USDA 4-hour refrigerator and 48-hour freezer food safety timelines during U.S. power outages, plus cooler thresholds for South Carolina and Texas.",
                "keyword": "how long does food last in fridge without power",
                "hub_target": hub,
                "alert_hub_target": "/alerts/south-carolina.html",
                "spoke_intent_angle": "food_safety_timeline",
                "cluster": "blackout_72h",
                "paragraphs": long_body,
                "faqs": [
                    {"q": "How long is milk safe in a fridge without power?", "a": "Milk stays safe up to four hours in an unopened refrigerator held below 40 degrees Fahrenheit."},
                    {"q": "Can I refreeze thawed meat after a blackout?", "a": "You can safely refreeze meat only if it still contains ice crystals or remained at 40 degrees or below."},
                    {"q": "How long does a full freezer stay cold?", "a": "A full unopened freezer keeps food frozen for about 48 hours, or 24 hours if half full."},
                ],
                "image": str(img_path),
                "credit": "Photo: U.S. Department of Agriculture (Public Domain)",
            }), encoding="utf-8")

            arts_p = tmp / "articles.json"
            news_p = tmp / "news.json"
            slugs_p = tmp / "slugs.json"
            state_p = tmp / "state.json"
            plan_p = tmp / "plan.json"
            niche_p = tmp / "niche.json"
            arts_p.write_text("{}", encoding="utf-8")
            news_p.write_text('{"articles": []}', encoding="utf-8")
            slugs_p.write_text("{}", encoding="utf-8")
            state_p.write_text('{"published": [], "used_backlog_ids": []}', encoding="utf-8")
            plan_p.write_text('{"keywords": []}', encoding="utf-8")
            niche_p.write_text("[]", encoding="utf-8")

            def _fake_save(raw_bytes, out_path, is_portrait_bias=False, apply_grade=True):
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_bytes(b"RIFF\x1a\x00\x00\x00WEBPVP8 ")
                return True

            with mock.patch.object(wes.media_engine, "_is_duplicate_media", return_value=False), \
                 mock.patch.object(wes.media_engine, "_process_and_save", side_effect=_fake_save), \
                 mock.patch.object(wes.media_engine, "_record_used_media"):
                res = wes.apply_spoke_json(
                    spoke_json,
                    force=True,
                    skip_build=True,
                    articles_path=arts_p,
                    news_path=news_p,
                    slugs_path=slugs_p,
                    state_path=state_p,
                    plan_path=plan_p,
                    niche_log_path=niche_p,
                    gsc_data_override={"has_data": False},
                    assets_dir=tmp / "assets",
                    now_dt=datetime(2026, 12, 22, 3, 0, 0, tzinfo=timezone.utc),
                )

            self.assertEqual(res["status"], "published", msg=res)
            self.assertEqual(res["published_count"], 1)
            self.assertGreaterEqual(res["published"][0]["hub_link_count"], 2)

            arts_data = json.loads(arts_p.read_text(encoding="utf-8"))
            pub_url = res["published"][0]["url"]
            eg_blk = arts_data[pub_url]["evergreen_seo"]
            self.assertEqual(eg_blk["hub_target"], hub)
            self.assertEqual(eg_blk["spoke_intent_angle"], "food_safety_timeline")
            self.assertTrue(eg_blk["anti_cannibalization_checked"])

            state_data = json.loads(state_p.read_text(encoding="utf-8"))
            self.assertEqual(state_data["published"][0]["hub_target"], hub)
            self.assertTrue(state_data["published"][0]["anti_cannibalization_checked"])

            spoke_map = build_guides._load_guide_spoke_links(
                striking_links_path=tmp / "missing_sl.json",
                news_path=news_p,
                slugs_path=slugs_p,
                articles_path=arts_p,
            )
            guide_slug = "best-72-hour-blackout-power-outage-kit"
            self.assertTrue(any("how-long-does-food-last" in x["href"] for x in spoke_map[guide_slug]))
            guide_html = build_guides.build_guide_html(
                build_guides.GUIDES[0],
                "2026-12-22T03:00:00+00:00",
                spoke_links=spoke_map[guide_slug],
            )
            self.assertIn("Related Readiness Deep-Dives", guide_html)

            # Verify apply_spoke_json rejects a Hub-cannibalizing payload
            bad_json = tmp / "bad_spoke.json"
            bad_json.write_text(json.dumps({
                "headline": "72-Hour Blackout Power Outage Kit Guide",
                "meta_description": "A complete 72-hour blackout power outage kit guide for U.S. households preparing for extended grid blackouts and severe weather.",
                "keyword": "72 hour blackout power outage kit",
                "hub_target": hub,
                "paragraphs": long_body,
                "faqs": [
                    {"q": "How long is milk safe in a fridge without power?", "a": "Milk stays safe up to four hours in an unopened refrigerator held below 40 degrees Fahrenheit."},
                    {"q": "Can I refreeze thawed meat after a blackout?", "a": "You can safely refreeze meat only if it still contains ice crystals or remained at 40 degrees or below."},
                    {"q": "How long does a full freezer stay cold?", "a": "A full unopened freezer keeps food frozen for about 48 hours, or 24 hours if half full."},
                ],
                "image": str(img_path),
                "credit": "Photo: U.S. Department of Agriculture (Public Domain)",
            }), encoding="utf-8")
            with mock.patch.object(wes.media_engine, "_is_duplicate_media", return_value=False):
                bad_res = wes.apply_spoke_json(
                    bad_json,
                    force=True,
                    skip_build=True,
                    articles_path=arts_p,
                    news_path=news_p,
                    slugs_path=slugs_p,
                    state_path=state_p,
                    plan_path=plan_p,
                    niche_log_path=niche_p,
                    gsc_data_override={"has_data": False},
                    assets_dir=tmp / "assets",
                    now_dt=datetime(2026, 12, 22, 4, 0, 0, tzinfo=timezone.utc),
                )
            self.assertEqual(bad_res["status"], "rejected")
            self.assertIn("Anti-cannibalization gate blocked", bad_res["errors"][0])

    def test_refresh_keyword_plan_preserves_and_backfills_published_url(self):
        slug = "how-to-lower-winter-electric-bill-during-cold-snap"
        pub_url = f"https://mwnwire.live/articles/{slug}-551c89.html"
        pub_at = "2026-12-19T22:37:43.430607+00:00"
        with tempfile.TemporaryDirectory() as td:
            plan_path = Path(td) / "keyword_plan.json"
            plan_path.write_text(json.dumps({
                "updated_at": "2026-12-20T00:00:00+00:00",
                "keywords": [{
                    "id": slug,
                    "target_slug": slug,
                    "primary_keyword": "how to lower winter electric bill during cold snap",
                    "cluster": "personal_finance",
                    "status": "published",
                    "published_url": pub_url,
                    "published_at": pub_at,
                }],
            }), encoding="utf-8")
            with mock.patch.object(bkp, "fetch_google_suggest_us", return_value=[]), \
                 mock.patch.object(bkp, "fetch_google_trends_us", return_value=[]), \
                 mock.patch.object(bkp, "_fetch_json_safe", return_value=None), \
                 mock.patch.object(bkp, "_load_best_gsc_data", return_value=None), \
                 mock.patch.object(bkp, "_load_best_gsc_striking_data", return_value=None):
                plan = bkp.refresh_keyword_plan(dry_run=True, path=plan_path)
            by_id = {k.get("id"): k for k in plan.get("keywords") or []}
            self.assertIn(slug, by_id)
            self.assertEqual(by_id[slug]["status"], "published")
            self.assertEqual(by_id[slug]["published_url"], pub_url)
            self.assertEqual(by_id[slug]["published_at"], pub_at)

            # Also verify published items without prior published_url get backfilled from existing_pages
            for item in plan.get("keywords") or []:
                if item.get("status") == "published":
                    self.assertTrue(
                        str(item.get("published_url") or "").startswith("https://mwnwire.live/"),
                        f"Missing published_url on {item.get('id')}",
                    )


if __name__ == "__main__":
    unittest.main()

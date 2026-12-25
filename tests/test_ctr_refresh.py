import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import build_seo as bs
import refresh_ctr_from_gsc as rcg


class TestCtrRefresh(unittest.TestCase):
    def _write_fixture(self, tmp: Path, refreshes: list[dict] | None = None):
        now = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
        gsc_data = {
            "has_data": True,
            "updated_at": now.isoformat(),
            "windows": {
                "28d": {
                    "top_pages": [
                        {
                            "path": "/articles/sap-ecc-deadline-guide-b5d378.html",
                            "clicks": 0,
                            "impressions": 120,
                            "ctr": 0.0,
                            "position": 5.2,
                        },
                        {
                            "path": "/articles/home-prayer-case-409a0b.html",
                            "clicks": 1,
                            "impressions": 80,
                            "ctr": 1.25,
                            "position": 9.8,
                        },
                        {
                            "path": "/articles/high-ctr-page-111111.html",
                            "clicks": 5,
                            "impressions": 100,
                            "ctr": 5.0,
                            "position": 4.0,
                        },
                        {
                            "path": "/articles/low-impr-page-222222.html",
                            "clicks": 0,
                            "impressions": 10,
                            "ctr": 0.0,
                            "position": 6.0,
                        },
                        {
                            "path": "/articles/deep-page-333333.html",
                            "clicks": 0,
                            "impressions": 90,
                            "ctr": 0.0,
                            "position": 24.0,
                        },
                        {
                            "path": "/alerts/texas.html",
                            "clicks": 0,
                            "impressions": 200,
                            "ctr": 0.0,
                            "position": 7.0,
                        },
                    ],
                    "top_queries": [
                        {
                            "query": "sap ecc 6.0 end of life 2027 cost",
                            "clicks": 0,
                            "impressions": 30,
                            "ctr": 0.0,
                            "position": 5.0,
                        },
                        {
                            "query": "supreme court home prayer zoning case",
                            "clicks": 1,
                            "impressions": 20,
                            "ctr": 5.0,
                            "position": 8.0,
                        },
                    ],
                }
            },
        }
        urls = {
            "sap": "https://example.com/sap-ecc",
            "pray": "https://example.com/home-prayer",
            "high": "https://example.com/high-ctr",
            "low": "https://example.com/low-impr",
            "deep": "https://example.com/deep",
        }
        slugs_map = {
            urls["sap"]: "articles/sap-ecc-deadline-guide-b5d378.html",
            urls["pray"]: "articles/home-prayer-case-409a0b.html",
            urls["high"]: "articles/high-ctr-page-111111.html",
            urls["low"]: "articles/low-impr-page-222222.html",
            urls["deep"]: "articles/deep-page-333333.html",
        }
        articles_map = {
            urls["sap"]: {
                "paragraphs": [
                    "SAP enterprise customers face a 2027 support deadline for legacy ECC 6.0 systems, weighing S/4HANA migration costs against extended maintenance premiums.",
                    "IT leaders report that rushing cloud transitions risks operational downtime across supply chain and finance workloads.",
                ],
                "card_summary": "Old summary.",
            },
            urls["pray"]: {
                "paragraphs": [
                    "The Supreme Court is weighing whether local zoning laws can block an Ohio homeowner from hosting neighborhood Jewish prayer gatherings.",
                    "Under the Religious Land Use and Institutionalized Persons Act, courts must evaluate whether residential assembly limits impose a substantial burden.",
                ],
                "card_summary": "Old prayer summary.",
            },
            urls["high"]: {"paragraphs": ["High CTR article body."], "card_summary": "High CTR."},
            urls["low"]: {"paragraphs": ["Low impression body."], "card_summary": "Low impr."},
            urls["deep"]: {"paragraphs": ["Deep rank body."], "card_summary": "Deep rank."},
        }
        news_obj = {
            "articles": [
                {"url": urls["sap"], "title": "ECC You Later: SAP Users Sail Past 2027 Support Deadline", "summary": "Old summary.", "category": "Innovation", "published_at": "2026-12-08T10:00:00+00:00"},
                {"url": urls["pray"], "title": "He Invited Neighbors Over to Pray. Now It Is a Supreme Court Case.", "summary": "Old prayer summary.", "category": "US & Canada", "published_at": "2026-12-09T10:00:00+00:00"},
                {"url": urls["high"], "title": "High CTR Story", "summary": "High CTR.", "category": "Business", "published_at": "2026-12-09T10:00:00+00:00"},
                {"url": urls["low"], "title": "Low Impression Story", "summary": "Low impr.", "category": "Business", "published_at": "2026-12-09T10:00:00+00:00"},
                {"url": urls["deep"], "title": "Deep Rank Story", "summary": "Deep rank.", "category": "Business", "published_at": "2026-12-09T10:00:00+00:00"},
            ]
        }

        gsc_path = tmp / "gsc_metrics.json"
        arts_path = tmp / "articles.json"
        news_path = tmp / "news.json"
        slugs_path = tmp / "slugs.json"
        log_path = tmp / "ctr_refresh_log.json"

        gsc_path.write_text(json.dumps(gsc_data), encoding="utf-8")
        arts_path.write_text(json.dumps(articles_map), encoding="utf-8")
        news_path.write_text(json.dumps(news_obj), encoding="utf-8")
        slugs_path.write_text(json.dumps(slugs_map), encoding="utf-8")
        if refreshes is not None:
            log_path.write_text(json.dumps({"refreshes": refreshes}), encoding="utf-8")

        return now, urls, gsc_path, arts_path, news_path, slugs_path, log_path

    def test_selects_qualifying_pages_respects_cooldown_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            now = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
            # Mark 'home-prayer-case-409a0b' as refreshed 5 days ago -> excluded by 21d cooldown
            # Mark 'sap-ecc-deadline-guide-b5d378' as refreshed 25 days ago -> eligible again
            refreshes = [
                {"slug": "home-prayer-case-409a0b", "refreshed_at": (now - timedelta(days=5)).isoformat()},
                {"slug": "sap-ecc-deadline-guide-b5d378", "refreshed_at": (now - timedelta(days=25)).isoformat()},
            ]
            now, urls, gsc_path, arts_path, news_path, slugs_path, log_path = self._write_fixture(tmp, refreshes=refreshes)

            res1 = rcg.run_ctr_refresh(
                articles_path=arts_path,
                news_path=news_path,
                slugs_path=slugs_path,
                log_path=log_path,
                gsc_path=gsc_path,
                limit=5,
                dry_run=False,
                skip_build=True,
                fetch_remote=False,
                now_dt=now,
                api_keys=[],
            )
            self.assertEqual(res1["status"], "updated")
            self.assertEqual(res1["updated_count"], 1)
            self.assertEqual(res1["updated"][0]["slug"], "sap-ecc-deadline-guide-b5d378")
            self.assertLessEqual(len(res1["updated"][0]["new_seo_title"]), 60)
            self.assertLessEqual(len(res1["updated"][0]["new_meta_description"]), 155)
            self.assertIn("sap ecc", res1["updated"][0]["new_seo_title"].lower())

            # Verify slugs & paragraphs unchanged
            arts_after = json.loads(arts_path.read_text(encoding="utf-8"))
            self.assertEqual(
                arts_after[urls["sap"]]["paragraphs"][0],
                "SAP enterprise customers face a 2027 support deadline for legacy ECC 6.0 systems, weighing S/4HANA migration costs against extended maintenance premiums.",
            )
            self.assertEqual(arts_after[urls["sap"]]["seo_title"], res1["updated"][0]["new_seo_title"])
            self.assertEqual(arts_after[urls["sap"]]["meta_description"], res1["updated"][0]["new_meta_description"])

            # Second run immediately after must be idempotent (0 updates due to 21d log)
            res2 = rcg.run_ctr_refresh(
                articles_path=arts_path,
                news_path=news_path,
                slugs_path=slugs_path,
                log_path=log_path,
                gsc_path=gsc_path,
                limit=5,
                dry_run=False,
                skip_build=True,
                fetch_remote=False,
                now_dt=now + timedelta(minutes=5),
                api_keys=[],
            )
            self.assertEqual(res2["status"], "idle_no_candidates")
            self.assertEqual(res2["updated_count"], 0)

    def test_dry_run_does_not_mutate_files_and_gemini_override_is_validated(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            now, urls, gsc_path, arts_path, news_path, slugs_path, log_path = self._write_fixture(tmp)
            orig_arts = arts_path.read_text(encoding="utf-8")

            def fake_gemini(payload, keys, models, state, log_prefix=""):
                return {
                    "seo_title": "SAP ECC 6.0 End of Life: 2027 Extended Maintenance Cost",
                    "meta_description": "Ahead of the 2027 SAP ECC 6.0 end of life cutoff, IT teams weigh S/4HANA migration risks against extended maintenance premiums.",
                }

            res_dry = rcg.run_ctr_refresh(
                articles_path=arts_path,
                news_path=news_path,
                slugs_path=slugs_path,
                log_path=log_path,
                gsc_path=gsc_path,
                limit=5,
                dry_run=True,
                skip_build=True,
                fetch_remote=False,
                now_dt=now,
                api_keys=["fake-key"],
                gemini_caller=fake_gemini,
            )
            self.assertEqual(res_dry["status"], "dry_run_ok")
            self.assertEqual(res_dry["updated_count"], 2)
            self.assertEqual(arts_path.read_text(encoding="utf-8"), orig_arts)
            self.assertFalse(log_path.exists())

    def test_build_seo_honors_meta_description_and_syncs_noindex_html(self):
        rep = {
            "seo_title": "Why an NFL Game Trip Now Costs Families $2,000 a Weekend",
            "meta_description": "Tickets, travel, lodging, and stadium concessions push a single NFL game trip near $2,000, squeezing middle-class household budgets via dynamic pricing.",
            "paragraphs": ["Para one."],
        }
        sample_html = (
            '<html><head><meta name="robots" content="index, follow" />'
            '<title>Old Title — MWN</title>'
            '<meta name="description" content="Old desc" />'
            '<meta property="og:title" content="Old Title" />'
            '<meta property="og:description" content="Old desc" />'
            '<meta name="twitter:title" content="Old Title" />'
            '<meta name="twitter:description" content="Old desc" />'
            '</head><body></body></html>'
        )
        synced = bs._sync_noindex_html_seo(sample_html, rep)
        self.assertIn('<meta name="robots" content="noindex, follow" />', synced)
        self.assertIn("<title>Why an NFL Game Trip Now Costs Families $2,000 a Weekend</title>", synced)
        self.assertIn(rep["meta_description"], synced)

    def test_min_impressions_15_threshold_and_local_anti_overrides(self):
        self.assertEqual(rcg.MIN_IMPRESSIONS, 15)
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            now, urls, gsc_path, arts_path, news_path, slugs_path, log_path = self._write_fixture(tmp)
            gsc_data = json.loads(gsc_path.read_text(encoding="utf-8"))
            gsc_data["windows"]["28d"]["top_pages"].extend([
                {
                    "path": "/articles/impr-15-qualifies-444444.html",
                    "clicks": 0,
                    "impressions": 15,
                    "ctr": 0.0,
                    "position": 7.4,
                },
                {
                    "path": "/articles/impr-14-excluded-555555.html",
                    "clicks": 0,
                    "impressions": 14,
                    "ctr": 0.0,
                    "position": 5.5,
                },
            ])
            gsc_path.write_text(json.dumps(gsc_data), encoding="utf-8")

            slugs_map = json.loads(slugs_path.read_text(encoding="utf-8"))
            slugs_map["https://example.com/impr-15"] = "articles/impr-15-qualifies-444444.html"
            slugs_map["https://example.com/impr-14"] = "articles/impr-14-excluded-555555.html"
            slugs_path.write_text(json.dumps(slugs_map), encoding="utf-8")

            arts_map = json.loads(arts_path.read_text(encoding="utf-8"))
            arts_map["https://example.com/impr-15"] = {
                "paragraphs": ["Utilities in Texas face summer transformer shortages across regional grids."],
                "card_summary": "Old summary 15.",
            }
            arts_map["https://example.com/impr-14"] = {
                "paragraphs": ["Fourteen impressions article body."],
                "card_summary": "Old summary 14.",
            }
            arts_path.write_text(json.dumps(arts_map), encoding="utf-8")

            news_obj = json.loads(news_path.read_text(encoding="utf-8"))
            news_obj["articles"].extend([
                {"url": "https://example.com/impr-15", "title": "Texas Grid Faces Transformer Crunch", "summary": "Old summary 15.", "category": "Readiness", "published_at": "2026-12-09T10:00:00+00:00"},
                {"url": "https://example.com/impr-14", "title": "Fourteen Impressions Story", "summary": "Old summary 14.", "category": "Business", "published_at": "2026-12-09T10:00:00+00:00"},
            ])
            news_path.write_text(json.dumps(news_obj), encoding="utf-8")

            cands = rcg.list_ctr_candidates(
                articles_path=arts_path,
                news_path=news_path,
                slugs_path=slugs_path,
                log_path=log_path,
                gsc_path=gsc_path,
                limit=5,
                fetch_remote=False,
                now_dt=now,
            )
            cand_slugs = [c["slug"] for c in cands["candidates"]]
            self.assertIn("impr-15-qualifies-444444", cand_slugs)
            self.assertNotIn("impr-14-excluded-555555", cand_slugs)

            res = rcg.run_ctr_refresh(
                articles_path=arts_path,
                news_path=news_path,
                slugs_path=slugs_path,
                log_path=log_path,
                gsc_path=gsc_path,
                limit=5,
                dry_run=False,
                skip_build=True,
                fetch_remote=False,
                now_dt=now,
                overrides={
                    "impr-15-qualifies-444444": {
                        "seo_title": "Texas Power Grid Transformer Shortage: Household Prep",
                        "meta_description": "Texas utilities face multi-week transformer delays ahead of peak demand, leaving households to prepare backup power and outage checklists early.",
                    }
                },
            )
            self.assertEqual(res["updated_count"], 1)
            self.assertEqual(res["updated"][0]["source"], "local_anti_gsc_ctr_refresh")
            self.assertEqual(res["updated"][0]["slug"], "impr-15-qualifies-444444")

    def test_paired_queries_for_path_and_striking_pages_merge(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            now, urls, gsc_path, arts_path, news_path, slugs_path, log_path = self._write_fixture(tmp)
            gsc_data = {"has_data": True, "windows": {"28d": {"top_pages": [], "top_queries": []}}}
            striking_data = {
                "has_data": True,
                "windows": {
                    "28d": {
                        "pages": [
                            {"path": "/articles/sap-ecc-deadline-guide-b5d378.html", "impressions": 40, "clicks": 0, "ctr": 0.0, "position": 8.2}
                        ],
                        "pairs": [
                            {"query": "sap ecc 6 end of life 2027", "path": "/articles/sap-ecc-deadline-guide-b5d378.html", "impressions": 30, "clicks": 0, "ctr": 0.0, "position": 7.5},
                            {"query": "sap ecc maintenance deadline", "path": "/articles/sap-ecc-deadline-guide-b5d378.html", "impressions": 10, "clicks": 0, "ctr": 0.0, "position": 9.1},
                        ],
                    }
                },
            }
            slugs_map = json.loads(slugs_path.read_text(encoding="utf-8"))
            arts_map = json.loads(arts_path.read_text(encoding="utf-8"))
            news_obj = json.loads(news_path.read_text(encoding="utf-8"))
            news_by_url = {str(a["url"]): a for a in news_obj["articles"]}
            cands = rcg.select_ctr_candidates(
                gsc_data=gsc_data,
                slugs_map=slugs_map,
                articles_map=arts_map,
                news_by_url=news_by_url,
                recently_refreshed=set(),
                striking_data=striking_data,
            )
            self.assertEqual(len(cands), 1)
            self.assertEqual(cands[0]["matched_queries"][0]["query"], "sap ecc 6 end of life 2027")

    def test_github_workflows_do_not_run_ai_evergreen_or_ctr_refresh(self):
        workflows_dir = REPO_ROOT / ".github" / "workflows"
        for wf in workflows_dir.glob("*.yml"):
            txt = wf.read_text(encoding="utf-8")
            self.assertNotIn("write_evergreen_seo.py", txt, msg=f"{wf.name} must not run write_evergreen_seo.py on GH Actions")
            self.assertNotIn("refresh_ctr_from_gsc.py", txt, msg=f"{wf.name} must not run refresh_ctr_from_gsc.py on GH Actions")
            self.assertNotIn("optimize_striking_distance.py", txt, msg=f"{wf.name} must not run optimize_striking_distance.py on GH Actions")

    def test_striking_distance_ctr_overrides_links_and_readiness_early_cta(self):
        import html as html_mod
        import re
        import build_state_pages as bsp

        sm_txt = (REPO_ROOT / "sitemap.xml").read_text(encoding="utf-8")
        arts_map = json.loads((REPO_ROOT / "data" / "articles.json").read_text(encoding="utf-8"))
        news_by_url = {
            str(a.get("url") or ""): a
            for a in (json.loads((REPO_ROOT / "data" / "news.json").read_text(encoding="utf-8")).get("articles") or [])
            if isinstance(a, dict)
        }

        alerts_txt = (REPO_ROOT / "alerts.html").read_text(encoding="utf-8")
        self.assertIn("Blackout Warning Today", alerts_txt)
        self.assertIn("/articles/72-hour-winter-blackout-checklist-what-every-u-s-household-needs-bd1efe.html", alerts_txt)
        self.assertIn("/articles/east-texas-tornado-outage-readiness-a6fbc7.html", alerts_txt)
        self.assertIn("/articles/massachusetts-emergency-alert-52eaf4.html", alerts_txt)

        # Upgraded CTR titles/descriptions persist in data/articles.json and survive build_article_html()
        ctr_targets = [
            (
                "https://mwnwire.live/guides/72-hour-winter-blackout-checklist-us-households",
                "72-hour-winter-blackout-checklist-what-every-u-s-household-needs-bd1efe",
                "72-Hour Winter Blackout Checklist",
            ),
            (
                "https://www.nytimes.com/2026/12/10/us/politics/biden-amtrak-train.html",
                "of-all-the-trains-on-the-northeast-corridor-joe-biden-walked-ont-b94c1b",
                "Joe Biden",
            ),
            (
                "https://www.nytimes.com/2026/12/09/us/ohio-prayer-gathering-supreme-court.html",
                "he-invited-neighbors-over-to-pray-now-its-a-supreme-court-case-409a0b",
                "Supreme Court",
            ),
            (
                "https://www.nytimes.com/2026/12/07/business/economy/ai-home-building-permits.html",
                "housing-is-expensive-red-tape-makes-it-worse-could-a-i-help-457112",
                "AI",
            ),
        ]
        for url, slug, keyword in ctr_targets:
            rep = arts_map[url]
            art = news_by_url[url]
            self.assertTrue(rep.get("seo_title"))
            self.assertTrue(140 <= len(rep.get("meta_description") or "") <= 155)
            rebuilt = bs.build_article_html(art, slug, rep, [], indexable=True)
            m_t = re.search(r"<title>(.*?)</title>", rebuilt, re.S)
            self.assertIsNotNone(m_t)
            rendered_title = html_mod.unescape(m_t.group(1).strip())
            self.assertIn(keyword, rendered_title)
            self.assertLessEqual(len(rendered_title), 65)
            self.assertIn(rep["meta_description"], rebuilt)

        # Bidirectional contextual links & indexability for Readiness blackout cluster
        tx_rel = "articles/east-texas-tornado-outage-readiness-a6fbc7.html"
        ma_rel = "articles/massachusetts-emergency-alert-52eaf4.html"
        chk_rel = "articles/72-hour-winter-blackout-checklist-what-every-u-s-household-needs-bd1efe.html"
        for rel in (tx_rel, ma_rel, chk_rel):
            self.assertIn(f"https://mwnwire.live/{rel}", sm_txt)
            txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("index, follow", txt)
            self.assertIn("../alerts.html", txt)
        for rel in (tx_rel, ma_rel):
            txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("72-hour-winter-blackout-checklist-what-every-u-s-household-needs-bd1efe.html", txt)
        chk_txt = (REPO_ROOT / chk_rel).read_text(encoding="utf-8")
        self.assertIn("east-texas-tornado-outage-readiness-a6fbc7.html", chk_txt)
        self.assertIn("massachusetts-emergency-alert-52eaf4.html", chk_txt)

        # State alerts template highlights live NWS alerts, utility status, and 72-hour offline checklist
        for st_slug in ("south-carolina", "arkansas", "idaho", "west-virginia", "michigan"):
            st_txt = (REPO_ROOT / "alerts" / f"{st_slug}.html").read_text(encoding="utf-8")
            m_t = re.search(r"<title>(.*?)</title>", st_txt, re.S)
            self.assertIsNotNone(m_t)
            self.assertIn("Live NWS Weather Alerts &amp; Outages", m_t.group(1))
            self.assertLessEqual(len(html_mod.unescape(m_t.group(1))), 60)
            self.assertIn("offline 72-hour blackout checklist", st_txt)
            self.assertIn("outage status", st_txt)
        self.assertTrue(any(r[2] == "south-carolina" for r in bsp.STATES_DATA))

        # Early inline Readiness CTA strictly on Readiness articles, NEVER on non-readiness general news
        for rel in (tx_rel, ma_rel, chk_rel):
            txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertIn('class="readiness-inline-cta"', txt)
            self.assertIn("utm_source=mwnwire&amp;utm_medium=readiness_inline_cta&amp;utm_campaign=blackout_prep", txt)
            self.assertIn("data-pwa-install-btn", txt)

        for non_readiness_rel in (
            "articles/of-all-the-trains-on-the-northeast-corridor-joe-biden-walked-ont-b94c1b.html",
            "articles/he-invited-neighbors-over-to-pray-now-its-a-supreme-court-case-409a0b.html",
            "articles/housing-is-expensive-red-tape-makes-it-worse-could-a-i-help-457112.html",
        ):
            txt = (REPO_ROOT / non_readiness_rel).read_text(encoding="utf-8")
            self.assertNotIn('class="readiness-inline-cta"', txt)
            self.assertNotIn("readiness_inline_cta", txt)


if __name__ == "__main__":
    unittest.main()

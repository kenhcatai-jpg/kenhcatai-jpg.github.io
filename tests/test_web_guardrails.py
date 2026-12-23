import html
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path, PurePosixPath
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import build_seo as bs
import check_undefined_names as cun
import editorial_guard as eg
import fetch_feeds as ff

FORBIDDEN_PUBLIC_PREFIXES = (
    "AGENTS.md",
    "CLAUDE.md",
    "LESSONS_LEARNED.md",
    "docs/",
    ".agents/",
    "graphify-out/",
    "CREDENTIALS_LOCAL.md",
    ".gitattributes",
)
FORBIDDEN_PUBLIC_BASENAMES = {
    "AGENTS.md",
    "CLAUDE.md",
    "LESSONS_LEARNED.md",
    "CREDENTIALS_LOCAL.md",
    "ops_rules.json",
    "channels.json",
    ".gitattributes",
}


def find_opsec_violations(tracked_paths: list[str]) -> list[str]:
    violations: list[str] = []
    for rel in tracked_paths:
        norm = rel.replace("\\", "/").lstrip("./")
        base = norm.rsplit("/", 1)[-1]
        if base in FORBIDDEN_PUBLIC_BASENAMES or any(
            norm == p.rstrip("/") or norm.startswith(p) for p in FORBIDDEN_PUBLIC_PREFIXES
        ):
            violations.append(norm)
    return violations


class TestWebGuardrails(unittest.TestCase):
    def test_ast_checker_catches_undefined_name(self):
        broken = """
def render():
    return undefined_var + 1
"""
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "broken.py"
            p.write_text(broken, encoding="utf-8")
            issues = cun.find_undefined_names(p)
        self.assertEqual([name for _, name in issues], ["undefined_var"])

    def test_ast_checker_allows_valid_code(self):
        valid = """
from __future__ import annotations
import json

def parse_it(raw: str) -> dict:
    return json.loads(raw)
"""
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "valid.py"
            p.write_text(valid, encoding="utf-8")
            issues = cun.find_undefined_names(p)
        self.assertEqual(issues, [])

    def test_fetch_feeds_fails_loud_when_all_feeds_error(self):
        with patch.object(ff, "fetch_feed", side_effect=RuntimeError("network down")):
            with self.assertRaises(SystemExit) as ctx:
                ff.main()
        self.assertEqual(ctx.exception.code, 1)

    def test_fetch_feeds_stub_title_filter(self):
        self.assertTrue(ff.is_stub_title("The Latest"))
        self.assertFalse(ff.is_stub_title("Texas grid operators issue summer reliability alert for ERCOT"))

    def test_opsec_matcher_blocks_forbidden_paths(self):
        sample = [
            "index.html",
            "scripts/fetch_feeds.py",
            "AGENTS.md",
            "docs/LESSONS_LEARNED.md",
            "graphify-out/graph.json",
            "data/ops_rules.json",
        ]
        self.assertEqual(
            find_opsec_violations(sample),
            ["AGENTS.md", "docs/LESSONS_LEARNED.md", "graphify-out/graph.json", "data/ops_rules.json"],
        )

    def test_public_repo_opsec_no_internal_files_tracked(self):
        out = subprocess.check_output(["git", "-C", str(REPO_ROOT), "ls-files"], text=True)
        tracked = [line.strip() for line in out.splitlines() if line.strip()]
        self.assertEqual(find_opsec_violations(tracked), [])
        gi = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
        for token in ("AGENTS.md", "docs/", "LESSONS_LEARNED.md", "graphify-out/"):
            self.assertIn(token, gi)

    def test_desktop_promo_rail_appended_at_bottom_and_non_sticky(self):
        promo_js = (REPO_ROOT / "promo.js").read_text(encoding="utf-8")
        m_fn = re.search(
            r"function\s+mountDesktopRail\s*\(\)\s*\{(.*?)function\s+mountMobileInArticle\s*\(",
            promo_js,
            re.DOTALL,
        )
        self.assertIsNotNone(m_fn, "mountDesktopRail() block not found in promo.js")
        body = m_fn.group(1)
        self.assertIn("sidebar.appendChild(wrap)", body)
        self.assertNotIn("sidebar.prepend(", body)
        self.assertNotIn("sidebar.insertBefore(", body)
        self.assertNotIn("es-rail-top", body)

        styles_css = (REPO_ROOT / "styles.css").read_text(encoding="utf-8")
        m_css = re.search(r"\.es-rail-wrap\s*\{([^}]*)\}", styles_css)
        self.assertIsNotNone(m_css, ".es-rail-wrap rule not found in styles.css")
        rule = m_css.group(1)
        self.assertIn("position: static", rule)
        self.assertNotIn("position: sticky", rule)
        self.assertNotIn("position: fixed", rule)

    def test_dashboard_excludes_removed_clear_cents_daily_page(self):
        dash = (REPO_ROOT / "dashboard.html").read_text(encoding="utf-8")
        self.assertNotIn("1392553343951123", dash)
        self.assertNotIn("fb_cc", dash)
        self.assertNotIn("Clear Cents Daily", dash)
        m_active = re.search(r"ACTIVE_FB_CHANNELS\s*=\s*new Set\(\[(.*?)\]\)", dash)
        self.assertIsNotNone(m_active)
        self.assertNotIn('"cc"', m_active.group(1))

    def test_dashboard_focuses_exclusively_on_active_channels_without_mwnd(self):
        dash = (REPO_ROOT / "dashboard.html").read_text(encoding="utf-8")
        build_guides_src = (REPO_ROOT / "scripts" / "build_guides.py").read_text(encoding="utf-8")
        guide_files = sorted((REPO_ROOT / "guides").glob("*.html"))
        self.assertGreaterEqual(len(guide_files), 5)

        for retired_pid in (
            "1655842717605731",
            "1523656500824745",
            "1515558098297111",
            "1514664931722380",
            "1438934415976685",
            "1452019097996971",
            "1530560513468874",
        ):
            self.assertNotIn(retired_pid, dash)
        for retired_name in (
            "MWN Dispatch",
            "Atlas Macro",
            "Stormline Ready",
            "Everyday Dollar",
            "Silicon Shift",
            "Home Grid Guide",
            "Plain Context",
        ):
            self.assertNotIn(retired_name, dash)
        self.assertNotIn("fb_mwnd", dash.replace("delete utmRaw.fb_mwnd;", ""))
        self.assertNotIn("https://www.facebook.com/MWNDispatch/", dash)

        for retired_token in ("1655842717605731", "fb_mwnd", "MWN Dispatch", "https://www.facebook.com/MWNDispatch/"):
            self.assertNotIn(retired_token, build_guides_src)
            for gf in guide_files:
                self.assertNotIn(retired_token, gf.read_text(encoding="utf-8"), f"{retired_token} found in {gf.name}")

        m_active = re.search(r"ACTIVE_FB_CHANNELS\s*=\s*new Set\(\[(.*?)\]\)", dash)
        self.assertIsNotNone(m_active)
        active_set = {x.strip().strip('"').strip("'") for x in m_active.group(1).split(",") if x.strip()}
        self.assertEqual(active_set, {"fw", "sigd", "geogrid"})
        self.assertIn("1590059920848200", dash)
        self.assertIn("fb_sigd", dash)
        self.assertIn("1579920025201191", dash)
        self.assertIn("fb_geogrid", dash)
        self.assertIn("daily-schedule-panel", dash)
        m_retired = re.search(r"RETIRED_OPS_KEYS\s*=\s*new Set\(\[(.*?)\]\)", dash)
        self.assertIsNotNone(m_retired)
        retired_set = {x.strip().strip('"').strip("'") for x in m_retired.group(1).split(",") if x.strip()}
        self.assertIn("mwn_dispatch", retired_set)
        self.assertIn("fb_reels_acc2", retired_set)
        self.assertIn("fb_reels_acc3", retired_set)

    def test_select_related_articles_eliminates_orphans(self):
        selected = [
            ({"title": f"US grid power alert story {i}", "category": "US & Canada" if i < 6 else ("Business" if i < 11 else "World")}, f"story-{i}")
            for i in range(12)
        ]
        by_cat: dict[str, list[int]] = {}
        for idx, (art, _) in enumerate(selected):
            by_cat.setdefault(art["category"], []).append(idx)

        inbound = {s: 0 for _, s in selected}
        for idx, (_, slug) in enumerate(selected):
            rel = bs.select_related_articles(selected, idx, by_cat, count=4)
            rel_slugs = [rslug for _, rslug in rel]
            self.assertEqual(len(rel_slugs), 4)
            self.assertEqual(len(set(rel_slugs)), 4)
            self.assertNotIn(slug, rel_slugs)
            for rslug in rel_slugs:
                inbound[rslug] += 1

        self.assertTrue(all(cnt >= 1 for cnt in inbound.values()), f"Orphaned slugs: {inbound}")

    def test_fit_meta_description_skips_injected_boilerplate(self):
        paras = [
            "Affected residents can monitor [live Texas weather alerts and 72-hour blackout checklist](/alerts/texas.html).",
            "Texas grid regulators launched a residential virtual power plant pilot to stabilize peak summer demand across 12,000 homes.",
        ]
        desc = eg.fit_meta_description("", paras, "Texas Virtual Power Plant Pilot", min_len=90, max_len=155)
        self.assertNotIn("Affected residents can monitor", desc)
        self.assertIn("virtual power plant", desc.lower())

    @staticmethod
    def _sitemap_paths() -> list[tuple[str, str]]:
        sm_txt = (REPO_ROOT / "sitemap.xml").read_text(encoding="utf-8")
        return re.findall(r"<loc>(https://mwnwire\.live([^<]*))</loc>", sm_txt)

    @staticmethod
    def _url_to_file(path: str) -> Path:
        return REPO_ROOT / "index.html" if path in ("", "/") else REPO_ROOT / path.lstrip("/")

    def test_sitemap_has_zero_orphan_pages(self):
        sm_urls = self._sitemap_paths()
        all_paths = {(p or "/") for _, p in sm_urls}
        inbound = {p: 0 for p in all_paths}

        for _, path in sm_urls:
            cur = path or "/"
            f = self._url_to_file(path)
            self.assertTrue(f.exists(), f"Missing sitemap file: {path}")
            txt = f.read_text(encoding="utf-8", errors="ignore")
            for href in re.findall(r'href="([^"#?]+)"', txt, re.I):
                if href.startswith("https://mwnwire.live"):
                    target = href[len("https://mwnwire.live"):] or "/"
                elif href.startswith("/"):
                    target = href
                elif href.startswith("../"):
                    target = "/" + href[3:]
                elif href.endswith(".html"):
                    bd = "/" + str(PurePosixPath(cur).parent).lstrip("/.")
                    target = ("" if bd == "/" else bd) + "/" + href
                else:
                    continue
                if target in ("/index.html", ""):
                    target = "/"
                if target in inbound and target != cur:
                    inbound[target] += 1

        orphans = [p for p, cnt in inbound.items() if p != "/" and cnt == 0]
        self.assertEqual(orphans, [], f"Found orphan pages in sitemap: {orphans[:10]}")

    def test_sitemap_pages_seo_invariants(self):
        sm_urls = self._sitemap_paths()
        seen_titles: dict[str, str] = {}
        seen_descs: dict[str, str] = {}

        for full_url, path in sm_urls:
            cur = path or "/"
            f = self._url_to_file(path)
            self.assertTrue(f.exists(), f"Missing sitemap file: {path}")
            txt = f.read_text(encoding="utf-8", errors="ignore")

            m_rob = re.search(r'<meta\s+name="robots"\s+content="([^"]+)"', txt, re.I)
            if m_rob is not None:
                self.assertNotIn("noindex", m_rob.group(1).lower(), f"Noindex in sitemap: {cur}")

            m_can = re.search(r'<link\s+rel="canonical"\s+href="([^"]+)"', txt, re.I)
            self.assertIsNotNone(m_can, f"Missing canonical: {cur}")
            self.assertEqual(m_can.group(1).rstrip("/"), full_url.rstrip("/"), f"Canonical mismatch: {cur}")

            h1s = re.findall(r"<h1\b", txt, re.I)
            self.assertEqual(len(h1s), 1, f"Expected exactly 1 <h1> on {cur}, found {len(h1s)}")

            m_t = re.search(r"<title>(.*?)</title>", txt, re.S | re.I)
            self.assertIsNotNone(m_t, f"Missing <title>: {cur}")
            title = html.unescape(re.sub(r"\s+", " ", m_t.group(1)).strip())
            self.assertNotIn(title, seen_titles, f"Duplicate title {title!r} on {cur} and {seen_titles.get(title)}")
            seen_titles[title] = cur
            if cur.startswith(("/articles/", "/guides/")):
                self.assertLessEqual(len(title), 65, f"Title too long ({len(title)} chars) on {cur}: {title}")

            m_d = re.search(r'<meta\s+name="description"\s+content="([^"]*)"', txt, re.I)
            self.assertIsNotNone(m_d, f"Missing meta description: {cur}")
            desc = html.unescape(m_d.group(1).strip())
            self.assertTrue(bool(desc), f"Empty meta description: {cur}")
            self.assertNotIn(desc, seen_descs, f"Duplicate meta desc on {cur} and {seen_descs.get(desc)}: {desc}")
            seen_descs[desc] = cur

    def test_gemini_model_chains_and_timeout_thought_fallback(self):
        import json
        import media_engine as me
        import write_articles as wa
        import write_evergreen_seo as wes

        self.assertEqual(
            eg.DEFAULT_GEMINI_MODELS,
            ("gemini-4-hydrogen", "gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite"),
        )
        self.assertEqual(wa.MODEL, "gemini-4-hydrogen")
        self.assertEqual(wes.MODEL, "gemini-4-hydrogen")
        self.assertEqual(me.GEMINI_MODELS, ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite"])

        dead_models = ("gemini-3.1-flash-lite-preview", "gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-3-flash-preview")
        for py_file in SCRIPTS_DIR.glob("*.py"):
            txt = py_file.read_text(encoding="utf-8", errors="ignore")
            for dead in dead_models:
                self.assertNotIn(dead, txt, f"Dead/deprecated model {dead!r} still referenced in {py_file.name}")

        # Verify _adapt_payload_for_model strips sampling params on gemini-4-* and upgrades MINIMAL -> LOW on 4 / 3.8
        raw_payload = json.dumps({
            "contents": [{"role": "user", "parts": [{"text": "hi"}]}],
            "generationConfig": {"temperature": 0.7, "topP": 0.9, "thinkingConfig": {"thinkingLevel": "MINIMAL"}},
        }).encode("utf-8")
        p4 = json.loads(eg._adapt_payload_for_model(raw_payload, "gemini-4-hydrogen").decode("utf-8"))
        self.assertNotIn("temperature", p4["generationConfig"])
        self.assertNotIn("topP", p4["generationConfig"])
        self.assertEqual(p4["generationConfig"]["thinkingConfig"]["thinkingLevel"], "LOW")
        p38 = json.loads(eg._adapt_payload_for_model(raw_payload, "gemini-3.8-flash").decode("utf-8"))
        self.assertEqual(p38["generationConfig"]["thinkingConfig"]["thinkingLevel"], "LOW")

        # Verify call_gemini_json falls back on TimeoutError and ignores thought parts
        seen_urls = []
        class _FakeResp:
            def __init__(self, body: bytes):
                self._b = body
            def read(self):
                return self._b
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=30):
            seen_urls.append(req.full_url)
            if "gemini-4-hydrogen" in req.full_url:
                raise TimeoutError("timed out")
            return _FakeResp(json.dumps({
                "candidates": [{
                    "content": {
                        "parts": [
                            {"thought": True, "text": "internal reasoning"},
                            {"text": '{"paragraphs": ["ok"]}'},
                        ]
                    }
                }]
            }).encode("utf-8"))

        state = [0, 0]
        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            res = eg.call_gemini_json(raw_payload, ["k1"], ["gemini-4-hydrogen", "gemini-3.8-flash"], state)
        self.assertEqual(res, {"paragraphs": ["ok"]})
        self.assertEqual(len(seen_urls), 2)
        self.assertIn("gemini-3.8-flash", seen_urls[1])

    def test_media_engine_imports_without_pillow(self):
        code = (
            "import sys; "
            "sys.modules['PIL'] = None; "
            f"sys.path.insert(0, {str(SCRIPTS_DIR)!r}); "
            "import media_engine as me, write_articles as wa, write_evergreen_seo as wes; "
            "assert me.Image is None; "
            "assert me.GEMINI_MODELS == ['gemini-3.8-flash', 'gemini-3.6-flash', 'gemini-3.5-flash-lite']; "
            "assert wa.MODEL == 'gemini-4-hydrogen' and wes.MODEL == 'gemini-4-hydrogen'"
        )
        proc = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr or proc.stdout)

    def test_ga4_event_tracking_parity_and_readiness_pwa_ctas(self):
        analytics_js = (REPO_ROOT / "analytics.js").read_text(encoding="utf-8")
        pwa_js = (REPO_ROOT / "pwa.js").read_text(encoding="utf-8")
        promo_js = (REPO_ROOT / "promo.js").read_text(encoding="utf-8")

        # analytics.js must stub window.gtag eagerly (before whenVisible) and track click + auxclick
        self.assertIn("ensureGtagStub()", analytics_js)
        self.assertLess(analytics_js.index("ensureGtagStub()"), analytics_js.index("whenVisible("))
        self.assertIn('"elesurvivor_click"', analytics_js)
        self.assertIn('"partner_click"', analytics_js)
        self.assertIn('"outbound_click"', analytics_js)
        self.assertIn('"auxclick"', analytics_js)
        self.assertIn('transport_type: "beacon"', analytics_js)

        # pwa.js must guard text-node clicks, include beacon transport, and create guide fallback if needed
        self.assertIn("target.nodeType === 3", pwa_js)
        self.assertIn('trackPwaEvent("pwa_install_click"', pwa_js)
        self.assertIn('trackPwaEvent("pwa_app_installed"', pwa_js)
        self.assertIn('trackPwaEvent("pwa_standalone_open"', pwa_js)
        self.assertIn('transport_type: "beacon"', pwa_js)

        # promo.js must restrict EleSurvivor to emergency/alerts/guides pages and use beacon transport
        self.assertIn("isAlertsPage() || isGuidesPage() || isEmergencyArticle()", promo_js)
        self.assertIn('payload.transport_type = "beacon"', promo_js)

        # High-intent readiness templates and live pages must include data-pwa-install-btn + analytics.js + pwa.js
        for rel in (
            "alerts.html",
            "readiness.html",
            "alerts/florida.html",
            "guides/best-72-hour-blackout-power-outage-kit.html",
        ):
            txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("analytics.js", txt, f"Missing analytics.js in {rel}")
            self.assertIn("pwa.js", txt, f"Missing pwa.js in {rel}")
            self.assertIn("data-pwa-install-btn", txt, f"Missing data-pwa-install-btn in {rel}")

        # JS syntax check via node --check (when node is installed)
        import shutil
        if shutil.which("node"):
            for js_name in ("analytics.js", "promo.js", "pwa.js", "sw.js", "newsletter.js", "app.js"):
                res = subprocess.run(["node", "--check", str(REPO_ROOT / js_name)], capture_output=True, text=True, check=False)
                self.assertEqual(res.returncode, 0, msg=f"node --check failed on {js_name}: {res.stderr}")

    def test_sprint1_noindex_guardrail_and_core_pillar_protection(self):
        gsc_map = {
            "/articles/grid-test.html": {"clicks": 0, "impressions": 14, "position": 8.0},
            "/articles/budget-test.html": {"clicks": 2, "impressions": 20, "position": 18.0},
            "/articles/lifestyle-test.html": {"clicks": 26, "impressions": 394, "position": 4.9},
        }
        # Core pillar + active GSC -> protected
        prot1, r1 = eg.should_protect_from_noindex(
            "/articles/grid-test.html",
            {"title": "Power grid supply alert raises blackout risk", "category": "Earth"},
            {},
            gsc_map,
        )
        self.assertTrue(prot1, r1)
        prot2, _ = eg.should_protect_from_noindex(
            "/articles/budget-test.html",
            {"title": "U.S. household budget and utility cost squeeze", "category": "Business"},
            {},
            gsc_map,
        )
        self.assertTrue(prot2)
        # Off-niche lifestyle -> NOT protected even with clicks
        prot3, _ = eg.should_protect_from_noindex(
            "/articles/lifestyle-test.html",
            {"title": "After 5,000 Operations, a Surgeon Faces a New Challenge: Retirement", "category": "World"},
            {},
            gsc_map,
        )
        self.assertFalse(prot3)

        articles_map = {
            "https://example.com/grid": {"paragraphs": ["Grid alert"]},
            "https://example.com/lifestyle": {"paragraphs": ["Surgeon retired"]},
        }
        self.assertFalse(
            eg.mark_article_noindex(
                articles_map,
                "https://example.com/grid",
                "thin_legacy_lt250w",
                article_meta={"title": "Power grid supply alert", "category": "Earth"},
                path="/articles/grid-test.html",
                gsc_pages_map=gsc_map,
            )
        )
        self.assertNotIn("noindex", articles_map["https://example.com/grid"])
        self.assertTrue(
            eg.mark_article_noindex(
                articles_map,
                "https://example.com/lifestyle",
                "off_niche",
                article_meta={"title": "Surgeon retirement story", "category": "World"},
                path="/articles/lifestyle-test.html",
                gsc_pages_map=gsc_map,
            )
        )
        self.assertTrue(articles_map["https://example.com/lifestyle"]["noindex"])

    def test_sprint1_elesurvivor_isolation_and_onpage_invariants(self):
        self.assertFalse(bs.is_elesurvivor_eligible_article({"category": "Business", "title": "Fed vote on bank rules"}))
        self.assertFalse(bs.is_elesurvivor_eligible_article({"category": "World", "title": "Diplomatic summit"}))
        self.assertTrue(bs.is_elesurvivor_eligible_article({"category": "Readiness", "title": "Winter Blackout Prep"}))
        self.assertTrue(bs.is_elesurvivor_eligible_article({"category": "Earth", "title": "Power grid alert warns of blackouts"}))

        # Trust & home static pages must have 0 elesurvivor.com anchor links and 0 grow.me
        for rel in ("index.html", "about.html", "editorial-policy.html", "dmca.html", "privacy.html"):
            txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("faves.grow.me", txt, f"grow.me still present in {rel}")
            self.assertEqual(
                re.findall(r'<a\b[^>]*elesurvivor\.com', txt, re.I),
                [],
                f"Commercial EleSurvivor anchor found on {rel}",
            )

        # Homepage must have fixed brand H1 and lead H2 (SSR + app.js)
        idx_txt = (REPO_ROOT / "index.html").read_text(encoding="utf-8")
        h1s = re.findall(r"<h1\b[^>]*>(.*?)</h1>", idx_txt, re.S | re.I)
        self.assertEqual(len(h1s), 1)
        self.assertIn("Meridian World News", h1s[0])
        self.assertIn('class="lead-headline"', idx_txt)
        app_js = (REPO_ROOT / "app.js").read_text(encoding="utf-8")
        self.assertNotIn("<h1>", app_js)
        self.assertIn('<h2 class="lead-headline">', app_js)

        # Readiness hub, alerts, and guides retain sponsored EleSurvivor links
        for rel in ("readiness.html", "alerts.html", "alerts/texas.html", "guides/best-72-hour-blackout-power-outage-kit.html"):
            txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("elesurvivor.com", txt, f"Missing EleSurvivor link on {rel}")
            self.assertNotIn("faves.grow.me", txt, f"grow.me still present in {rel}")

        # slugify word-boundary trim <= 55 chars + 6-char hash; fit_seo_title avoids hanging stopwords
        slug = bs.slugify("Airports prepare for holiday travel surge as severe weather threatens disruptions", "https://example.com/1")
        slug_base = re.sub(r"-[0-9a-f]{6}$", "", slug)
        self.assertLessEqual(len(slug_base), 55)
        self.assertFalse(slug_base.endswith("thre"))

        fitted = bs.fit_seo_title("How to Heat Home During Winter Power Outage Safely Without Electricity", max_len=54)
        self.assertLessEqual(len(fitted), 54)
        self.assertNotIn(fitted.split()[-1].lower(), {"without", "for", "to", "of", "the", "and"})

    def test_sprint1_ga4_learning_excludes_noindex_and_prioritizes_core_pillars(self):
        import ga4_learning as gl

        news_items = [
            {"url": "https://ex.com/w", "title": "World Surgeon Story", "category": "World"},
            {"url": "https://ex.com/r", "title": "Texas Blackout Prep Guide for U.S. Homes", "category": "Readiness"},
        ]
        articles_map = {
            "https://ex.com/w": {"noindex": True, "paragraphs": ["World surgeon retired."]},
            "https://ex.com/r": {"paragraphs": ["Texas blackout checklist."]},
        }
        slugs_map = {
            "https://ex.com/w": "articles/world-surgeon-111111.html",
            "https://ex.com/r": "articles/texas-blackout-222222.html",
        }
        tw = {"updated_at": "2026-12-19", "category_weights": {"World": 1.2, "Readiness": 1.0, "Personal Finance": 1.0}}
        ga4 = {
            "updated_at": "2026-12-19",
            "summary": {"total_sessions": 150},
            "pages": [
                {"page_path": "/articles/world-surgeon-111111.html", "sessions": 30, "engaged_sessions": 20, "average_session_duration": 70.0},
                {"page_path": "/articles/texas-blackout-222222.html", "sessions": 20, "engaged_sessions": 15, "average_session_duration": 55.0},
            ],
        }
        ctx = gl.load_ga4_learning_context(news_items, articles_map, slugs_map, topic_weights_data=tw, ga4_metrics_data=ga4)
        self.assertEqual(ctx["excluded_noindex_pages"], 1)
        self.assertEqual(len(ctx["top_duration_samples"]), 1)
        self.assertEqual(ctx["top_duration_samples"][0]["page_path"], "/articles/texas-blackout-222222.html")
        self.assertGreater(ctx["applied_category_weights"]["Readiness"], ctx["applied_category_weights"]["World"])
        self.assertGreater(ctx["applied_category_weights"]["Personal Finance"], ctx["applied_category_weights"]["World"])

    def test_sprint2_guides_depth_reviews_and_elesurvivor_cap(self):
        guide_files = [
            "guides/best-72-hour-blackout-power-outage-kit.html",
            "guides/emergency-water-filtration-storage-guide.html",
            "guides/hurricane-severe-storm-evacuation-go-bag-checklist.html",
            "guides/solar-power-bank-emergency-charging-guide.html",
            "guides/winter-freeze-ice-storm-home-survival-kit.html",
        ]
        brands = ("Jackery", "EcoFlow", "Anker", "Sawyer", "LifeStraw", "Goal Zero", "Berkey", "Coleman", "Jetboil", "NOCO")
        for rel in guide_files:
            txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
            m = re.search(r"<main[^>]*>(.*?)</main>", txt, re.S)
            self.assertIsNotNone(m, f"Missing <main> in {rel}")
            body_text = re.sub(r"<[^>]+>", " ", m.group(1))
            words = len(re.findall(r"[A-Za-z0-9'-]+", body_text))
            self.assertGreaterEqual(words, 1800, f"{rel} too short: {words} words")
            self.assertLessEqual(words, 2500, f"{rel} too long: {words} words")
            es_links = re.findall(r'<a[^>]+href="https://(?:www\.)?elesurvivor\.com[^"]*"', txt, re.I)
            self.assertGreaterEqual(len(es_links), 3, f"{rel} has too few EleSurvivor links: {len(es_links)}")
            self.assertLessEqual(len(es_links), 4, f"{rel} exceeds EleSurvivor link cap: {len(es_links)}")
            self.assertIn('"@type": "Person"', txt, f"Missing Person schema in {rel}")
            self.assertIn('"@type": "FAQPage"', txt, f"Missing FAQPage schema in {rel}")
            brand_hits = sum(1 for b in brands if b.lower() in body_text.lower())
            self.assertGreaterEqual(brand_hits, 2, f"Missing multi-brand benchmarks in {rel}")

    def test_sprint2_state_alerts_jaccard_below_40(self):
        import random

        def main_tokens(path: Path) -> set[str]:
            txt = path.read_text(encoding="utf-8")
            m = re.search(r"<main[^>]*>(.*?)</main>", txt, re.S)
            self.assertIsNotNone(m, f"Missing <main> in {path.name}")
            clean = re.sub(r"<[^>]+>", " ", m.group(1)).lower()
            return {w for w in re.findall(r"[a-z0-9]{3,}", clean)}

        def jaccard(a: set[str], b: set[str]) -> float:
            return len(a & b) / max(1, len(a | b))

        al_toks = main_tokens(REPO_ROOT / "alerts" / "alabama.html")
        ak_toks = main_tokens(REPO_ROOT / "alerts" / "alaska.html")
        self.assertLess(jaccard(al_toks, ak_toks), 0.40, "alabama vs alaska Jaccard >= 0.40")

        all_states = sorted((REPO_ROOT / "alerts").glob("*.html"))
        self.assertEqual(len(all_states), 51)
        rng = random.Random(42)
        for _ in range(10):
            p1, p2 = rng.sample(all_states, 2)
            j = jaccard(main_tokens(p1), main_tokens(p2))
            self.assertLess(j, 0.40, f"{p1.name} vs {p2.name} Jaccard={j:.3f} >= 0.40")

        sample_html = (REPO_ROOT / "alerts" / "texas.html").read_text(encoding="utf-8")
        self.assertIn("<table", sample_html)
        self.assertIn("data-pwa-install-btn", sample_html)
        self.assertNotIn("faves.grow.me", sample_html)

    def test_sprint2_cannibalization_rss_and_personal_finance(self):
        import fetch_feeds as ff

        expected_urls = [
            "https://mwnwire.live/guides/72-hour-winter-blackout-checklist-us-households",
            "https://mwnwire.live/readiness/2026-12-06-715c38ff",
            "https://mwnwire.live/articles/how-to-prepare-for-winter-blackout-850a38.html",
            "https://mwnwire.live/articles/how-to-prepare-for-a-power-outage-1e5f7f.html",
            "https://mwnwire.live/articles/home-backup-power-checklist-3ce980.html",
            "https://mwnwire.live/articles/pjm-rolling-blackout-warning-household-readiness-6ed793.html",
            "https://mwnwire.live/articles/new-york-grid-cyberattack-blackout-readiness-62aa20.html",
            "https://mwnwire.live/articles/hurricane-evacuation-go-bag-checklist-b789d5.html",
        ]
        articles = json.loads((REPO_ROOT / "data" / "articles.json").read_text(encoding="utf-8"))
        news_by_url = {
            x["url"]: x
            for x in json.loads((REPO_ROOT / "data" / "news.json").read_text(encoding="utf-8")).get("articles", [])
            if x.get("url")
        }
        slugs = json.loads((REPO_ROOT / "data" / "slugs.json").read_text(encoding="utf-8"))
        titles = set()
        for url in expected_urls:
            self.assertIn(url, slugs, f"Missing slug mapping for {url}")
            self.assertIn(url, articles, f"Missing article payload for {url}")
            self.assertIn(url, news_by_url, f"Missing news entry for {url}")
            art = articles[url]
            titles.add(news_by_url[url].get("title", "").strip())
            body = " ".join(art.get("paragraphs") or [])
            self.assertIn("/guides/", body, f"Missing pillar /guides/ link in {url}")
        self.assertEqual(len(titles), len(expected_urls), "Duplicate titles remain across Readiness cluster")

        feed_names = {f["source"] for f in ff.FEEDS}
        for retired in ("BBC World", "The Guardian", "BBC Business", "BBC Science", "The Register", "The Verge"):
            self.assertNotIn(retired, feed_names, f"Retired non-US/tabloid feed still present: {retired}")
        for required in ("CFPB Newsroom", "NPR Your Money", "NPR Economy"):
            self.assertIn(required, feed_names, f"Missing US Personal Finance feed: {required}")

        kp = json.loads((REPO_ROOT / "data" / "keyword_plan.json").read_text(encoding="utf-8"))
        pf_active = [
            x for x in (kp.get("keywords") or [])
            if x.get("cluster") == "personal_finance" and x.get("status") in ("queued", "published")
        ]
        self.assertGreaterEqual(
            len(pf_active),
            8,
            f"Expected >= 8 active (queued/published) personal_finance keywords, got {len(pf_active)}",
        )
        for item in pf_active:
            if item.get("status") == "published":
                self.assertTrue(
                    str(item.get("published_url") or "").startswith("https://mwnwire.live/"),
                    f"Published personal_finance keyword missing valid published_url: {item}",
                )

    def test_sprint2_eeat_person_schema_and_trust_pages(self):
        for rel in ("about.html", "editorial-policy.html"):
            txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
            for anchor in ("daniel-mercer", "claire-vance", "hannah-caldwell", "marcus-lin", "david-kowalski"):
                self.assertIn(anchor, txt, f"Missing editor anchor {anchor} in {rel}")
            for agency in ("NOAA", "NWS", "FEMA", "EIA", "DOE", "CDC"):
                self.assertIn(agency, txt, f"Missing federal agency {agency} in {rel}")
            self.assertNotIn("faves.grow.me", txt)

        sample_art = (REPO_ROOT / "articles" / "how-to-prepare-for-a-power-outage-1e5f7f.html").read_text(encoding="utf-8")
        self.assertIn('"@type": "Person"', sample_art)
        self.assertIn("../about.html#", sample_art)

    def test_wire_noindex_classifier_and_build_article_html_robots(self):
        wl = {"/articles/gsc-active-sample-123456.html"}

        # Evergreen / Niche / Readiness / Local-Anti -> indexable
        self.assertEqual(
            eg.classify_article_indexability(
                {"url": "https://mwnwire.live/articles/local.html", "category": "Personal Finance"},
                {"evergreen_seo": {"keyword": "electric bill"}, "schema_type": "Article"},
                "articles/local.html",
                whitelist_paths=wl,
            ),
            (True, "evergreen_seo"),
        )
        self.assertEqual(
            eg.classify_article_indexability(
                {"url": "https://mwnwire.live/articles/niche.html", "category": "Readiness"},
                {"niche_seo": {"cluster": "blackout_72h"}},
                "articles/niche.html",
                whitelist_paths=wl,
            ),
            (True, "niche_seo"),
        )
        self.assertEqual(
            eg.classify_article_indexability(
                {"url": "https://example.com/wire-gsc", "category": "Business"},
                {"article_origin": "wire_auto", "seo_indexable": False},
                "articles/gsc-active-sample-123456.html",
                whitelist_paths=wl,
            ),
            (True, "gsc_whitelist"),
        )

        # Legacy pruned noindex always wins even if in whitelist
        self.assertEqual(
            eg.classify_article_indexability(
                {"url": "https://example.com/old", "category": "World"},
                {"noindex": True},
                "articles/gsc-active-sample-123456.html",
                whitelist_paths=wl,
            ),
            (False, "legacy_noindex"),
        )

        # Routine automated wire article -> noindex, follow
        self.assertEqual(
            eg.classify_article_indexability(
                {"url": "https://www.nytimes.com/2026/12/23/business/fed.html", "category": "Business"},
                {"article_origin": "wire_auto", "seo_indexable": False, "paragraphs": ["Fed report."]},
                "articles/fed-wire-summary-abcdef.html",
                whitelist_paths=wl,
            ),
            (False, "wire_summary_noindex"),
        )

        sample_art = {
            "title": "Fed Holds Rates Steady Amid Inflation Data",
            "summary": "Federal Reserve officials held interest rates steady while monitoring inflation.",
            "url": "https://example.com/fed-wire",
            "source": "NPR Economy",
            "category": "Business",
            "published_at": "2026-12-23T12:00:00+00:00",
        }
        sample_rep = {
            "paragraphs": [
                "Federal Reserve officials left benchmark interest rates unchanged on Wednesday, according to NPR Economy.",
                "## What Happened",
                "Policymakers cited steady labor markets and persistent shelter inflation.",
            ],
        }
        html_noindex = bs.build_article_html(sample_art, "fed-wire-abcdef", sample_rep, [], indexable=False)
        self.assertIn('<meta name="robots" content="noindex, follow" />', html_noindex)
        html_index = bs.build_article_html(sample_art, "fed-wire-abcdef", sample_rep, [], indexable=True)
        self.assertIn(
            '<meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1" />',
            html_index,
        )

    def test_sitemap_pruned_to_core_pillars_and_gsc_whitelist(self):
        sm_txt = (REPO_ROOT / "sitemap.xml").read_text(encoding="utf-8")
        sm_urls = set(re.findall(r"<loc>(https://mwnwire\.live[^<]*)</loc>", sm_txt))
        nsm_txt = (REPO_ROOT / "news-sitemap.xml").read_text(encoding="utf-8")
        nsm_urls = set(re.findall(r"<loc>(https://mwnwire\.live[^<]*)</loc>", nsm_txt))

        # Sitemap should be cleanly pruned well below the old 475-URL bloat
        self.assertLessEqual(len(sm_urls), 180)
        self.assertGreaterEqual(len(sm_urls), 100)

        # Core pages & pillars retained
        for core_url in (
            "https://mwnwire.live/",
            "https://mwnwire.live/readiness.html",
            "https://mwnwire.live/alerts.html",
            "https://mwnwire.live/about.html",
            "https://mwnwire.live/alerts/texas.html",
            "https://mwnwire.live/guides/best-72-hour-blackout-power-outage-kit.html",
            "https://mwnwire.live/articles/doe-grid-equipment-rules-power-readiness-0521c2.html",
            "https://mwnwire.live/articles/louisiana-meta-data-center-gas-plants-grid-readiness-a59e15.html",
            "https://mwnwire.live/articles/how-to-make-baby-formula-in-a-power-cut-e71ff7.html",
            "https://mwnwire.live/articles/how-to-lower-winter-electric-bill-during-cold-snap-551c89.html",
        ):
            self.assertIn(core_url, sm_urls, f"Core/pillar URL missing from sitemap.xml: {core_url}")

        wl_paths = eg.load_seo_index_whitelist(REPO_ROOT / "data" / "seo_index_whitelist.json")
        self.assertGreaterEqual(len(wl_paths), 35)

        arts = json.loads((REPO_ROOT / "data" / "articles.json").read_text(encoding="utf-8"))
        news_obj = json.loads((REPO_ROOT / "data" / "news.json").read_text(encoding="utf-8"))
        slugs = json.loads((REPO_ROOT / "data" / "slugs.json").read_text(encoding="utf-8"))
        news_urls = {a.get("url"): a for a in news_obj.get("articles") or [] if isinstance(a, dict) and a.get("url")}

        wire_checked = 0
        for u, rep in arts.items():
            if not isinstance(rep, dict) or rep.get("noindex"):
                continue
            rel = slugs.get(u, "")
            if not rel or u not in news_urls:
                continue
            full_u = f"https://mwnwire.live/{rel.lstrip('/')}"
            is_idx, _ = eg.classify_article_indexability(
                news_urls[u], rep, rel, whitelist_paths=wl_paths
            )
            html_file = REPO_ROOT / rel
            self.assertTrue(html_file.exists(), f"Missing live HTML file: {rel}")
            html_txt = html_file.read_text(encoding="utf-8", errors="ignore")
            m_rob = re.search(r'<meta\s+name="robots"\s+content="([^"]+)"', html_txt, re.I)
            self.assertIsNotNone(m_rob, f"Missing robots meta in {rel}")
            if not is_idx:
                wire_checked += 1
                self.assertEqual(m_rob.group(1), "noindex, follow", f"Wire article not noindex: {rel}")
                self.assertNotIn(full_u, sm_urls, f"Wire article leaked into sitemap.xml: {full_u}")
                self.assertNotIn(full_u, nsm_urls, f"Wire article leaked into news-sitemap.xml: {full_u}")
        self.assertGreaterEqual(wire_checked, 200)


if __name__ == "__main__":
    unittest.main()

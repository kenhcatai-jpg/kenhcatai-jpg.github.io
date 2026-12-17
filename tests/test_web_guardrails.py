import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import check_undefined_names as cun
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

    def test_dashboard_focuses_exclusively_on_flagships_mwnd_and_fw(self):
        dash = (REPO_ROOT / "dashboard.html").read_text(encoding="utf-8")
        for retired_pid in (
            "1523656500824745",
            "1515558098297111",
            "1514664931722380",
            "1438934415976685",
            "1452019097996971",
            "1530560513468874",
        ):
            self.assertNotIn(retired_pid, dash)
        for retired_name in (
            "Atlas Macro",
            "Stormline Ready",
            "Everyday Dollar",
            "Silicon Shift",
            "Home Grid Guide",
            "Plain Context",
        ):
            self.assertNotIn(retired_name, dash)
        m_active = re.search(r"ACTIVE_FB_CHANNELS\s*=\s*new Set\(\[(.*?)\]\)", dash)
        self.assertIsNotNone(m_active)
        active_set = {x.strip().strip('"').strip("'") for x in m_active.group(1).split(",") if x.strip()}
        self.assertEqual(active_set, {"mwnd", "fw"})
        self.assertIn("RETIRED_OPS_KEYS", dash)
        self.assertIn("fb_reels_acc2", dash)
        self.assertIn("fb_reels_acc3", dash)


if __name__ == "__main__":
    unittest.main()

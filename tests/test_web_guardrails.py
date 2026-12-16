import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import check_undefined_names as cun
import fetch_feeds as ff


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


if __name__ == "__main__":
    unittest.main()

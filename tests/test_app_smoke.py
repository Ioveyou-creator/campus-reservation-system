"""Streamlit AppTest smoke test ensuring every navigation page renders without exceptions."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class StreamlitAppSmokeTests(unittest.TestCase):
    def test_all_pages_render_without_exception(self) -> None:
        at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20)
        at.run()
        self.assertFalse(at.exception, f"Initial page raised: {at.exception}")

        for page_key in ("홈", "조회", "등록", "수정", "삭제", "소개"):
            at.button(key=f"top_{page_key}").click()
            at.run()
            self.assertFalse(at.exception, f"Page '{page_key}' raised: {at.exception}")


if __name__ == "__main__":
    unittest.main(verbosity=2)

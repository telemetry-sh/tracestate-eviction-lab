from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


class IdCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: list[str] = []

    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        for key, value in attrs:
            if key == "id" and value:
                self.ids.append(value)


class StaticTests(unittest.TestCase):
    def test_html_ids_are_unique(self) -> None:
        parser = IdCollector()
        parser.feed((ROOT / "public" / "index.html").read_text())
        self.assertEqual(len(parser.ids), len(set(parser.ids)))

    def test_local_assets_exist(self) -> None:
        html = (ROOT / "public" / "index.html").read_text()
        for asset in re.findall(r'(?:src|href)="([^"]+)"', html):
            if asset.startswith(("http:", "https:", "#")):
                continue
            self.assertTrue((ROOT / "public" / asset).is_file(), asset)

    def test_controls_and_breakpoints_exist(self) -> None:
        html = (ROOT / "public" / "index.html").read_text()
        css = (ROOT / "public" / "styles.css").read_text()
        js = (ROOT / "public" / "app.js").read_text()
        for control in (
            "startingMembers",
            "addedHops",
            "hintPosition",
            "criticalTraces",
            "fallbackPercent",
        ):
            self.assertIn(f'id="{control}"', html)
            self.assertIn(control, js)
        self.assertIn("@media (max-width: 1040px)", css)
        self.assertIn("@media (max-width: 720px)", css)


if __name__ == "__main__":
    unittest.main()

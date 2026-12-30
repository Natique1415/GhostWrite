"""Keep the public demo, benchmark summary and release inputs in sync."""

import hashlib
import json
import re
import tomllib
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from ghostwrite.inference.prompt_builder import SLASH_INSTRUCTIONS

ROOT = Path(__file__).resolve().parents[1]


class ReleaseTests(unittest.TestCase):
    def test_version_and_integrity(self):
        version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
        self.assertIn(f"## {version} ", (ROOT / "CHANGELOG.md").read_text(encoding="utf8"))
        self.assertIn(f"u'{version}'", (ROOT / "version_info.txt").read_text())
        exe = ROOT / "dist/GhostWrite.exe"
        if not exe.is_file():
            self.skipTest("Source-only checkout")
        with exe.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        self.assertEqual(exe.with_suffix(".exe.sha256").read_text().strip(), f"{digest}  {exe.name}")

    def test_demo_and_local_links(self):
        for path in [ROOT / "README.md", *ROOT.glob("docs/*.md")]:
            for url in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf8")):
                if not url.startswith(("https:", "http:", "#")):
                    self.assertTrue((path.parent / url.split("#")[0]).exists(), (path.name, url))
        media = ROOT / "docs/media"
        with (media / "ghostwrite.mp4").open("rb") as source:
            self.assertEqual(source.read(8)[4:], b"ftyp")
        with (media / "preview.gif").open("rb") as source:
            self.assertEqual(source.read(6), b"GIF89a")

    def test_latency_chart_matches_raw_data(self):
        chart = ET.parse(ROOT / "docs/media/latency.svg")
        labels = list(chart.getroot().itertext())
        for tier in ("fast", "balanced"):
            data = json.loads((ROOT / f"benchmarks/phase3-{tier}.json").read_text(encoding="utf8"))
            for key in ("first_ms", "total_ms"):
                self.assertIn(f"{data[key]:.0f} ms", labels)
        self.assertIn(f"{len(SLASH_INSTRUCTIONS)} built-in commands",
                      (ROOT / "README.md").read_text(encoding="utf8"))

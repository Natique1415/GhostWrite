"""Keep the public demo, benchmark summary and release inputs in sync."""

import hashlib
import json
import re
import tomllib
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from PyQt6.QtGui import QImageReader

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

    def test_local_links(self):
        for path in [ROOT / "README.md", *ROOT.glob("docs/*.md")]:
            for url in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf8")):
                if not url.startswith(("https:", "http:", "#")):
                    self.assertTrue((path.parent / url.split("#")[0]).exists(), (path.name, url))

    def test_walkthrough_streams_with_audio(self):
        # A fast-start MP4 puts both track descriptions before the media data.
        with (ROOT / "docs/media/ghostwrite.mp4").open("rb") as source:
            header, media, _ = source.read(256 * 1024).partition(b"mdat")
        self.assertEqual(header[4:8], b"ftyp")
        self.assertTrue(media)
        for tag in (b"moov", b"vide", b"soun"):
            self.assertIn(tag, header)

    def test_readme_preview_loops(self):
        preview = QImageReader(str(ROOT / "docs/media/preview.gif"))
        self.assertTrue(preview.canRead(), preview.errorString())
        self.assertTrue(preview.supportsAnimation())
        self.assertGreater(preview.imageCount(), 1)
        self.assertEqual(preview.loopCount(), -1)
        self.assertEqual(preview.size().width() * 9, preview.size().height() * 16)

    def test_latency_chart_matches_raw_data(self):
        chart = ET.parse(ROOT / "docs/media/latency.svg")
        labels = list(chart.getroot().itertext())
        for tier in ("fast", "balanced"):
            data = json.loads((ROOT / f"benchmarks/phase3-{tier}.json").read_text(encoding="utf8"))
            for key in ("first_ms", "total_ms"):
                self.assertIn(f"{data[key]:.0f} ms", labels)
        self.assertIn(f"{len(SLASH_INSTRUCTIONS)} built-in commands",
                      (ROOT / "README.md").read_text(encoding="utf8"))

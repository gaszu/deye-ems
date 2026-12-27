"""Check both embedded screenshots and links used by GitHub and HACS."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class GalleryTest(unittest.TestCase):
    def test_current_repository_contains_only_technical_views(self):
        # The first historical Technical capture predates the technical folder.
        root = ROOT / "preview" / "screenshots"
        for path in root.rglob("*"):
            if path.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
                continue
            relative = path.relative_to(root)
            with self.subTest(path=relative):
                self.assertTrue("technical" in relative.parts or relative.as_posix() == "2.8.13/styl-techniczny.png")

    def test_gallery_matches_release(self):
        manifest = ROOT / "custom_components/deye_ems/manifest.json"
        version = json.loads(manifest.read_text(encoding="utf-8"))["version"]
        self.assertTrue(json.loads((ROOT / "hacs.json").read_text())["render_readme"])
        for doc in ("README.md", "INSTALL.md", "preview/README.md"):
            page = (ROOT / doc).read_text(encoding="utf-8")
            links = re.findall(r"\]\(([^)\s]*screenshots/[^)\s]+)\)", page)
            self.assertTrue(links, doc)
            # If a renderer is unavailable, published docs must explicitly label
            # the unmodified gallery as a previous release rather than pretend
            # older screenshots were captured from the current panel.
            caption = re.search(r"Zrzuty ekranu w galerii przedstawiają wydanie (\d+\.\d+\.\d+)\. Kod i podgląd lokalny są aktualne dla (\d+\.\d+\.\d+)\.", page)
            gallery_version = version
            if caption:
                gallery_version, preview_version = caption.groups()
                self.assertEqual(preview_version, version)
                self.assertLess(tuple(map(int, gallery_version.split("."))), tuple(map(int, version.split("."))))
            for link in links:
                with self.subTest(doc=doc, link=link):
                    path = "screenshots/" + link.split("screenshots/")[-1]
                    self.assertTrue(path.startswith(f"screenshots/{gallery_version}/technical/"))
                    self.assertTrue((ROOT / "preview" / path).is_file())

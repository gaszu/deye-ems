"""Check both embedded screenshots and links used by GitHub and HACS."""
import hashlib
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class GalleryTest(unittest.TestCase):
    def test_current_repository_contains_only_technical_views(self):
        # The first historical Technical capture predates the technical folder.
        root = ROOT / "preview" / "screenshots"
        directories = [p for p in root.iterdir() if p.is_dir() and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", p.name)]
        self.assertLessEqual(len(directories),3,"Only the newest three versioned galleries belong in the current tree")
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
        # Marketplace renders the concise README. Detailed illustrations remain
        # in the user guide and installation/preview documentation.
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"https://github.com/gaszu/deye-ems/blob/v{version}/GUIDE.md", readme)
        self.assertNotIn("/preview/screenshots/", readme)
        self.assertLess(len(readme.split()),600)
        for doc in ("GUIDE.md", "INSTALL.md", "preview/README.md"):
            page = (ROOT / doc).read_text(encoding="utf-8")
            links = re.findall(r"\]\(([^)\s]*screenshots/[^)\s]+)\)", page)
            self.assertTrue(links, doc)
            # HACS selects the installed tag. Stale documentation cannot be
            # fixed by a ZIP attached later or by a different branch.
            gallery_version = version
            self.assertNotIn("Zrzuty ekranu w galerii przedstawiają wydanie", page, doc)
            for link in links:
                with self.subTest(doc=doc, link=link):
                    if doc == "GUIDE.md":
                        self.assertTrue(link.startswith(f"https://raw.githubusercontent.com/gaszu/deye-ems/v{version}/preview/screenshots/"),link)
                    path = "screenshots/" + link.split("screenshots/")[-1]
                    self.assertTrue(path.startswith(f"screenshots/{gallery_version}/technical/"))
                    self.assertTrue((ROOT / "preview" / path).is_file())

    def test_gallery_capture_manifest_matches_current_sources(self):
        manifest = ROOT / "custom_components/deye_ems/manifest.json"
        version = json.loads(manifest.read_text(encoding="utf-8"))["version"]
        gallery = ROOT / "preview" / "screenshots" / version / "technical"
        capture = json.loads((gallery / "gallery.json").read_text(encoding="utf-8"))
        self.assertEqual(capture["version"], version)
        self.assertEqual(capture["palette"], "technical")
        for relative in (
            "custom_components/deye_ems/frontend/deye-ems-panel.js",
            "custom_components/deye_ems/frontend/appearance.css",
            "preview/index.html", "tools/capture_gallery.py",
        ):
            self.assertEqual(capture["sources"][relative], hashlib.sha256((ROOT / relative).read_bytes()).hexdigest())
        image_hashes = capture["images"]
        self.assertEqual(set(image_hashes), {p.name for p in gallery.glob("*.png")})
        self.assertGreaterEqual(len(image_hashes), 73)
        for name, digest in image_hashes.items():
            raw = (gallery / name).read_bytes()
            self.assertTrue(raw.startswith(b"\x89PNG\r\n\x1a\n"), name)
            self.assertEqual(hashlib.sha256(raw).hexdigest(), digest, name)

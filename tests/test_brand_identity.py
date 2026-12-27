"""Guard the common GASZU master and the existing HA brand asset contract."""
import hashlib
from pathlib import Path
import struct
import unittest

ROOT = Path(__file__).resolve().parents[1]
BRAND = ROOT / "custom_components" / "deye_ems" / "brand"


class BrandIdentityTest(unittest.TestCase):
    def test_shared_master_is_the_approved_artwork(self):
        svg = (BRAND / "icon.svg").read_bytes()
        raster = (BRAND / "icon-128.png").read_bytes()
        # The checksum prevents an accidental redraw or product-specific palette.
        self.assertEqual(hashlib.sha256(svg).hexdigest(),
                         "a7c1d000036cb26e21572c5a7808e05659916b3d6f637021ad19d974a82ff0d5")
        self.assertEqual(hashlib.sha256(raster).hexdigest(),
                         "03c12f18257d61575f66fd20a4ad0c29c22a5f583e1c46bb9f3f19beb2a9a034")
        self.assertEqual((BRAND / "dark_icon.svg").read_bytes(), svg)
        self.assertEqual((BRAND.parent / "frontend" / "gaszu-mark.svg").read_bytes(), svg)
        self.assertIn("![GASZU](custom_components/deye_ems/brand/icon-128.png)",
                      (ROOT / "README.md").read_text(encoding="utf-8"))

    def test_raster_dimensions_and_theme_equivalence(self):
        for name, size in (("icon-128.png", 128), ("icon.png", 256), ("icon@2x.png", 512)):
            with self.subTest(name=name):
                raster = (BRAND / name).read_bytes()
                self.assertEqual(raster[:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(struct.unpack(">II", raster[16:24]), (size, size))
                if size != 128:
                    self.assertEqual((BRAND / ("dark_" + name)).read_bytes(), raster)

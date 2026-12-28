"""Retention is scoped to the current tree and orders version numbers numerically."""
import tempfile
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.prune_gallery import outdated_galleries, prune

class GalleryRetention(unittest.TestCase):
    def test_retains_current_and_two_previous_without_touching_other_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            for name in ("5.1.9","5.1.10","5.1.11","4.6.1","notes"):
                (root/name).mkdir()
                (root/name/"test.png").write_bytes(b"synthetic")
            self.assertEqual([p.name for p in outdated_galleries(root,"5.1.11")],["4.6.1"])
            prune(root,"5.1.11")
            self.assertEqual({p.name for p in root.iterdir()},{"5.1.9","5.1.10","5.1.11","notes"})

    def test_refuses_missing_or_older_current_gallery(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/"5.1.4").mkdir();(root/"5.1.3").mkdir()
            for current in ("5.1.3","5.1.5","bad"):
                with self.assertRaises(ValueError): prune(root,current)
            self.assertEqual({p.name for p in root.iterdir()},{"5.1.4","5.1.3"})

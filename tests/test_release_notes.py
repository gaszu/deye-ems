"""Verify what Marketplace/HACS receives without contacting GitHub."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ReleaseNotesTest(unittest.TestCase):
    def test_release_body_is_only_tagged_changelog_link(self):
        version = json.loads((ROOT / "custom_components/deye_ems/manifest.json").read_text())["version"]
        workflow = (ROOT / ".github/workflows/release.yml").read_text()
        script = textwrap.dedent(workflow.split("- name: Publish new version once", 1)[1].split("run: |\n", 1)[1])
        self.assertTrue((ROOT / f"release-notes/{version}.md").is_file())
        # Capture release create's exact arguments. No network, tag or release.
        with tempfile.TemporaryDirectory() as temp:
            gh = Path(temp) / "gh"
            gh.write_text("#!/usr/bin/env python3\nimport json,sys\n"
                          "if sys.argv[1:3] != ['release','create']: sys.exit(1)\n"
                          "print(json.dumps(sys.argv[1:]))\n")
            gh.chmod(0o755)
            env = {**os.environ, "PATH": temp + os.pathsep + os.environ["PATH"],
                   "GITHUB_REPOSITORY": "gaszu/deye-ems", "GITHUB_SHA": "synthetic",
                   "RELEASE_VERSION": version}
            result = subprocess.run(["bash", "-e", "-c", script], cwd=ROOT, env=env,
                                    capture_output=True, text=True, check=True)
        args = json.loads(result.stdout.strip())
        self.assertEqual(args[2], f"v{version}")
        self.assertNotIn("--notes-file", args)
        self.assertIn("dist/deye-ems.zip", args)
        self.assertIn(f"dist/deye-ems-{version}.zip", args)
        self.assertEqual(args[args.index("--notes") + 1],
                         f"[Pełny opis zmian / Full changelog](https://github.com/gaszu/deye-ems/blob/v{version}/release-notes/{version}.md)")

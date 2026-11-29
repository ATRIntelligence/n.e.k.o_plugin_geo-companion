import tomllib
import unittest
from pathlib import Path


class ManifestTests(unittest.TestCase):
    def test_manifest_entry_and_id(self):
        manifest = tomllib.loads(
            (Path(__file__).parents[1] / "plugin.toml").read_text(encoding="utf-8")
        )
        self.assertEqual(manifest["plugin"]["id"], "neko_geo_companion")
        self.assertEqual(manifest["plugin"]["version"], "0.5.2-tool-optimization")
        self.assertEqual(
            manifest["plugin"]["entry"],
            "plugin.plugins.neko_geo_companion:NekoGeoCompanion",
        )


if __name__ == "__main__":
    unittest.main()

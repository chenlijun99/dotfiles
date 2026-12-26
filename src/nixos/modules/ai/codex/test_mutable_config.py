from __future__ import annotations

import unittest

import tomllib
from mutable_config import ConfigError, merge_config


class MergeConfigTest(unittest.TestCase):
    def test_static_settings_win_and_runtime_tables_survive(self) -> None:
        existing = """
model = "runtime-model"

[features]
hooks = false

[projects."/workspace"]
trust_level = "trusted"
"""
        static = """
model_provider = "portkey"

[features]
hooks = true
"""

        parsed = tomllib.loads(merge_config(existing, static))

        self.assertEqual(parsed["model"], "runtime-model")
        self.assertEqual(parsed["model_provider"], "portkey")
        self.assertTrue(parsed["features"]["hooks"])
        self.assertEqual(parsed["projects"]["/workspace"]["trust_level"], "trusted")

    def test_invalid_existing_config_fails(self) -> None:
        with self.assertRaisesRegex(ConfigError, "existing config"):
            merge_config("[projects", "")

    def test_invalid_static_config_fails(self) -> None:
        with self.assertRaisesRegex(ConfigError, "static config"):
            merge_config("", "[features")


if __name__ == "__main__":
    unittest.main()

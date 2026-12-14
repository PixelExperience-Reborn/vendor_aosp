#!/usr/bin/env python3
# SPDX-FileCopyrightText: PixelExperience-Reborn
# SPDX-License-Identifier: Apache-2.0
"""The partner configuration the Google setup wizard reads by name.

With setupwizard.theme=glif_expressive, setupdesign (RecyclerItemAdapter)
rounds the outer corners of the first and last item of a list only with the
partner value setup_design_items_group_corner_radius: without it the Wi-Fi
networks and the other option lists of the setup screens have square corners.
"""
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "setupwizard/res/values/partner_config.xml"


class PartnerConfigTest(unittest.TestCase):
    def values(self, tag):
        return {e.get("name"): e.text for e in ET.parse(CONFIG).getroot().iter(tag)}

    def test_glif_expressive_theme(self):
        self.assertRegex((ROOT / "config/common.mk").read_text(),
                         r"setupwizard\.theme=glif_expressive\b")

    def test_list_groups_have_rounded_corners(self):
        self.assertEqual(self.values("dimen").get("setup_design_items_group_corner_radius"),
                         "20dp")

    def test_extended_and_dynamic_color_configs_stay_on(self):
        bools = self.values("bool")
        for name in ("dynamic_color_enabled", "full_dynamic_color_enabled",
                     "extended_partner_config_enabled"):
            with self.subTest(name=name):
                self.assertEqual(bools.get(name), "true")

    def test_names_are_partner_config_keys(self):
        """Every dimension is a setupcompat PartnerConfigKey name."""
        for name in self.values("dimen"):
            with self.subTest(name=name):
                self.assertRegex(name, r"^setup_(design|compat)_[a-z0-9_]+$")


if __name__ == "__main__":
    unittest.main()

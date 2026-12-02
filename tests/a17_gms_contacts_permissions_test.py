"""Google Play services and the contacts sync adapter get the contacts permissions by default."""
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
XML = ROOT / "config/default-permissions/default-permissions-pe-gms.xml"
WANTED = {"android.permission.READ_CONTACTS", "android.permission.WRITE_CONTACTS",
          "android.permission.GET_ACCOUNTS"}


class GmsContactsPermissionsTest(unittest.TestCase):
    def test_both_packages_get_the_three_permissions(self):
        packages = {e.get("package"): {p.get("name") for p in e.findall("permission")}
                    for e in ET.parse(XML).getroot().findall("exception")}
        self.assertEqual(sorted(packages), ["com.google.android.gms",
                                            "com.google.android.syncadapters.contacts"])
        for permissions in packages.values():
            self.assertEqual(permissions, WANTED)

    def test_installed_to_product_only_with_gms(self):
        text = (ROOT / "config/common.mk").read_text()
        marker = "default-permissions-pe-gms.xml:$(TARGET_COPY_OUT_PRODUCT)/etc/default-permissions/"
        self.assertIn(marker, text)
        gms = text.rindex("ifeq ($(WITH_GMS),true)", 0, text.index(marker))
        self.assertNotIn("endif", text[gms:text.index(marker)])


if __name__ == "__main__":
    unittest.main()

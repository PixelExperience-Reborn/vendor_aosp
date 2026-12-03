"""Google Play services and the contacts sync adapter get the contacts permissions by default."""
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
XML = ROOT / "config/default-permissions/default-permissions-pe-gms.xml"
WANTED = {"android.permission.READ_CONTACTS", "android.permission.WRITE_CONTACTS",
          "android.permission.GET_ACCOUNTS"}
# Google Play services also reads the SIM and the SMS (sign-in with the SIM, SMS Retriever).
PHONE_AND_SMS = {"android.permission.READ_PHONE_STATE", "android.permission.READ_PHONE_NUMBERS",
                 "android.permission.READ_SMS", "android.permission.RECEIVE_SMS",
                 "android.permission.SEND_SMS"}
# Quick Share advertises, scans and connects over Bluetooth Low Energy through Google Play services.
NEARBY_DEVICES = {"android.permission.BLUETOOTH_ADVERTISE", "android.permission.BLUETOOTH_SCAN",
                  "android.permission.BLUETOOTH_CONNECT", "android.permission.NEARBY_WIFI_DEVICES",
                  # Android 17: the devices of the local network, for an app that targets SDK 37
                  "android.permission.ACCESS_LOCAL_NETWORK"}


class GmsContactsPermissionsTest(unittest.TestCase):
    def test_the_packages_get_their_permissions(self):
        packages = {e.get("package"): {p.get("name") for p in e.findall("permission")}
                    for e in ET.parse(XML).getroot().findall("exception")}
        self.assertEqual(sorted(packages), ["com.google.android.gms",
                                            "com.google.android.syncadapters.contacts"])
        self.assertEqual(packages["com.google.android.gms"], WANTED | PHONE_AND_SMS | NEARBY_DEVICES)
        self.assertEqual(packages["com.google.android.syncadapters.contacts"], WANTED)

    def test_installed_to_product_only_with_gms(self):
        text = (ROOT / "config/common.mk").read_text()
        marker = "default-permissions-pe-gms.xml:$(TARGET_COPY_OUT_PRODUCT)/etc/default-permissions/"
        self.assertIn(marker, text)
        gms = text.rindex("ifeq ($(WITH_GMS),true)", 0, text.index(marker))
        self.assertNotIn("endif", text[gms:text.index(marker)])


if __name__ == "__main__":
    unittest.main()

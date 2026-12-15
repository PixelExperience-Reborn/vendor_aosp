#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""The AOSP WebView, told that it runs inside other apps (vendor/aosp/webview)."""
import contextlib
import hashlib
import importlib.util
import io
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import unittest
import zipfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("patch_webview", ROOT / "webview/patch_webview.py")
pw = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pw)

CONTEXT = "Landroid/content/Context;"
STRING = "Ljava/lang/String;"
OBJECT = "Ljava/lang/Object;"


def _uleb(value):
    out = bytearray()
    while True:
        byte = value & 0x7f
        value >>= 7
        out.append(byte | (0x80 if value else 0))
        if not value:
            return bytes(out)


class DexBuilder:
    """Writes the parts of a dex file that patch_webview reads."""

    def __init__(self):
        self.strings, self.types, self.protos, self.methods, self.classes = [], [], [], [], []

    def s(self, text):
        if text not in self.strings:
            self.strings.append(text)
        return self.strings.index(text)

    def t(self, desc):
        idx = self.s(desc)
        if idx not in self.types:
            self.types.append(idx)
        return self.types.index(idx)

    def m(self, cls, name, ret, params=()):
        proto = (self.s(ret[0] if len(ret) == 1 else "L"), self.t(ret), tuple(self.t(p) for p in params))
        if proto not in self.protos:
            self.protos.append(proto)
        method = (self.t(cls), self.protos.index(proto), self.s(name))
        if method not in self.methods:
            self.methods.append(method)
        return self.methods.index(method)

    def cls(self, desc, methods):
        """methods: [(method index, code units as bytes, registers, ins, outs)]."""
        self.classes.append((self.t(desc), sorted(methods)))

    def build(self):
        header = 0x70
        so = header
        to = so + 4 * len(self.strings)
        po = to + 4 * len(self.types)
        mo = po + 12 * len(self.protos)
        co = mo + 8 * len(self.methods)
        data_off = co + 32 * len(self.classes)
        data = bytearray()

        def put(blob, align=1):
            while (data_off + len(data)) % align:
                data.append(0)
            pos = data_off + len(data)
            data.extend(blob)
            return pos

        string_offs = [put(_uleb(len(s)) + s.encode() + b"\0") for s in self.strings]
        param_offs = []
        for _, _, params in self.protos:
            if params:
                blob = struct.pack("<I", len(params)) + b"".join(struct.pack("<H", p) for p in params)
                param_offs.append(put(blob, 4))
            else:
                param_offs.append(0)
        class_data_offs = []
        for _, methods in self.classes:
            code_offs = []
            for _, insns, regs, ins, outs in methods:
                code_offs.append(put(struct.pack("<HHHHII", regs, ins, outs, 0, 0, len(insns) // 2) + insns, 4))
            blob = _uleb(0) + _uleb(0) + _uleb(len(methods)) + _uleb(0)
            prev = 0
            for (idx, _, _, _, _), code_off in zip(methods, code_offs):
                blob += _uleb(idx - prev) + _uleb(0x9) + _uleb(code_off)
                prev = idx
            class_data_offs.append(put(blob))
        out = bytearray(data_off) + data
        out[0:8] = b"dex\n035\0"
        struct.pack_into("<IIII", out, 0x20, len(out), header, 0x12345678, 0)
        struct.pack_into("<II", out, 0x30, 0, 0)
        struct.pack_into("<14I", out, 0x38, len(self.strings), so, len(self.types), to,
                         len(self.protos), po, 0, 0, len(self.methods), mo,
                         len(self.classes), co, len(data), data_off)
        for i, off in enumerate(string_offs):
            struct.pack_into("<I", out, so + 4 * i, off)
        for i, s in enumerate(self.types):
            struct.pack_into("<I", out, to + 4 * i, s)
        for i, ((shorty, ret, _), poff) in enumerate(zip(self.protos, param_offs)):
            struct.pack_into("<III", out, po + 12 * i, shorty, ret, poff)
        for i, (c, p, n) in enumerate(self.methods):
            struct.pack_into("<HHI", out, mo + 8 * i, c, p, n)
        for i, ((c, _), cdo) in enumerate(zip(self.classes, class_data_offs)):
            struct.pack_into("<8I", out, co + 32 * i, c, 1, 0xffffffff, 0, 0xffffffff, 0, cdo, 0)
        pw.fix_dex_header(out)
        return bytes(out)


def check_code(b, version=True, missing=True, branch_reg=1, package=pw.GMS_PACKAGE):
    """isGooglePlayServicesAvailable as R8 compiles it, in short.

    0000 const-string v1, package
    0002 invoke-virtual {v3}, Context.getPackageName()
    0005 move-result-object v0
    0006 invoke-virtual {v1, v0}, String.equals(Object)
    0009 move-result v1
    000a const/4 v0, 1
    000b if-nez v<branch_reg>, +7          -> 0012
    000d const-string v1, version key
    000f new-instance v1, MissingManifestValueException
    0011 throw v1
    0012 return v0
    """
    get_name = b.m(CONTEXT, "getPackageName", STRING)
    equals = b.m(STRING, "equals", "Z", [OBJECT])
    key = b.s(pw.GMS_VERSION_KEY if version else "com.google.app.id")
    exc = b.t(pw.MISSING_MANIFEST_VALUE if missing else "Ljava/lang/IllegalStateException;")
    return (struct.pack("<BBH", 0x1a, 1, b.s(package))
            + struct.pack("<BBHH", 0x6e, 0x10, get_name, 0x0003)
            + bytes([0x0c, 0x00])
            + struct.pack("<BBHH", 0x6e, 0x20, equals, 0x0001)
            + bytes([0x0a, 0x01, 0x12, 0x10])
            + struct.pack("<BBh", 0x39, branch_reg, 7)
            + struct.pack("<BBH", 0x1a, 1, key)
            + struct.pack("<BBH", 0x22, 1, exc)
            + bytes([0x27, 0x01, 0x0f, 0x00]))


BRANCH_UNIT = 0x0b


def make_dex(checks=1, **kw):
    b = DexBuilder()
    for i in range(checks):
        cls = "Lcom/example/Check%d;" % i
        method = b.m(cls, "available", "I", [CONTEXT])
        b.cls(cls, [(method, check_code(b, **kw), 4, 1, 2)])
    return b.build()


def code_start(dex):
    d = pw.Dex(bytearray(dex))
    return d.code[0][0] + 16


def header_ok(dex):
    return (struct.unpack_from("<I", dex, 8)[0] == zlib.adler32(dex[12:]) & 0xffffffff
            and dex[12:32] == hashlib.sha1(dex[32:]).digest())


class DexPatchTest(unittest.TestCase):
    def test_builder_writes_a_valid_header(self):
        self.assertTrue(header_ok(make_dex()))

    def test_if_nez_becomes_goto_with_the_same_target(self):
        dex = make_dex()
        out, found = pw.patch_dex(dex)
        self.assertEqual(len(found), 1)
        method, pos, unit, target = found[0]
        self.assertEqual(method, "Lcom/example/Check0;->available(Landroid/content/Context;)I")
        self.assertEqual((unit, target), (BRANCH_UNIT, BRANCH_UNIT + 7))
        self.assertEqual(pos, code_start(dex) + 2 * BRANCH_UNIT)
        self.assertEqual(dex[pos:pos + 4], bytes([0x39, 0x01, 0x07, 0x00]))
        self.assertEqual(out[pos:pos + 4], bytes([0x29, 0x00, 0x07, 0x00]))
        changed = [i for i in range(32, len(dex)) if dex[i] != out[i]]
        self.assertEqual(changed, [pos, pos + 1])
        self.assertTrue(header_ok(out))

    def test_only_the_manifest_check_is_skipped(self):
        for kw in ({"version": False}, {"missing": False}, {"branch_reg": 0},
                   {"package": "com.android.vending"}):
            with self.subTest(**kw):
                dex = make_dex(**kw)
                out, found = pw.patch_dex(dex)
                self.assertEqual(found, [])
                self.assertEqual(out, dex)

    def test_patched_dex_has_no_check_left(self):
        out, _ = pw.patch_dex(make_dex())
        self.assertEqual(pw.patch_dex(out)[1], [])

    def test_damaged_dex_is_refused(self):
        dex = bytearray(make_dex())
        dex[-1] ^= 0xff
        with self.assertRaisesRegex(pw.PatchError, "checksum"):
            pw.patch_dex(bytes(dex))

    def test_instruction_sizes(self):
        sizes = {0x00: 1, 0x0e: 1, 0x12: 1, 0x13: 2, 0x14: 3, 0x18: 5, 0x1a: 2, 0x1b: 3,
                 0x22: 2, 0x26: 3, 0x28: 1, 0x29: 2, 0x2a: 3, 0x2b: 3, 0x38: 2, 0x39: 2,
                 0x44: 2, 0x52: 2, 0x60: 2, 0x6e: 3, 0x72: 3, 0x74: 3, 0x78: 3, 0x7b: 1,
                 0x90: 2, 0xb0: 1, 0xd0: 2, 0xd8: 2, 0xfa: 4, 0xfb: 4, 0xfc: 3, 0xfd: 3,
                 0xfe: 2, 0xff: 2}
        for op, units in sizes.items():
            self.assertEqual(pw._units(op), units, hex(op))


class ApkPatchTest(unittest.TestCase):
    ENTRIES = [
        ("AndroidManifest.xml", zipfile.ZIP_DEFLATED, b"<manifest/>" * 50),
        ("classes.dex", zipfile.ZIP_STORED, None),
        ("classes2.dex", zipfile.ZIP_STORED, None),
        ("lib/arm64-v8a/libwebviewchromium.so", zipfile.ZIP_STORED, b"\x7fELF" + bytes(4096)),
        ("lib/armeabi-v7a/libwebviewchromium.so", zipfile.ZIP_STORED, b"\x7fELF" + bytes(2048)),
        ("res/xml/config.xml", zipfile.ZIP_DEFLATED, b"<x/>"),
        ("META-INF/MANIFEST.MF", zipfile.ZIP_DEFLATED, b"Manifest-Version: 1.0\n"),
        ("META-INF/CERT.SF", zipfile.ZIP_DEFLATED, b"Signature-Version: 1.0\n"),
        ("META-INF/CERT.RSA", zipfile.ZIP_DEFLATED, b"\x30\x82"),
        ("META-INF/services/org.example.Service", zipfile.ZIP_DEFLATED, b"org.example.Impl\n"),
    ]

    def write_apk(self, path, dex1, dex2):
        with zipfile.ZipFile(path, "w") as z:
            for name, ctype, data in self.ENTRIES:
                if name == "classes.dex":
                    data = dex1
                elif name == "classes2.dex":
                    data = dex2
                info = zipfile.ZipInfo(name, date_time=(2008, 1, 1, 0, 0, 0))
                info.compress_type = ctype
                z.writestr(info, data)

    def test_apk_keeps_every_entry_but_the_old_signature(self):
        with tempfile.TemporaryDirectory() as d:
            src, dst = Path(d, "in.apk"), Path(d, "out.apk")
            other = make_dex(checks=1, version=False)
            self.write_apk(src, make_dex(), other)
            changes = pw.patch_apk(src, dst, log=io.StringIO())
            self.assertEqual([c[0] for c in changes], ["classes.dex"])
            with zipfile.ZipFile(src) as a, zipfile.ZipFile(dst) as b:
                self.assertIsNone(b.testzip())
                kept = [i for i in a.infolist()
                        if i.filename not in ("META-INF/MANIFEST.MF", "META-INF/CERT.SF",
                                              "META-INF/CERT.RSA")]
                self.assertEqual([i.filename for i in b.infolist()], [i.filename for i in kept])
                for x, y in zip(kept, b.infolist()):
                    self.assertEqual(x.compress_type, y.compress_type, x.filename)
                    self.assertEqual(x.date_time, y.date_time, x.filename)
                    if x.filename != "classes.dex":
                        self.assertEqual(a.read(x), b.read(y), x.filename)
                patched = b.read("classes.dex")
                self.assertTrue(header_ok(patched))
                self.assertEqual(patched, pw.patch_dex(make_dex())[0])

    def test_exactly_one_check_or_nothing_is_written(self):
        for dex1, dex2 in ((make_dex(checks=2), make_dex(version=False)),
                           (make_dex(), make_dex()),
                           (make_dex(version=False), make_dex(missing=False))):
            with self.subTest(), tempfile.TemporaryDirectory() as d:
                src, dst = Path(d, "in.apk"), Path(d, "out.apk")
                self.write_apk(src, dex1, dex2)
                with self.assertRaisesRegex(pw.PatchError, "exactly one"):
                    pw.patch_apk(src, dst, log=io.StringIO())
                self.assertFalse(dst.exists())

    def test_patched_apk_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            src, mid, dst = Path(d, "in.apk"), Path(d, "mid.apk"), Path(d, "out.apk")
            self.write_apk(src, make_dex(), make_dex(version=False))
            pw.patch_apk(src, mid, log=io.StringIO())
            with self.assertRaisesRegex(pw.PatchError, "found 0"):
                pw.patch_apk(mid, dst, log=io.StringIO())

    def test_command_line_fails_the_build(self):
        with tempfile.TemporaryDirectory() as d:
            src, dst = Path(d, "in.apk"), Path(d, "out.apk")
            self.write_apk(src, make_dex(version=False), make_dex(version=False))
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(pw.main([str(src), str(dst)]), 1)
            self.assertIn("found 0", err.getvalue())
            self.write_apk(src, make_dex(), make_dex(version=False))
            with contextlib.redirect_stderr(err):
                self.assertEqual(pw.main([str(src), str(dst)]), 0)
            self.assertIn("manifest check skipped", err.getvalue())


@unittest.skipUnless(os.environ.get("PE_AOSP_WEBVIEW_APK"),
                     "PE_AOSP_WEBVIEW_APK: an APK of external/chromium-webview")
class AospWebViewTest(unittest.TestCase):
    """On the real WebView, e.g. 145.0.7632.218/arm64/webview.apk."""

    def test_one_branch_of_the_library_is_patched(self):
        src = Path(os.environ["PE_AOSP_WEBVIEW_APK"])
        with tempfile.TemporaryDirectory() as d:
            dst = Path(d, "webview.apk")
            changes = pw.patch_apk(src, dst, log=io.StringIO())
            self.assertEqual(len(changes), 1)
            name, method, pos, unit, target = changes[0]
            self.assertTrue(method.endswith("(Landroid/content/Context;I)I"), method)
            with zipfile.ZipFile(src) as a, zipfile.ZipFile(dst) as b:
                self.assertEqual([i.filename for i in a.infolist()],
                                 [i.filename for i in b.infolist()])
                self.assertEqual([i.compress_type for i in a.infolist()],
                                 [i.compress_type for i in b.infolist()])
                old, new = a.read(name), b.read(name)
                self.assertEqual([i for i in range(32, len(old)) if old[i] != new[i]],
                                 [pos, pos + 1])
                self.assertEqual(new[pos:pos + 2], b"\x29\x00")
                self.assertTrue(header_ok(new))
                for info in a.infolist():
                    if info.filename != name:
                        self.assertEqual(info.CRC, b.getinfo(info.filename).CRC, info.filename)


class BuildRulesTest(unittest.TestCase):
    bp = (ROOT / "webview/Android.bp").read_text()

    def module(self, kind, name):
        m = re.search(r"^%s \{\n    name: \"%s\",\n(.*?)^\}" % (kind, name), self.bp, re.S | re.M)
        self.assertIsNotNone(m, "%s %s" % (kind, name))
        return m.group(1)

    def test_tool_genrule_and_app(self):
        tool = self.module("python_binary_host", "pe_patch_webview")
        self.assertIn('main: "patch_webview.py"', tool)
        gen = self.module("genrule", "webview_pe_apk")
        # webview is a device module of the common arch and a genrule has no
        # variant: srcs cannot depend on it, device_common_srcs can.
        self.assertIn('device_common_srcs: [":webview"]', gen)
        self.assertNotRegex(gen, r'(?m)^    srcs:')
        self.assertIn('tools: ["pe_patch_webview"]', gen)
        self.assertIn('cmd: "$(location pe_patch_webview) $(in) $(out)"', gen)
        app = self.module("android_app_import", "webview_pe")
        self.assertIn('apk: ":webview_pe_apk"', app)
        self.assertIn('overrides: ["webview"]', app)
        # The same certificate and partition as webview: the provider keeps its signer.
        self.assertIn("default_dev_cert: true", app)
        self.assertIn("product_specific: true", app)
        self.assertNotIn("presigned", app)
        self.assertNotIn("certificate:", app)
        for lib in ("libwebviewchromium_loader", "libwebviewchromium_plat_support"):
            self.assertIn('"%s"' % lib, app)

    def test_uses_libraries_of_the_cp2a_webview(self):
        app = self.module("android_app_import", "webview_pe")
        self.assertIn('select(release_flag("RELEASE_PACKAGE_WEBVIEW_VERSION")', app)
        default = re.search(r"default: \[(.*?)\]", app, re.S).group(1)
        self.assertEqual(re.findall(r'"([^"]+)"', default),
                         ["android.test.base", "androidx.window.extensions",
                          "android.ext.adservices"])

    def test_installed_in_every_edition(self):
        mk = (ROOT / "config/common.mk").read_text()
        m = re.search(r"^PRODUCT_PACKAGES \+= \\\n    webview_pe\n", mk, re.M)
        self.assertIsNotNone(m)
        # Not inside a conditional block: the crash does not depend on GMS.
        before = mk[:m.start()]
        depth = sum(1 for l in before.splitlines() if re.match(r"if(n?eq|n?def)\b", l))
        depth -= sum(1 for l in before.splitlines() if l.startswith("endif"))
        self.assertEqual(depth, 0)

    def test_no_apk_is_committed(self):
        files = subprocess.run(["git", "-C", str(ROOT), "ls-files", "webview"],
                               capture_output=True, text=True, check=True).stdout.split()
        self.assertLessEqual(set(files), {"webview/Android.bp", "webview/patch_webview.py"})
        self.assertFalse([f for f in files if f.endswith((".apk", ".dex", ".zip"))])


if __name__ == "__main__":
    unittest.main()

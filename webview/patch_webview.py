#!/usr/bin/env python3
# SPDX-FileCopyrightText: PixelExperience-Reborn
# SPDX-License-Identifier: Apache-2.0
"""The AOSP WebView, told that it runs inside other apps.

The WebView of external/chromium-webview carries the Google Play services
client library (play-services-basement). Before it talks to Google Play
services, the library checks that the AndroidManifest.xml of the app it runs
in declares the meta-data com.google.android.gms.version with exactly the
version the library was built with. If the meta-data is missing, the library
throws GooglePlayServicesMissingManifestValueException. If the value is
different, it throws GooglePlayServicesIncorrectManifestValueException.

The WebView runs inside the process of the app that shows it, so the check
reads the manifest of that app, never the manifest of the WebView. Few apps
declare that exact value, so the check throws in nearly every app. Chromium
does not catch the exception, so the app crashes:

- barcode, text and face detection of web pages (shape detection);
- WebOTP (SmsProviderGms);
- the WebAuthn checks (ExternalAuthUtils.canUseGooglePlayServices);
- every DynamiteModule the library loads.

On mondrian this crashed Via on the first site that used barcode detection:
an IllegalStateException in JNI, then SIGTRAP.

The library has a mode for this case. With "APK independent context" enabled
(GooglePlayServicesUtilLight.enableUsingApkIndependentContext()), it skips the
manifest check and keeps every other check:

- Google Play services is installed and enabled;
- it is signed by Google;
- its version is at least the one requested.

R8 removed the setter from the AOSP build, because nothing in the AOSP build
calls it. So this tool skips the check in place.

In GoogleApiAvailabilityLight.isGooglePlayServicesAvailable(Context, int), the
check runs unless the caller is Google Play services itself:

    if (!"com.google.android.gms".equals(context.getPackageName())
            && !apkIndependentContext.get()) {
        ... meta-data check, the two exceptions ...
    }

In the bytecode, the first condition is an if-nez that jumps past the whole
block. The tool turns it into a goto/16 with the same offset (both take two
code units), so the block is never entered. The tool then updates the SHA-1
signature and the Adler-32 checksum of the dex file.

The tool finds the branch by what the code does, not by the obfuscated
names. It refuses to write anything unless exactly one branch matches across
all the dex files. The block the branch skips must read
com.google.android.gms.version and must create
GooglePlayServicesMissingManifestValueException.

The output is an unsigned APK. android_app_import signs it with the same
default dev certificate as the webview module and aligns it
(vendor/aosp/webview/Android.bp). No APK is committed: the input is the
webview module of external/chromium-webview.
"""

import argparse
import hashlib
import re
import struct
import sys
import zipfile
import zlib

GMS_PACKAGE = "com.google.android.gms"
GMS_VERSION_KEY = "com.google.android.gms.version"
MISSING_MANIFEST_VALUE = (
    "Lcom/google/android/gms/common/GooglePlayServicesMissingManifestValueException;")
GET_PACKAGE_NAME = ("Landroid/content/Context;", "getPackageName", "Ljava/lang/String;", ())
STRING_EQUALS = ("Ljava/lang/String;", "equals", "Z", ("Ljava/lang/Object;",))

OP_CONST_4 = 0x12
OP_CONST_16 = 0x13
OP_CONST_STRING = 0x1a
OP_CONST_STRING_JUMBO = 0x1b
OP_MOVE_RESULT = 0x0a
OP_MOVE_RESULT_OBJECT = 0x0c
OP_NEW_INSTANCE = 0x22
OP_GOTO_16 = 0x29
OP_IF_NEZ = 0x39
OP_INVOKE_VIRTUAL = 0x6e

DEX_FILE = re.compile(r"classes\d*\.dex")
# v1 signature files: android_app_import signs the APK again.
SIGNATURE_FILE = re.compile(r"META-INF/([^/]+\.(SF|RSA|DSA|EC)|MANIFEST\.MF)", re.IGNORECASE)


class PatchError(Exception):
    pass


def _units(op):
    """Size in 16-bit code units of the instruction with this opcode."""
    if op == 0x18:
        return 5
    if op in (0xfa, 0xfb):
        return 4
    if (op in (0x03, 0x06, 0x09, 0x14, 0x17, 0x1b, 0x24, 0x25, 0x26, 0x2a, 0x2b, 0x2c,
               0xfc, 0xfd)
            or 0x6e <= op <= 0x72 or 0x74 <= op <= 0x78):
        return 3
    if (op in (0x02, 0x05, 0x08, 0x13, 0x15, 0x16, 0x19, 0x1a, 0x1c, 0x1f, 0x20, 0x22,
               0x23, 0x29, 0xfe, 0xff)
            or 0x2d <= op <= 0x3d or 0x44 <= op <= 0x6d or 0x90 <= op <= 0xaf
            or 0xd0 <= op <= 0xe2):
        return 2
    return 1


def _uleb128(data, pos):
    value = shift = 0
    while True:
        byte = data[pos]
        pos += 1
        value |= (byte & 0x7f) << shift
        shift += 7
        if not byte & 0x80:
            return value, pos


def dex_checksum(data):
    return zlib.adler32(bytes(data[12:])) & 0xffffffff


def fix_dex_header(data):
    """Updates the SHA-1 signature, then the Adler-32 checksum that covers it."""
    data[12:32] = hashlib.sha1(bytes(data[32:])).digest()
    struct.pack_into("<I", data, 8, dex_checksum(data))


class Dex:
    """The parts of a dex file the patch needs: strings, types, methods and code."""

    def __init__(self, data):
        if data[:4] != b"dex\n" or len(data) < 0x70:
            raise PatchError("not a dex file")
        stored, = struct.unpack_from("<I", data, 8)
        if stored != dex_checksum(data):
            raise PatchError("dex checksum mismatch: the input is damaged")
        self.data = data
        (ns, so, nt, to, np_, po, _nf, _fo, nm, mo, nc, co) = struct.unpack_from(
            "<12I", data, 0x38)
        self.strings = []
        for i in range(ns):
            off, = struct.unpack_from("<I", data, so + 4 * i)
            _, start = _uleb128(data, off)
            end = data.index(b"\0", start)
            self.strings.append(bytes(data[start:end]).decode("utf-8", "surrogateescape"))
        self.types = [self.strings[struct.unpack_from("<I", data, to + 4 * i)[0]]
                      for i in range(nt)]
        self.protos = []
        for i in range(np_):
            _shorty, ret, params_off = struct.unpack_from("<III", data, po + 12 * i)
            params = ()
            if params_off:
                n, = struct.unpack_from("<I", data, params_off)
                params = tuple(self.types[struct.unpack_from("<H", data, params_off + 4 + 2 * j)[0]]
                               for j in range(n))
            self.protos.append((self.types[ret], params))
        self.methods = []
        for i in range(nm):
            cls, proto, name = struct.unpack_from("<HHI", data, mo + 8 * i)
            ret, params = self.protos[proto]
            self.methods.append((self.types[cls], self.strings[name], ret, params))
        self.code = []  # (code_item offset, method index)
        for i in range(nc):
            class_data_off, = struct.unpack_from("<I", data, co + 32 * i + 24)
            if class_data_off:
                self._read_class_data(class_data_off)

    def _read_class_data(self, pos):
        data = self.data
        static_fields, pos = _uleb128(data, pos)
        instance_fields, pos = _uleb128(data, pos)
        direct, pos = _uleb128(data, pos)
        virtual, pos = _uleb128(data, pos)
        for _ in range(static_fields + instance_fields):
            _, pos = _uleb128(data, pos)
            _, pos = _uleb128(data, pos)
        index = 0
        for k in range(direct + virtual):
            if k == direct:
                index = 0
            delta, pos = _uleb128(data, pos)
            _, pos = _uleb128(data, pos)
            code_off, pos = _uleb128(data, pos)
            index += delta
            if code_off:
                self.code.append((code_off, index))

    def method_name(self, index):
        cls, name, ret, params = self.methods[index]
        return "%s->%s(%s)%s" % (cls, name, "".join(params), ret)

    def instructions(self, code_off):
        """(code unit, opcode, byte offset) of each instruction, payloads skipped."""
        data = self.data
        n, = struct.unpack_from("<I", data, code_off + 12)
        base = code_off + 16
        unit = 0
        while unit < n:
            word, = struct.unpack_from("<H", data, base + 2 * unit)
            op = word & 0xff
            if op == 0 and word != 0:
                size, = struct.unpack_from("<H", data, base + 2 * unit + 2)
                if word == 0x0100:
                    unit += 4 + 2 * size
                elif word == 0x0200:
                    unit += 2 + 4 * size
                elif word == 0x0300:
                    count, = struct.unpack_from("<I", data, base + 2 * unit + 4)
                    unit += 4 + (size * count + 1) // 2
                else:
                    raise PatchError("unknown payload %#06x" % word)
                continue
            yield unit, op, base + 2 * unit
            unit += _units(op)


def _string_at(dex, op, pos):
    if op == OP_CONST_STRING:
        return dex.strings[struct.unpack_from("<H", dex.data, pos + 2)[0]]
    if op == OP_CONST_STRING_JUMBO:
        return dex.strings[struct.unpack_from("<I", dex.data, pos + 2)[0]]
    return None


def _invoke(dex, pos):
    """(method, argument registers) of an invoke-virtual."""
    data = dex.data
    count = data[pos + 1] >> 4
    method, = struct.unpack_from("<H", data, pos + 2)
    regs, = struct.unpack_from("<H", data, pos + 4)
    args = [(regs >> (4 * i)) & 0xf for i in range(4)] + [data[pos + 1] & 0xf]
    cls, name, ret, params = dex.methods[method]
    return (cls, name, ret, params), args[:count]


def _manifest_check_branch(dex, insns, k):
    """The if-nez of `"com.google.android.gms".equals(context.getPackageName())`.

    insns[k] must be the const-string of "com.google.android.gms". Returns
    (byte offset of the if-nez, its code unit, its target) when the following
    code is that comparison and the if-nez skips the manifest check.
    """
    data = dex.data

    def at(j):
        return insns[j] if j < len(insns) else (None, None, None)

    unit, op, pos = insns[k]
    if _string_at(dex, op, pos) != GMS_PACKAGE:
        return None
    gms = data[pos + 1]
    _, op, pos = at(k + 1)
    if op != OP_INVOKE_VIRTUAL:
        return None
    method, args = _invoke(dex, pos)
    if method != GET_PACKAGE_NAME or len(args) != 1:
        return None
    _, op, pos = at(k + 2)
    if op != OP_MOVE_RESULT_OBJECT:
        return None
    package = data[pos + 1]
    _, op, pos = at(k + 3)
    if op != OP_INVOKE_VIRTUAL:
        return None
    method, args = _invoke(dex, pos)
    if method != STRING_EQUALS or sorted(args) != sorted([gms, package]):
        return None
    _, op, pos = at(k + 4)
    if op != OP_MOVE_RESULT:
        return None
    result = data[pos + 1]
    # Constants the compiler moved between the comparison and the branch.
    j = k + 5
    while at(j)[1] in (OP_CONST_4, OP_CONST_16):
        _, op, pos = at(j)
        dest = data[pos + 1] & 0xf if op == OP_CONST_4 else data[pos + 1]
        if dest == result or j > k + 7:
            return None
        j += 1
    branch_unit, op, pos = at(j)
    if op != OP_IF_NEZ or data[pos + 1] != result:
        return None
    offset, = struct.unpack_from("<h", data, pos + 2)
    target = branch_unit + offset
    if offset <= 2:
        return None
    reads_version = creates_missing = False
    for unit, op, ipos in insns[j + 1:]:
        if unit >= target:
            break
        if _string_at(dex, op, ipos) == GMS_VERSION_KEY:
            reads_version = True
        if op == OP_NEW_INSTANCE:
            t, = struct.unpack_from("<H", data, ipos + 2)
            creates_missing |= dex.types[t] == MISSING_MANIFEST_VALUE
    if not (reads_version and creates_missing):
        return None
    return pos, branch_unit, target


def find_manifest_checks(dex):
    """Every branch that skips the manifest check: (method, byte offset, unit, target)."""
    found = []
    for code_off, method in dex.code:
        insns = list(dex.instructions(code_off))
        for k, (_, op, _) in enumerate(insns):
            if op in (OP_CONST_STRING, OP_CONST_STRING_JUMBO):
                branch = _manifest_check_branch(dex, insns, k)
                if branch:
                    found.append((dex.method_name(method),) + branch)
    return found


def patch_dex(data):
    """Returns the patched dex file and the branches it changed."""
    data = bytearray(data)
    found = find_manifest_checks(Dex(data))
    for _, pos, _, _ in found:
        # if-nez vAA, +off (21t) -> goto/16 +off (20t): same size, same target.
        data[pos] = OP_GOTO_16
        data[pos + 1] = 0
    if found:
        fix_dex_header(data)
    return bytes(data), found


def patch_apk(src, dst, log=None):
    log = log or sys.stderr
    with zipfile.ZipFile(src) as apk:
        entries = apk.infolist()
        patched = {}
        changes = []
        for entry in entries:
            if DEX_FILE.fullmatch(entry.filename):
                data, found = patch_dex(apk.read(entry))
                if found:
                    patched[entry.filename] = data
                    changes += [(entry.filename,) + f for f in found]
        if len(changes) != 1:
            raise PatchError(
                "expected exactly one Google Play services manifest check, found %d%s" % (
                    len(changes),
                    "".join("\n  %s: %s at code unit %#x" % (c[0], c[1], c[3]) for c in changes)))
        with zipfile.ZipFile(dst, "w") as out:
            out.comment = apk.comment
            for entry in entries:
                if SIGNATURE_FILE.fullmatch(entry.filename):
                    continue
                info = zipfile.ZipInfo(entry.filename, date_time=entry.date_time)
                info.compress_type = entry.compress_type
                info.external_attr = entry.external_attr
                info.create_system = entry.create_system
                data = patched.get(entry.filename)
                out.writestr(info, data if data is not None else apk.read(entry))
    name, method, _, unit, target = changes[0]
    print("%s: %s: if-nez at code unit %#x -> goto/16 %#x (manifest check skipped)"
          % (name, method, unit, target), file=log)
    return changes


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("input", help="APK of the webview module")
    parser.add_argument("output", help="unsigned APK to write")
    args = parser.parse_args(argv)
    try:
        patch_apk(args.input, args.output)
    except PatchError as e:
        print("patch_webview: %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

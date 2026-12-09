#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
#
# Copyright (C) 2026 PixelExperience-Reborn
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""Draws "Drop", the boot animation of PixelExperience Reborn.

A drop falls into the middle of the screen. Circles run out from where it
lands, the first one stays as the ring of the PE letter P and the stem of the
letter runs down from it. While the system boots, circles in the colours of the
logo keep running out over the water. Once boot is complete the last circle
runs out, "Pixel Experience" settles like a reflection, "Reborn" comes in under
its right end and the screen fades to black.

The frames are masks for the dynamic colouring of the AOSP boot animation
(frameworks/base/cmds/bootanimation): the red, green, blue and alpha channels
of a frame weigh the four colours of the dynamic_colors line, and a pixel with
all four channels at 0.05 or more is drawn as white of their mean. The four
quarters of the ring are the four colours, so the animation is drawn in the
colours of the wallpaper once persist.bootanim.color1..4 are set, and in the PE
colours until then.

What keeps it smooth on the device:
- Every frame is cropped to what it shows (trim.txt), so it decodes fast.
- PNG rows are stored unfiltered: decoding a frame is only inflating it.
- A frame is the mean of several moments within its 1/60 s, so fast motion is
  blurred the way a camera sees it instead of jumping from frame to frame.
- The waiting part is periodic and the parts meet without a jump: the circle
  that is half way out when the loop starts is sent out by the intro, and the
  finale lets the circle that is half way out when it starts run out.

Usage: make_bootanimation.py --width 1440 --height 3200 bootanimation_1440.zip
"""

import argparse
import math
import struct
import zipfile
import zlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT = Path(__file__).resolve().parent / "Outfit[wght].ttf"

FPS = 60
SUBFRAMES = {"intro": 12, "loop": 6, "outro": 6}  # moments averaged into a frame
SHUTTER = 0.5      # part of the frame interval these moments cover
DESIGN_W = 1440    # sizes below are pixels of a 1440 x 3200 screen

# The PE logo: top left, top right, bottom right and bottom left quarter of the
# ring; the stem has the colour of the bottom left quarter.
PE_COLORS = ("#FB4132", "#398AFC", "#23B953", "#FDC80A")

INTRO_S, LOOP_S, OUTRO_S = 2.5, 1.0, 2.0
IMPACT = 0.62                  # the drop lands
SPLASHES = (0.02, 0.14)        # circles of the splash, after the impact
DRIP = (1.42, 0.78)            # the stem runs down: start and duration
RIPPLE_LIFE = 2.0 * LOOP_S     # a circle of the loop runs out in two periods
FIRST_RIPPLE = INTRO_S - LOOP_S  # half way out when the loop starts

WHITE_MIN = 13  # 13 / 255 >= 0.05: the white threshold of the shader


def clamp(v, lo=0.0, hi=1.0):
    return min(hi, max(lo, v))


def seg(t, a, b):
    return clamp((t - a) / (b - a))


def smooth(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def ease_out(x):
    return 1 - (1 - clamp(x)) ** 3


def ease_in_out(x):
    x = clamp(x)
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


class Geometry:
    def __init__(self, width, height):
        self.w, self.h = width, height
        s = self.s = width / DESIGN_W

        def y(v):
            return height / 2 + (v - 1600) * s

        self.cx = width / 2
        self.cy = y(1300)
        self.R = 200 * s                    # outer radius of the ring
        self.T = 104 * s                    # width of the ring and the stem
        self.rc = self.R - self.T / 2       # middle line of the ring
        self.scx = self.cx - self.R + self.T / 2   # middle line of the stem
        self.cap = self.cy + 332 * s        # centre of the round end of the stem
        self.drop_top = y(540)
        self.wm_base, self.wm_size = y(2000), 110 * s
        self.rb_base, self.rb_size = y(2104), 72 * s
        self.wave = 5 * s
        self.rise = 18 * s


class Text:
    """A line of text as a coverage layer placed on the screen."""

    def __init__(self, text, size, weight, x, y, anchor, right_ink=None):
        font = ImageFont.truetype(str(FONT), size)
        font.set_variation_by_axes([weight])
        left, top, right, bottom = font.getbbox(text, anchor=anchor)
        if right_ink is not None:      # move it so that its ink ends there
            x = right_ink - right
        self.right_ink = x + right
        pad = 3
        self.ox = math.floor(x + left) - pad
        self.oy = math.floor(y + top) - pad
        w = math.ceil(right - left) + 2 * pad + 2
        h = math.ceil(bottom - top) + 2 * pad + 2
        img = Image.new("L", (w, h), 0)
        ImageDraw.Draw(img).text((x - self.ox, y - self.oy), text, font=font,
                                 fill=255, anchor=anchor)
        self.cov = np.asarray(img, dtype=np.float32) / 255

    def box(self, margin):
        h, w = self.cov.shape
        return (self.ox - margin, self.oy - margin, self.ox + w + margin, self.oy + h + margin)

    def shifted(self, dx_rows, dy=0.0):
        """The layer moved right by dx_rows (one value per row) and down by
        dy, with sub-pixel precision."""
        h, w = self.cov.shape
        cov = self.cov
        if dy:
            i0 = math.floor(dy)
            f = dy - i0
            pad = abs(i0) + 1
            p = np.pad(cov, ((pad, pad), (0, 0)))
            src = np.arange(h) + pad - i0
            cov = p[src] * (1 - f) + p[src - 1] * f
        src = np.arange(w, dtype=np.float32)[None, :] - dx_rows[:, None]
        i0 = np.floor(src).astype(np.int64)
        f = (src - i0).astype(np.float32)
        padded = np.pad(cov, ((0, 0), (1, 2)))
        rows = np.arange(h)[:, None]
        a = padded[rows, np.clip(i0 + 1, 0, w + 2)]
        b = padded[rows, np.clip(i0 + 2, 0, w + 2)]
        return a * (1 - f) + b * f


class Canvas:
    """Masks of one moment over a box of the screen."""

    def __init__(self, box, g):
        x0, y0, x1, y1 = box
        self.x0, self.y0 = x0, y0
        ys, xs = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        self.X, self.Y = xs + 0.5, ys + 0.5
        self.D = np.hypot(self.X - g.cx, self.Y - g.cy)
        wl = np.clip(0.5 - (self.X - g.cx), 0, 1)
        wt = np.clip(0.5 - (self.Y - g.cy), 0, 1)
        self.quarters = np.stack([wl * wt, (1 - wl) * wt,
                                  (1 - wl) * (1 - wt), wl * (1 - wt)])
        self.col = np.zeros((4,) + self.X.shape, np.float32)
        self.acol = np.zeros(self.X.shape, np.float32)
        self.white = np.zeros(self.X.shape, np.float32)

    def colour(self, weights, cov):
        self.col = weights + self.col * (1 - cov)
        self.acol = cov + self.acol * (1 - cov)

    def light(self, cov):
        self.white = cov + self.white * (1 - cov)

    def band(self, rc, width, alpha):
        """A circle in the four colours of the ring, of middle radius rc."""
        cov = np.clip(0.5 - (np.abs(self.D - rc) - width / 2), 0, 1) * alpha
        self.colour(self.quarters * cov, cov)

    def stem(self, g, length, bulb):
        """The stem from the middle of the ring down by length, with a round
        drop of radius bulb at its end while it runs down."""
        r = g.T / 2
        py = np.clip(self.Y, g.cy, g.cy + length)
        d = np.hypot(self.X - g.scx, self.Y - py) - r
        if bulb > r:
            db = np.hypot(self.X - g.scx, self.Y - (g.cy + length)) - bulb
            k = 0.3 * g.T
            h = np.clip(0.5 + 0.5 * (db - d) / k, 0, 1)
            d = db * (1 - h) + d * h - k * h * (1 - h)
        cov = np.clip(0.5 - d, 0, 1)
        weights = np.zeros_like(self.col)
        weights[3] = cov
        self.colour(weights, cov)

    def drop(self, x, y, r1, r2, h, alpha):
        """A white drop: round bottom of radius r1 at (x, y), a tail of
        length h narrowing to r2 above it."""
        px = np.abs(self.X - x)
        py = y - self.Y
        b = (r1 - r2) / h
        a = math.sqrt(1 - b * b)
        k = -b * px + a * py
        d = np.where(k < 0, np.hypot(px, py) - r1,
                     np.where(k > a * h, np.hypot(px, py - h) - r2,
                              a * px + b * py - r1))
        self.light(np.clip(0.5 - d, 0, 1) * alpha)

    def text(self, layer, dx_rows, alpha, white, dy=0.0):
        cov = layer.shifted(dx_rows, dy) * alpha
        h, w = cov.shape
        ys, xs = layer.oy - self.y0, layer.ox - self.x0
        if white:
            sl = self.white[ys:ys + h, xs:xs + w]
            sl[...] = cov + sl * (1 - cov)
        else:
            weights = np.zeros((4, h, w), np.float32)
            weights[3] = cov
            sl = (slice(None), slice(ys, ys + h), slice(xs, xs + w))
            self.col[sl] = weights + self.col[sl] * (1 - cov)
            self.acol[ys:ys + h, xs:xs + w] = cov + self.acol[ys:ys + h, xs:xs + w] * (1 - cov)


def ring_box(g, r):
    return (g.cx - r, g.cy - r, g.cx + r, g.cy + r)


def letter_box(g, extra=0.0):
    return (g.cx - g.R - 2, g.cy - g.R - 2, g.cx + g.R + 2, g.cap + g.T / 2 + extra + 2)


def ripple(g, u):
    """Middle radius, width and opacity of a circle u of the way out."""
    if not 0 < u < 1:
        return 0, 0, 0
    r = g.R + 16 * g.s + 200 * g.s * (1 - (1 - u) ** 1.8)
    w = 9 * g.s * (1 - 0.6 * u)
    a = 0.8 * smooth(u / 0.12) * (1 - u) ** 1.5
    return r, w, a


class Scene:
    def __init__(self, g):
        self.g = g
        self.wordmark = Text("Pixel Experience", g.wm_size, 500, g.cx, g.wm_base, "ms")
        self.reborn = Text("Reborn", g.rb_size, 400, 0, g.rb_base, "rs",
                           right_ink=self.wordmark.right_ink)

    def ops(self, part, t):
        """What is drawn at t seconds into a part: (box, draw) pairs, from
        the bottom up."""
        g, ops = self.g, []
        ripples = []
        if part == "intro":
            for d in SPLASHES:
                u = (t - IMPACT - d) / 0.9
                if 0 < u < 1:
                    r = 10 * g.s + 380 * g.s * (1 - (1 - u) ** 2.2)
                    ripples.append((r, (7 * (1 - u) + 1.5) * g.s,
                                    0.6 * smooth(u / 0.04) * (1 - u) ** 2))
            ripples.append(ripple(g, (t - FIRST_RIPPLE) / RIPPLE_LIFE))
        elif part == "loop":
            first = math.floor(t / LOOP_S) * LOOP_S
            for b in (first, first - LOOP_S):
                ripples.append(ripple(g, (t - b) / RIPPLE_LIFE))
        else:
            ripples.append(ripple(g, (t + LOOP_S) / RIPPLE_LIFE))
        for r, w, a in ripples:
            if a > 0 and r > 0:
                ops.append((ring_box(g, r + w + 2), lambda c, r=r, w=w, a=a: c.band(r, w, a)))

        if part == "intro":
            u = seg(t, DRIP[0], DRIP[0] + DRIP[1])
            if u > 0:
                length = (g.cap - g.cy) * ease_in_out(u)
                # The drop at its end swells only once it is out of the ring.
                out = smooth((length - 150 * g.s) / (80 * g.s))
                bulb = g.T / 2 * (1 + 0.28 * out * math.sin(math.pi * u) ** 2)
                ops.append((letter_box(g, bulb), lambda c, l=length, b=bulb: c.stem(g, l, b)))
            tau = t - IMPACT
            if tau > 0:
                outer = g.R * (1 - math.exp(-6.5 * tau) * math.cos(9 * tau))
                width = g.T * (1 - math.exp(-7 * tau) * (1 + 7 * tau))
                if width > 0.01:
                    ops.append((ring_box(g, outer + 2),
                                lambda c, rc=outer - width / 2, w=width: c.band(rc, w, 1)))
            if t < IMPACT + 0.1:
                q = clamp(t / IMPACT)
                y = g.drop_top + (g.cy - g.drop_top) * q * q
                k = 1 - ease_out(seg(t, IMPACT, IMPACT + 0.08))
                alpha = smooth(t / 0.18)
                if k > 0 and alpha > 0:
                    r1, r2, h = 21 * g.s * k, 4 * g.s * k, (18 + 70 * q) * g.s * k + 1e-3
                    box = (g.cx - r1 - 2, y - h - r2 - 2, g.cx + r1 + 2, y + r1 + 2)
                    ops.append((box, lambda c, y=y, r1=r1, r2=r2, h=h, a=alpha:
                                c.drop(g.cx, y, r1, r2, h, a)))
        else:
            ops.append((letter_box(g), lambda c: c.stem(g, g.cap - g.cy, 0)))
            ops.append((ring_box(g, g.R + 2), lambda c: c.band(g.rc, g.T, 1)))

        if part == "outro":
            a = ease_out(seg(t, 0.1, 0.7))
            if a > 0:
                # It comes up out of the water: a ripple runs through it and
                # dies out before it is bright.
                amp = g.wave * (1 - smooth(seg(t, 0.1, 0.6)))
                rise = g.rise * (1 - ease_out(seg(t, 0.1, 0.8)))
                layer = self.wordmark
                rows = np.arange(layer.cov.shape[0], dtype=np.float32)
                dx = amp * np.sin(2 * math.pi * rows / (70 * g.s) + 2 * math.pi * 1.2 * t)
                ops.append((layer.box(math.ceil(max(g.wave, g.rise)) + 2),
                            lambda c, l=layer, dx=dx, a=a, dy=rise: c.text(l, dx, a, True, dy)))
            a = ease_out(seg(t, 0.45, 0.95))
            if a > 0:
                layer = self.reborn
                dx = 28 * g.s * (1 - ease_out(seg(t, 0.45, 1.0)))
                rows = np.full(layer.cov.shape[0], dx, np.float32)
                ops.append((layer.box(math.ceil(28 * g.s) + 2),
                            lambda c, l=layer, dx=rows, a=a: c.text(l, dx, a, False)))
        return ops

    def fade(self, part, t):
        return 1 - smooth(seg(t, 1.65, OUTRO_S)) if part == "outro" else 1.0

    def frame(self, part, index):
        """One frame as RGBA masks, cropped: (array, x, y) or None if black."""
        g = self.g
        t0 = index / FPS
        n = SUBFRAMES[part]
        times = [t0 + ((j + 0.5) / n - 0.5) * SHUTTER / FPS for j in range(n)]
        moments = [self.ops(part, t) for t in times]
        boxes = [box for ops in moments for box, _ in ops]
        if not boxes:
            return None
        x0 = max(0, math.floor(min(b[0] for b in boxes)))
        y0 = max(0, math.floor(min(b[1] for b in boxes)))
        x1 = min(g.w, math.ceil(max(b[2] for b in boxes)))
        y1 = min(g.h, math.ceil(max(b[3] for b in boxes)))
        col = acol = white = 0
        for t, ops in zip(times, moments):
            c = Canvas((x0, y0, x1, y1), g)
            for _, draw in ops:
                draw(c)
            k = self.fade(part, t)
            col = col + c.col * k
            acol = acol + c.acol * k
            white = white + c.white * k
        col, acol, white = col / n, acol / n, white / n

        # A pixel is either colour or white: mixed, the shader would draw it
        # grey. White below the threshold of the shader would be drawn as the
        # sum of the four colours, so it is rounded to nothing or to the
        # faintest white.
        out = np.round(np.clip(col, 0, 1) * 255).astype(np.int32)
        w8 = np.round(np.clip(white, 0, 1) * 255).astype(np.int32)
        w8 = np.where(w8 < WHITE_MIN // 2, 0, np.maximum(w8, WHITE_MIN))
        is_white = (white > acol) & (w8 > 0)
        out = np.where(is_white[None], w8[None], out)
        # Colour never reaches the white threshold in all four channels.
        mixed = (~is_white) & np.all(out >= WHITE_MIN, axis=0)
        if mixed.any():
            low = np.argmin(out, axis=0)
            for ch in range(4):
                out[ch][mixed & (low == ch)] = 0
        rgba = np.moveaxis(out, 0, -1).astype(np.uint8)

        ys, xs = np.nonzero(rgba.any(axis=2))
        if len(ys) == 0:
            return None
        rgba = rgba[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        return rgba, x0 + int(xs.min()), y0 + int(ys.min())


def png(rgba):
    """An RGBA PNG with every row unfiltered."""
    h, w, _ = rgba.shape
    raw = np.zeros((h, w * 4 + 1), np.uint8)
    raw[:, 1:] = rgba.reshape(h, w * 4)

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw.tobytes(), 9))
            + chunk(b"IEND", b""))


def stored(zf, name, data):
    info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_STORED
    info.external_attr = 0o644 << 16
    zf.writestr(info, data)


def build(width, height, out):
    scene = Scene(Geometry(width, height))
    parts = (("intro", "part0", INTRO_S, "c 1 0"),
             ("loop", "part1", LOOP_S, "c 0 0"),
             ("outro", "part2", OUTRO_S, "c 1 0"))
    desc = [f"{width} {height} {FPS}",
            "dynamic_colors part0 " + " ".join(PE_COLORS) + " 0 0"]
    desc += [f"{kind} {folder} #000000" for _, folder, _, kind in parts]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as zf:
        stored(zf, "desc.txt", ("\n".join(desc) + "\n").encode())
        for part, folder, seconds, _ in parts:
            trims = []
            for i in range(round(seconds * FPS)):
                frame = scene.frame(part, i)
                if frame is None:
                    rgba, x, y = np.zeros((1, 1, 4), np.uint8), 0, 0
                else:
                    rgba, x, y = frame
                stored(zf, f"{folder}/{i:05d}.png", png(rgba))
                trims.append(f"{rgba.shape[1]}x{rgba.shape[0]}+{x}+{y}")
            stored(zf, f"{folder}/trim.txt", ("\n".join(trims) + "\n").encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--width", type=int, default=1440)
    parser.add_argument("--height", type=int, default=3200)
    parser.add_argument("out")
    args = parser.parse_args()
    build(args.width, args.height, args.out)


if __name__ == "__main__":
    main()

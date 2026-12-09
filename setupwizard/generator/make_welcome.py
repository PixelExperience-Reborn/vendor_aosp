#!/usr/bin/env python3
# SPDX-FileCopyrightText: PixelExperience-Reborn
# SPDX-License-Identifier: Apache-2.0
"""The animated background of the welcome screen of the setup wizard ("Pixels").

The Google setup wizard plays raw/welcome_bg_material_you of the partner
customization package (PixelExperienceSetupWizard) full screen behind the
welcome text, cropped to the centre and looped for ever. It reads the resource
by name, so the dark theme takes raw-night and the light theme raw.

The logo is the "P" of the boot animation "Drop": a ring in the four PE colours
(top left, top right, bottom right, bottom left) with the stem running down the
left side in the colour of the bottom left quarter. It springs up out of a dim
field of dots, and every 2.5 s a wave in the colours of the logo runs out from
it over the field while the logo beats once.

The root composition is an intro that plays once followed by a precomposition
of the periodic part, time-remapped as a saw tooth, so the intro comes back
only after about half an hour. No masks, mattes, images or expressions.

Usage: make_welcome.py [RES_DIR]  (default: ../res next to this script)
"""

import json
import math
import sys
from pathlib import Path

FR = 60
W, H = 720, 1600            # a 20:9 screen; the setup wizard crops to the centre
CX, CY = 360.0, 300.0       # centre of the ring, above the welcome text
R = 78.0                    # outer radius of the ring
T = R * 104 / 200           # width of the ring and of the stem (as in "Drop")
RC = R - T / 2              # middle line of the ring
SCX = CX - RC               # middle line of the stem
CAP = CY + R * 332 / 200    # centre of the round end of the stem
TOTAL_S = 30 * 60           # the intro comes back after about half an hour

PE = ("#FB4132", "#398AFC", "#23B953", "#FDC80A")  # TL, TR, BR, BL
# Lottie ellipses start at 12 o'clock and run clockwise: TR, BR, BL, TL.
QUARTER_FROM_TOP = (1, 2, 3, 0)

# neutral: colour of the dim dots; dots: their opacity; lit: peak of the wave.
THEMES = {
    "dark": {"neutral": "#FFFFFF", "dots": 0.17, "lit": 0.95},
    "light": {"neutral": "#1B1B1F", "dots": 0.13, "lit": 1.0},
}
# Resource directory of each theme in the partner package.
OUTPUTS = {"light": "raw", "dark": "raw-night"}
RESOURCE = "welcome_bg_material_you.json"


def rgb(hexc, a=1.0):
    h = hexc.lstrip("#")
    return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)] + [a]


def clamp(v, lo=0.0, hi=1.0):
    return min(hi, max(lo, v))


def ease_in_out(x):
    x = clamp(x)
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def r3(v):
    if isinstance(v, (list, tuple)):
        return [r3(x) for x in v]
    return round(v, 3)


# ---------------------------------------------------------------- properties

def static(v):
    return {"a": 0, "k": r3(v)}


def keys(frames, values):
    """Linear keyframes. values are numbers or lists; frames ascending."""
    out = []
    n = len(frames)
    for i, (t, v) in enumerate(zip(frames, values)):
        v = v if isinstance(v, (list, tuple)) else [v]
        k = {"t": round(t, 3), "s": r3(v)}
        if i < n - 1:
            d = len(v)
            k["o"] = {"x": [0.0] * d, "y": [0.0] * d}
            k["i"] = {"x": [1.0] * d, "y": [1.0] * d}
        out.append(k)
    return {"a": 1, "k": out}


def sampled(f, t0, t1, step=2):
    """Keyframes of f(frame) sampled every step frames over [t0, t1]."""
    frames = []
    t = t0
    while t < t1:
        frames.append(t)
        t += step
    frames.append(t1)
    return keys(frames, [f(t) for t in frames])


def eased(points):
    """Keyframes with an ease-in-out between each pair: [(frame, value)]."""
    out = []
    for i, (t, v) in enumerate(points):
        v = v if isinstance(v, (list, tuple)) else [v]
        k = {"t": round(t, 3), "s": r3(v)}
        if i < len(points) - 1:
            d = len(v)
            k["o"] = {"x": [0.42] * d, "y": [0.0] * d}
            k["i"] = {"x": [0.58] * d, "y": [1.0] * d}
        out.append(k)
    return {"a": 1, "k": out}


def prop(v):
    if isinstance(v, dict):
        return v
    return static(list(v) if isinstance(v, tuple) else v)


def transform(p=(0, 0), a=(0, 0), s=(100, 100), r=0, o=100):
    return {"ty": "tr", "p": prop(p), "a": prop(a), "s": prop(s),
            "r": prop(r), "o": prop(o), "sk": static(0), "sa": static(0)}


def layer_ks(p=(0, 0, 0), a=(0, 0, 0), s=(100, 100, 100), o=100):
    return {"o": prop(o), "r": static(0), "p": prop(p), "a": prop(a), "s": prop(s)}


# -------------------------------------------------------------------- shapes

def ellipse(c, size):
    return {"ty": "el", "d": 1, "p": static(list(c)), "s": static([size, size])}


def stroke(color, width, cap=1):
    return {"ty": "st", "c": static(rgb(color)), "o": static(100), "w": static(width),
            "lc": cap, "lj": 2, "ml": 4, "bm": 0}


def fill(color, opacity=100):
    return {"ty": "fl", "c": static(rgb(color)), "o": prop(opacity), "r": 1, "bm": 0}


def trim(s, e):
    return {"ty": "tm", "s": prop(s), "e": prop(e), "o": prop(0), "m": 1}


def path(vertices):
    """An open path; vertices: [(v, in_tangent, out_tangent)], tangents relative."""
    return {"ty": "sh", "ks": {"a": 0, "k": {"c": False, "v": [r3(v) for v, _, _ in vertices],
                                             "i": [r3(i) for _, i, _ in vertices],
                                             "o": [r3(o) for _, _, o in vertices]}}}


def group(items, name="g", tr=None):
    return {"ty": "gr", "nm": name, "it": items + [tr or transform()]}


def shape_layer(name, shapes, ip, op, ks=None):
    return {"ddd": 0, "ind": 1, "ty": 4, "nm": name, "sr": 1, "ks": ks or layer_ks(),
            "ao": 0, "shapes": shapes, "ip": ip, "op": op, "st": 0, "bm": 0}


def precomp_layer(name, ref, ip, op, tm):
    return {"ddd": 0, "ind": 1, "ty": 0, "nm": name, "refId": ref, "sr": 1,
            "ks": layer_ks(), "ao": 0, "w": W, "h": H, "ip": ip, "op": op, "st": 0, "bm": 0,
            "tm": tm}


def number(layers):
    for i, lay in enumerate(layers, 1):
        lay["ind"] = i
    return layers


# ---------------------------------------------------------------- the logo

def ring_quarters():
    """The four quarters of the ring, each in its colour."""
    return [group([ellipse((CX, CY), 2 * RC), trim(25 * q, 25 * (q + 1)),
                   stroke(PE[QUARTER_FROM_TOP[q]], T)], name="quarter %d" % q)
            for q in range(4)]


def stem_shape(end_frac):
    """The stem as a line from inside the ring down to CAP, round ends.

    It starts T/2 below the centre, so its round top lies in the bottom left
    quarter of the ring, which has the same colour."""
    line = path([((SCX, CY + T / 2), (0, 0), (0, 0)), ((SCX, CAP), (0, 0), (0, 0))])
    return group([line, trim(0, end_frac), stroke(PE[3], T, cap=2)], name="stem")


# --------------------------------------------------------------- composition

def tm_saw(intro_f, loop_f, total_f):
    """Time remap of the periodic part: 0 .. loop at every period."""
    k = []
    t = intro_f
    while t < total_f:
        k.append({"t": t, "s": [0], "o": {"x": [0], "y": [0]}, "i": {"x": [1], "y": [1]}})
        end = min(t + loop_f - 1, total_f)
        k.append({"t": end, "s": [round((end - t) / FR, 4)], "h": 1,
                  "o": {"x": [0], "y": [0]}, "i": {"x": [1], "y": [1]}})
        t += loop_f
    k[-1].pop("h", None)
    k[-1].pop("o", None)
    k[-1].pop("i", None)
    return {"a": 1, "k": k}


def total_frames(intro_s, loop_s):
    periods = max(1, round((TOTAL_S - intro_s) / loop_s))
    return round(intro_s * FR) + periods * round(loop_s * FR)


def composition(name, intro_layers, loop_layers, intro_s, loop_s):
    """The intro layers above the periodic part."""
    intro_f, loop_f = round(intro_s * FR), round(loop_s * FR)
    total_f = total_frames(intro_s, loop_s)
    loop_asset = {"id": "loop", "nm": "loop", "layers": number(loop_layers)}
    layers = list(intro_layers)
    layers.append(precomp_layer("loop", "loop", intro_f, total_f,
                                tm=tm_saw(intro_f, loop_f, total_f)))
    return {"v": "5.7.4", "fr": FR, "ip": 0, "op": total_f, "w": W, "h": H, "nm": name,
            "ddd": 0, "assets": [loop_asset], "layers": number(layers), "markers": []}


def pixels(theme):
    th = THEMES[theme]
    period = 2.5
    loop_s = 4 * period
    pf, lf = round(period * FR), round(loop_s * FR)
    intro_s = period
    intro_f = round(intro_s * FR)
    S, DOT = 34.0, 3.3                  # grid step and radius of a dot
    D0, D1, BAND = R + 20, 360.0, 22.0  # the field is a ring of bands round the logo
    bands = int(math.ceil((D1 - D0) / BAND))

    dots = {}  # (band, quarter) -> [(x, y)]
    n = int(D1 // S) + 1
    for gy in range(-n, n + 1):
        for gx in range(-n, n + 1):
            x, y = CX + gx * S, CY + gy * S
            d = math.hypot(x - CX, y - CY)
            if not D0 <= d < D1 or y > 650 or y < 30:
                continue
            b = int((d - D0) // BAND)
            q = (0 if x < CX else 1) if y < CY else (3 if x < CX else 2)
            if abs(x - CX) < 1e-6:
                q = 1 if y < CY else 2
            dots.setdefault((b, q), []).append((x, y))

    def dot_shapes(pts):
        return [ellipse(p, 2 * DOT) for p in pts]

    def fade(b):                       # weaker away from the logo
        return (1 - b / bands) ** 0.9

    # Wave timing: band b lights at phase b * step; a pulse rises then falls.
    step, rise, fall = 0.065, 0.22, 0.85

    def lit_opacity(b):
        peak = 100 * th["lit"] * fade(b) ** 0.8
        pts = [(0, 0)]
        for k in range(4):
            t0 = (k * period + b * step) * FR
            pts += [(t0, 0), (t0 + rise * FR, peak), (t0 + (rise + fall) * FR, 0)]
        pts.append((lf, 0))
        out = []
        for t, v in pts:
            if out and abs(out[-1][0] - t) < 1e-6:
                out[-1] = (t, v)
            else:
                out.append((t, v))
        return eased(out)

    # The dim field, assembled band by band from the ring outwards: one layer,
    # a group per band.
    field_intro, field_loop = [], []
    for b in range(bands):
        pts = [p for q in range(4) for p in dots.get((b, q), [])]
        if not pts:
            continue
        a = 100 * th["dots"] * (0.35 + 0.65 * fade(b))
        t0 = (0.25 + 0.05 * b) * FR
        o = eased([(0, 0), (t0, 0), (t0 + 0.5 * FR, a), (intro_f, a)])
        field_intro.append(group(dot_shapes(pts) + [fill(th["neutral"], o)], name="band %d" % b))
        field_loop.append(group(dot_shapes(pts) + [fill(th["neutral"], a)], name="band %d" % b))
    base_intro = [shape_layer("field", field_intro, 0, intro_f)]
    base_loop = [shape_layer("field", field_loop, 0, lf)]

    # The wave: one layer per band, a group per colour.
    lit = []
    for b in range(bands):
        groups = [group(dot_shapes(dots[(b, q)]) + [fill(PE[q])], name="q%d" % q)
                  for q in range(4) if dots.get((b, q))]
        if groups:
            lit.append(shape_layer("wave %d" % b, groups, 0, lf, ks=layer_ks(o=lit_opacity(b))))

    # The logo springs up out of the field, then beats with every wave.
    s0, s1 = round(0.55 * FR), round(1.55 * FR)

    def spring(t):
        tau = (t - s0) / FR
        return 100 * (1 - math.exp(-6 * tau) * math.cos(10 * tau)) if tau > 0 else 0
    intro_scale = sampled(lambda t: [max(0.01, spring(t))] * 2 if t < s1 else [100, 100],
                          s0, s1, 2)
    beat = []
    for k in range(4):
        t0 = k * pf
        beat += [(t0, [100, 100]), (t0 + 0.12 * FR, [103, 103]), (t0 + 0.5 * FR, [100, 100])]
    beat.append((lf, [100, 100]))
    d0, d1 = round(1.3 * FR), round(2.1 * FR)
    stem_end = sampled(lambda t: 100 * ease_in_out((t - d0) / (d1 - d0)), d0, d1, 2)

    def logo(scale, stem):
        ring = group(ring_quarters(), name="ring",
                     tr=transform(p=(CX, CY), a=(CX, CY), s=scale))
        return [group([stem_shape(stem)], name="stem g",
                      tr=transform(p=(CX, CY), a=(CX, CY), s=scale)), ring]

    intro_logo = shape_layer("logo", logo(intro_scale, stem_end), s0, intro_f)
    loop_logo = shape_layer("logo", logo(eased(beat), 100), 0, lf)
    return composition("pixels", [intro_logo] + base_intro,
                       [loop_logo] + lit + base_loop, intro_s, loop_s)


def render(theme):
    return json.dumps(pixels(theme), separators=(",", ":"))


def main():
    res = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "res"
    for theme, folder in OUTPUTS.items():
        out = res / folder
        out.mkdir(parents=True, exist_ok=True)
        (out / RESOURCE).write_text(render(theme))


if __name__ == "__main__":
    main()

# Drop: the boot animation of PixelExperience Reborn

A drop falls on black water. Rings spread from where it lands, and the first
one stops to become the bowl of the "P"; the stem of the letter runs down from
it. While the system boots, rings in the four colours of the logo keep moving
out over the water. Once boot is complete, the current ring finishes and the
words "Pixel Experience" appear under the letter, with "Reborn" under their
right edge. Then the screen fades to black.

The two archives in `bootanimation/` are drawn by `make_bootanimation.py`:

| Archive | Screen | Used when |
|---|---|---|
| `bootanimation_1440.zip` | 1440 × 3200 | `TARGET_BOOT_ANIMATION_RES := 1440` |
| `bootanimation_1080.zip` | 1080 × 2400 | `TARGET_BOOT_ANIMATION_RES := 1080` or unset |

`config/bootanimation.mk` installs the archive as
`product/media/bootanimation.zip`.

## Regenerating

You need Python 3, NumPy and Pillow (with FreeType). Run from this directory:

```bash
python3 make_bootanimation.py --width 1440 --height 3200 ../bootanimation_1440.zip
```

```bash
python3 make_bootanimation.py --width 1080 --height 2400 ../bootanimation_1080.zip
```

Each archive takes about two minutes. With the same NumPy, Pillow and FreeType
versions, the output is the same byte for byte. Then check both archives:

```bash
python3 -m unittest tests/a17_bootanimation_test.py
```

Run that last command from the root of `vendor/aosp`.

## How it stays smooth

The AOSP player (`frameworks/base/cmds/bootanimation`) decodes and draws every
frame within 1/60 s. The archives are built for that:

- **Trimmed frames.** Every frame is cropped to what it draws and placed with
  `trim.txt`, so the player decodes and uploads only that area.
- **Fast decoding.** PNG rows are unfiltered and every zip entry is stored,
  as the player requires. There is nothing to undo while decoding.
- **Motion blur.** Each frame is the mean of several moments within half a
  frame, so fast motion is blurred instead of stepped.
- **Seamless joins.** The loop is exactly periodic, and the parts join without
  a jump: the intro already has the ring that the loop starts with, and the
  outro continues the last ring of the loop.

The loop's frames stay in memory as textures: about 145 MiB at 1440 and
81 MiB at 1080.

## Colours

The frames are masks for the player's dynamic colouring (`dynamic_colors` in
`desc.txt`). Each quarter of the rings is drawn in its own channel, and the
four channels are coloured with the four colours of the logo: `#FB4132`,
`#398AFC`, `#23B953` and `#FDC80A`. White pixels have all four channels equal
and above the shader's threshold, so the shader draws them white.

If `persist.bootanim.color1` to `persist.bootanim.color4` are set, the player
uses those colours from the second frame on. Nothing sets these properties
yet, so the logo colours are shown.

## Font

The words are set in Outfit (`Outfit[wght].ttf`), by The Outfit Project
Authors, under the SIL Open Font License 1.1 (`OFL.txt`). It comes from
`google/fonts` (`ofl/outfit`). The font is used only to draw the frames and is
not installed on the device.

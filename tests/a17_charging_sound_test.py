"""The charging sounds play as loud as each other.

The framework plays both on the system stream (Notifier,
playChargingStartedFeedback), so the loudness of the file decides how loud
the sound is. The wired one is the AOSP ChargingStarted.ogg with 17 dB of
gain: as shipped by AOSP it is 17 dB quieter than WirelessChargingStarted.ogg
(-36.5 LUFS, peak -22.4 dBFS) and was barely audible.
"""
from pathlib import Path
import re
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "audio/ui"
FFMPEG = shutil.which("ffmpeg")


def loudness(path):
    """Integrated loudness (LUFS) and true peak (dBFS) of an audio file."""
    out = subprocess.run(
        [FFMPEG, "-hide_banner", "-nostdin", "-i", str(path),
         "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True, text=True, check=True).stderr
    summary = out[out.rindex("Summary:"):]
    integrated = float(re.search(r"I:\s+(-?[\d.]+) LUFS", summary).group(1))
    peak = float(re.search(r"Peak:\s+(-?[\d.]+) dBFS", summary).group(1))
    return integrated, peak


class ChargingSoundTest(unittest.TestCase):
    def test_both_sounds_are_installed(self):
        audio = (ROOT / "config/audio.mk").read_text()
        for name in ("ChargingStarted.ogg", "WirelessChargingStarted.ogg"):
            self.assertIn(f"vendor/aosp/audio/ui/{name}:$(TARGET_COPY_OUT_PRODUCT)"
                          f"/media/audio/ui/{name}", audio)

    @unittest.skipUnless(FFMPEG, "ffmpeg is not installed")
    def test_wired_is_as_loud_as_wireless(self):
        wired, wired_peak = loudness(UI / "ChargingStarted.ogg")
        wireless, _ = loudness(UI / "WirelessChargingStarted.ogg")
        self.assertLessEqual(abs(wired - wireless), 1.0)
        # Gain without clipping.
        self.assertLess(wired_peak, -1.0)


if __name__ == "__main__":
    unittest.main()

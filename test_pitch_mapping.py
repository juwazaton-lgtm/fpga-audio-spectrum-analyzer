"""W1-T03：独立映射测试和真实 FFT 链路测试。"""

import math
import unittest
from unittest.mock import patch

import numpy as np

from fft_interpolation import Estimate
from pitch_mapping import analyze_frame, map_pitch


class MappingTests(unittest.TestCase):
    def test_standard_notes_and_octave_boundary(self):
        for hz, midi, note, octave in [
            (440, 69, "A4", 4),
            (261.6255653005986, 60, "C4", 4),
            (277.1826309768721, 61, "C#4", 4),
            (493.8833012561241, 71, "B4", 4),
            (523.2511306011972, 72, "C5", 5),
            (8.175798915643707, 0, "C-1", -1),
            (12543.853951415975, 127, "G9", 9),
        ]:
            with self.subTest(note=note):
                pitch = map_pitch(hz)
                self.assertEqual((pitch.midi, pitch.note, pitch.octave), (midi, note, octave))
                self.assertAlmostEqual(pitch.reference_hz, hz)
                self.assertAlmostEqual(pitch.cents, 0)

    def test_signed_cents(self):
        for cents in (-25, 25):
            pitch = map_pitch(440 * 2 ** (cents / 1200))
            self.assertEqual(pitch.note, "A4")
            self.assertAlmostEqual(pitch.cents, cents)

    def test_midpoint_rounds_up(self):
        midpoint = 440 * 2 ** (-1 / 24)  # G#4 和 A4 的几何平均值
        self.assertEqual(map_pitch(midpoint * 0.999999).midi, 68)
        self.assertEqual(map_pitch(midpoint).midi, 69)
        self.assertAlmostEqual(map_pitch(midpoint).cents, -50)

    def test_invalid_frequency(self):
        for hz in (None, "440", True, 0, -440, math.nan, math.inf, -math.inf,
                   1e-320, 1, 20000, 1e308):
            with self.subTest(hz=hz):
                self.assertIsNone(map_pitch(hz))


class ChainTests(unittest.TestCase):
    def test_seven_tones(self):
        time = np.arange(1024) / 48000
        for hz, note, midi in [
            (220, "A3", 57), (261.6255653005986, "C4", 60),
            (329.6275569128699, "E4", 64), (435, "A4", 69),
            (440, "A4", 69), (445, "A4", 69), (880, "A5", 81),
        ]:
            with self.subTest(hz=hz):
                status, freq, pitch = analyze_frame(np.sin(2 * np.pi * hz * time))
                self.assertEqual(status, "ok")
                self.assertEqual((pitch.note, pitch.midi), (note, midi))
                self.assertAlmostEqual(pitch.cents, 1200 * math.log2(freq / pitch.reference_hz))
                if hz == 440:
                    self.assertLessEqual(abs(pitch.cents), 5)
                elif hz in (435, 445):
                    self.assertGreater(pitch.cents * (hz - 440), 0)

    def test_silence_and_invalid_frame(self):
        self.assertEqual(analyze_frame(np.zeros(1024)), ("silence", None, None))
        self.assertEqual(analyze_frame(np.full(1024, np.nan)), ("invalid_frame", None, None))

    def test_failed_estimate_never_produces_note(self):
        for result, status in [
            (Estimate("flat_peak", 421.875), "flat_peak"),
            (Estimate("boundary", 46.875), "boundary"),
            (Estimate("ok", 421.875, math.nan), "invalid_frequency"),
        ]:
            with patch("fft_interpolation.estimate_frequency", return_value=result):
                self.assertEqual(analyze_frame(np.zeros(1024)), (status, None, None))


if __name__ == "__main__":
    unittest.main()

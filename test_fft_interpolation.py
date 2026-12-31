"""W1-T02 回归测试。运行 python -m unittest -v。"""

import unittest
from unittest.mock import patch

import numpy as np

from fft_interpolation import FS, N, estimate_frequency, interpolate_peak


class FrequencyTests(unittest.TestCase):
    def setUp(self):
        self.t = np.arange(1024) / 48000

    def test_six_tones(self):
        self.assertEqual((FS, N), (48000, 1024))
        for freq in (220, 440, 445, 880, 1000, 1500):
            with self.subTest(freq=freq):
                result = estimate_frequency(np.sin(2 * np.pi * freq * self.t))
                self.assertEqual(result.status, "ok")
                self.assertEqual(result.raw_hz, round(freq / 46.875) * 46.875)
                self.assertLessEqual(abs(result.estimated_hz - freq), 1.0)

    def test_dc_bias(self):
        tone = np.sin(2 * np.pi * 440 * self.t)
        clean = estimate_frequency(tone)
        biased = estimate_frequency(tone + 10)
        self.assertEqual(biased.status, "ok")
        self.assertEqual(biased.raw_hz, 421.875)
        self.assertAlmostEqual(biased.estimated_hz, clean.estimated_hz, places=9)

    def test_ignore_dc_bin(self):
        spectrum = np.zeros(513)
        spectrum[0] = 10
        spectrum[8:11] = [0.5, 1, 0.5]
        with patch("fft_interpolation.amplitude_spectrum", return_value=(None, spectrum)):
            result = estimate_frequency(self.t)
        self.assertEqual(result.estimated_hz, 421.875)

    def assert_rejected(self, result, status):
        self.assertEqual(result.status, status)
        self.assertIsNone(result.estimated_hz)

    def test_silence_and_constant(self):
        for value in (0, 3.5):
            result = estimate_frequency(np.full(N, value))
            self.assert_rejected(result, "silence")
            self.assertIsNone(result.raw_hz)

    def test_boundaries(self):
        for k in (0, 1, 511, 512):
            with self.subTest(k=k):
                self.assert_rejected(interpolate_peak(np.ones(513), k), "boundary")
        self.assert_rejected(estimate_frequency((-1.0) ** np.arange(N)), "boundary")

    def test_zero_log_input(self):
        with np.errstate(all="raise"):
            self.assert_rejected(interpolate_peak([0, 0, 1, 0.5, 0], 2),
                                 "invalid_amplitude")

    def test_zero_and_near_zero_denominator(self):
        for center in (1, 1 + 1e-14):
            self.assert_rejected(interpolate_peak([0, 1, center, 1, 0], 2), "flat_peak")

    def test_invalid_input(self):
        for frame in (np.zeros(N - 1), np.full(N, np.nan)):
            self.assert_rejected(estimate_frequency(frame), "invalid_frame")
        self.assert_rejected(interpolate_peak([0, 2, 1, 0.25, 0], 2), "not_peak")


if __name__ == "__main__":
    unittest.main()

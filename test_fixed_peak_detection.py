"""W1-T13：整数功率、峰值决策和历史向量交叉验证。"""

import csv
import unittest

import numpy as np

from fixed_peak_detection import (
    Peak, ROOT, detect_peak, float_reference, load_fft440, power_spectrum, tone_spectra,
)


class FixedPeakTests(unittest.TestCase):
    def test_zero_and_dc_only(self):
        x = np.zeros((1024, 2), dtype=np.int32)
        self.assertEqual(detect_peak(power_spectrum(x)), Peak("zero_power"))
        x[0] = (-2**23, 0)
        x[513] = (-2**23, -2**23)
        p = power_spectrum(x)
        self.assertEqual(len(p), 513)
        self.assertEqual(p[0], 2**46)
        self.assertEqual(detect_peak(p, 0), Peak("zero_power"))
        self.assertIsNone(float_reference(x)[1])

    def test_full_scale_squares(self):
        lo, hi = -2**23, 2**23 - 1
        x = np.zeros((1024, 2), dtype=np.int32)
        x[1:4] = [(hi, hi), (lo, lo), (hi, lo)]
        p = power_spectrum(x)
        self.assertEqual(p.dtype.kind, "u")
        self.assertEqual(list(p[1:4]), [2*hi*hi, 2**47, hi*hi + lo*lo])
        self.assertEqual(detect_peak(p), Peak("ok", 2, 93.75, 2**47, 2*hi*hi, hi*hi + lo*lo))

    def test_dc_dominant_and_ties(self):
        x = np.zeros((1024, 2), dtype=int)
        x[0] = (100, 100)
        x[10], x[12], x[512] = (3, -4), (0, 5), (-5, 0)
        self.assertEqual(detect_peak(power_spectrum(x)), Peak("ok", 10, 468.75, 25, 0, 0))
        self.assertEqual(float_reference(x)[1], 10)

    def test_boundaries_and_neighbors(self):
        for k in (1, 2, 510, 511, 512):
            p = list(range(513))
            p[k] = 1000
            expected = "boundary" if k in (1, 511, 512) else "ok"
            self.assertEqual(detect_peak(p), Peak(expected, k, k * 46.875, 1000,
                                                   k - 1, k + 1 if k < 512 else None))

    def test_minimum_inclusive(self):
        p = [0] * 513
        p[8] = 1
        self.assertEqual(detect_peak(p).index, 8)
        p[8] = 20
        for threshold in (19, 20):
            self.assertEqual(detect_peak(p, threshold).power, 20)
        self.assertEqual(detect_peak(p, 21), Peak("below_threshold"))
        p[8] = 2**48 - 1
        self.assertEqual(detect_peak(p, p[8]).power, p[8])

    def test_invalid_fft(self):
        for bad in ([], np.zeros((513, 2), int), np.zeros((2, 1024), int),
                    np.zeros(1024, complex), np.zeros((1024, 2), bool),
                    np.full((1024, 2), np.nan), np.ones((1024, 2), float)):
            with self.assertRaises(ValueError):
                power_spectrum(bad)
        for code in (-2**23 - 1, 2**23):
            x = np.zeros((1024, 2), dtype=int)
            x[-1, 1] = code  # 即使是舍弃的负频率也必须验证。
            with self.assertRaises(ValueError):
                power_spectrum(x)

    def test_invalid_power_and_threshold(self):
        for bad in ([-1] * 513, [2**48] * 513, [0] * 512, [0] * 514,
                    [0.0] * 513, [True] * 513, np.zeros((513, 1), int)):
            with self.assertRaises(ValueError):
                detect_peak(bad)
        for threshold in (-1, 2**48, 1.5, True, None, np.inf):
            with self.assertRaises(ValueError):
                detect_peak([0] * 513, threshold)

    def test_random_integer_reference(self):
        rng = np.random.default_rng(102413)
        for _ in range(16):
            x = rng.integers(-2**23, 2**23, (1024, 2), dtype=np.int32)
            p = power_spectrum(x)
            expected = [int(r)**2 + int(i)**2 for r, i in x[:513]]
            np.testing.assert_array_equal(p, expected)
            self.assertEqual(detect_peak(p).index, float_reference(x)[1])

    def test_tones_and_csv(self):
        with (ROOT / "fixed_peak_results.csv").open(encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual([r["input_hz"] for r in rows], ["440", "1500"])
        for (hz, x), row in zip(tone_spectra(), rows, strict=True):
            k = {440: 9, 1500: 32}[hz]
            peak = detect_peak(power_spectrum(x))
            self.assertEqual(peak.index, k)
            self.assertEqual(float_reference(x)[1], k)
            self.assertEqual((row["status"], row["passed"]), ("ok", "True"))
            self.assertEqual((int(row["index"]), int(row["float_index"])), (k, k))
            self.assertEqual(float(row["raw_hz"]), k * 48000 / 1024)
            for key, i in (("left", k - 1), ("power", k), ("right", k + 1)):
                r, im = x[i]
                self.assertEqual(int(row[key]), int(r)**2 + int(im)**2)

    def test_mem_readback(self):
        lines = (ROOT / "test_vectors" / "power440.mem").read_text("ascii").splitlines()
        self.assertEqual(len(lines), 513)
        for line, (r, i) in zip(lines, load_fft440()[:513], strict=True):
            self.assertRegex(line, r"^[0-9A-F]{12}$")
            self.assertEqual(int(line, 16), int(r)**2 + int(i)**2)


if __name__ == "__main__":
    unittest.main()

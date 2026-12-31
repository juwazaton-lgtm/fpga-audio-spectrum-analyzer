"""独立用 Python 整数整除核对移位、补码向量和单次加窗。"""

import csv
import math
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

import numpy as np

from fixed_dc_removal import (
    ACC_BITS, DIFF_BITS, FS, N, ROOT, check_width, frames, generate, remove_dc,
)
from fixed_window import apply_window, hann_q15
from pcm_model import decode_word, read_mem

LO, HI = -(1 << 23), (1 << 23) - 1


class DCRemovalTests(unittest.TestCase):
    def test_constants_and_full_scale(self):
        self.assertEqual((FS, N, ACC_BITS, DIFF_BITS), (48000, 1024, 34, 25))
        for code in (0, 123456, -123456, HI, LO):
            total, mean, out = remove_dc(np.full(N, code, dtype=np.int32))
            self.assertEqual((total, mean), (code * 1024, code))
            self.assertFalse(out.any())

    def test_width_guards(self):
        for bits in (34, 25, 24):
            limit = 1 << (bits - 1)
            check_width(np.array([-limit, limit - 1]), bits)
            for bad in (-limit - 1, limit):
                with self.assertRaises(OverflowError):
                    check_width(np.array([0, bad, 0]), bits)

    def test_negative_rounding(self):
        x = np.zeros(N, dtype=int)
        x[:2] = [-4, 3]
        total, mean, out = remove_dc(x)
        self.assertEqual((total, mean), (-1, -1))
        np.testing.assert_array_equal(out[:3], [-2, 2, 0])

    def test_asymmetric_peaks(self):
        for base, spike in [(LO, HI), (HI, LO)]:
            x = np.full(N, base, dtype=np.int32)
            x[-1] = spike
            total, mean, out = remove_dc(x)
            self.assertEqual(total, base * 1023 + spike)
            self.assertEqual(mean, total // 1024)
            self.assertGreater(abs(spike - mean), 2**23)
            np.testing.assert_array_equal(out, [(int(v) - mean) // 2 for v in x])
            self.assertTrue(np.all((LO <= out) & (out <= HI)))

    def test_invalid_frames(self):
        for bad in ([], [1] * 1023, [0] * 1025, np.zeros((2, 512), dtype=int),
                    [HI + 1] * N, [LO - 1] * N, [0.5] * N, [True] * N,
                    [np.nan] * N, [np.inf] * N, ["0"] * N):
            with self.assertRaises(ValueError):
                remove_dc(bad)

    def test_vectors_and_single_window(self):
        folder = ROOT / "test_vectors"
        x = decode_word(read_mem(folder / "dc_biased440.mem"), 24)
        y = decode_word(read_mem(folder / "dc_removed440.mem"), 24)
        expected = [round((0.25 + 0.6 * math.sin(2 * math.pi * 440 * i / 48000))
                          * 2**23) for i in range(1024)]
        np.testing.assert_array_equal(x, expected)
        mean = sum(expected) // 1024
        np.testing.assert_array_equal(y, [(v - mean) // 2 for v in expected])
        _, windowed = apply_window(y, hann_q15())
        rom = (folder / "hann_q15.mem").read_text("ascii").splitlines()
        reference = [int(v) * int(c, 16) // 32768 for v, c in zip(y, rom)]
        np.testing.assert_array_equal(windowed, reference)
        self.assertGreater(max(map(abs, reference)), 0)

    def test_regeneration_and_error_budget(self):
        with TemporaryDirectory() as tmp:
            dest = Path(tmp)
            generate(dest)
            for filename in ("dc_biased440.mem", "dc_removed440.mem"):
                path = Path("test_vectors") / filename
                np.testing.assert_array_equal(read_mem(dest / path), read_mem(ROOT / path))
            with (dest / "fixed_dc_results.csv").open(encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
        with (ROOT / "fixed_dc_results.csv").open(encoding="utf-8") as f:
            saved = list(csv.DictReader(f))
        cases = dict(frames())
        self.assertEqual(len(rows), 8)
        self.assertEqual(len(saved), 8)
        self.assertEqual(set(cases), {r["case"] for r in rows})
        for row in rows + saved:
            x = list(map(int, cases[row["case"]]))
            total = sum(x)
            y = [(v - total // 1024) // 2 for v in x]
            errors = [(a - (v - total / 1024) / 2) / 2**23 for a, v in zip(y, x)]
            peak = max(map(abs, errors))
            rmse = math.sqrt(sum(e * e for e in errors) / 1024)
            self.assertLessEqual(peak, 2**-23)
            self.assertEqual(float(row["max_abs_error_fs"]), peak)
            self.assertAlmostEqual(float(row["rmse_fs"]), rmse, delta=1e-18)
            self.assertEqual(row["passed"], "True")
            _, windowed = apply_window(y, hann_q15())
            self.assertEqual(int(row["window_peak_code"]), max(abs(windowed)))


if __name__ == "__main__":
    unittest.main()

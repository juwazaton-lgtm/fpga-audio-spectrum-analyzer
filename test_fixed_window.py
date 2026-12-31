"""独立计算 Hann 系数和整数期望值，逐字核对 W1-T08 产物。"""

import csv
import math
import unittest

import numpy as np

from fixed_window import PRODUCT_BITS, ROOT, apply_window, hann_q15
from pcm_model import read_mem


class FixedWindowTests(unittest.TestCase):
    def test_hann_and_rom(self):
        q = hann_q15()
        self.assertEqual(q.dtype, np.int16)
        self.assertEqual(len(q), 1024)
        self.assertEqual((q[0], q[-1]), (0, 0))
        self.assertEqual((q.min(), q.max()), (0, 32767))
        np.testing.assert_array_equal(q, q[::-1])
        expected = [min(32767, round(32768 * math.sin(math.pi * i / 1023)**2))
                    for i in range(1024)]
        np.testing.assert_array_equal(q, expected)
        rom = ROOT / "test_vectors" / "hann_q15.mem"
        self.assertEqual(rom.read_text("ascii").splitlines(), [f"{v:04X}" for v in expected])

    def test_full_scale_products(self):
        self.assertEqual(PRODUCT_BITS, 40)
        for x in (-8388608, 8388607):
            w = hann_q15()
            product, result = apply_window(np.full(1024, x, dtype=np.int32), w)
            exact = [x * int(c) for c in w]
            self.assertGreater(max(map(abs, exact)), 2**31)
            self.assertTrue(all(-2**39 <= p < 2**39 for p in exact))
            np.testing.assert_array_equal(product, exact)
            np.testing.assert_array_equal(result, [p // 32768 for p in exact])

    def test_negative_shift(self):
        _, result = apply_window([-1, -3, 3, -2], [1, 16384, 16384, 16384])
        np.testing.assert_array_equal(result, [-1, -2, 1, -1])

    def test_zero(self):
        product, result = apply_window(np.zeros(1024, dtype=int), hann_q15())
        self.assertFalse(product.any() or result.any())

    def test_invalid_operands(self):
        for x, w in [(8388608, 1), (-8388609, 1), (1, -1), (1, 32768)]:
            with self.assertRaises(ValueError):
                apply_window([x], [w])
        with self.assertRaises(ValueError):
            apply_window([0, 1], [1])

    def test_vectors_and_metrics(self):
        directory = ROOT / "test_vectors"
        with (ROOT / "fixed_window_results.csv").open(encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual([int(row["input_bits"]) for row in rows], [18, 20, 24])
        for row in rows:
            bits = row["input_bits"]
            with self.subTest(bits=bits):
                self.assertEqual((row["sample_rate_hz"], row["samples"]), ("48000", "1024"))
                words = read_mem(directory / f"pcm440_{bits}bit.mem")
                output = read_mem(directory / f"windowed440_{bits}bit.mem")
                errors = []
                for i, word in enumerate(words):
                    # 直接对传输字做符号扩展，独立于模型中的解码和左移。
                    x = int(word) - (1 << 24) if word >= 1 << 23 else int(word)
                    w = math.sin(math.pi * i / 1023)**2
                    y = x * min(32767, round(w * 32768)) // 32768
                    self.assertEqual(output[i], y & 0xFFFFFF, f"sample {i}")
                    errors.append((y - x * w) / 2**23)
                peak = max(map(abs, errors))
                rmse = math.sqrt(sum(e * e for e in errors) / 1024)
                self.assertLessEqual(peak, 4e-5)
                self.assertAlmostEqual(float(row["max_abs_error_fs"]), peak, delta=1e-14)
                self.assertAlmostEqual(float(row["rmse_fs"]), rmse, delta=1e-14)
                self.assertEqual(row["passed"], "True")


if __name__ == "__main__":
    unittest.main()

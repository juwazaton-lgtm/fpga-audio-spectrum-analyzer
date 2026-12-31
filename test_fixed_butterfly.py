"""W1-T11：核对 ROM 补码、整数数据通路和两种参考误差。"""

import csv
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from fixed_butterfly import ROOT, butterfly, checked, generate, q15, twiddles

LO, HI = -(1 << 23), (1 << 23) - 1


class ButterflyTests(unittest.TestCase):
    def test_rounding_and_angles(self):
        self.assertEqual([q15(v / 32768) for v in (-2.5, -1.5, -0.5, 0.5, 1.5, 2.5)],
                         [-2, -2, 0, 0, 2, 2])
        self.assertEqual([q15(v) for v in (-2, -1, 1, 2)], [-32768, -32768, 32767, 32767])
        table = twiddles()
        self.assertEqual(table[0], (32767, 0))
        self.assertEqual(table[128], (23170, -23170))
        self.assertEqual(table[256], (0, -32768))
        self.assertEqual(table[384], (-23170, -23170))
        self.assertEqual(table[511], (-32767, -201))

    def test_rom_readback(self):
        expected = np.exp(-2j * np.pi * np.arange(512) / 1024)
        pairs = []
        for part, values in (("real", expected.real), ("imag", expected.imag)):
            path = ROOT / "test_vectors" / f"twiddle_{part}_q15.mem"
            lines = path.read_text("ascii").splitlines()
            self.assertEqual(len(lines), 512)
            for line in lines:
                self.assertRegex(line, r"^[0-9A-F]{4}$")
            codes = [int.from_bytes(bytes.fromhex(s), "big", signed=True) for s in lines]
            np.testing.assert_array_equal(codes, np.clip(np.rint(values * 32768), -32768, 32767))
            pairs.append(codes)
        self.assertEqual(list(zip(*pairs)), twiddles())

    def test_zero_and_negative_shift(self):
        z = (0, 0)
        self.assertEqual(butterfly(z, z, (23170, -23170)), (z, z))
        self.assertEqual(butterfly(z, (-1, 1), (32767, 0)), ((-1, 0), (1, 0)))
        # 两项分别移位会得到不同结果，必须先做复乘加减。
        self.assertEqual(butterfly(z, (1, 1), (23170, -23170)), ((1, 0), (-1, 0)))

    def test_full_scale_and_wide_results(self):
        for x in (LO, HI):
            self.assertEqual(butterfly((x, x), (x, x), (0, -32768)), ((2*x, 0), (0, 2*x)))
        # 人工构造的合法 Q1.15 分量组合，不是单位旋转因子。
        # 两项相加达到 +2^39，右移得到 +2^24，分别需要 41 位和 26 位。
        a = np.array([HI, LO], dtype=np.int32)
        b = np.array([LO, LO], dtype=np.int32)
        w = np.array([-32768, -32768], dtype=np.int16)
        self.assertEqual(butterfly(a, b, w), ((HI, LO + 2**24), (HI, LO - 2**24)))

    def test_overflow_guards(self):
        for bits in (40, 41, 26, 27):
            bound = 1 << (bits - 1)
            for valid in (-bound, bound - 1):
                self.assertEqual(checked(valid, bits), valid)
            for invalid in (-bound - 1, bound):
                with self.assertRaises(OverflowError):
                    checked(invalid, bits)

    def test_invalid_inputs(self):
        for i, limit in enumerate((2**23, 2**23, 2**15)):
            for bad in (None, (0,), (1, 2, 3), (0, True), (0.0, 1), (np.nan, 0),
                        (0, np.inf), ("1", 0), (limit, 0), (0, -limit - 1)):
                operands = [(0, 0)] * 3
                operands[i] = bad
                with self.subTest(i=i, bad=bad), self.assertRaises(ValueError):
                    butterfly(*operands)

    def test_all_cases_and_csv(self):
        with TemporaryDirectory() as temp:
            rows = generate(Path(temp))
        with (ROOT / "fixed_butterfly_results.csv").open(encoding="utf-8") as f:
            saved = list(csv.DictReader(f))
        self.assertEqual(len(rows), 1028)
        self.assertEqual(len(saved), len(rows))
        self.assertEqual([r["k"] for r in rows if r["case"] == "random"], list(range(512)))
        labels = ("plus_r", "plus_i", "minus_r", "minus_i")
        for row, record in zip(rows, saved):
            for key in ("case", "k", "ar", "ai", "br", "bi", "wr", "wi", *labels):
                self.assertEqual(str(row[key]), record[key])
            a = complex(row["ar"], row["ai"])
            b = complex(row["br"], row["bi"])
            # 二进制分母为 2^15，全部中间整数均在双精度的精确表示范围内。
            rom = complex(row["wr"], row["wi"]) / 32768
            ideal = np.exp(-2j * np.pi * row["k"] / 1024)
            for key, w in (("rom", rom), ("ideal", ideal)):
                p, m = a + b*w, a - b*w
                errors = []
                for label, ref in zip(labels, (p.real, p.imag, m.real, m.imag)):
                    error = abs(row[label] - ref)
                    errors.append(error)
                    self.assertAlmostEqual(float(record[f"{key}_{label}_err_lsb"]),
                                           error, delta=1e-8)
                peak = max(errors)
                if key == "rom":
                    self.assertLess(peak, 1)
                else:
                    self.assertLessEqual(peak, 513)
                self.assertAlmostEqual(float(record[f"{key}_max_lsb"]), peak, delta=1e-8)
                self.assertAlmostEqual(float(record[f"{key}_max_fs"]), peak / 2**23, delta=2e-15)
            self.assertTrue(row["passed"])
            self.assertEqual(record["passed"], "True")


if __name__ == "__main__":
    unittest.main()

"""W1-T07：边界码、补码往返和落盘向量验证。"""

import csv
import tempfile
import unittest
from pathlib import Path

import numpy as np

from pcm_model import decode_word, dequantize, encode_word, generate, quantize, read_mem
from pitch_mapping import analyze_frame


class PCMTests(unittest.TestCase):
    def test_known_words(self):
        # 手算边界码，独立检查符号位与补零位置。
        for bits, positive, minus_one in [
            (18, 0x7FFFC0, 0xFFFFC0),
            (20, 0x7FFFF0, 0xFFFFF0),
            (24, 0x7FFFFF, 0xFFFFFF),
        ]:
            with self.subTest(bits=bits):
                s = 2 ** (bits - 1)
                codes = [0, s - 1, -s, -1, 1]
                words = [0, positive, 0x800000, minus_one, 2 ** (24 - bits)]
                np.testing.assert_array_equal(encode_word(codes, bits), words)
                np.testing.assert_array_equal(decode_word(words, bits), codes)
                np.testing.assert_array_equal(dequantize(codes, bits),
                                              [0, 1 - 1/s, -1, -1/s, 1/s])

    def test_rounding_and_saturation(self):
        for bits in (18, 20, 24):
            s = 2 ** (bits - 1)
            x = np.array([-2.5, -1.5, -0.5, 0.5, 1.5, 2.5]) / s
            np.testing.assert_array_equal(quantize(x, bits), [-2, -2, 0, 0, 2, 2])
            x = [-1e300, -1, -1/s, 0, 1 - 1/s, 1, 1e300]
            np.testing.assert_array_equal(quantize(x, bits),
                                          [-s, -s, -1, 0, s - 1, s - 1, s - 1])

    def test_round_trip(self):
        rng = np.random.default_rng(440)
        for bits in (18, 20, 24):
            s = 2 ** (bits - 1)
            codes = rng.integers(-s, s, size=8192)
            words = encode_word(codes, bits)
            np.testing.assert_array_equal(words, (codes * 2 ** (24 - bits)) % 2**24)
            np.testing.assert_array_equal(decode_word(words, bits), codes)
            np.testing.assert_array_equal(quantize(dequantize(codes, bits), bits), codes)

    def test_bad_inputs(self):
        for value in (np.inf, -np.inf, np.nan, 1j):
            with self.assertRaises(ValueError):
                quantize(value, 18)
        with self.assertRaises(ValueError):
            quantize(0, 16)
        for bits in (18, 20, 24):
            s = 2 ** (bits - 1)
            for bad in (-s-1, s, 0.25):
                with self.assertRaises(ValueError):
                    encode_word(bad, bits)
            for bad in (-1, 0x1000000):
                with self.assertRaises(ValueError):
                    decode_word(bad, bits)
        for bits in (18, 20):
            for i in range(24 - bits):
                with self.assertRaises(ValueError):
                    decode_word(1 << i, bits)
        self.assertEqual(decode_word(1, 24), 1)

    def test_export_and_pitch(self):
        # 在临时目录重新生成，测试不覆盖仓库中的实验产物。
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            generate(folder)
            with (folder / "pcm_quantization_results.csv").open(encoding="utf-8") as file:
                rows = list(csv.DictReader(file))
            self.assertEqual([int(row["bits"]) for row in rows], [18, 20, 24])
            x = 0.8 * np.sin(2 * np.pi * 440 * (np.arange(1024) / 48000))
            for row in rows:
                bits = int(row["bits"])
                with self.subTest(bits=bits):
                    path = folder / "test_vectors" / f"pcm440_{bits}bit.mem"
                    self.assertRegex(path.read_bytes(), rb"\A(?:[0-9A-F]{6}\n){1024}\Z")
                    words = read_mem(path)
                    self.assertTrue(np.all(words % 2 ** (24 - bits) == 0))
                    # 不调用模型解码器，按 24 位补码直接还原并独立核对。
                    signed = np.where(words < 0x800000, words, words - 0x1000000)
                    decoded = signed / 2**23
                    err = decoded - x
                    self.assertLessEqual(np.max(np.abs(err)), 2.0 ** -bits)
                    self.assertAlmostEqual(float(row["max_abs_error_fs"]), max(abs(err)), 15)
                    self.assertAlmostEqual(float(row["rmse_fs"]), np.sqrt(np.mean(err**2)), 15)
                    status, freq, pitch = analyze_frame(decoded)
                    self.assertEqual((status, pitch.note), ("ok", "A4"))
                    self.assertLessEqual(abs(pitch.cents), 5)
                    self.assertAlmostEqual(float(row["estimated_hz"]), freq)
                    self.assertAlmostEqual(float(row["cents"]), pitch.cents)
                    self.assertEqual((row["note"], row["passed"]), ("A4", "True"))


if __name__ == "__main__":
    unittest.main()

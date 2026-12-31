"""W1-T12：全频谱、逐级地址与定点结果验证。"""

import csv
import unittest
from unittest.mock import patch

import numpy as np

from fixed_butterfly import butterfly, twiddles
from fixed_fft import FS, N, ROOT, cases, fixed_fft, load_rom
from pcm_model import decode_word, read_mem


class FixedFFTTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = dict(cases())
        cls.outputs = {}
        cls.traces = {}
        for name, x in cls.inputs.items():
            trace = []
            cls.outputs[name] = fixed_fft(x, trace=trace)
            cls.traces[name] = trace

    def test_spectra_and_report(self):
        self.assertEqual((FS, N), (48000, 1024))
        with (ROOT / "fixed_fft_results.csv").open(encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual([r["case"] for r in rows], list(self.inputs))
        for row in rows:
            name = row["case"]
            with self.subTest(case=name):
                y = self.outputs[name]
                self.assertEqual(y.shape, (1024, 2))
                self.assertEqual(y.dtype.kind, "i")
                ref = np.fft.fft(self.inputs[name]) / 2048
                err = np.abs(y[:, 0] + 1j * y[:, 1] - ref)
                peak = err.max()
                self.assertLessEqual(peak, 2048)
                rmse = np.linalg.norm(err) / 32
                for key, value in (("max_error_lsb", peak), ("rmse_lsb", rmse),
                                   ("max_error_fs", peak / 2**23), ("rmse_fs", rmse / 2**23)):
                    self.assertAlmostEqual(float(row[key]), value, delta=1e-8)
                if np.any(ref):
                    self.assertAlmostEqual(float(row["relative_max"]), peak / abs(ref).max(),
                                           delta=1e-10)
                else:
                    self.assertEqual(row["relative_max"], "")
                self.assertEqual(row["passed"], "True")
                for s in self.traces[name]:
                    for key in ("raw_max", "max_code", "overflow"):
                        self.assertEqual(row[f"s{s['stage']}_{key}"], str(s[key]))

    def test_dc_impulses_and_nyquist(self):
        for case in ("zero", "impulse_1lsb"):
            self.assertFalse(self.outputs[case].any())
        pulse = self.outputs["impulse_full"]
        self.assertTrue(np.all(pulse[:, 0] == 4095))
        self.assertFalse(pulse[:, 1].any())
        for case, sign in (("dc_neg", -1), ("dc_pos", 1)):
            y = self.outputs[case]
            self.assertEqual(np.sign(y[0, 0]), sign)
            self.assertEqual(np.argmax(abs(y[:, 0])), 0)
        self.assertEqual(np.argmax(abs(self.outputs["alternating"][:, 0])), 512)

    def test_tone_peaks(self):
        for name, index in (("sine1500", 32), ("frontend440", 9)):
            y = self.outputs[name]
            power = np.sum(y**2, axis=1)
            self.assertEqual(np.argmax(power[1:512]) + 1, index)
            self.assertEqual(np.argmax(power[513:]) + 513, 1024 - index)
        self.assertLess(self.outputs["sine1500"][32, 1], 0)

    def test_window_once_and_output_words(self):
        folder = ROOT / "test_vectors"
        dc = decode_word(read_mem(folder / "dc_removed440.mem"), 24)
        q = [int(s, 16) for s in (folder / "hann_q15.mem").read_text("ascii").splitlines()]
        np.testing.assert_array_equal(self.inputs["frontend440"], dc * q // 32768)
        for i, part in enumerate(("real", "imag")):
            words = read_mem(folder / f"fft440_{part}.mem")
            np.testing.assert_array_equal(decode_word(words, 24), self.outputs["frontend440"][:, i])

    def test_rom_schedule_and_stage_count(self):
        table = twiddles()
        self.assertEqual(load_rom(), table)
        addresses = {w: i for i, w in enumerate(table)}
        seen = []

        def observe(a, b, w):
            seen.append(addresses[w])
            return butterfly(a, b, w)

        with patch("fixed_fft.butterfly", observe):
            fixed_fft(self.inputs["random"])
        self.assertEqual(len(seen), 5120)
        for s in range(10):
            expected = list(range(0, 512, 512 >> s)) * (512 >> s)
            self.assertEqual(seen[s * 512:(s + 1) * 512], expected)

    def test_stage_bounds(self):
        for trace in self.traces.values():
            self.assertEqual(len(trace), 10)
            bound = 2**22
            for i, s in enumerate(trace, 1):
                self.assertEqual((s["stage"], s["butterflies"]), (i, 512))
                bound += bound * np.sqrt(2) / 65536 + np.sqrt(2)
                self.assertLessEqual(s["max_code"], bound)
                self.assertLess(s["raw_max"], 2**26)
                self.assertFalse(s["overflow"])

    def test_overflow_is_not_clipped(self):
        for bad in (2**24, -2**24 - 1):
            trace = []
            with patch("fixed_fft.butterfly", return_value=((0, bad), (0, 0))):
                with self.assertRaises(OverflowError):
                    fixed_fft(self.inputs["zero"], trace=trace)
            self.assertTrue(trace[0]["overflow"])
            self.assertEqual(len(trace), 1)

    def test_invalid_inputs(self):
        for bad in (None, [], [1] * 512, [0] * 1025, np.zeros((32, 32), dtype=int),
                    [2**23] * N, [-2**23 - 1] * N, [True] * N, [0j] * N,
                    [0.5] * N, [np.nan] * N, [np.inf] * N, ["1"] * N):
            with self.assertRaises(ValueError):
                fixed_fft(bad)


if __name__ == "__main__":
    unittest.main()

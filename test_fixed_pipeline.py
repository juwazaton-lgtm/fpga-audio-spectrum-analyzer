"""W1-T16：单帧接口、连续调用、逐字回读及历史同源数据回归。"""

import csv
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from fixed_pipeline import ROOT, analyze_frame, cases, generate, summary

VECTORS = ROOT / "test_vectors"
E2E = VECTORS / "e2e"


def csv_rows(name):
    with (ROOT / name).open(encoding="utf-8", newline="") as f:
        return {row["case"]: row for row in csv.DictReader(f)}


class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = dict(cases())
        cls.frames = {name: analyze_frame(x, trace=True) for name, x in cls.inputs.items()}

    def test_tones(self):
        expected = {
            "sine220": (5, 219271, 57, "A3", -575),
            "sine440": (9, 440635, 69, "A4", 249),
            "biased440": (9, 440624, 69, "A4", 245),
            "sine880": (19, 879303, 81, "A5", -137),
            "sine1500": (32, 1500000, 90, "F#6", 2325),
        }
        for name, values in expected.items():
            with self.subTest(name=name):
                r = self.frames[name]
                self.assertTrue(r.valid)
                self.assertEqual(r.status, "ok")
                self.assertEqual((r.peak_index, r.frequency_mhz, r.midi, r.note, r.centi_cent),
                                 values)
                self.assertEqual(r.octave, r.midi // 12 - 1)

    def test_silence_and_dc(self):
        for name in ("silence", "dc"):
            r = self.frames[name]
            self.assertFalse(r.valid)
            self.assertEqual(r.status, "zero_power")
            self.assertFalse(r.spectrum.any() or r.power.any())
            self.assertEqual(r.trace.pitch.status, "invalid_upstream")
            self.assertEqual((r.peak_index, r.frequency_mhz, r.midi, r.note, r.centi_cent),
                             (None,) * 5)

    def test_invalid_inputs(self):
        for bad in (None, [], [0] * 1023, [0] * 1025, np.zeros((32, 32), int),
                    [0] * 1023 + [True], [0.5] * 1024, [0j] * 1024, ["0"] * 1024,
                    [np.nan] * 1024, [np.inf] * 1024, [2**23] * 1024, [-2**23 - 1] * 1024):
            r = analyze_frame(bad, trace=True)
            self.assertFalse(r.valid)
            self.assertEqual(r.status, "invalid_input")
            self.assertIsNone(r.trace)
            self.assertIsNone(r.spectrum)
            self.assertIsNone(r.midi)

    def test_rejection_and_boundary(self):
        r = analyze_frame(self.inputs["sine440"], min_power=2**48 - 1)
        self.assertEqual(r.status, "below_threshold")
        self.assertIsNone(r.frequency_mhz)
        nyquist = np.tile([2**23 - 1, -2**23], 512)
        r = analyze_frame(nyquist, trace=True)
        self.assertEqual((r.status, r.peak_index, r.trace.estimate.raw_mhz),
                         ("boundary", 512, 24000000))
        self.assertFalse(r.valid)
        self.assertIsNone(r.note)

    def test_consecutive_frames(self):
        for name in ("sine440", "silence", "biased440", "dc", "sine880", "sine440"):
            samples = self.inputs[name].copy()
            actual = analyze_frame(samples)
            samples[:] = 0
            ref = self.frames[name]
            self.assertIsNone(actual.trace)
            for key in ("valid", "status", "peak_index", "frequency_mhz", "midi", "note",
                        "octave", "centi_cent"):
                self.assertEqual(getattr(actual, key), getattr(ref, key))
            np.testing.assert_array_equal(actual.spectrum, ref.spectrum)
            np.testing.assert_array_equal(actual.power, ref.power)

    def test_single_preprocessing_pass(self):
        rom = (VECTORS / "hann_q15.mem").read_text("ascii").splitlines()
        coefficients = [int(v, 16) for v in rom]
        for name, r in self.frames.items():
            t = r.trace
            x = self.inputs[name]
            mean = sum(map(int, x)) // 1024
            centered = (x - mean) // 2
            np.testing.assert_array_equal(t.pcm, x)
            np.testing.assert_array_equal(t.dc_removed, centered)
            np.testing.assert_array_equal(t.window_product, centered * coefficients)
            np.testing.assert_array_equal(t.windowed, centered * coefficients // 32768)
            self.assertEqual(len(t.fft_stages), 10)
            self.assertEqual(r.spectrum.shape, (1024, 2))
            self.assertEqual(r.power.shape, (513,))
            np.testing.assert_array_equal(r.power, (r.spectrum[:513]**2).sum(axis=1))

    def test_historical_vectors(self):
        for old, new in (("dc_biased440", "pcm"), ("dc_removed440", "dc_removed"),
                         ("fft440_real", "fft_real"), ("fft440_imag", "fft_imag"),
                         ("power440", "power")):
            self.assertEqual((VECTORS / f"{old}.mem").read_text("ascii"),
                             (E2E / "biased440" / f"{new}.mem").read_text("ascii"))
        interp = csv_rows("fixed_interpolation_results.csv")
        pitch = csv_rows("fixed_pitch_results.csv")
        for name, r in self.frames.items():
            if not r.valid:
                continue
            saved = interp[name]
            for field, value in (("k", r.peak_index), ("left", r.trace.peak.left),
                                 ("center", r.trace.peak.power), ("right", r.trace.peak.right),
                                 ("delta_q16", r.trace.estimate.delta_q16),
                                 ("estimated_mhz", r.frequency_mhz)):
                self.assertEqual(int(saved[field]), value)
            if name in ("sine440", "biased440"):
                self.assertEqual(int(pitch[name]["centi_cent"]), r.centi_cent)
                self.assertEqual(pitch[name]["note"], r.note)

    def test_golden_files(self):
        for name in ("sine440", "biased440", "silence"):
            r = self.frames[name]
            t = r.trace
            folder = E2E / name
            for key, values in (("pcm", t.pcm), ("dc_removed", t.dc_removed),
                                ("windowed", t.windowed), ("fft_real", r.spectrum[:, 0]),
                                ("fft_imag", r.spectrum[:, 1]), ("power", r.power)):
                lines = (folder / f"{key}.mem").read_text("ascii").splitlines()
                width = 12 if key == "power" else 6
                self.assertEqual(len(lines), 513 if key == "power" else 1024)
                for word, value in zip(lines, values, strict=True):
                    self.assertRegex(word, rf"^[0-9A-F]{{{width}}}$")
                    decoded = int.from_bytes(bytes.fromhex(word), "big", signed=width == 6)
                    self.assertEqual(decoded, value)
            saved = json.loads((folder / "status.json").read_text("ascii"))
            self.assertEqual(saved, summary(name, r))

    def test_regeneration(self):
        with TemporaryDirectory() as tmp:
            output = Path(tmp)
            generate(output)
            files = [p for p in output.rglob("*") if p.is_file()]
            self.assertEqual(len(files), 22)
            for p in files:
                self.assertEqual(p.read_text("ascii"),
                                 (ROOT / p.relative_to(output)).read_text("ascii"))


if __name__ == "__main__":
    unittest.main()

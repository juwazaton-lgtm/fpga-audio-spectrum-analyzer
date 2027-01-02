"""W1-T15：独立浮点参考、完整链路和实测报告。"""

import csv
import math
import random
import sys
import unittest
from dataclasses import asdict

import numpy as np

from fixed_dc_removal import remove_dc
from fixed_fft import fixed_fft
from fixed_interpolation import interpolate_peak
from fixed_peak_detection import detect_peak, power_spectrum
from fixed_pitch_mapping import (
    ROM, ROOT, interpolated_log2_q16, load_boundaries, map_pitch,
)
from fixed_window import apply_window, hann_q15
from pcm_model import FS, N, decode_word, quantize, read_mem
from pitch_mapping import map_pitch as float_pitch, reference_frequency
import matplotlib.pyplot as plt

SEED = 102415


def chain(biased):
    """只在测试层串联各模块。保留上游真实状态，不退回原始频点。"""
    if biased:
        words = read_mem(ROOT / "test_vectors" / "dc_biased440.mem")
        samples = decode_word(words, 24)
    else:
        samples = quantize(np.sin(2 * np.pi * 440 * np.arange(N) / FS), 24)
    _, _, centered = remove_dc(samples)
    _, windowed = apply_window(centered, hann_q15())
    peak = detect_peak(power_spectrum(fixed_fft(windowed)))
    return interpolate_peak(peak)


def cases():
    for n in range(128):
        yield "standard", n, round(reference_frequency(n) * 1000), "ok"
    for n, edge in enumerate(load_boundaries()):
        for offset in (-1, 0, 1):
            yield "boundary", n, edge + offset, "ok"
    for cents in (-25, 25):
        yield "detune", cents, round(440000 * 2**(cents / 1200)), "ok"
    rng = random.Random(SEED)
    limits = load_boundaries()
    for i in range(4096):
        yield "random", i, rng.randrange(limits[0], limits[-1]), "ok"
    for biased in (False, True):
        estimate = chain(biased)
        yield "biased440" if biased else "sine440", 440, estimate.estimated_mhz, estimate.status


def measure(case, label, mhz, status):
    actual = map_pitch(mhz, status)
    ref = float_pitch(mhz / 1000) if status == "ok" else None
    error = None
    if actual.valid and ref is not None:
        error = abs(actual.centi_cent / 100 - ref.cents)
        passed = ((actual.midi, actual.note, actual.octave) == (ref.midi, ref.note, ref.octave)
                  and error <= 0.1)
    else:
        passed = not actual.valid and ref is None and actual.status == "out_of_range"
    if case in ("sine440", "biased440"):
        passed = passed and actual.note == "A4" and abs(actual.centi_cent) <= 500
    return dict(case=case, label=label, mhz=mhz, upstream=status, **asdict(actual),
                reference_midi=ref.midi if ref else None,
                reference_cents=ref.cents if ref else None, abs_error_cents=error, passed=passed)


def generate():
    rows = [measure(*case) for case in cases()]
    with (ROOT / "fixed_pitch_results.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    valid = [r for r in rows if r["valid"]]
    print("Total / valid:", len(rows), len(valid))
    print("Worst:", max(valid, key=lambda r: r["abs_error_cents"]))
    print("Chain:", *rows[-2:])
    if not all(r["passed"] for r in rows):
        raise SystemExit("Pitch verification failed")

    fig, axes = plt.subplots(2, 1, figsize=(10, 6), layout="constrained",
                             height_ratios=(1.6, 1))
    for case, label, color in (("random", "Random", "#90b9bc"),
                               ("boundary", "Boundary", "#c55b23"),
                               ("standard", "Standard", "#163c68")):
        group = [r for r in valid if r["case"] == case]
        axes[0].scatter([r["midi"] for r in group], [r["abs_error_cents"] for r in group],
                        color=color, s=9, label=label, alpha=0.75)
    axes[0].set(title="Mapping error at equal integer mHz", xlabel="MIDI number",
                ylabel="Absolute error (cents)", xlim=(-1, 128), ylim=(0, 0.05))
    axes[0].legend(ncol=3, fontsize=8)
    for y, row in enumerate(rows[-2:]):
        for key, color, marker, dy in (("centi_cent", "#00766b", "o", -0.12),
                                       ("reference_cents", "#bc501c", "s", 0.12)):
            value = row[key] / 100 if key == "centi_cent" else row[key]
            label = "Fixed" if key == "centi_cent" else "Float"
            axes[1].scatter(value, y+dy, c=color, marker=marker, s=45)
            axes[1].text(value + 0.002, y+dy, f"{label}  {value:+.4f}", va="center", fontsize=9)
    axes[1].set_yticks([0, 1], ["440 Hz", "440 Hz + DC"])
    axes[1].set(title="Full chain: deviation from A4", xlabel="Deviation (cents)",
                xlim=(2.44, 2.52), ylim=(-0.45, 1.45))
    for ax in axes:
        ax.grid(axis="x", alpha=0.2)
    fig.savefig(ROOT / "fixed_pitch_comparison.png", dpi=150)
    plt.close(fig)


class FixedPitchTests(unittest.TestCase):
    def assert_reference(self, mhz):
        result = map_pitch(mhz, "ok")
        ref = float_pitch(mhz / 1000)
        self.assertEqual(result.valid, ref is not None)
        if ref is not None:
            self.assertEqual((result.midi, result.note, result.octave),
                             (ref.midi, ref.note, ref.octave))
            self.assertIs(type(result.centi_cent), int)
            self.assertLessEqual(abs(result.centi_cent / 100 - ref.cents), 0.1)
        return result

    def test_rom_exact_ceiling(self):
        lines = ROM.read_text("ascii").splitlines()
        self.assertEqual(len(lines), 129)
        for i, word in enumerate(lines):
            self.assertRegex(word, r"^[0-9A-F]{6}$")
            edge = int(word, 16)
            # 两边取 24 次幂并移去负指数，纯整数验证 edge-1 < 边界 <= edge。
            shift = 2*i - 139
            scale = 1 << max(0, -shift)
            target = 440000**24 << max(0, shift)
            self.assertLess((edge - 1)**24 * scale, target)
            self.assertLessEqual(target, edge**24 * scale)

    def test_all_notes_and_octaves(self):
        for n in range(128):
            result = self.assert_reference(round(reference_frequency(n) * 1000))
            self.assertEqual(result.midi, n)
            if n % 12 == 0:
                self.assertEqual(result.note, f"C{n//12 - 1}")
        self.assertEqual(map_pitch(440000, "ok").centi_cent, 0)

    def test_boundary_neighbors(self):
        for i, edge in enumerate(load_boundaries()):
            for offset in (-1, 0, 1):
                result = self.assert_reference(edge + offset)
                expected = i - 1 if offset < 0 else i
                self.assertEqual(result.midi, expected if 0 <= expected < 128 else None)

    def test_detune_sign(self):
        for cents in (-25, 25):
            result = self.assert_reference(round(440000 * 2**(cents / 1200)))
            self.assertEqual(result.note, "A4")
            self.assertLessEqual(abs(result.centi_cent - 100*cents), 10)

    def test_log_endpoints_and_last_segment(self):
        for e in range(24):
            self.assertEqual(interpolated_log2_q16(1 << e), e << 16)
        for mhz in (440000, 2**20 - 1, 2**24 - 1, 511 << 12, 1023 << 11):
            self.assertLess(abs(interpolated_log2_q16(mhz) - math.log2(mhz)*65536), 1.2)
        self.assertEqual(interpolated_log2_q16(2**24 - 1), 24 << 16)
        for bad in (0, -1, 2**24, False, 42.0):
            with self.assertRaises(ValueError):
                interpolated_log2_q16(bad)

    def test_invalid_frequency_and_range(self):
        for bad in (0, -1, 1 << 25, 440000.0, None, True, "440000", np.inf, np.nan, 1j):
            self.assertEqual(map_pitch(bad, "ok").status, "invalid_frequency")
        for outside in (1, 7943, 12911417, 24000000, (1 << 25) - 1):
            self.assertEqual(map_pitch(outside, "ok").status, "out_of_range")
        self.assertEqual(map_pitch(np.uint32(440000), "ok").note, "A4")

    def test_upstream_rejection(self):
        for status in ("boundary", "low_curvature", "zero_power", "invalid_index",
                       "below_threshold", "not_peak", "offset_out_of_range", None, True):
            pitch = map_pitch(440000, status)
            self.assertFalse(pitch.valid)
            self.assertEqual((pitch.midi, pitch.note, pitch.octave, pitch.centi_cent),
                             (None, None, None, None))
        silent = interpolate_peak(detect_peak(power_spectrum(fixed_fft(np.zeros(N, int)))))
        self.assertFalse(map_pitch(silent.estimated_mhz, silent.status).valid)

    def test_full_chain(self):
        for biased, expected in ((False, 440635), (True, 440624)):
            est = chain(biased)
            self.assertEqual((est.status, est.estimated_mhz), ("ok", expected))
            result = map_pitch(est.estimated_mhz, est.status)
            self.assertTrue(result.valid)
            self.assertEqual((result.midi, result.note), (69, "A4"))
            self.assertLessEqual(abs(result.centi_cent), 500)

    def test_seeded_cases_and_report(self):
        with (ROOT / "fixed_pitch_results.csv").open(encoding="utf-8") as f:
            saved = list(csv.DictReader(f))
        self.assertEqual(len(saved), 4615)
        for case, row in zip(cases(), saved, strict=True):
            current = measure(*case)
            self.assertTrue(current["passed"], case)
            for key, value in current.items():
                if isinstance(value, float):
                    self.assertAlmostEqual(value, float(row[key]), delta=1e-9)
                else:
                    self.assertEqual(row[key], "" if value is None else str(value))


if __name__ == "__main__":
    if sys.argv[1:] == ["--generate"]:
        generate()
    else:
        unittest.main()

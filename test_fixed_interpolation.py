"""W1-T14 独立浮点参考和全链路测试。--generate 生成 CSV 和比较图。"""

import csv
import math
import random
import sys
import unittest
from dataclasses import replace
from unittest.mock import patch

import numpy as np

from fixed_dc_removal import remove_dc
from fixed_fft import fixed_fft
from fixed_interpolation import (
    Q, ROM, interpolate_peak, load_lut, log2_q16, round_div, unsigned,
)
from fixed_peak_detection import Peak, detect_peak, power_spectrum
from fixed_window import apply_window, hann_q15
from pcm_model import FS, N, ROOT, decode_word, quantize, read_mem
from pitch_mapping import map_pitch
import matplotlib.pyplot as plt

TONES = (220, 440, 445, 880, 1000, 1500)


def lut_probe():
    # 每个常值区间的首尾覆盖最大绝对误差。低于 256 的输入逐个枚举。
    points = set(range(1, 256))
    for e in range(8, 48):
        step = 1 << (e - 8)
        for start in range(1 << e, 1 << (e + 1), step):
            points.update((start, start + step - 1))
    rng = random.Random(102414)
    points.update(rng.randrange(1, 1 << 48) for _ in range(10000))
    previous = -1
    worst = (0, 0)
    for p in sorted(points):
        code = log2_q16(p)
        if code < previous:
            raise AssertionError(f"Non-monotone LUT at {p}")
        previous = code
        worst = max(worst, (abs(code / Q - math.log2(p)), p))
    return worst


def measure(hz, biased=False):
    if biased:
        path = ROOT / "test_vectors" / "dc_biased440.mem"
        codes = decode_word(read_mem(path), 24)
    else:
        codes = quantize(np.sin(2 * np.pi * hz * np.arange(N) / FS), 24)
    _, _, centered = remove_dc(codes)
    _, windowed = apply_window(centered, hann_q15())
    power = power_spectrum(fixed_fft(windowed))
    if biased:
        original = (ROOT / "test_vectors" / "power440.mem").read_text("ascii").splitlines()
        np.testing.assert_array_equal(power, [int(v, 16) for v in original])
    peak = detect_peak(power)
    est = interpolate_peak(peak)
    if est.status != "ok":
        raise AssertionError(f"{hz} Hz: {est.status}")

    # 与定点模型使用相同整数功率，浮点参考不经过 LUT 或 Q16 除法。
    a, b, c = map(math.log2, (peak.left, peak.power, peak.right))
    offset = 0.5 * (a - c) / (a - 2*b + c)
    ref = (peak.index + offset) * FS / N
    fixed = est.estimated_mhz / 1000
    pitch = map_pitch(fixed) if hz == 440 else None
    passed = abs(fixed - ref) <= 0.3
    if hz == 440:
        passed = (passed and abs(fixed - hz) <= 1 and pitch is not None
                  and pitch.note == "A4" and abs(pitch.cents) <= 5)
    return dict(case="biased440" if biased else f"sine{hz}", input_hz=hz,
                k=peak.index, left=peak.left, center=peak.power, right=peak.right,
                raw_mhz=est.raw_mhz, curvature_q16=est.curvature_q16,
                delta_q16=est.delta_q16, estimated_mhz=est.estimated_mhz,
                reference_hz=ref, abs_ref_error_hz=abs(fixed - ref),
                abs_input_error_hz=abs(fixed - hz), note=pitch.note if pitch else None,
                cents=pitch.cents if pitch else None, status=est.status, passed=passed)


def all_rows():
    return [measure(hz) for hz in TONES] + [measure(440, biased=True)]


def generate():
    worst, p = lut_probe()
    print(f"Max log2 error {worst:.15g} at P={p}")
    rows = all_rows()
    with (ROOT / "fixed_interpolation_results.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    fig, axes = plt.subplots(2, 1, figsize=(10, 6), layout="constrained")
    labels = [str(hz) for hz in TONES] + ["440 + DC"]
    for ax, key, title, color in (
        (axes[0], "abs_input_error_hz", "Absolute error vs. input tone", "#21567c"),
        (axes[1], "abs_ref_error_hz", "Absolute error vs. floating log2 interpolation", "#087567"),
    ):
        bars = ax.bar(labels, [r[key] for r in rows], color=color, width=0.58)
        ax.bar_label(bars, fmt="%.4f", padding=3)
        ax.set_title(title, loc="left")
        ax.set_ylabel("Error (Hz)")
        ax.set_ylim(0, max(bars.datavalues) * 1.3)
        ax.grid(axis="y", alpha=0.2)
    axes[1].set_xlabel("Input frequency (Hz)")
    fig.savefig(ROOT / "fixed_interpolation_comparison.png", dpi=150)
    plt.close(fig)
    if worst > 0.00565 or not all(r["passed"] for r in rows):
        raise SystemExit("Verification failed")


class FixedInterpolationTests(unittest.TestCase):
    peak = Peak("ok", 9, 421.875, 16, 4, 8)

    def test_rom_words(self):
        lines = ROM.read_text("ascii").splitlines()
        self.assertEqual(len(lines), 256)
        for j, line in enumerate(lines):
            self.assertRegex(line, r"^[0-9A-F]{4}$")
            self.assertEqual(int(line, 16), round(math.log2(1 + j / 256) * 65536))
        self.assertEqual((load_lut()[0], load_lut()[-1]), (0, 65351))

    def test_lut_domain(self):
        for e in range(48):
            self.assertEqual(log2_q16(1 << e), e << 16)
        self.assertEqual(log2_q16(2**48 - 1), (47 << 16) + 65351)
        self.assertLessEqual(lut_probe()[0], 0.00565)

    def test_invalid_log_inputs_and_width(self):
        for bad in (0, -1, 2**48, True, 1.5, None, np.nan):
            with self.assertRaises(ValueError):
                log2_q16(bad)
        for bits in (6, 8, 22, 23, 24, 25, 41):
            for bad in (-1, 1 << bits):
                with self.assertRaises(OverflowError):
                    unsigned(bad, bits)

    def test_signed_rounding(self):
        for n, expected in ((1, 0), (2, 1), (3, 1), (6, 2), (9, 2)):
            for sign in (-1, 1):
                self.assertEqual(round_div(n * sign, 4), expected * sign)
        for den in (0, -1, 1.5):
            with self.assertRaises(ValueError):
                round_div(1, den)

    def test_delta_and_frequency(self):
        for left, right, delta in ((4, 8, 10923), (8, 4, -10923), (4, 4, 0)):
            est = interpolate_peak(replace(self.peak, left=left, right=right))
            self.assertEqual((est.raw_mhz, est.delta_q16), (421875, delta))
            self.assertEqual(est.estimated_mhz, round((9 + delta / Q) * 46875))
        high = Peak("ok", 510, None, 2**48 - 1, 1, 2**48 - 2)
        est = interpolate_peak(high)
        self.assertEqual(est.delta_q16, 32768)
        self.assertEqual(est.estimated_mhz, 23929688)
        self.assertEqual(interpolate_peak(replace(high, left=high.right, right=1)).delta_q16,
                         -32768)

    def test_invalid_states_and_boundary(self):
        for status in ("boundary", "zero_power", "below_threshold", "unknown"):
            est = interpolate_peak(replace(self.peak, status=status))
            self.assertEqual(est.status, "invalid_status" if status == "unknown" else status)
            self.assertIsNone(est.estimated_mhz)
        for k in (1, 511, 512):
            est = interpolate_peak(replace(self.peak, index=k))
            self.assertEqual((est.status, est.raw_mhz), ("boundary", k * 46875))
            self.assertIsNone(est.delta_q16)
        for k in (0, 513, None, True):
            self.assertEqual(interpolate_peak(replace(self.peak, index=k)).status, "invalid_index")

    def test_power_guards(self):
        for field in ("left", "power", "right"):
            for value in (0, -1, 2**48, None, True, 1.0):
                est = interpolate_peak(replace(self.peak, **{field: value}))
                self.assertEqual(est.status, "zero_power" if value == 0 else "invalid_power")
                self.assertIsNone(est.estimated_mhz)
        for side in (dict(left=16), dict(right=17)):
            self.assertEqual(interpolate_peak(replace(self.peak, **side)).status, "not_peak")
        flat = replace(self.peak, left=999, power=1000, right=999)
        self.assertEqual(interpolate_peak(flat).status, "low_curvature")

    def test_curvature_and_corrupt_offsets(self):
        # 精确控制 Q16 临界值。非单调三点仅用于注入异常。
        for codes, status in [([0, 4096, 1], "low_curvature"), ([0, 4096, 0], "ok"),
                              ([0, 10000, 10001], "offset_out_of_range")]:
            with patch("fixed_interpolation.log2_q16", side_effect=codes):
                self.assertEqual(interpolate_peak(self.peak).status, status)
        with patch("fixed_interpolation.round_div", return_value=-32769):
            self.assertEqual(interpolate_peak(self.peak).status, "offset_out_of_range")

    def test_chain_and_report(self):
        with (ROOT / "fixed_interpolation_results.csv").open(encoding="utf-8") as f:
            saved = list(csv.DictReader(f))
        for row, report in zip(all_rows(), saved, strict=True):
            with self.subTest(case=row["case"]):
                self.assertTrue(row["passed"])
                self.assertLessEqual(row["abs_ref_error_hz"], 0.3)
                for key in ("case", "k", "raw_mhz", "delta_q16", "estimated_mhz", "status", "passed"):
                    self.assertEqual(str(row[key]), report[key])
                if row["input_hz"] == 440:
                    self.assertLessEqual(row["abs_input_error_hz"], 1)
                    self.assertEqual(row["note"], "A4")
                    self.assertLessEqual(abs(row["cents"]), 5)


if __name__ == "__main__":
    if sys.argv[1:] == ["--generate"]:
        generate()
    else:
        unittest.main()

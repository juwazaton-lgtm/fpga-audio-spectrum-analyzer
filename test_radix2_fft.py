"""W1-T10 的独立参考、自动化测试和 CSV 生成入口。"""

import csv
import sys
import unittest

import numpy as np

from fixed_dc_removal import remove_dc
from fixed_window import apply_window, hann_q15
from pcm_model import FS, N, ROOT, decode_word, dequantize, read_mem
from radix2_fft import bit_reversed_indices, radix2_fft

LIMIT = 1e-9
SEED = 102410
TRACE_INPUT = np.arange(8) / 8
INVALID = {
    "empty": [], "length3": [1, 0, 1], "length1023": np.zeros(1023),
    "scalar": 1, "matrix": np.zeros((2, 4)), "text": ["1", "2"],
    "boolean": [True, False], "nan": [0, np.nan], "infinity": [np.inf, 0],
    "imag_nan": [complex(0, np.nan), 0],
}


def processed_440():
    """从未加窗的传输字开始，去直流后仅加一次定点窗。"""
    words = read_mem(ROOT / "test_vectors" / "dc_biased440.mem")
    _, _, centered = remove_dc(decode_word(words, 24))
    _, windowed = apply_window(centered, hann_q15())
    return dequantize(windowed, 24)


def cases():
    yield "single", np.array([0.5j])
    yield "two", np.array([1, -1])
    yield "four", np.array([0.25, 0.5j, -0.75, 1])
    yield "eight", TRACE_INPUT
    impulse = np.zeros(N)
    impulse[0] = 1
    yield "impulse", impulse
    yield "dc", np.full(N, 0.5)
    yield "sine1500", np.sin(2 * np.pi * 1500 * np.arange(N) / FS)
    rng = np.random.default_rng(SEED)
    yield "random_real", rng.uniform(-1, 1, N)
    yield "random_complex", (rng.uniform(-1, 1, N) + 1j * rng.uniform(-1, 1, N)) / 1.5
    yield "fixed_frontend440", processed_440()


def measure(name, x):
    peak = float(np.max(np.abs(x)))
    if not peak <= 1:
        raise ValueError("Test signal exceeds full scale")
    error = np.abs(radix2_fft(x) - np.fft.fft(x))
    maximum = float(error.max())
    return dict(case=name, check="spectrum", n=len(x), input_peak=peak,
                max_abs_error=maximum, rmse=float(np.sqrt(np.mean(error**2))),
                limit=LIMIT, passed=maximum <= LIMIT)


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def generate():
    rows = [measure(name, x) for name, x in cases()]
    for name, x in INVALID.items():
        try:
            radix2_fft(x)
        except ValueError:
            rejected = True
        else:
            rejected = False
        rows.append(dict(case=name, check="reject", n=np.size(x), passed=rejected))
    write_csv(ROOT / "radix2_fft_results.csv", rows)

    snapshots = []
    radix2_fft(TRACE_INPUT, trace=snapshots)
    order = bit_reversed_indices(8)
    trace = []
    for stage, data in enumerate(snapshots):
        size = 1 << stage
        for i, value in enumerate(data):
            # 第 0 级记录源地址。后续每对输出共享同一对上一级输入。
            a = i & ~(size // 2)  # 清除区分上下半组的地址位
            trace.append(dict(stage=stage, size=size, index=i,
                              source=order[i] if stage == 0 else "",
                              a=a if stage else "", b=a + size // 2 if stage else "",
                              j=a % size if stage else "",
                              real=value.real, imag=value.imag))
    write_csv(ROOT / "test_vectors" / "fft_stage_trace.csv", trace)
    if not all(r["passed"] for r in rows):
        raise SystemExit("FFT verification failed")


class Radix2Tests(unittest.TestCase):
    def test_full_complex_spectra(self):
        for name, x in cases():
            with self.subTest(case=name):
                original = x.copy()
                row = measure(name, x)
                self.assertLessEqual(row["max_abs_error"], LIMIT)
                np.testing.assert_array_equal(x, original)

    def test_invalid_inputs(self):
        for name, x in INVALID.items():
            with self.subTest(case=name), self.assertRaises(ValueError):
                radix2_fft(x)

    def test_stages_and_addresses(self):
        trace = []
        result = radix2_fft(TRACE_INPUT, trace=trace)
        self.assertEqual(len(trace), 4)
        np.testing.assert_array_equal(trace[0], TRACE_INPUT[[0, 4, 2, 6, 1, 5, 3, 7]])
        # 每一级的连续块都是原输入等间隔子序列的独立 DFT。
        for stage, offsets in [(1, [0, 2, 1, 3]), (2, [0, 1]), (3, [0])]:
            expected = np.concatenate([np.fft.fft(TRACE_INPUT[k::len(offsets)])
                                       for k in offsets])
            np.testing.assert_allclose(trace[stage], expected, rtol=0, atol=1e-14)
        np.testing.assert_array_equal(trace[-1], result)
        with (ROOT / "test_vectors" / "fft_stage_trace.csv").open(encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 32)
        for pos, row in enumerate(rows):
            stage, i = divmod(pos, 8)
            self.assertEqual((int(row["stage"]), int(row["index"])), (stage, i))
            self.assertAlmostEqual(complex(float(row["real"]), float(row["imag"])),
                                   trace[stage][i], delta=1e-14)
            if stage:
                half = 2**(stage - 1)
                self.assertEqual([int(row[k]) for k in ("a", "b", "j")],
                                 [i & ~half, i | half, i % half])
            else:
                self.assertEqual(TRACE_INPUT[int(row["source"])], trace[0][i])

    def test_ten_stages_and_sine_sign(self):
        self.assertEqual((FS, N), (48000, 1024))
        trace = []
        y = radix2_fft(np.sin(2 * np.pi * 1500 * np.arange(N) / FS), trace=trace)
        self.assertEqual(len(trace), 11)
        self.assertEqual(y.shape, (1024,))
        self.assertAlmostEqual(y[32], -512j, delta=LIMIT)
        self.assertAlmostEqual(y[992], 512j, delta=LIMIT)

    def test_exactly_one_window(self):
        folder = ROOT / "test_vectors"
        dc = decode_word(read_mem(folder / "dc_removed440.mem"), 24)
        rom = [int(s, 16) for s in (folder / "hann_q15.mem").read_text("ascii").splitlines()]
        expected = (dc * rom // 32768) / 2**23
        np.testing.assert_array_equal(processed_440(), expected)


if __name__ == "__main__":
    if sys.argv[1:] == ["--generate"]:
        generate()
    else:
        unittest.main()

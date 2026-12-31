"""W1-T12：1024 点定点 DIT FFT。核心只处理整数码，参考与绘图在核心之外。"""

import csv
import re

import numpy as np

from fixed_butterfly import butterfly
from fixed_dc_removal import remove_dc
from fixed_window import apply_window, hann_q15
from pcm_model import (
    FS, N, ROOT, SIGN_BIT, checked_integers, decode_word, encode_word, quantize, read_mem,
)
from radix2_fft import bit_reversed_indices
import matplotlib.pyplot as plt

STAGES = 10
DIVISOR = 1 << (STAGES + 1)
LIMIT = 2048
SEED = 102412
PEAKS = {"sine1500": 32, "frontend440": 9}


def load_rom():
    """按同一地址配对两份 W1-T11 ROM，解释为有符号 16 位补码。"""
    parts = []
    for part in ("real", "imag"):
        path = ROOT / "test_vectors" / f"twiddle_{part}_q15.mem"
        lines = path.read_text("ascii").splitlines()
        if len(lines) != N // 2 or any(not re.fullmatch(r"[0-9a-fA-F]{4}", s) for s in lines):
            raise ValueError(f"Invalid twiddle ROM: {path}")
        parts.append([int.from_bytes(bytes.fromhex(s), "big", signed=True) for s in lines])
    return list(zip(*parts))


def fixed_fft(samples, *, trace=None):
    """输入一帧实数码，返回自然顺序的 (N, 2) 整数数组，列为实部、虚部。"""
    x = checked_integers(samples, -SIGN_BIT, SIGN_BIT - 1)
    if x.shape != (N,) or N != 1 << STAGES:
        raise ValueError("Expected 1024 real signed 24-bit PCM codes")
    rom = load_rom()
    data = [(int(x[i]) >> 1, 0) for i in bit_reversed_indices(N)]

    for stage in range(1, STAGES + 1):
        size = 1 << stage
        half = size // 2
        stride = N // size
        count = 0
        for start in range(0, N, size):
            for j in range(half):
                a = start + j
                b = a + half
                # 同级蝶形互不重叠，先保留经 W1-T11 检查的 27 位输出。
                data[a], data[b] = butterfly(data[a], data[b], rom[j * stride])
                count += 1

        if trace is not None:
            raw_peak = max(abs(v) for pair in data for v in pair)
        # 整级结束才缩放。负数向下取整，越界立即抛错，不限幅。
        data = [(r >> 1, i >> 1) for r, i in data]
        low = min(min(pair) for pair in data)
        high = max(max(pair) for pair in data)
        overflow = low < -SIGN_BIT or high >= SIGN_BIT
        if trace is not None:
            trace.append(dict(stage=stage, butterflies=count, raw_max=raw_peak,
                              max_code=max(-low, high), overflow=overflow))
        if overflow:
            raise OverflowError(f"Stage {stage} exceeds 24 bits: [{low}, {high}]")
    return np.asarray(data, dtype=np.int64)


def cases():
    lo, hi = -SIGN_BIT, SIGN_BIT - 1
    yield "zero", np.zeros(N, dtype=np.int64)
    for name, level in (("impulse_1lsb", 1), ("impulse_full", hi)):
        pulse = np.zeros(N, dtype=np.int64)
        pulse[0] = level
        yield name, pulse
    yield "dc_pos", np.full(N, hi)
    yield "dc_neg", np.full(N, lo)
    yield "alternating", np.tile([hi, lo], N // 2)
    yield "random", np.random.default_rng(SEED).integers(lo, hi + 1, N)
    yield "sine1500", quantize(np.sin(2 * np.pi * 1500 * np.arange(N) / FS), 24)
    words = read_mem(ROOT / "test_vectors" / "dc_biased440.mem")
    _, _, centered = remove_dc(decode_word(words, 24))
    _, windowed = apply_window(centered, hann_q15())
    yield "frontend440", windowed


def measure(name, x):
    trace = []
    result = fixed_fft(x, trace=trace)
    # 此处才转换为复浮点数。参考从 FFT 入口的同一帧整数码开始。
    actual = result[:, 0] + 1j * result[:, 1]
    reference = np.fft.fft(x) / DIVISOR
    error = np.abs(actual - reference)
    maximum = float(error.max())
    rmse = float(np.sqrt(np.mean(error**2)))
    ref_peak = float(np.abs(reference).max())
    peak = int(np.argmax(np.abs(actual[1:N // 2])) + 1) if name in PEAKS else None
    count = sum(s["butterflies"] for s in trace)
    row = dict(case=name, stages=len(trace), butterflies=count, peak_bin=peak,
               max_error_lsb=maximum, rmse_lsb=rmse, max_error_fs=maximum / SIGN_BIT,
               rmse_fs=rmse / SIGN_BIT, relative_max=maximum / ref_peak if ref_peak else None,
               passed=maximum <= LIMIT and peak == PEAKS.get(name)
               and len(trace) == STAGES and count == 5120)
    for s in trace:
        for key in ("raw_max", "max_code", "overflow"):
            row[f"s{s['stage']}_{key}"] = s[key]
    return row, result, reference, error


def plot_comparison(path, tones):
    fig, axes = plt.subplots(2, 2, figsize=(11, 6), layout="constrained")
    bins = np.arange(N)
    for col, (name, title) in enumerate((("frontend440", "440 Hz after DC removal and Hann"),
                                         ("sine1500", "1500 Hz without window"))):
        result, reference, error = tones[name]
        actual = np.hypot(result[:, 0], result[:, 1])
        ax = axes[0, col]
        ax.plot(bins[:45], np.abs(reference[:45]) / SIGN_BIT, color="#183f67",
                label="NumPy / 2048")
        ax.plot(bins[:45], actual[:45] / SIGN_BIT, "o", ms=4, mfc="none",
                color="#cf5519", label="Fixed")
        ax.set(title=title, xlabel="Frequency bin", ylabel="Magnitude (FS)")
        ax.legend(fontsize=8)
        ax = axes[1, col]
        ax.plot(bins, error, lw=1, color="#08776b")
        ax.set(title=f"Peak complex error = {error.max():.3f} LSB",
               xlabel="Frequency bin (full spectrum)", ylabel="Absolute error (input LSB)",
               xlim=(0, N - 1), ylim=(0, None))
    for ax in axes.flat:
        ax.grid(alpha=0.2)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def generate(output=ROOT):
    folder = output / "test_vectors"
    folder.mkdir(parents=True, exist_ok=True)
    rows, tones = [], {}
    for name, x in cases():
        row, result, reference, error = measure(name, x)
        rows.append(row)
        if name in PEAKS:
            tones[name] = result, reference, error
        if name == "frontend440":
            for col, part in enumerate(("real", "imag")):
                path = folder / f"fft440_{part}.mem"
                words = encode_word(result[:, col], 24)
                path.write_bytes("".join(f"{v:06X}\n" for v in words).encode("ascii"))
                np.testing.assert_array_equal(decode_word(read_mem(path), 24), result[:, col])

    with (output / "fixed_fft_results.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    plot_comparison(output / "fixed_fft_comparison.png", tones)
    return rows


if __name__ == "__main__":
    results = generate()
    for row in results:
        print(row["case"], row["max_error_lsb"], row["peak_bin"], row["passed"])
    if not all(row["passed"] for row in results):
        raise SystemExit("FFT verification failed")

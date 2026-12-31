"""W1-T09：整帧去均值，保留一位缩放余量。"""

import csv

import numpy as np

from fixed_window import apply_window, hann_q15
from pcm_model import (
    FS, N, ROOT, SIGN_BIT, WORD_BITS, checked_integers, decode_word,
    dequantize, encode_word, quantize, read_mem,
)
import matplotlib.pyplot as plt

MEAN_SHIFT = 10
ACC_BITS = 34
DIFF_BITS = 25
LSB = 1 / SIGN_BIT


def check_width(values, bits):
    """int64 只作载体，越过目标有符号位宽时立即报错。"""
    bound = 1 << (bits - 1)
    if np.any(values < -bound) or np.any(values >= bound):
        raise OverflowError(f"Signed {bits}-bit overflow")


def remove_dc(samples):
    """输入一帧有符号 PCM 码，返回帧和、整数均值和缩放后的输出码。"""
    x = checked_integers(samples, -SIGN_BIT, SIGN_BIT - 1)
    if x.shape != (N,) or N != 1 << MEAN_SHIFT:
        raise ValueError("Expected a single frame of 1024 signed PCM codes")

    partial = np.cumsum(x, dtype=np.int64)
    check_width(partial, ACC_BITS)
    total = int(partial[-1])
    # 两次算术右移都向负无穷取整，包括负数有余数的情况。
    mean = total >> MEAN_SHIFT
    diff = x - mean
    check_width(diff, DIFF_BITS)
    output = diff >> 1
    check_width(output, WORD_BITS)
    return total, mean, output


def frames():
    """输入覆盖两种极性，以及差值超过 24 位范围的单点脉冲。"""
    for name, code in [("zero", 0), ("dc_pos", 123456), ("dc_neg", -123456),
                       ("full_pos", SIGN_BIT - 1), ("full_neg", -SIGN_BIT)]:
        yield name, np.full(N, code, dtype=np.int64)
    for name, base, peak in [("spike_pos", -SIGN_BIT, SIGN_BIT - 1),
                             ("spike_neg", SIGN_BIT - 1, -SIGN_BIT)]:
        x = np.full(N, base, dtype=np.int64)
        x[0] = peak
        yield name, x
    t = np.arange(N) / FS
    yield "biased440", quantize(0.25 + 0.6 * np.sin(2 * np.pi * 440 * t), WORD_BITS)


def export_frame(path, codes):
    words = encode_word(codes, WORD_BITS)
    path.write_bytes("".join(f"{w:06X}\n" for w in words).encode("ascii"))
    decoded = decode_word(read_mem(path), WORD_BITS)
    np.testing.assert_array_equal(decoded, codes)
    return decoded


def plot_comparison(path, x, y, error):
    t = np.arange(N) * 1000 / FS
    fig, axes = plt.subplots(3, 1, sharex=True, figsize=(10, 6),
                             height_ratios=[2, 2, 1], layout="constrained")
    for ax, data, label, color in zip(
        axes[:2], (x, y), ("Input   /   440 Hz + 0.25 FS bias",
                           "After frame mean removal   /   gain 0.5"),
        ("#225686", "#04776b"),
    ):
        ax.plot(t, data, color=color)
        ax.axhline(data.mean(), color="#a83c12", ls="--",
                   label=f"Mean = {data.mean():.4g} FS")
        ax.set(title=label, ylabel="Amplitude (FS)", ylim=(-1, 1))
        ax.legend(loc="lower right")
    axes[2].scatter(t, error / LSB, s=3, color="#823e89")
    axes[2].set(title="Fixed output minus floating reference", ylabel="Error (LSB)",
                xlabel="Time (ms)", ylim=(-1, 1))
    for ax in axes:
        ax.grid(alpha=0.2)
        ax.margins(x=0)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def generate(output=ROOT):
    folder = output / "test_vectors"
    folder.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, codes in frames():
        if name == "biased440":
            codes = export_frame(folder / "dc_biased440.mem", codes)
        total, mean, out = remove_dc(codes)
        if name == "biased440":
            out = export_frame(folder / "dc_removed440.mem", out)

        x = dequantize(codes, WORD_BITS)
        y = dequantize(out, WORD_BITS)
        reference = (x - x.mean()) / 2
        error = y - reference
        peak = float(np.max(np.abs(error)))
        # 误差只衡量去直流阶段。另将输出直接送入一次定点窗。
        _, windowed = apply_window(out, hann_q15())
        rows.append({
            "case": name, "sample_rate_hz": FS, "samples": N,
            "sum_codes": total, "mean_code": mean,
            "input_mean_fs": float(x.mean()), "output_mean_fs": float(y.mean()),
            "max_abs_error_fs": peak, "rmse_fs": float(np.sqrt(np.mean(error**2))),
            "max_abs_error_lsb": peak / LSB, "limit_fs": LSB,
            "window_peak_code": int(np.max(np.abs(windowed))), "passed": peak <= LSB,
        })
        if name == "biased440":
            plot_comparison(output / "fixed_dc_comparison.png", x, y, error)

    with (output / "fixed_dc_results.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return rows


if __name__ == "__main__":
    results = generate()
    for row in results:
        print(row["case"], row["max_abs_error_lsb"], "LSB", row["passed"])
    if not all(row["passed"] for row in results):
        raise SystemExit("DC removal error exceeds one LSB")

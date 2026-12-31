"""W1-T08：有符号 24 位 PCM × Q1.15 对称 Hann 窗。"""

import csv

import numpy as np

from pcm_model import (
    FS, N, PRECISIONS, ROOT, SIGN_BIT, WORD_BITS, checked_integers,
    decode_word, dequantize, encode_word, read_mem,
)
import matplotlib.pyplot as plt

FRAC_BITS = 15
SCALE = 1 << FRAC_BITS
PRODUCT_BITS = WORD_BITS + 16
ERROR_LIMIT = 4e-5


def hann_q15():
    """最近整数舍入，半码取偶。先饱和再转换，防止 32768 变为负数。"""
    rounded = np.rint(np.hanning(N) * SCALE)
    return np.clip(rounded, 0, SCALE - 1).astype(np.int16)


def apply_window(samples, coefficients):
    """返回完整的有符号 40 位乘积和 24 位输出，均用 int64 承载。"""
    x = checked_integers(samples, -SIGN_BIT, SIGN_BIT - 1)
    w = checked_integers(coefficients, 0, SCALE - 1)
    if x.shape != w.shape:
        raise ValueError("Expected one coefficient per sample")

    product = x * w
    limit = 1 << (PRODUCT_BITS - 1)
    if np.any(product < -limit) or np.any(product >= limit):
        raise OverflowError("Signed 40-bit product overflow")
    # 算术右移保留符号，负数有余数时向负无穷取整。
    result = np.clip(product >> FRAC_BITS, -SIGN_BIT, SIGN_BIT - 1)
    return product, result


def plot_comparison(path, reference, fixed, errors):
    """以 24 位输入展示波形，三组残差分别绘制以免曲线重叠。"""
    fig, axes = plt.subplots(4, 1, figsize=(10, 6), sharex=True,
                             height_ratios=[2.5, 1, 1, 1], layout="constrained")
    t = np.arange(N) * 1000 / FS
    axes[0].set_title("440 Hz   /   Symmetric Hann   /   1024 samples at 48 kHz",
                      loc="left", weight="bold")
    axes[0].plot(t, reference, color="#15385a", label="Float (24-bit input)")
    axes[0].plot(t, fixed, "o", markevery=12, ms=3, color="#e67a27",
                 label="Fixed (every 12th sample)")
    axes[0].set_ylabel("Amplitude (FS)")
    axes[0].legend(loc="upper right", fontsize=8)
    for ax, (bits, error) in zip(axes[1:], errors.items()):
        ax.plot(t, error * 1e6, lw=0.85, color="#00786d")
        ax.set_ylabel(f"{bits}-bit\nµFS")
        ax.set_ylim(-25, 25)
    axes[1].set_title("Fixed − float   /   error in millionths of full scale", loc="left")
    for ax in axes:
        ax.grid(alpha=0.2)
        ax.margins(x=0)
    axes[-1].set_xlabel("Time (ms)")
    fig.savefig(path, dpi=150)
    plt.close(fig)


def generate(output=ROOT):
    """只读 W1-T07 向量，使用相同的解码样本分别进行两种加窗。"""
    directory = output / "test_vectors"
    directory.mkdir(parents=True, exist_ok=True)
    coefficients = hann_q15()
    rom = "".join(f"{c:04X}\n" for c in coefficients)
    (directory / "hann_q15.mem").write_bytes(rom.encode("ascii"))

    rows = []
    errors = {}
    for bits in PRECISIONS:
        source = ROOT / "test_vectors" / f"pcm440_{bits}bit.mem"
        codes = decode_word(read_mem(source), bits)
        # 解码会移除填充位，乘法前恢复到以 D23 为符号位的尺度。
        x24 = codes << (WORD_BITS - bits)
        _, windowed = apply_window(x24, coefficients)
        words = encode_word(windowed, WORD_BITS)
        path = directory / f"windowed440_{bits}bit.mem"
        path.write_bytes("".join(f"{v:06X}\n" for v in words).encode("ascii"))

        recovered = decode_word(read_mem(path), WORD_BITS)
        np.testing.assert_array_equal(recovered, windowed)
        fixed = dequantize(recovered, WORD_BITS)
        reference = dequantize(codes, bits) * np.hanning(N)
        error = fixed - reference
        errors[bits] = error
        peak = float(np.max(np.abs(error)))
        rows.append({
            "input_bits": bits, "sample_rate_hz": FS, "samples": N,
            "max_abs_error_fs": peak, "rmse_fs": float(np.sqrt(np.mean(error ** 2))),
            "limit_fs": ERROR_LIMIT, "passed": peak <= ERROR_LIMIT,
        })
        if bits == 24:
            waveform = reference, fixed

    with (output / "fixed_window_results.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    plot_comparison(output / "fixed_window_comparison.png", *waveform, errors)
    return rows


if __name__ == "__main__":
    results = generate()
    for row in results:
        print(row)
    if not all(row["passed"] for row in results):
        raise SystemExit("Window error exceeded limit")

"""W1-T02：对数幅度三点插值与单音频率误差验证。"""

import csv
from dataclasses import dataclass

import numpy as np

from fft_basic import FS, N, OUTPUT_DIR, amplitude_spectrum
import matplotlib.pyplot as plt

TONES = (220, 440, 445, 880, 1000, 1500)
LIMIT_HZ = 1.0
SILENCE_LEVEL = 1e-12  # 相对于单位峰值，按去均值后的最大绝对值判断
CURVATURE_TOL = 1e-12  # 自然对数幅度的二阶差分阈值


@dataclass(frozen=True)
class Estimate:
    status: str
    raw_hz: float | None = None
    estimated_hz: float | None = None


def interpolate_peak(amplitudes, k):
    """用峰值两侧的频点拟合抛物线。失败时保留可用的原始峰值。"""
    if k <= 0 or k >= len(amplitudes) - 1:
        return Estimate("boundary")

    raw = k * FS / N
    # 直流和奈奎斯特频点没有加倍，不能与内部频点直接比较对数幅度。
    if k == 1 or k == len(amplitudes) - 2:
        return Estimate("boundary", raw)

    triplet = np.asarray(amplitudes[k - 1:k + 2], dtype=float)
    if not np.all(np.isfinite(triplet)) or np.any(triplet <= 0):
        return Estimate("invalid_amplitude", raw)

    alpha, beta, gamma = np.log(triplet)
    denominator = alpha - 2 * beta + gamma
    if abs(denominator) <= CURVATURE_TOL:
        return Estimate("flat_peak", raw)
    if beta < max(alpha, gamma):
        return Estimate("not_peak", raw)

    # 横坐标以 k 为原点，delta 的单位是频点间距。
    delta = 0.5 * (alpha - gamma) / denominator
    return Estimate("ok", raw, (k + delta) * FS / N)


def estimate_frequency(samples):
    """处理一帧实数样本，不补零。"""
    frame = np.asarray(samples, dtype=float)
    if frame.shape != (N,) or not np.all(np.isfinite(frame)):
        return Estimate("invalid_frame")
    centered = frame - frame.mean()
    if np.max(np.abs(centered)) <= SILENCE_LEVEL:
        return Estimate("silence")

    _, amplitudes = amplitude_spectrum(centered, FS)
    # 跳过直流，切片索引需加 1 才能还原为 FFT 索引。
    k = 1 + int(np.argmax(amplitudes[1:]))
    return interpolate_peak(amplitudes, k)


def measure(freq):
    time = np.arange(N) / FS
    result = estimate_frequency(np.sin(2 * np.pi * freq * time))
    raw, estimated = result.raw_hz, result.estimated_hz
    error = None if estimated is None else abs(estimated - freq)
    return {
        "input_hz": freq,
        "raw_hz": raw,
        "estimated_hz": estimated,
        "raw_error_hz": None if raw is None else abs(raw - freq),
        "estimated_error_hz": error,
        "status": result.status,
        "passed": error is not None and error <= LIMIT_HZ,
    }


def save_comparison(rows):
    """上下两图使用不同纵轴范围，便于读出亚赫兹误差。"""
    fig, axes = plt.subplots(2, 1, figsize=(9, 5.6), sharex=True,
                             layout="constrained")
    fig.suptitle(f"Single-tone absolute error  |  {N}-point Hann FFT")
    labels = [str(row["input_hz"]) for row in rows]
    for ax, key, title, color in [
        (axes[0], "raw_error_hz", "Peak bin", "#285680"),
        (axes[1], "estimated_error_hz", "Log-parabolic interpolation", "#00796b"),
    ]:
        values = [row[key] for row in rows]
        bars = ax.bar(labels, values, width=0.58, color=color)
        ax.bar_label(bars, fmt="%.4f", padding=3)
        ax.set(title=title, ylabel="Absolute error (Hz)",
               ylim=(0, 1.25 * max(LIMIT_HZ, max(values))))
        ax.set_axisbelow(True)
        ax.grid(axis="y", alpha=0.2)
    axes[1].axhline(LIMIT_HZ, color="#bb3825", linestyle="--", label="1 Hz limit")
    axes[1].legend(loc="upper right", frameon=False)
    axes[1].set_xlabel("Input frequency (Hz)")
    fig.savefig(OUTPUT_DIR / "fft_interpolation_comparison.png", dpi=160)
    plt.close(fig)


def main():
    rows = [measure(freq) for freq in TONES]
    with (OUTPUT_DIR / "fft_interpolation_results.csv").open(
        "w", encoding="utf-8", newline=""
    ) as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    for row in rows:
        print(row)
    if all(row["status"] == "ok" for row in rows):
        save_comparison(rows)
    if not all(row["passed"] for row in rows):
        raise SystemExit("Frequency accuracy check failed. See CSV for details.")


if __name__ == "__main__":
    main()

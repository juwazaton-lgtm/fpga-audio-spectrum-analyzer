"""W1-T13：24 位复数 FFT 码的单边功率谱与整数峰值搜索。"""

import csv
from dataclasses import asdict, dataclass
from fractions import Fraction
from numbers import Integral

import numpy as np

from fixed_dc_removal import remove_dc
from fixed_fft import fixed_fft
from fixed_window import apply_window, hann_q15
from pcm_model import FS, N, ROOT, SIGN_BIT, checked_integers, decode_word, quantize, read_mem
import matplotlib.pyplot as plt

LAST = N // 2
MAX_POWER = (1 << 48) - 1


@dataclass(frozen=True)
class Peak:
    status: str
    index: int | None = None
    raw_hz: Fraction | None = None
    power: int | None = None
    left: int | None = None
    right: int | None = None


def power_spectrum(spectrum):
    """验证整帧的两列整数码，仅输出直流至奈奎斯特频点。"""
    x = checked_integers(spectrum, -SIGN_BIT, SIGN_BIT - 1)
    if x.shape != (N, 2):
        raise ValueError("Expected 1024 pairs of signed 24-bit codes")
    # 先扩展到 int64 再平方。单项最大 2^46，和最大 2^47。
    squares = x[:LAST + 1] * x[:LAST + 1]
    if np.any(squares < 0) or np.any(squares >= 1 << 47):
        raise OverflowError("Square exceeds signed 48-bit range")
    power = squares[:, 0] + squares[:, 1]
    if np.any(power < 0) or np.any(power > MAX_POWER):
        raise OverflowError("Power exceeds unsigned 48-bit range")
    return power.astype(np.uint64)


def detect_peak(power, min_power=1):
    """从小到大扫描，只有严格更大才更新。非零峰达到阈值即接受。"""
    if (isinstance(min_power, bool) or not isinstance(min_power, Integral)
            or not 0 <= int(min_power) <= MAX_POWER):
        raise ValueError("Expected unsigned 48-bit threshold")
    p = checked_integers(power, 0, MAX_POWER)
    if p.shape != (LAST + 1,):
        raise ValueError("Expected 513 power values")
    k = 1
    for i in range(2, LAST + 1):
        if p[i] > p[k]:
            k = i
    best = int(p[k])
    if best == 0:
        return Peak("zero_power")
    if best < int(min_power):
        return Peak("below_threshold")
    status = "boundary" if k in (1, LAST - 1, LAST) else "ok"
    return Peak(status, k, Fraction(k * FS, N), best, int(p[k - 1]),
                int(p[k + 1]) if k < LAST else None)


def load_fft440():
    folder = ROOT / "test_vectors"
    return np.column_stack([
        decode_word(read_mem(folder / f"fft440_{part}.mem"), 24)
        for part in ("real", "imag")
    ])


def tone_spectra():
    """回读 440 Hz 历史向量，并核对重算结果。两个单音均只加窗一次。"""
    folder = ROOT / "test_vectors"
    x440 = decode_word(read_mem(folder / "dc_biased440.mem"), 24)
    x1500 = quantize(np.sin(2 * np.pi * 1500 * np.arange(N) / FS), 24)
    for hz, x in ((440, x440), (1500, x1500)):
        _, _, centered = remove_dc(x)
        _, windowed = apply_window(centered, hann_q15())
        spectrum = fixed_fft(windowed)
        if hz == 440:
            stored = load_fft440()
            np.testing.assert_array_equal(stored, spectrum)
            spectrum = stored
        yield hz, spectrum


def float_reference(spectrum):
    """仅供独立验证和绘图，从同一整数输入计算浮点幅度。"""
    z = spectrum[:LAST + 1, 0] + 1j * spectrum[:LAST + 1, 1]
    amplitude = np.abs(z)
    best = max(range(1, LAST + 1), key=amplitude.__getitem__)
    return amplitude, best if amplitude[best] else None


def plot_comparison(path, tones):
    fig, axes = plt.subplots(2, 1, figsize=(10, 6), layout="constrained")
    bins = np.arange(45)
    for ax, (hz, p, amp, peak) in zip(axes, tones):
        ax.bar(bins, p[:45] / peak.power, color="#28788a", width=0.7,
               label="Integer power / peak power")
        ax.plot(bins, amp[:45] / amp[peak.index], "o-", color="#253457",
                ms=3, lw=1.1, label="Float magnitude / peak magnitude")
        ax.scatter(peak.index, 1, color="#ce3921", zorder=4, s=42)
        ax.set(title=f"{hz} Hz input    /    bin {peak.index}    /    {float(peak.raw_hz):g} Hz",
               ylabel="Relative to own peak", ylim=(0, 1.14), xlim=(-0.8, 44.8))
        ax.grid(axis="y", alpha=0.2)
        ax.legend(loc="upper right" if hz == 440 else "upper left", fontsize=9)
    axes[-1].set_xlabel("FFT bin (detail, bins 0–44)")
    fig.savefig(path, dpi=150)
    plt.close(fig)


def generate(output=ROOT):
    folder = output / "test_vectors"
    folder.mkdir(parents=True, exist_ok=True)
    rows, tones = [], []
    for hz, spectrum in tone_spectra():
        power = power_spectrum(spectrum)
        peak = detect_peak(power)
        amplitude, ref = float_reference(spectrum)
        expected = {440: 9, 1500: 32}[hz]
        row = dict(input_hz=hz, min_power=1, **asdict(peak))
        row.update(raw_hz=float(peak.raw_hz) if peak.raw_hz is not None else None,
                   float_index=ref, expected_index=expected,
                   passed=peak.status == "ok" and peak.index == ref == expected)
        rows.append(row)
        tones.append((hz, power, amplitude, peak))
        if hz == 440:
            text = "".join(f"{v:012X}\n" for v in power)
            (folder / "power440.mem").write_bytes(text.encode("ascii"))

    with (output / "fixed_peak_results.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    if not all(r["passed"] for r in rows):
        raise SystemExit("Peak verification failed")
    plot_comparison(output / "fixed_peak_comparison.png", tones)
    return rows


if __name__ == "__main__":
    for result in generate():
        print(result)

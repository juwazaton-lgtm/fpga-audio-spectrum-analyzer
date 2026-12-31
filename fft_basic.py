"""W1-T01：用单帧正弦信号验证 FFT 主峰检测。"""

from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")  # 直接保存图片，运行时无需图形界面。
import matplotlib.pyplot as plt

FS = 48_000  # 采样率，单位 Hz
N = 1024     # 每帧采样点数，也是 FFT 点数
F_IN = 440   # 正弦信号频率，单位 Hz
AMPLITUDE = 1.0
OUTPUT_DIR = Path(__file__).resolve().parent


def amplitude_spectrum(samples, fs):
    """计算单边幅度谱，返回频率坐标和对应的线性幅度。"""
    size = len(samples)
    window = np.hanning(size)  # 对称 Hann 窗，减小截断引起的旁瓣泄漏
    spectrum = np.fft.rfft(samples * window)
    frequencies = np.fft.rfftfreq(size, d=1 / fs)

    # 用窗系数之和补偿加窗增益，再合并正负频率的幅度。
    # 直流和偶数点 FFT 的奈奎斯特频点没有独立的负频率配对。
    amplitudes = np.abs(spectrum) / window.sum()
    amplitudes[1:(size + 1) // 2] *= 2
    return frequencies, amplitudes


def save_plot(frequencies, amplitudes, peak):
    """标出离散频点，红点表示主峰。"""
    fig, ax = plt.subplots(figsize=(9, 4.5), layout="constrained")
    visible = frequencies <= 2000
    ax.plot(frequencies[visible], amplitudes[visible], "o-", color="#16638a",
            markersize=4, linewidth=1.5)
    x, y = frequencies[peak], amplitudes[peak]
    ax.scatter(x, y, color="red", s=60, zorder=3)
    ax.annotate(f"Bin {peak}   /   {x:.3f} Hz", (x, y), xytext=(20, -3),
                textcoords="offset points", va="center", color="#b51b22")
    ax.set(xlim=(0, 2000), ylim=(0, max(1, y) * 1.05),
           xlabel="Frequency (Hz)", ylabel="Single-sided amplitude",
           title=f"{F_IN} Hz sine wave  |  {N}-point FFT with Hann window")
    ax.grid(alpha=0.2)
    fig.savefig(OUTPUT_DIR / "fft_spectrum.png", dpi=160)
    plt.close(fig)


def main():
    time = np.arange(N) / FS  # 第 n 个采样时刻为 n / FS 秒
    samples = AMPLITUDE * np.sin(2 * np.pi * F_IN * time)
    frequencies, amplitudes = amplitude_spectrum(samples, FS)
    peak = int(np.argmax(amplitudes))  # 在完整单边谱中查找，索引从 0 开始

    report = (
        f"采样率 = {FS} Hz\n"
        f"FFT 点数 = {N}\n"
        f"频率分辨率 = {FS / N:.3f} Hz\n"
        f"输入频率 = {F_IN} Hz\n"
        f"峰值索引 = {peak}\n"
        f"检测频率 = {frequencies[peak]:.3f} Hz\n"
        f"频率偏差（检测值减输入值） = {frequencies[peak] - F_IN:.3f} Hz\n"
    )
    save_plot(frequencies, amplitudes, peak)
    (OUTPUT_DIR / "fft_results.txt").write_text(report, encoding="utf-8")
    print(report, end="")


if __name__ == "__main__":
    main()

"""W1-T03：十二平均律音高映射，以及单音 FFT 链路验证。"""

import csv
import math
from dataclasses import dataclass
from numbers import Real
from pathlib import Path

NOTES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
OUTPUT = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Pitch:
    midi: int
    note: str  # 完整音名，例如 C#4
    octave: int
    reference_hz: float
    cents: float


def reference_frequency(n: int) -> float:
    return 440 * 2 ** ((n - 69) / 12)


def map_pitch(frequency: float) -> Pitch | None:
    """直接映射频率，不依赖 FFT。无效输入或超出 MIDI 范围时返回 None。"""
    if isinstance(frequency, bool) or not isinstance(frequency, Real):
        return None
    # 先用宽松范围排除极端值，避免除以 440 时下溢或转换溢出。
    if not reference_frequency(-1) < frequency < reference_frequency(128):
        return None
    m = 69 + 12 * math.log2(frequency / 440)
    # 消除中点附近的浮点舍入噪声，恰好在半音中点时取较高音。
    lower = math.floor(m)
    n = lower + 1 if m - lower >= 0.5 - 1e-12 else lower
    if not 0 <= n <= 127:
        return None
    octave = n // 12 - 1
    reference = reference_frequency(n)
    cents = 1200 * math.log2(frequency / reference)
    return Pitch(n, f"{NOTES[n % 12]}{octave}", octave, reference, cents)


def analyze_frame(samples):
    """返回状态、估计频率和音高。失败时不使用原始峰值替代插值结果。"""
    from fft_interpolation import estimate_frequency

    estimate = estimate_frequency(samples)
    if estimate.status != "ok":
        return estimate.status, None, None
    pitch = map_pitch(estimate.estimated_hz)
    if pitch is None:
        return "invalid_frequency", None, None
    return "ok", estimate.estimated_hz, pitch


CASES = (
    (220, "A3"), (reference_frequency(60), "C4"), (reference_frequency(64), "E4"),
    (435, "A4"), (440, "A4"), (445, "A4"), (880, "A5"),
)


def measure(input_hz, expected):
    import numpy as np
    from fft_basic import FS, N

    time = np.arange(N) / FS
    samples = np.sin(2 * np.pi * input_hz * time)
    status, freq, pitch = analyze_frame(samples)
    # 相对真实输入的误差保留方向，与相对标准音的偏差分开记录。
    error = 1200 * math.log2(freq / input_hz) if pitch else None
    passed = (pitch is not None and pitch.note == expected
              and (input_hz != 440 or abs(pitch.cents) <= 5))
    return {
        "input_hz": input_hz,
        "estimated_hz": freq,
        "midi": pitch.midi if pitch else None,
        "note": pitch.note if pitch else None,
        "octave": pitch.octave if pitch else None,
        "reference_hz": pitch.reference_hz if pitch else None,
        "deviation_cents": pitch.cents if pitch else None,
        "error_hz": freq - input_hz if pitch else None,
        "error_cents": error,
        "expected_note": expected,
        "status": status,
        "passed": passed,
    }


def save_plot(rows):
    from matplotlib import pyplot as plt

    labels = [f"{r['input_hz']:.2f}\n{r['note']}" for r in rows]
    fig, axes = plt.subplots(2, 1, figsize=(10, 6), sharex=True, layout="constrained")
    for ax, key, title, color in (
        (axes[0], "deviation_cents", "Deviation from nearest standard note", "#22618c"),
        (axes[1], "error_cents", "FFT estimation error relative to input", "#00786b"),
    ):
        values = [r[key] for r in rows]
        bars = ax.bar(labels, values, width=0.58, color=color)
        ax.bar_label(bars, fmt="%+.2f", padding=3)
        span = max(abs(v) for v in values) * 1.28
        ax.set(title=title, ylabel="Cents", ylim=(-span, span))
        ax.axhline(0, color="#344054", linewidth=0.9)
        ax.set_axisbelow(True)
        ax.grid(axis="y", alpha=0.2)
    axes[1].set_xlabel("Input frequency (Hz) and detected note")
    fig.savefig(OUTPUT / "pitch_error_comparison.png", dpi=150)
    plt.close(fig)


def main():
    rows = [measure(freq, expected) for freq, expected in CASES]
    with (OUTPUT / "pitch_results.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    if not all(row["passed"] for row in rows):
        raise SystemExit("Pitch check failed. See pitch_results.csv.")
    save_plot(rows)
    print(f"PASS: {len(rows)} tones")


if __name__ == "__main__":
    main()

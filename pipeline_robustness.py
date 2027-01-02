"""W1-T17：用冻结的单帧接口测量鲁棒性，保留全部输出和拒绝状态。"""

import csv
from collections import Counter
from dataclasses import dataclass
from statistics import mean, median

import numpy as np

from fixed_pipeline import analyze_frame
from pcm_model import FS, N, ROOT, SIGN_BIT, quantize
import matplotlib.pyplot as plt

SEED = 102417
FRAMES = 20


@dataclass(frozen=True)
class Condition:
    name: str
    amp: float = 0
    second_hz: int = 0
    second_amp: float = 0
    snr: int | None = None
    noise_rms: float = 0
    dc: float = 0


CONDITIONS = (
    *(Condition(f"tone_{a}", a) for a in (0.8, 0.1, 0.01, 0.001, 0.0001)),
    *(Condition(f"snr_{s}", 0.15, snr=s) for s in (40, 20, 10, 0)),
    *(Condition(f"harm_{a}_{b}", a, 880, b)
      for a, b in ((0.3, 0.15), (0.3, 0.3), (0.15, 0.3), (0.1, 0.6))),
    *(Condition(f"dual_{a}_{b}", a, 660, b)
      for a, b in ((0.45, 0.2), (0.3, 0.3), (0.2, 0.45))),
    Condition("silence"), Condition("dc", dc=0.25),
    Condition("noise_0.0001", noise_rms=0.0001), Condition("noise_0.001", noise_rms=0.001),
)


def rms(x):
    return float(np.sqrt(np.mean(x**2)))


def stimulus(c, frame):
    """按帧号独立重建。同一帧号跨工况共用相位和标准高斯噪声。"""
    rng = np.random.default_rng([SEED, frame])
    phi, psi = rng.uniform(0, 2 * np.pi, 2)
    t = np.arange(N) / FS
    clean = c.amp * np.sin(2 * np.pi * 440 * t + phi)
    clean += c.second_amp * np.sin(2 * np.pi * c.second_hz * t + psi) + c.dc
    level = c.noise_rms if c.snr is None else rms(clean) * 10**(-c.snr / 20)
    noise = rng.standard_normal(N)
    noise *= level / rms(noise)
    x = clean + noise
    # 在量化器限幅前检查，任何超范围样本均不能作为正常 SNR 测试。
    clipped = int(np.count_nonzero((x < -1) | (x > 1 - 1 / SIGN_BIT)))
    codes = quantize(x, 24)
    residual = rms(codes / SIGN_BIT - clean)
    actual = 20 * np.log10(rms(clean) / residual) if c.snr is not None else None
    meta = dict(case=c.name, frame=frame, seed=SEED, amp440_fs=c.amp,
                phase440_rad=phi if c.amp else None, second_hz=c.second_hz or None,
                second_amp_fs=c.second_amp, second_phase_rad=psi if c.second_hz else None,
                dc_fs=c.dc, noise_rms_fs=rms(noise), target_snr_db=c.snr,
                actual_snr_db=actual, input_peak_fs=float(max(abs(x))), clipped_samples=clipped)
    return codes, meta


def measure(c, frame):
    codes, row = stimulus(c, frame)
    result = analyze_frame(codes, trace=True)
    hz = result.frequency_mhz / 1000 if result.frequency_mhz is not None else None
    # 主峰偏离 440 Hz 与偏离最近输入分量分别报告。
    error = hz - 440 if hz is not None and c.amp else None
    nearest = None
    if error is not None:
        nearest = min(abs(error), abs(hz - c.second_hz)) if c.second_hz else abs(error)
    targets = ("A4", "E5") if c.second_hz == 660 else ("A4",) if c.amp else ()
    row.update(valid=result.valid, status=result.status, peak_index=result.peak_index,
               peak_power=int(result.power[1:].max()), frequency_hz=hz, note=result.note,
               cents=result.centi_cent / 100 if result.valid else None,
               target="/".join(targets) or None, hit=result.note in targets if targets else None,
               error_440_hz=error, nearest_abs_hz=nearest,
               peak_status=result.trace.peak.status, interpolation_status=result.trace.estimate.status,
               pitch_status=result.trace.pitch.status)
    return row


def distribution(values):
    return " ".join(f"{key}={count}" for key, count in sorted(Counter(values).items()))


def summarize(group):
    def average(field, absolute=False):
        values = [r[field] for r in group if r[field] is not None]
        return mean(map(abs, values) if absolute else values) if values else None

    peaks = [r["peak_power"] for r in group]
    snrs = [r["actual_snr_db"] for r in group if r["actual_snr_db"] is not None]
    return dict(case=group[0]["case"], frames=len(group), valid_rate=average("valid"),
                target=group[0]["target"], target_rate=average("hit"),
                notes=distribution(r["note"] for r in group if r["valid"]),
                statuses=distribution(r["status"] for r in group),
                frequency_count=sum(r["frequency_hz"] is not None for r in group),
                mae_440_hz=average("error_440_hz", True), mae_nearest_hz=average("nearest_abs_hz"),
                mean_cents=average("cents"), mean_abs_cents=average("cents", True),
                min_power=min(peaks), median_power=median(peaks), max_power=max(peaks),
                min_snr_db=min(snrs, default=None), max_snr_db=max(snrs, default=None),
                clipped_frames=sum(r["clipped_samples"] > 0 for r in group))


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def plot(path, groups):
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(13, 7), layout="constrained",
                                 gridspec_kw={"width_ratios": [1.35, 1]})
    labels = [c.name.replace("_", " ") for c in CONDITIONS]
    left = np.zeros(len(labels))
    for note, color in (("A4", "#087c72"), ("A5", "#d47726"), ("E5", "#4563a5"),
                        ("Other", "#ae5483"), ("Invalid", "#d9dfe5")):
        def category(row):
            if not row["valid"]:
                return "Invalid"
            return row["note"] if row["note"] in ("A4", "A5", "E5") else "Other"

        rates = np.array([100 * mean(category(r) == note for r in g) for g in groups])
        ax.barh(labels, rates, left=left, label=note, color=color, height=0.72)
        left += rates
    ax.invert_yaxis()
    ax.set(title="Output by condition  /  20 frames each", xlabel="All frames (%)", xlim=(0, 100))
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.07), ncol=5, fontsize=8)
    for group in groups:
        name = group[0]["case"]
        if name.startswith(("tone_0.00", "noise_")):
            bx.scatter([r["frame"] for r in group], [r["peak_power"] for r in group],
                       label=name.replace("_", " "), s=30)
    bx.set(yscale="log", xlabel="Paired frame index", ylabel="Peak power (code²)",
           title="Weak tones and noise  /  default minimum = 1", ylim=(0.7, None))
    bx.axhline(1, color="#333333", ls="--")
    bx.set_xticks(range(0, FRAMES, 2))
    bx.grid(alpha=0.2)
    bx.legend(loc="upper center", bbox_to_anchor=(0.5, -0.07), ncol=2, fontsize=8)
    fig.savefig(path, dpi=140)
    plt.close(fig)


def generate(output=ROOT):
    groups = [[measure(c, i) for i in range(FRAMES)] for c in CONDITIONS]
    rows = [r for g in groups for r in g]
    write_csv(output / "pipeline_robustness_results.csv", rows)
    write_csv(output / "pipeline_robustness_summary.csv", [summarize(g) for g in groups])
    plot(output / "pipeline_robustness_comparison.png", groups)
    print(f"{len(rows)} frames, {sum(r['clipped_samples'] for r in rows)} clipped samples")
    if any(r["clipped_samples"] for r in rows):
        raise ValueError("Clipping detected; inspect saved rows before interpreting SNR")
    return rows


if __name__ == "__main__":
    generate()

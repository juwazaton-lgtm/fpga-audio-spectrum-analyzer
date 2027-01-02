"""W1-T16：单帧定点音频黄金参考模型和可复现的逐级向量。"""

import csv
import json
from dataclasses import dataclass

import numpy as np

from fixed_dc_removal import remove_dc
from fixed_fft import fixed_fft
from fixed_interpolation import Estimate, integer, interpolate_peak
from fixed_peak_detection import Peak, detect_peak, power_spectrum
from fixed_pitch_mapping import FixedPitch, map_pitch
from fixed_window import apply_window, hann_q15
from pcm_model import FS, N, ROOT, SIGN_BIT, decode_word, encode_word, quantize, read_mem

GOLDEN_CASES = ("sine440", "biased440", "silence")


@dataclass(frozen=True)
class FrameTrace:
    pcm: np.ndarray
    dc_sum: int
    dc_mean: int
    dc_removed: np.ndarray
    window_product: np.ndarray
    windowed: np.ndarray
    fft_stages: list
    peak: Peak
    estimate: Estimate
    pitch: FixedPitch


@dataclass(frozen=True)
class FrameResult:
    valid: bool
    status: str
    spectrum: np.ndarray | None = None
    power: np.ndarray | None = None
    peak_index: int | None = None
    frequency_mhz: int | None = None
    midi: int | None = None
    note: str | None = None
    octave: int | None = None
    centi_cent: int | None = None
    trace: FrameTrace | None = None


def analyze_frame(samples, *, trace=False, min_power=1):
    """只接收已解码的 24 位有符号码。每帧独立，失败保留首个异常状态。"""
    # 在统一 dtype 之前检查混合列表，避免 True 被隐式转换成整数 1。
    values = np.asarray(samples, dtype=object)
    if values.shape != (N,) or any(
        not integer(v) or not -SIGN_BIT <= int(v) < SIGN_BIT for v in values
    ):
        return FrameResult(False, "invalid_input")
    pcm = values.astype(np.int64)
    total, mean, centered = remove_dc(pcm)
    product, windowed = apply_window(centered, hann_q15())
    stages = [] if trace else None
    spectrum = fixed_fft(windowed, trace=stages)
    power = power_spectrum(spectrum)
    peak = detect_peak(power, min_power)
    estimate = interpolate_peak(peak)
    pitch = map_pitch(estimate.estimated_mhz, estimate.status)

    status = next((s for s in (peak.status, estimate.status, pitch.status) if s != "ok"), "ok")
    details = None
    if trace:
        details = FrameTrace(pcm, total, mean, centered, product, windowed, stages,
                             peak, estimate, pitch)
    return FrameResult(pitch.valid, status, spectrum, power, peak.index,
                       estimate.estimated_mhz, pitch.midi, pitch.note, pitch.octave,
                       pitch.centi_cent, details)


def cases():
    for hz in (220, 440, 880, 1500):
        yield f"sine{hz}", quantize(np.sin(2 * np.pi * hz * np.arange(N) / FS), 24)
    path = ROOT / "test_vectors" / "dc_biased440.mem"
    yield "biased440", decode_word(read_mem(path), 24)
    yield "silence", np.zeros(N, dtype=np.int64)
    yield "dc", np.full(N, 123456, dtype=np.int64)


def summary(name, result):
    """CSV 与 JSON 共享同一组标量，空值表示该级没有可用输出。"""
    t = result.trace
    return dict(case=name, valid=result.valid, status=result.status,
                dc_sum=t.dc_sum, dc_mean=t.dc_mean, peak_status=t.peak.status,
                peak_index=result.peak_index, left=t.peak.left, peak_power=t.peak.power,
                right=t.peak.right, interpolation_status=t.estimate.status,
                raw_mhz=t.estimate.raw_mhz, curvature_q16=t.estimate.curvature_q16,
                delta_q16=t.estimate.delta_q16, frequency_mhz=result.frequency_mhz,
                pitch_status=t.pitch.status, midi=result.midi, note=result.note,
                octave=result.octave, centi_cent=result.centi_cent)


def export_frame(folder, result, row):
    folder.mkdir(parents=True, exist_ok=True)
    t = result.trace
    for key, codes in (("pcm", t.pcm), ("dc_removed", t.dc_removed),
                       ("windowed", t.windowed), ("fft_real", result.spectrum[:, 0]),
                       ("fft_imag", result.spectrum[:, 1])):
        words = encode_word(codes, 24)
        path = folder / f"{key}.mem"
        path.write_bytes("".join(f"{v:06X}\n" for v in words).encode("ascii"))
        np.testing.assert_array_equal(decode_word(read_mem(path), 24), codes)
    power = "".join(f"{v:012X}\n" for v in result.power)
    (folder / "power.mem").write_bytes(power.encode("ascii"))
    (folder / "status.json").write_bytes((json.dumps(row, indent=2) + "\n").encode("ascii"))


def generate(output=ROOT):
    rows = []
    for name, samples in cases():
        result = analyze_frame(samples, trace=True)
        row = summary(name, result)
        rows.append(row)
        if name in GOLDEN_CASES:
            export_frame(output / "test_vectors" / "e2e" / name, result, row)
    with (output / "fixed_pipeline_results.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return rows


if __name__ == "__main__":
    for item in generate():
        print(item["case"], item["status"], item["frequency_mhz"], item["note"],
              item["centi_cent"])

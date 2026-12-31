"""W1-T07：通用左对齐 PCM 参考模型，传输字固定为 24 位。"""

import csv
from pathlib import Path

import numpy as np

from fft_basic import FS, N
from pitch_mapping import analyze_frame

PRECISIONS = (18, 20, 24)
WORD_BITS = 24
SIGN_BIT = 1 << (WORD_BITS - 1)
WORD_MASK = (1 << WORD_BITS) - 1
ROOT = Path(__file__).resolve().parent


def scale_for(bits):
    """一个归一化满量程单位对应的整数码数。"""
    if not isinstance(bits, (int, np.integer)) or bits not in PRECISIONS:
        raise ValueError("PCM precision must be 18, 20 or 24 bits")
    return 1 << (int(bits) - 1)


def quantize(samples, bits):
    """归一化实数转有符号整数。舍入到最近整数，恰好半码时取偶数。"""
    scale = scale_for(bits)
    x = np.asarray(samples)
    if x.dtype.kind not in "iuf" or not np.all(np.isfinite(x)):
        raise ValueError("Expected finite real samples")
    # 先限幅避免极大值乘法溢出。正端只能表示到 1 - 1/scale。
    x = np.clip(x.astype(np.float64), -1.0, 1.0)
    codes = np.rint(x * scale)
    return np.clip(codes, -scale, scale - 1).astype(np.int64)


def checked_integers(values, low, high):
    values = np.asarray(values)
    if values.dtype.kind not in "iu" or np.any(values < low) or np.any(values > high):
        raise ValueError(f"Expected integers in [{low}, {high}]")
    return values.astype(np.int64)


def dequantize(codes, bits):
    """有符号整数码转回归一化浮点数。"""
    scale = scale_for(bits)
    return checked_integers(codes, -scale, scale - 1) / scale


def encode_word(codes, bits):
    """保留 B 位补码，左移至 D23 对齐，返回非负的 24 位字。"""
    scale = scale_for(bits)
    signed = checked_integers(codes, -scale, scale - 1)
    return (signed & (2 * scale - 1)) << (WORD_BITS - int(bits))


def decode_word(words, bits):
    """检查填充位，将 D23 符号扩展到 int64，再算术右移。"""
    scale_for(bits)
    shift = WORD_BITS - int(bits)
    words = checked_integers(words, 0, WORD_MASK)
    if np.any(words & ((1 << shift) - 1)):
        raise ValueError("Nonzero PCM padding bits")
    signed = np.where(words >= SIGN_BIT, words - (1 << WORD_BITS), words)
    return signed >> shift


def read_mem(path):
    """严格读取一帧，每行只允许六个十六进制字符。"""
    rows = path.read_text(encoding="ascii").splitlines()
    if len(rows) != N or any(len(row) != 6 or any(
        ch not in "0123456789abcdefABCDEF" for ch in row
    ) for row in rows):
        raise ValueError(f"Expected {N} six-digit hex words in {path}")
    return np.array([int(row, 16) for row in rows], dtype=np.int64)


def generate(output=ROOT):
    """输出向量并回读，用文件中的样本计算误差和音高。"""
    directory = output / "test_vectors"
    directory.mkdir(parents=True, exist_ok=True)
    time = np.arange(N) / FS
    samples = 0.8 * np.sin(2 * np.pi * 440 * time)
    rows = []
    for bits in PRECISIONS:
        codes = quantize(samples, bits)
        words = encode_word(codes, bits)
        path = directory / f"pcm440_{bits}bit.mem"
        path.write_bytes("".join(f"{word:06X}\n" for word in words).encode("ascii"))

        recovered = decode_word(read_mem(path), bits)
        if not np.array_equal(recovered, codes):
            raise ValueError(f"PCM round trip failed for {bits} bits")
        decoded = dequantize(recovered, bits)
        error = decoded - samples
        status, freq, pitch = analyze_frame(decoded)
        peak_error = float(np.max(np.abs(error)))
        rows.append({
            "bits": bits, "padding_bits": WORD_BITS - bits,
            "sample_rate_hz": FS, "samples": N, "input_hz": 440, "peak_fs": 0.8,
            "max_abs_error_fs": peak_error,
            "rmse_fs": float(np.sqrt(np.mean(error ** 2))),
            "estimated_hz": freq, "note": pitch.note if pitch else None,
            "cents": pitch.cents if pitch else None, "status": status,
            "passed": (status == "ok" and pitch is not None and pitch.note == "A4"
                       and abs(pitch.cents) <= 5 and peak_error <= 0.5 / scale_for(bits)),
        })

    with (output / "pcm_quantization_results.csv").open(
        "w", newline="", encoding="utf-8"
    ) as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return rows


if __name__ == "__main__":
    results = generate()
    for result in results:
        print(result["bits"], result["note"], result["cents"], result["passed"])
    if not all(row["passed"] for row in results):
        raise SystemExit("PCM verification failed. See pcm_quantization_results.csv.")

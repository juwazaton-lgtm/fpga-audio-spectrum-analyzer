"""W1-T14：离线生成 log2 ROM，在线用整数完成峰值插值。"""

from dataclasses import dataclass
from functools import lru_cache
from numbers import Integral

from fixed_butterfly import checked
from fixed_peak_detection import FS, N, ROOT, MAX_POWER, Peak

Q = 1 << 16
MIN_CURVATURE = Q // 8
BIN_MHZ = FS * 1000 // N
ROM = ROOT / "test_vectors" / "log2_q16.mem"


def generate_lut(path=ROM):
    """只用于离线制表，半码取偶。"""
    from math import log2

    codes = [round(log2(1 + j / 256) * Q) for j in range(256)]
    path.write_bytes("".join(f"{v:04X}\n" for v in codes).encode("ascii"))
    load_lut.cache_clear()


@lru_cache(maxsize=1)
def load_lut():
    lines = ROM.read_text("ascii").splitlines()
    if len(lines) != 256 or any(len(s) != 4 or any(
            c not in "0123456789abcdefABCDEF" for c in s) for s in lines):
        raise ValueError("Expected 256 four-digit hex ROM entries")
    return tuple(int(s, 16) for s in lines)


def unsigned(value, bits):
    if not 0 <= value < 1 << bits:
        raise OverflowError(f"{value} exceeds unsigned {bits}-bit range")
    return value


def integer(value):
    return isinstance(value, Integral) and not isinstance(value, bool)


def log2_q16(power):
    """移去最高位的 1，取紧随其后的 8 位，不足时低位补零。"""
    if not integer(power) or not 1 <= int(power) <= MAX_POWER:
        raise ValueError("Expected a positive unsigned 48-bit power")
    p = int(power)
    e = unsigned(p.bit_length() - 1, 6)
    fraction = p - (1 << e)
    j = unsigned(fraction >> (e - 8) if e >= 8 else fraction << (8 - e), 8)
    return unsigned((e << 16) + load_lut()[j], 22)


def round_div(num, den):
    """正分母，绝对值相除，最近整数，恰好一半时远离零。"""
    if not integer(num) or not integer(den) or den <= 0:
        raise ValueError("Expected integer numerator and positive integer denominator")
    num, den = int(num), int(den)
    unsigned(abs(num), 41)
    unsigned(den, 24)
    quotient, remainder = divmod(abs(num), den)
    if unsigned(remainder << 1, 25) >= den:
        quotient += 1
    return -quotient if num < 0 else quotient


@dataclass(frozen=True)
class Estimate:
    status: str
    raw_mhz: int | None = None
    curvature_q16: int | None = None
    delta_q16: int | None = None
    estimated_mhz: int | None = None


def interpolate_peak(peak: Peak):
    """使用 W1-T13 的峰值索引及三点功率。无效时不生成估计频率。"""
    if not isinstance(peak, Peak):
        return Estimate("invalid_peak")
    if peak.status not in ("ok", "boundary"):
        return Estimate(peak.status if peak.status in ("zero_power", "below_threshold")
                        else "invalid_status")
    if not integer(peak.index) or not 1 <= int(peak.index) <= N // 2:
        return Estimate("invalid_index")
    k = int(peak.index)
    raw = unsigned(k * BIN_MHZ, 25)
    if peak.status == "boundary" or k in (1, 511, 512):
        return Estimate("boundary", raw)

    powers = (peak.left, peak.power, peak.right)
    if any(not integer(p) or not 0 <= int(p) <= MAX_POWER for p in powers):
        return Estimate("invalid_power", raw)
    left, center, right = map(int, powers)
    if min(left, center, right) == 0:
        return Estimate("zero_power", raw)
    if center <= max(left, right):
        return Estimate("not_peak", raw)

    a, b, c = map(log2_q16, powers)
    curvature = checked(unsigned(b << 1, 23) - unsigned(a + c, 23), 24)
    if curvature < MIN_CURVATURE:
        return Estimate("low_curvature", raw, curvature)
    difference = checked(c - a, 23)
    # 舍入前检查真实偏移量，避免越界值被舍入回半个频点。
    if abs(difference) > curvature:
        return Estimate("offset_out_of_range", raw, curvature)
    numerator = checked(difference << 16, 39)
    denominator = unsigned(curvature << 1, 24)
    delta = checked(round_div(numerator, denominator), 17)
    if abs(delta) > Q // 2:
        return Estimate("offset_out_of_range", raw, curvature)
    position = unsigned((k << 16) + delta, 25)
    product = unsigned(position * BIN_MHZ, 41)
    mhz = unsigned(round_div(product, Q), 25)
    return Estimate("ok", raw, curvature, delta, mhz)


if __name__ == "__main__":
    generate_lut()

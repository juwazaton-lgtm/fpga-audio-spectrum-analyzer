"""W1-T15：离线半音边界表与在线整数音高映射。"""

from bisect import bisect_right
from dataclasses import dataclass
from functools import lru_cache

from fixed_butterfly import checked
from fixed_interpolation import Q, ROOT, integer, load_lut, round_div, unsigned

A4_MHZ = 440000
ROM = ROOT / "test_vectors" / "midi_boundaries_mhz.mem"
NOTES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


@dataclass(frozen=True)
class FixedPitch:
    valid: bool
    status: str
    midi: int | None = None
    note: str | None = None
    octave: int | None = None
    centi_cent: int | None = None


def generate_boundaries(path=ROM):
    """仅离线使用高精度十进制幂。地址 n 对应 MIDI n 的下界。"""
    from decimal import Decimal, ROUND_CEILING, localcontext

    with localcontext() as ctx:
        ctx.prec = 60
        words = []
        for n in range(129):
            exponent = Decimal(2 * n - 139) / 24
            edge = A4_MHZ * Decimal(2) ** exponent
            value = unsigned(int(edge.to_integral_value(rounding=ROUND_CEILING)), 24)
            words.append(f"{value:06X}\n")
    path.write_bytes("".join(words).encode("ascii"))
    load_boundaries.cache_clear()


@lru_cache(maxsize=1)
def load_boundaries():
    lines = ROM.read_text("ascii").splitlines()
    if len(lines) != 129 or any(len(s) != 6 or any(
            c not in "0123456789abcdefABCDEF" for c in s) for s in lines):
        raise ValueError("Expected 129 six-digit hex MIDI boundaries")
    limits = tuple(int(s, 16) for s in lines)
    if not limits[0] or any(a >= b for a, b in zip(limits, limits[1:])):
        raise ValueError("Boundaries must be positive and strictly increasing")
    return limits


def interpolated_log2_q16(mhz):
    """以 2^e 为分母保留全部余数，线性插值后才舍入到 Q16。"""
    if not integer(mhz) or not 1 <= int(mhz) < 1 << 24:
        raise ValueError("Expected positive unsigned 24-bit mHz")
    f = int(mhz)
    e = unsigned(f.bit_length() - 1, 5)
    base = unsigned(1 << e, 24)
    scaled = unsigned((f - base) << 8, 32)
    j, remainder = divmod(scaled, base)
    unsigned(j, 8)
    unsigned(remainder, 23)
    lut = load_lut()
    left = lut[j]
    right = lut[j + 1] if j < 255 else Q
    slope = unsigned(right - left, 9)
    product = unsigned(slope * remainder, 32)
    fraction = unsigned(left + round_div(product, base), 17)
    # 最后一段可能舍入到 65536。用加法允许向指数进位。
    return unsigned((e << 16) + fraction, 21)


def map_pitch(mhz, status):
    """接收 W1-T14 的 estimated_mhz 和 status。无效时所有音高字段留空。"""
    if not isinstance(status, str) or status != "ok":
        return FixedPitch(False, "invalid_upstream")
    if not integer(mhz) or not 0 < int(mhz) < 1 << 25:
        return FixedPitch(False, "invalid_frequency")
    f = int(mhz)
    limits = load_boundaries()
    if not limits[0] <= f < limits[-1]:
        return FixedPitch(False, "out_of_range")
    midi = unsigned(bisect_right(limits, f) - 1, 7)
    octave = checked(midi // 12 - 1, 5)

    diff = checked(interpolated_log2_q16(f) - interpolated_log2_q16(A4_MHZ), 22)
    log_term = checked(diff * 120000, 39)
    semitones = checked(midi - 69, 8)
    note_term = checked((semitones * 10000) << 16, 37)
    numerator = checked(log_term - note_term, 40)
    deviation = checked(round_div(numerator, Q), 14)
    return FixedPitch(True, "ok", midi, f"{NOTES[midi % 12]}{octave}", octave, deviation)


if __name__ == "__main__":
    generate_boundaries()

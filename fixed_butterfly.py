"""W1-T11：1024 点正变换的旋转因子 ROM 和单个定点 DIT 蝶形。"""

import cmath
import csv
import math
import random
from fractions import Fraction
from numbers import Integral
from pathlib import Path

ROOT = Path(__file__).resolve().parent
N = 1024
Q = 1 << 15
FULL_SCALE = 1 << 23
SEED = 102411


def q15(value):
    """离线量化，恰好半码时取偶数，+1 饱和到 0x7FFF。"""
    return max(-Q, min(Q - 1, round(value * Q)))


def twiddles():
    """依地址 k 生成 W_N^k 的实部、虚部整数码。"""
    table = []
    for k in range(N // 2):
        angle = math.tau * k / N
        table.append((q15(math.cos(angle)), q15(-math.sin(angle))))
    return table


def input_pair(pair, bits):
    """验证有符号实、虚部。先转为 Python 整数，避免小类型乘法回绕。"""
    try:
        real, imag = pair
    except (TypeError, ValueError) as exc:
        raise ValueError("Expected a real/imaginary pair") from exc
    limit = 1 << (bits - 1)
    for code in (real, imag):
        if isinstance(code, bool) or not isinstance(code, Integral):
            raise ValueError("Expected integer components")
        if not -limit <= int(code) < limit:
            raise ValueError(f"Expected signed {bits}-bit components")
    return int(real), int(imag)


def checked(code, bits):
    """每次运算后先检查，再交给下一级。禁止饱和、截位或回绕。"""
    limit = 1 << (bits - 1)
    if not -limit <= code < limit:
        raise OverflowError(f"{code} exceeds signed {bits}-bit range")
    return code


def butterfly(a, b, w):
    """纯整数核心。输入为 (实部, 虚部)，返回 (A+BW, A−BW)。"""
    ar, ai = input_pair(a, 24)
    br, bi = input_pair(b, 24)
    wr, wi = input_pair(w, 16)

    rr = checked(br * wr, 40)
    ii = checked(bi * wi, 40)
    ri = checked(br * wi, 40)
    ir = checked(bi * wr, 40)
    # 复乘先合并交叉项，再一次性移除 Q1.15 的 15 个小数位。
    real = checked(rr - ii, 41)
    imag = checked(ri + ir, 41)
    tr = checked(real >> 15, 26)
    ti = checked(imag >> 15, 26)
    plus = checked(ar + tr, 27), checked(ai + ti, 27)
    minus = checked(ar - tr, 27), checked(ai - ti, 27)
    return plus, minus


def cases():
    lo, hi = -FULL_SCALE, FULL_SCALE - 1
    yield "zero", 0, (0, 0), (0, 0)
    yield "negative_shift", 0, (0, 0), (-1, 1)
    yield "positive_full", 0, (hi, hi), (hi, hi)
    yield "negative_full", 256, (lo, lo), (lo, lo)
    rng = random.Random(SEED)
    for k in range(N // 2):
        yield "extreme", k, (hi, lo), (lo, hi)
        ar, ai, br, bi = (rng.randint(lo, hi) for _ in range(4))
        yield "random", k, (ar, ai), (br, bi)


def measure(name, k, a, b, w):
    """两套参考均不执行整数移位，按四个输出分量分别统计绝对误差。"""
    plus, minus = butterfly(a, b, w)
    actual = plus + minus

    # 参考一用精确有理数表示 ROM 值，保留乘法的所有小数。
    c, s = (Fraction(v, Q) for v in w)
    u = b[0] * c - b[1] * s
    v = b[1] * c + b[0] * s
    exact = (a[0] + u, a[1] + v, a[0] - u, a[1] - v)

    # 参考二直接由地址计算理想复指数，不读 ROM。
    rotated = complex(*b) * cmath.exp(-2j * math.pi * k / N)
    p, m = complex(*a) + rotated, complex(*a) - rotated
    ideal = (p.real, p.imag, m.real, m.imag)
    row = dict(case=name, k=k, ar=a[0], ai=a[1], br=b[0], bi=b[1], wr=w[0], wi=w[1])
    for label, value in zip(("plus_r", "plus_i", "minus_r", "minus_i"), actual):
        row[label] = value
    for key, reference in (("rom", exact), ("ideal", ideal)):
        errors = [abs(y - ref) for y, ref in zip(actual, reference)]
        for label, error in zip(("plus_r", "plus_i", "minus_r", "minus_i"), errors):
            row[f"{key}_{label}_err_lsb"] = float(error)
        row[f"{key}_max_lsb"] = float(max(errors))
        row[f"{key}_max_fs"] = float(max(errors)) / FULL_SCALE
    row["passed"] = row["rom_max_lsb"] < 1 and row["ideal_max_lsb"] <= 513
    return row


def generate(output=ROOT):
    folder = output / "test_vectors"
    folder.mkdir(parents=True, exist_ok=True)
    table = twiddles()
    for index, part in enumerate(("real", "imag")):
        path = folder / f"twiddle_{part}_q15.mem"
        text = "".join(f"{pair[index] & 0xFFFF:04X}\n" for pair in table)
        path.write_bytes(text.encode("ascii"))

    rows = [measure(name, k, a, b, table[k]) for name, k, a, b in cases()]
    with (output / "fixed_butterfly_results.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return rows


if __name__ == "__main__":
    results = generate()
    print(f"{len(results)} butterflies completed without overflow")
    for ref in ("rom", "ideal"):
        worst = max(results, key=lambda row: row[f"{ref}_max_lsb"])
        print(ref, worst["case"], worst["k"], worst[f"{ref}_max_lsb"], "LSB",
              worst[f"{ref}_max_fs"], "FS")
    if not all(row["passed"] for row in results):
        raise SystemExit("Component error exceeds limit")

"""W1-T10：迭代式基 2 时间抽取 FFT。正变换不缩放，不做预处理。"""

import cmath
import math

import numpy as np


def bit_reversed_indices(n):
    """用固定宽度的二进制下标反转生成置换表，保留前导零。"""
    if isinstance(n, bool) or not isinstance(n, (int, np.integer)):
        raise ValueError("Length must be an integer")
    n = int(n)
    if n < 1 or n & (n - 1):
        raise ValueError("Length must be a positive power of two")

    indices = np.zeros(n, dtype=np.intp)
    # 反转 i 的低位后放到最高位，其余位沿用 i//2 的反转结果。
    for i in range(1, n):
        indices[i] = (indices[i >> 1] >> 1) | ((i & 1) * (n >> 1))
    return indices


def radix2_fft(samples, *, trace=None):
    """返回自然顺序的完整复数频谱。可传入空列表保存重排和各级快照。"""
    x = np.asarray(samples)
    if x.ndim != 1 or x.dtype.kind not in "iufc":
        raise ValueError("Expected a one-dimensional real or complex numeric vector")
    n = x.size
    order = bit_reversed_indices(n)
    data = x[order].astype(np.complex128, copy=False)
    if not np.isfinite(data).all():
        raise ValueError("Samples must be finite")
    if trace is not None:
        trace.append(data.copy())

    # 每级的各组复用同一组旋转因子，组长逐级翻倍。
    size = 2
    while size <= n:
        half = size // 2
        twiddles = [cmath.exp(-2j * math.pi * j / size) for j in range(half)]
        for start in range(0, n, size):
            for j, w in enumerate(twiddles):
                a = start + j
                b = a + half
                # 写回前取出两个输入，避免覆盖仍需使用的数据。
                u = data[a]
                v = w * data[b]
                data[a] = u + v
                data[b] = u - v
        if trace is not None:
            trace.append(data.copy())
        size *= 2
    return data

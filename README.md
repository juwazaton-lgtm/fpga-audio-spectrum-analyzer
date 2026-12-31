# FPGA 实时音频频谱分析仪

## W1-T03 · 音高映射与音分偏差

### 复现实验

在仓库根目录用 Python 3.11 或更高版本运行。已有前两次实验环境时，只需执行最后两行。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -v
.\.venv\Scripts\python.exe pitch_mapping.py
```

测试命令同时运行历史测试和 [音高测试](test_pitch_mapping.py)。[实验脚本](pitch_mapping.py) 写入 [七组实测数据](pitch_results.csv)，全部通过后生成下图。任一组未通过则以非零退出码结束。

![上图显示相对标准音的偏差，下图显示相对真实输入的估计误差](pitch_error_comparison.png)

### 十二平均律与独立接口

每个八度分为 12 个半音，每个半音为 100 cents。A4 对应 440 Hz 和 MIDI 69。独立函数 `map_pitch(frequency)` 只使用 Python 标准库，可直接接收以 Hz 表示的频率。

```python
from pitch_mapping import map_pitch

pitch = map_pitch(440.0)
if pitch is not None:
    print(pitch.midi, pitch.note, pitch.octave, pitch.reference_hz, pitch.cents)
```

1. 计算连续音高 `m = 69 + 12 * log2(f / 440)`。取最近整数 n，恰好在两个半音的几何平均频率时选较高音。为抵消浮点误差，距中点不超过 1e-12 个半音时按中点处理。
2. 用 `n % 12` 从 C 开始查音名，变化音统一写成升号形式。八度为 `n // 12 - 1`，所以 MIDI 71 为 B4，72 为 C5。
3. 标准频率为 `f_ref = 440 * 2 ** ((n - 69) / 12)`。偏差为 `cents = 1200 * log2(f / f_ref)`，正值偏高，负值偏低。

非正数、非有限值、非实数或舍入后超出 MIDI 0～127 的频率返回 None。完整链路调用 `analyze_frame(samples)`。静音、无效帧或插值失败时保留上游状态，频率与音高均返回 None。上游报告成功但频率无法映射时返回 `invalid_frequency`。CSV 对无效估计留空，`status` 记录链路状态，`passed` 记录验收结论。

### 两类验证与结果解读

- **独立映射**。直接输入标准频率，验证 A4、C4、C#4、B4 到 C5 的八度切换、MIDI 两端、半音中点和 ±25 cents。此组不经过 FFT。
- **完整链路**。对每个频率生成幅度 1、初相位 0 的单帧正弦波，复用 W1-T02 的 48000 Hz 采样、1024 点去均值、Hann 窗、实数 FFT 与对数幅度三点插值，再映射音高。七组依次识别为 A3、C4、E4、A4、A4、A4、A5。仅 440 Hz 额外要求绝对偏差不超过 5 cents，实测 +2.410 cents。

CSV 的 `deviation_cents` 以标准音为基准。`error_hz` 为估计频率减输入频率，`error_cents` 为 `1200 * log2(estimated_hz / input_hz)`。例如 435 Hz 估计为 435.746815 Hz，相对 A4 偏低 16.816 cents，相对实际输入却偏高 2.970 cents。图中两幅子图的纵轴范围不同。

音分衡量频率比，相同的 Hz 偏差在低频处对应更大的音分误差。220 Hz 识别为 A3，估计误差为 −5.822 cents。单峰算法在强谐波或多音输入下可能选中其他频率，本次结果仅验证理想单音。

---


## W1-T02 · 三点峰值插值与频率精度验证

在仓库根目录运行以下 PowerShell 命令。使用 Python 3.11 或更高版本。已有 W1-T01 虚拟环境时只需执行最后两行。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe fft_interpolation.py
```

[自动化测试](test_fft_interpolation.py) 检查六组单音及异常输入。[实验脚本](fft_interpolation.py) 重新生成 [完整数据](fft_interpolation_results.csv) 和下图。任一单音估计无效或绝对误差超过 1 Hz，脚本会以非零退出码结束。两条命令均保留 W1-T01 的结果文件。

### 从离散峰值估计频率

每帧取 1024 个样本，采样率为 48000 Hz。先减去帧均值，再复用 `fft_basic.amplitude_spectrum` 加对称 Hann 窗并计算单边幅度谱。FFT 不补零。跳过直流，在索引 1 至 512 中找幅度最大的频点 k。

主瓣顶部的对数幅度曲线可用抛物线近似。设 A 为单边幅度，取三个横坐标 −1、0、1，对应的纵坐标分别为相邻三点的自然对数幅度。通过三点确定抛物线，令导数为零，得到顶点相对于 k 的偏移量 delta。

```text
alpha = ln(A[k - 1])
beta  = ln(A[k])
gamma = ln(A[k + 1])
delta = 0.5 * (alpha - gamma) / (alpha - 2 * beta + gamma)
raw_hz = k * FS / N
estimated_hz = (k + delta) * FS / N
```

左右幅度相等时，非平坦峰的偏移为零。右侧幅度更大时，顶点向高频方向移动。以 440 Hz 为例，原始峰值为 421.875 Hz，插值后为 440.612879 Hz。

### 测试方法与结果

分别生成 220、440、445、880、1000、1500 Hz 的理想单音，每个信号幅度为 1、初相位为 0。两种方法共用同一帧频谱。CSV 记录输入频率、两种频率估计、各自与输入频率之差的绝对值、估计状态和通过标志。按未舍入的插值误差判定是否通过。

六组全部通过，最大插值误差为 0.738617 Hz（220 Hz）。1500 Hz 正好对应索引 32，原始误差为零，插值误差约为 4.96 × 10⁻⁷ Hz。图中数值保留四位小数，上下图纵轴刻度不同。

![六组单音插值前后绝对误差对比，红色虚线表示 1 Hz 上限](fft_interpolation_comparison.png)

### 防护与局限

只有 `status == "ok"` 时才使用 `estimated_hz`。失败时返回 None，CSV 中相应字段留空。测试还验证给 440 Hz 单音叠加常量 10 后估计不变，并用直流占优的模拟频谱检查搜索范围。

| 状态 | 触发条件 |
| --- | --- |
| invalid_frame | 帧长度或形状错误，或含非有限值 |
| silence | 去均值后最大绝对值不超过 1e-12，包括静音和纯直流 |
| boundary | 索引 0、512 缺少邻点。索引 1、511 的邻点涉及未加倍的单边谱端点，也保守拒绝 |
| invalid_amplitude | 三点含非正值或非有限值，无法安全取对数 |
| flat_peak | 分母绝对值不超过 1e-12，顶点位置不可靠 |
| not_peak | 中心幅度小于任一邻点 |

频点间距仍为 46.875 Hz。插值改善孤立单音的峰值定位，无法分开已重叠的主瓣。噪声、谐波及帧内频率变化可能改变最大峰或主瓣形状。六组测试的误差上限只适用于所测信号。

### 对 FPGA 移植的意义

这组浮点结果可用于核对定点实现的峰值索引、偏移方向和频率误差。逐帧去均值需要先累加再处理样本，设计时要考虑帧缓存和累加器位宽。找到主峰后仅需对三个幅度求对数。后续可评估查表精度、除法舍入和溢出，并根据量化步长重新设定静音与分母阈值。硬件输出也应携带有效标志。

---

## W1-T01 · Python FFT 基础算法验证

用一帧幅度为 1、频率为 440 Hz 的正弦信号验证浮点 FFT，作为后续定点计算的对照。

## 运行

在项目目录打开 PowerShell，使用 Python 3.11 或更高版本。若 python 未加入 PATH，可将第一条命令中的 python 换成解释器完整路径。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe fft_basic.py
```

程序在终端打印结果，同时在脚本所在目录保存 UTF-8 文本 [fft_results.txt](fft_results.txt) 和 [fft_spectrum.png](fft_spectrum.png)。再次运行会覆盖这两个文件。

## 实验原理

1. **采样**。采样率 Fs = 48000 Hz，每帧 N = 1024 点，时长约 21.33 ms。第 n 个样本为 x[n] = sin(2π × 440 × n / Fs)，n 从 0 到 1023。
2. **加窗**。用 NumPy 的 `np.hanning(N)` 生成对称 Hann 窗。窗系数 w[n] = 0.5 − 0.5 cos(2πn / (N − 1))。逐点相乘使帧两端平滑降至零，降低旁瓣泄漏，代价是主瓣变宽。
3. **实数 FFT**。`rfft` 利用实信号频谱的共轭对称性，保留从直流到 24000 Hz 的 513 个频点。索引 k 对应频率 k × Fs / N。
4. **单边幅度谱**。将 FFT 结果取模，除以窗系数之和以补偿窗增益。索引 1 到 511 的幅度乘 2，直流和奈奎斯特频点保持原值。输入频率偏离频点中心时，能量分散到相邻频点，最大幅度可能小于 1。
5. **主峰检测**。用 `np.argmax` 在全部 513 个幅度中找最大值。图中仅显示 0～2000 Hz，红点标出主峰。连线便于阅读，检测只使用离散频点。

## 为什么检测到 421.875 Hz

频率分辨率 Δf = 48000 / 1024 = **46.875 Hz**。440 / Δf ≈ 9.387，说明一帧包含非整数个周期。440 Hz 落在第 9 个频点（421.875 Hz，索引从 0 开始）和第 10 个频点（468.750 Hz）之间，离索引 9 更近。

本次实测最大幅度位于索引 **9**，检测频率为 **421.875 Hz**，比输入低 **18.125 Hz**。Hann 窗能降低旁瓣泄漏，但不会改变频点间距。直接取最大值只能报告频点中心频率。

![单边幅度谱，红点为主峰](fft_spectrum.png)

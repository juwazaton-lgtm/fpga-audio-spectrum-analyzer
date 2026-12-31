# PUI 技术咨询草稿 · 未发送

需回复的项目按优先级排列。资料依据见[审查报告](pui_electrical_review.md)中的 P、E、A。两个版本内容相同，待批准后择一使用。

## 中文稿

**主题　DMM-4026-B-I2S-R 在 3.3 V 下的直流保证值与单麦 48 kHz I²S 时序**

PUI Audio 技术支持团队，您好！

我们计划在自研 PCB 上使用一颗 DMM-4026-B-I2S-R 裸片，连接 Gowin GW1NR-9 的 LVCMOS33 接口。拟用 3.3 V、LR 低、CONFIG 拉地、SD 对地 100 kΩ，主机连续输出 3.072 MHz SCK 和 48 kHz WS，每帧两个 32 位槽。已查阅裸片及 EB-R 评估板 Rev A（2021-05-26）。烦请提供最新受控规格书、勘误和以下量产保证值，并注明电压、温度及负载条件。

1. 裸片第 1 页工作范围 1.5～3.6 V 与第 6 页 1.62～3.63 V 如何适用？请给出 VDD、全部 I/O、注入电流的绝对最大额定值、过冲容限、掉电输入限制与上电次序。
2. 请分别给出 SCK、WS、LR、CONFIG 的 VIH(min)、VIL(max)、输入漏电与电容，以及 SD 的 VOH(min)、VOL(max)、对应 IOH/IOL 和高阻漏电。140 pF 是最大负载、典型值还是测试条件？18 ns TDV 在何种负载下保证？单麦是否需要数据串阻？
3. 单颗能否使用上述 64 拍帧并仅读左槽？32 位单声道字是否指一个槽？CONFIG 能否直接接地，若需电阻请提供范围及上电采样窗口。LR 是否须保持固定？
4. 请提供逐位时序图。WS 下降后第一次 SCK 上升沿记为 0，是否应在第 1～24 个上升沿读取 D23～D0，D23～D6 为补码数据、D5～D0 固定为零？请说明每位推出边沿、最小和最大延迟、保持时间、输出使能及三态释放时间，尤其是左槽尾部与整个右槽。
5. 第 3 页 THWCLK 的 32/BCLK 从哪个边沿起算？如何同时满足 20 ns 建立时间和 32 拍半帧？单麦应采用哪种模式？请解释正常时钟上限 4.096 MHz 与表中 12.288 MHz 的适用范围，以及 500 ps RMS 抖动的定义。
6. 初次上电及唤醒的 20 ms 是否为最大值？请给出计时起点、首个有效采样与完全稳定的最坏等待时间，以及停钟和重新起钟要求。

谢谢！

## English draft

**Subject — DMM-4026-B-I2S-R DC limits at 3.3 V and single-mic timing at 48 kHz**

Dear PUI Audio Technical Support,

We are evaluating one bare DMM-4026-B-I2S-R on a custom PCB with a Gowin GW1NR-9 LVCMOS33 host. We propose 3.3 V, LR low, CONFIG pulled to ground, a 100 kΩ SD pull-down, continuous 3.072 MHz SCK and 48 kHz WS with two 32-bit slots per frame. We reviewed Rev A of the microphone and EB-R evaluation board data sheets dated May 26, 2021. Please share the current controlled specifications, errata and guaranteed limits over voltage, temperature and load.

1. How should we reconcile 1.5–3.6 V on page 1 with 1.62–3.63 V on page 6? Please provide absolute maximum ratings for VDD, all I/Os and injection currents, transient limits, power-off input limits and required sequencing.
2. Please specify VIH(min), VIL(max), leakage and capacitance for SCK, WS, LR and CONFIG, plus SD VOH(min), VOL(max), corresponding IOH/IOL and high-impedance leakage. Is 140 pF a maximum, typical value or test load? What load applies to the 18 ns TDV limit? Is SD series termination required for one mic?
3. Can one device use this 64-clock frame with only the left slot captured? Does the 32-bit mono word refer to one slot? May CONFIG be grounded directly? If a resistor is required, what range and sampling window apply? Must LR remain fixed?
4. Please supply a bit-level timing diagram. Numbering the first SCK rising edge after WS falls as zero, should we capture D23 through D0 on rising edges 1 through 24, with signed two’s-complement data in D23 through D6 and zeros in D5 through D0? Please specify the launch edge, minimum and maximum delays, hold time, output enable and release timing, including the left-slot tail and unselected right slot.
5. Which edge starts the 32/BCLK THWCLK interval on page 3? How do we satisfy both 20 ns setup and a 32-clock half-frame? Which mode applies to one mic? Please clarify the 4.096 MHz normal-mode ceiling versus the 12.288 MHz table entry and the definition of 500 ps RMS jitter.
6. Are the 20 ms cold-start and wake figures guaranteed maxima? Please specify the timing origin, worst-case delays to first valid data and full settling, and clock stop/restart requirements.

Thank you for your help.

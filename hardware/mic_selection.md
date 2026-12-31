# W1-T05 · 数字 MEMS 麦克风替代选型

2026-12-31（北京时间）公开资料快照｜供导师决策，未定料、未询单锁价、未变更 [INMP441 Rev A](frontend_design.md)。

**首选送审 PUI Audio DMM-4026-B-I2S-R，备用 TDK InvenSense MMICT5848-00-012。当前不能确认整项目在 200 元内完成。** 首选保留 3.3 V 供电方案的可能性，且能查到小批裸片。备用的在产依据更强，需补充 1.8 V 电源。若必须保留完整 24 位数据精度，首选的 18 位精度不满足，应优先复审 TDK。24 位传输不保证 24 位声学有效分辨率。

[参数与采购证据 CSV](mic_comparison.csv) · [费用明细 CSV](cost_estimate.csv) · [放行清单](procurement_checklist.md)

## 技术筛选

保留 Tang Nano 9K 作主机、单麦底部进音、左声道和 I²S。目标 WS 48 kHz，每帧两个 32 位槽，SCK 为 3.072 MHz。只取左槽，不增加模拟放大或外置 ADC。以下均按裸芯片评估。

|候选|48 kHz 与传输|声学指标与判定|
|---|---|---|
|[PUI DMM-4026-B-I2S-R](https://puiaudio.com/file/specs-DMM-4026-B-I2S-R.pdf)|正常 2.048～4.096 MHz，24 位中低 6 位补零。厂表列 48 kHz 通带 18 kHz|64 dBA，标称 20 Hz～20 kHz。厂表灵敏度 −26±1 dB 的参考写作 1 V/Pa，须澄清数字满量程定义，不直接与 dBFS 比高低。|
|[TDK T5848](https://datasheet.lcsc.com/datasheet/pdf/d238399e4bf2efa674db85db7a27f06b.pdf?productCode=C20344623)|高质量模式 2.0～3.7 MHz、64 拍、24 位；低功耗模式 48 拍，不选|−37±1 dBFS，68 dBA，低频 −3 dB 为 27 Hz，标称上端 18 kHz。须重新标定幅度与噪声门限。|
|[敏芯微 MSM261S4030H0，DS-050 v1.4 镜像](https://image.lceda.cn/attachments/2025/9/31PV0dL2oOLUgdqvjssAx4fWgHc9hcEsFSwGiSwd.pdf)|24 位、64 拍，标出 3.072 MHz，但时序表 WS 同时列 7.8 kHz，与比值不符。48 kHz 待厂商确认|−26±1 dBFS，规格表 57 dBA。频响见第 4 页典型曲线，未据图推定保证范围。暂缓。|
|[Knowles SPH0645LM4H-1-8](https://www.knowles.com/docs/default-source/default-document-library/sph0645lm4h-1-datasheet.pdf)|1.024～4.096 MHz、64 拍、24 位容器、18 位精度；包装表后缀 8|−26±1 dBFS，65 dBA，频响见图 3。[贸泽标注 Obsolete](https://www.mouser.com/en/ProductDetail/Syntiant/SPH0645LM4H-1-8?qs=TuK3vfAjtkXP9L009Fh60A%3D%3D)，排除。|
|[Knowles SPH0655LM4H-1-8](https://www.knowles.com/docs/default-source/default-document-library/sph0655lm4h-1_cornell_ii_datasheet9e1e1c731dff6ddbb37cff0000940c19.pdf)|正常 1.1～4.8 MHz，单比特 PDM，无 WS。即使使用同频时钟仍需抽取滤波|[Syntiant 产品表](https://www.syntiant.com/platform/sensors-and-microphones/mems/)列 −37±1 dBFS、66 dBA、低频滚降 25 Hz。[Rev E 镜像](https://www.mouser.com/catalog/specsheets/knowles_10162023_sph0655lm4h_1_cornell_ii_datasheet_2.pdf)给出五端定义。接口不符，排除。|

## 替换影响与判定条件

- **PUI**。[产品页](https://puiaudio.com/product/microphones/DMM-4026-B-I2S-R)有该型号，[DigiKey](https://www.digikey.com/en/products/detail/pui-audio-inc/DMM-4026-B-I2S-R/11587483)标为 Active，未取得原厂长期供货承诺。按手册首页和引脚表的交集取 1.62～3.6 V。七端 4 × 3 × 1 mm，底部声口标称 Ø0.25 mm。LR、CONFIG 接地，VDD 就近 100 nF，SD 下拉 100 kΩ。取消原 CHIPEN，重新核对数据串阻、上电及声孔环，不能套用九端封装。厂表分写单声道 32 位与双声道 64 位，须确认单麦仍送双槽时高阻区和采样边沿。
- **电平审查**。按 [GW1NR 表 3-12](https://cdn.gowinsemi.com.cn/DS117E.pdf#page=60) 的 LVCMOS33 标称 4 mA 档，主机高/低输出保证值为 2.90/0.40 V，输入门限为 2.0/0.8 V。PUI 需证明 VIH 要求不高于 2.90 V、VIL 允许值不低于 0.40 V，且 SD 在实际负载满足接收门限并留裕量。公开手册未确认完整直流保证值，不能仅凭供电范围批准直连。
- **TDK**。[原厂产品页](https://www.invensense.tdk.com/en-us/products/microphone/t5848)显示 Production。[DS-000479](https://invensense.tdk.com/wp-content/uploads/2024/04/DS-000479-T5848-Datasheet-v1.0.pdf) 表 6、10 和 §6.3 要求按 1.62～1.98 V 域设计。拟由 3.3 V 经独立稳压供电，LR 接地，禁用声活动检测时 WAKE、THSEL 不接，100 nF X7R 和 100 kΩ 下拉。按 [3674 图纸](https://dl.sipeed.com/TANG/Nano%209K/2_Schematic/Tang_nano_9K_3674_schematics.pdf) 优先评估空闲 BANK3 的 LVCMOS18，禁止用 3.3 V 时钟直驱。名义 1.80 V 时 SD 高低限 1.26/0.54 V（0.5 mA），对应主机门限 1.17/0.63 V，静态裕量各仅 90 mV。反向按 4 mA 档为 1.40/0.40 V，裕量各 230 mV。两路电源容差、可用脚和启动顺序未核实，必要时增加方向固定的电平转换并重算成本。
- **敏芯微**。[当前产品表](https://en.memsensing.com/product/176.html)未见 H0，不能由此断言停产。[C2840615](https://jlcpcb.com/partdetail/3020642-MSM261S4030H0R/C2840615) 对应 H0R，库列 61 dB、1.25 mm 高，H0 手册为 57 dBA、1.05 mm。禁止共用结论或代换。H0 的 2 脚 NC，CHIPEN 拉高，去耦需 100 nF 并 10 µF。
- 所有方案须重做符号和封装核对，复查声孔、钢网、地环及方向。TDK 商城简写 3.5 × 2.5 mm 与手册 3.50 × 2.65 mm 有差异，建库按原厂机械图。保留 HDMI 和 UART，未指定 GPIO，27 MHz 到位时钟的实现仍待验证。

## 裸片采购证据

查询日同上。网页及搜索索引可能滞后。国内立创商城和嘉立创下单系统的**实际可贴库存、单价、起购量、备损及工艺放行均待核实**。海外 JLCPCB 库列为 SMT 不代表国内有料。下表的零售参考来自独立渠道，未登录下单或预订。

|器件与国内编号|贴装线索|其他渠道快照|
|---|---|---|
|PUI [C3171792](https://item.szlcsc.com/3733729.html)|[海外库](https://jlcpcb.com/partdetail/PUI_Audio_Inc-DMM_4026_B_I2SR/C3171792)经济/标准型，高难度。另号 [C2875567](https://jlcpcb.com/partdetail/JIALICHUANGSMT-DMM_4026_B_I2SR/C2875567) 检索显示 0，不合并|[贸泽中国 665-DMM-4026-B-I2S-R](https://www.mouser.cn/zh/ProductDetail/PUI-Audio/DMM-4026-B-I2S-R?qs=zhx2xqPtQQxBuLVw%2Fwt86Q%3D%3D)，357 颗，1 颗起，含税 ¥27.1313/颗|
|TDK [C20344623](https://item.szlcsc.com/21670147.html)|[海外库](https://jlcpcb.com/partdetail/TDKInvenSense-MMICT5848_00012/C20344623)经济/标准型，高难度|[贸泽中国 410-MMICT5848-00-012](https://www.mouser.cn/zh/ProductDetail/TDK-InvenSense/MMICT5848-00-012?qs=sGAEpiMZZMsjQEIlrQmtZZtk3cP1onP%2FB%252B4FOSLFpzSR0Bp3Q3F2%2Fw%3D%3D)，51,751 颗，1 颗起，含税 ¥22.4983/颗|
|敏芯微 H0|仅发现 H0R 海外贴装记录，原号待核|未核实原号报价、库存或 MOQ|
|SPH0645 [C19272537](https://item.szlcsc.com/20550819.html)|[海外库](https://jlcpcb.com/partdetail/Knowles-SPH0645LM4H_18/C19272537)要求 X 射线|贸泽地区限售，未取得可用报价|
|SPH0655 [C22376158](https://item.szlcsc.com/23892901.html)|[海外扩展库](https://jlcpcb.com/parts/2nd/Audio_Products__Vibration_Motors/MEMS_Microphones_2306?Manufacturer=Knowles)显示 2,662 颗，1 颗起，US$0.7555/颗|[DigiKey](https://www.digikey.com/en/products/detail/syntiant/SPH0655LM4H-1-8/11506911)列 Active，仅作排除对照|

不计入 [PUI EB-R 评估板](https://item.szlcsc.com/18776247.html)、转接板及模块库存。贸泽整卷包装数量不等于剪切带 MOQ，也不代表两颗散料足以上机。

## 200 元预算判断

按 [FR-4 五片起价](https://www.jlc.com/)、[经济型计费](https://www.jlc.com/portal/server_guide_19327.html)和[五片选贴两片规则](https://www.jlc.com/portal/server_guide_21293.html)估算。采用一面贴两板、每板一颗、排针自焊、无优惠券的条件模型。贸泽单价只作为材料成本参照，**尚无证据证明该零售价和经济型贴装可同时取得**。[嘉立创工艺说明](https://www.jlc.com/portal/server_guide_51477.html)提示分板碎屑对开孔传感器的风险。需先取得工厂明确答复，若改标准型须重新计价。

|情景（人民币）|PUI|TDK|
|---|---:|---:|
|已有开发板，本轮新增|182.48|181.44|
|可容纳的历史支出及额外费用合计|17.52|18.56|
|多购一颗作损耗，已有板|209.61|203.93|
|新购开发板，无额外备损|289.76|288.72|

[Seeed 开发板](https://www.seeedstudio.com/Tang-Nano-9k-FPGA-board-Gowin-GW1NR-9-FPGA-8640-LUT4-6480-flip-flops-p-5381.html)按 US$14.90、预算换算 7.20 元/美元计 107.28 元，未计额外跨境税运。已有板只免除本轮采购，历史花费仍要计入整项目。按表中其他项目不变、历史花费为零时，若需三颗，PUI 每颗最高约 23.92 元，TDK 约 21.18 元（向下取到分）。没有满足余款的可贴报价前，建议只确认候选顺序，保留 Rev A，不放行投板。

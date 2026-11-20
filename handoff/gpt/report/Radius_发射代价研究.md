## 一、结论摘要
1. **T1：现在不能把 3.806–6.196 µs 记作可回收的固定税；默认 0 发。** [推导] 那是两个来源未对齐的读数之差（14 §5：10.893/13.283 − 7.087）；H1/H2/H3 可同时成立，两个自家包最多判定一种自家机制，不能反推出榜首用了什么。
2. [推导] 唯一值得先筛的是**单编译 key**：保持真实 dtype 与计算不变，只收缩打包/选择路径。冷态能省多少待测；按 11 §6 的发炮政策，必须有可支持 ≥9 µs 的证据才上台。先看生成物，无变化即停。
3. [推导] T1 最多用基线 A 和单 key B 各一发，目标真机预算 30 分钟（排程上限，非实测）。不够买到判别力就不发；转 c4 写端，再以真实触发率复核 c3，最后比较 c5/c6 的净分。
4. [猜测] T2 主嫌是**同一物理缓存行混用标量 GM store 与 MTE3**，不是尾槽下标。给命中段整物理行 DMA、尾槽/空槽/跨归属均走标量的保险补丁，以及只改行宽的本机诊断补丁；不把修法写成已证根因。
5. [推导] T3 最该打假的是 C10（榜单聚合口径）、C6（c4/c5 已到向量上限）、C4（35.6 cycle/槽是写端成本）。

## 二、假设表
[事实] 本包的 host 在 `TilingFunc` 解析 shape/属性，写 tiling 并选择 key、blockDim、workspace；kernel 签名保留 tiling/指针参数，声明 AIV-only（03_code 两份源码）。[推导] 用下列顺序记账，不把它当作判题秒表：**host 准备 → 解析/加载所选设备产物（可能提前）→ 参数/tiling 就绪与 stream 入队 → 前序依赖等待与 AIV 调度 → 编译器生成的入口前缀 → C++ 源码体/tiling 解码 → 设备完成及 host 结算**。包相关的是前两项及入口前缀，任务相关的是参数、依赖和核数；是否计入、是否重叠和各项量级均待测。源码宏不是两条可独立计时的设备指令。参考 [CANN 工程 tiling](https://www.hiascend.com/doc_center/source/en/CANNCommunityEdition/900/programug/Ascendcopdevg/atlas_ascendc_10_00021.html) 与 [MindStudio 的 Host/Device 时间线](https://www.hiascend.com/en-sg/document/detail/en/mindstudio/2600/TITools/msProf/docs/en/getting_started/quick_start.md)，不假定你们装了 profiler 或判题采用其计数。

| # | 机制与证据 | 裁决动作 | 若为真 / 若为假 | 预算 |
|---|---|---|---|---|
| H1 | [猜测] `tbest` 和单发列的计时边界、聚合器或版本不一致；11 §1 的说法在 22 C10 被列作未验证 | 动作 0：读已有规则/本人合法可见记录，同 case/version、同时间戳对同名字段 | 明示不同边界/聚合则成立；明示完全相同且样本可追溯则否定这个版本的 H1；裸数相同不够 | 0 发 |
| H2 | [猜测] 同口径的历史极小值与代表单发不等；14 §2 只证明本机出现过低值 | 动作 0：有同口径历史才检验 `tbest` 能否追溯到合格原始读数 | 能追溯为最小值支持历史选择；同版本下保留的更低合格值未进入榜单，否定该定义；没有历史不估尾概率 | 0 发 |
| M1 / H3 | [猜测] 两 key 冷装载或选择费；313568 B 是所见对象体积，不等于单 case 映射体积（14 §3、03 §4） | 动作 1 单 key，先判实际加载对象，分开首发/热发 | 同一所选 key 上冷有显著差、热无差才支持冷包机制；仅总包变小或仅热变快不支持；没差只能否定本实验里的大效应 | 0–2 发 |
| M2 | [事实] ret0 20→40 增 3.7–4.4 µs；真内核 40→20 比值 0.987（14 §3a、13 B16） | 不重新降核；若已有记录，仅对照调度等待和真正 task 时间 | 空任务唤醒若昂贵，差应落在对应阶段；看不到此差不支持空核解释。真格净收益已无证据 | 0 发 |
| M3 | [事实] host `GetWorkspaceSizes(1)` 后写 0；内核不解引用，原注释称历史非零分配 +920–1020 µs，未附原始记录 | 查现有 launch 记录是否在窗内有实际 allocation/clear，不改变 workspace ABI | 有 alloc/clear 且落窗才可能；只有零尺寸占位，无此事件则否。**不**用非零或未经验证的零槽 API 激发成本 | 0 发 |
| M4 | [事实] `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)` 已声明（入口） | 查产物 task type；若已有设备轨迹，再看是否真有 AIC task | 有 MIX/AIC 则查注册覆盖；仅 AIV 则排除“多唤 AIC”。不删现有声明 | 0 发 |
| M5 | [推导] tiling 为 12×4=48 B；14 §1 没隔离 DMA 或生成前缀 | 先看产物解码指令/计时边界；不提交删 spin 的包（还会消除代码且 48→44 B 未必改变搬运档） | 若独占账单应在对应区段见到；只有混合刀差/生成物无改变，不能证明有这笔钱；4 µs 是分辨率，不是上界 | 0 发 |
| M6 | [猜测] stream 等待、计时同步或冷 executor；14 §2 本机最小 2.80 µs 不是判题地板 | 若已有同次 host/task 轨迹对齐首/热；没有则只保留风险 | 若只在 host/任务前后差增大，支持窗外或排队；若 task 本身同幅变化，不支持纯排队。没有轨迹就不命名剩余差额 | 0 发 |

## 三、补丁 / 实验序列
[推导] 应用方式：从本文依次保存三个 diff 为 `t1.diff`、`t2-iso.diff`、`t2-32-local.diff`。以 v373 工程根为基点，对不同副本分别 `git apply --check` 再 `git apply`；第三个只叠在第二个上。T1 与 T2 不叠加。

### 动作 0：把三种“时间”对上，不提交
- [事实] 14 §1 按显示均值相减：p1disp→ret0 = −0.16 µs，不是 +0.05；ret0→tabonly = +10.25，不是 +10.04。若右列用配对或剔除样本，请注明；4.9 ns/项只能当该对照的估计（10.04 µs÷2048）。
- [事实] 14 §2 `ret0` median 15.17→15.54，直接反驳“随 reps 单调下降”。即使 min 下降也不能推出 median 都是排队。14 §4 的 30.14−22.340=7.800，和约 15−13.283=1.717、15−10.893=4.107 **不**是两次独立的 −8 校准。
- [推导] 查 v04/v177 的原始 case id、计时字段、Pass 状态、窗口/聚合和设备版本；特别是包说 WA 后整组读数不可用，故空核数必须有来源。拿不到同口径证据，就只称“账本摘录”，不拿它减 `tbest` 当预算。两空核差 2.390，也没超出一次重发的差异量级（11 §6）。
- [推导] 查榜单同时间戳、同用例、同格式的自有或合法可见记录；不尝试绕过 403。有权威计时定义就先回答 H1/H2；没有则继续只判 M1。预计 10 分钟，0 发。

### 动作 1：只缩减编译 key，冷/热双对照（T1 唯一候选）
- [推导] 唯一变量：所有 dtype 走同一已存在的 float 编译 key。文件：`op_host/radius.cpp` · TilingFunc · L43；`op_kernel/tiling_key_radius.h` · SEL · L12。保留 DECL、OpDef 双 dtype、真实 `dtype_x`、`isFp16`、qblk、blockDim、tiling ABI、workspace 和内核源码；不删 `DT_X` 模板以免改导出 ABI。调用写法均来自包内；单一选择集与 fp16→float key 的 CANN 目标兼容 **[UNVERIFIED]**。

```diff
--- a/op_host/radius.cpp
+++ b/op_host/radius.cpp
@@ -40,7 +40,7 @@
 
         // 数据类型 ⇒ tiling key（DT_X 一维，见 tiling_key_radius.h）。
         ge::DataType dtype_x = context->GetInputDesc(0)->GetDataType();
-        uint32_t DT_X = static_cast<uint32_t>(dtype_x);
+        uint32_t DT_X = static_cast<uint32_t>(ge::DT_FLOAT);
         ASCENDC_TPL_SEL_PARAM(context, DT_X);
 
         // 属性：三个都是 OPTIONAL，取不到时必须给默认值（题面默认 r=1.0 / K=32 / false）
--- a/op_kernel/tiling_key_radius.h
+++ b/op_kernel/tiling_key_radius.h
@@ -11,3 +11,3 @@
     ASCENDC_TPL_ARGS_SEL(
-        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
+        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT),
     ),
```
- [推导] 语义：`DT_X` 不参与计算，Process 用 `td_.isFp16`；只有编译/注册系统可能另附 dtype 绑定。补丁干净应用；沙箱以同一 kernel 源跑出 **29/29**，**不覆盖**两个改动点。本机先编 A=v373 原包、B=单 key；FP32/FP16 都真实派发并与 A 逐字节 OUTBIN 对拍，核对同输入 tiling 的 48 B 及 blockDim，并记录代码对象/key 清单、实际加载段大小或身份；任何 build/dispatch/OUTBIN 异常直接停。
- [推导] **预筛，0 发。** 同一锁内用现有 `reps×5`：A/B 交错、轮次交替先后；复用同一输入、分配、计时器与形状。每轮分别记新进程/新登记后首发与预热后 median；先确认“新进程”确实让被测加载阶段重新发生，不擅清共享设备缓存。记录 host 加载/注册是否落在计时窗口；已有 task 计时才加一列。用已有 `m=33,n=1024,D=3,K=64` 及其 fp16 同构输入做**合成**筛查，不冒充真格（12 定律9、14 §1）。差值 `D=(A首−B首)−(A热−B热)`。只有加载范围改变、五个配对轮次 D 同号且最小 D≥9 µs、热差在同批 ±1 µs 筛线内（11 §6、14 §4，均非置信区间）才进入提交流程。加载对象相同且没有整包加载证据、无可信冷状态、热差明显或只有 fp16 有信号，均不发。
- [推导] **发 1 原样 A；发 2 B。** 同版本/参考时刻，两包除一个 key 选择机制外不变。A 若非 8/8、运行口径变了、或 c1/c2/c7/c8 有任一偏 161 ≥5 µs（11 §6 的保守噪声筛线），停在 A，不拿 B 追噪声。记录 `I=tA−tB`。若只有 H1 或只有 H2，且 M1 无效，自家 `I` 应围绕 0；两者在这个实验**同预测**。若 M1 可稳定省 9，c1/c2 以 161 为示意会从 22.340/15.937 到 13.340/6.937 µs（11 §3，各减 9）；3.8–6.2 µs 的真实改变仍可能落入不可判带，不能称本设计已三分。
- [推导] **赢**：两格 fp32 主终点 c1/c2 同向且各 ≥9 µs、整发按同一 `tbest` 重算涨 >0.5 分，无异常回归，接受 B 的实际收益；c7/c8 同向可佐证，但它们若为 fp16 连 key 也换了，不能单独归因冷包。**平/不确定**：主终点均 |I|<5，或任何介于 5–9、异号、只快 fp16，不追第三发；只结案为“不足以立项”。**输**：任何主终点反向 ≥9 或非 8/8，撤回。c3–c6 全留读数作后验检查，不强设为零效应对照。即使赢也不能否定 H1/H2、不能认领榜首差额。
- [推导] 排序理由：读口径/产物是零发且可直接杀掉冷假设；不测试删 workspace 参数、删 AIV 声明、降核、裁热镜像或改 AddConfig（分别是未知 ABI、已关方向或改变设备匹配）。若没有满足门槛的包，明天转动作 2，不把剩余额度用满。

### 动作 2：T2 本机判根因，再决定是否验证写端收益
- [推导] **v383→v384 的 0.022 不是证据闭环。** 向上取整写的是 `[sb0+nst,sb0+ceil4(nst))`，**不在**本次真命中区间；只要单线程理想顺序，后续命中或末段空填会覆盖这些位置。硬件可能因共有物理行破坏这个论证，但不能反称空段永远不碰。无 v383 完整源码、未知 precision 分母和真实尾分布，1.4/64 只是数值巧合；只有证明两源码在 K%4≠0 时对同输入等价且硬件路径无副作用，才可用差值反证 K%4≠0。
- [推导] **R1/R2/R5 不能产生纯逻辑漏槽**：每批接受后才同时加一，`cntq=cs0+nst`；下批起点精确衔接；忽略自身/截断不改变不变量。尾段不论 `nfl=0` 或 `nfl>0`，最后不足 4 项在模 4 缓冲位置互异且已写；接缝 `b0=0` 禁 DMA 仍经逐行守卫写 row1。**R3** 两个方向事件均有配对等待、UB 两段不重合，不能仅凭 event 0 断言 WAR；若整行 DMA、没有共线时仍在跨查询处出现成批旧值，继续查时序而非槽算术。**R4** 512 B（64×8）是候选尺寸而非已证上限；现有成功只证明 v372 的调用与样本，[A2 API 文档](https://www.hiascend.com/document/detail/zh/canncommercial/800/apiref/ascendcopapi/atlasascendc_api_07_0265.html) 不支持“512 B 超 blockLen”，但不能代替 9.2.1 的设备验证。
- [猜测] **R6：绝对对齐和同一核的行一致性。** `sb0%4==0` 未检查两个 GM 基址；即使两基址均 32 B 对齐，v384 仍能混写一条 64 B 物理行。真实 `Process` L1460 起按绝对 64 B 分核，不能替同一核做 cache clean。以 `o0%64=o1%64=32,K=64`、同核同 QM 的 q0 命中 61、q1 命中至少 4 为反例：q0 的标量槽 60 先使含逻辑 60–67 的行变脏，q1 的 DMA 再写 64–67；全行回写若覆盖 MTE3 的另一半，最终错误集中于同线的 DMA 半行。两方向事件限制流水顺序，不等于 cache clean（[昇腾 DCache 文档](https://www.hiascend.com/document/detail/zh/canncommercial/80RC2/apiref/opdevgapi/atlasascendc_api_07_0170.html)）；若该器件在这一序列保持一致，**会读到完全正确**，故不能用例子认定 c3 的 2.15%。fp16/D2 的 Cast 本身不在写端新逻辑里；先看坏槽是否随对齐/余数变，而非见 fp16 就改 Cast。
- [推导] 独立的真缺陷：v384 `canE` 没把 `kk−cs` 限制在 NB；合法 K=2052、cs=0 且两行都归该核时，填 2052 槽进 2048 槽 UB（21 §3、10 §1、内核 NB 定义）。若 c3 确为 K=64，则它不是本次根因。保险版空段沿用原标量，不靠另一处覆盖。
- [推导] **保险补丁**（基于 v373，不叠在 v384 上）：文件 `op_kernel/radius.cpp` · `RadiusGridScan` · L942/L972/L1000/L1180。唯一算法机制是命中写法；扫描/排序/计数不动，按两行物理整行独占才 DMA。尾部/空槽/归属不明用 `RadiusPut`，UB 源偏移恒 0，命中缓存 `nst≤nh≤NB`，flush 均为 64 B 倍数。同线不会既有 DMA 又有标量：DMA 是全行且每槽只写一次，本核与别核依既有绝对行归属分写。本补丁不能保证所有微架构插入事件都与基线相同；必须真机对拍。

```diff
--- a/op_kernel/radius.cpp
+++ b/op_kernel/radius.cpp
@@ -942,6 +942,32 @@
     enum { UNIT = NRC_GM_PLANE ? 1 : (DD * 4) };   // 索引表一项 = 几个 float
 };
 
+// Full physical 64 B lines only: scalar GM stores may use a write-back DCache.
+__aicore__ inline bool RadiusCanDmaLines(const RadiusCoreArgs &a, int64_t slot,
+                                         int64_t end, uint32_t lineSlots, int64_t a0, int64_t b0,
+                                         int64_t a1, int64_t b1) {
+    const uint64_t byteMask = (uint64_t)lineSlots * sizeof(int64_t) - 1u;
+    return slot >= a0 && slot >= a1 && end <= b0 && end <= b1
+        && ((reinterpret_cast<uint64_t>(a.o0 + slot) & byteMask) == 0u)
+        && ((reinterpret_cast<uint64_t>(a.o1 + slot) & byteMask) == 0u);
+}
+
+__aicore__ inline void RadiusFlushChunk(GlobalTensor<int64_t> &og, LocalTensor<int64_t> &ub,
+                                        int64_t lo, int64_t hi) {
+    if (hi <= lo) { return; }
+    SetFlag<HardEvent::S_MTE3>(0);
+    WaitFlag<HardEvent::S_MTE3>(0);
+    DataCopyExtParams cp;
+    cp.blockCount = (uint16_t)1u;
+    cp.blockLen = (uint32_t)((hi - lo) * 8);
+    cp.srcStride = 0u;
+    cp.dstStride = 0u;
+    cp.rsv = 0u;
+    DataCopyPad(og[lo], ub, cp);
+    SetFlag<HardEvent::MTE3_S>(0);
+    WaitFlag<HardEvent::MTE3_S>(0);
+}
+
 // [v361] `FP16` 是编译期常量：块载入那一段按它二选一，其余逐字同 fp32 版。
 template <int DD, bool FP16>
 __aicore__ inline bool RadiusGridScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
@@ -972,6 +998,9 @@
     const uint32_t oQY2 = cur; cur = ((cur + (uint32_t)((DD == 3 ? QM : 1) * 4) + 63u) & ~63u);
     const uint32_t oQCT = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
     const uint32_t oQFL = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
+    // [v382] 写端攒批暂存区：两段 int64，各 NB 槽。**追加在末尾** ⇒ 上面所有既有偏移一字不动。
+    const uint32_t oWS0 = cur; cur = ((cur + (uint32_t)(NB * 8) + 63u) & ~63u);
+    const uint32_t oWS1 = cur; cur = ((cur + (uint32_t)(NB * 8) + 63u) & ~63u);
     const uint32_t ubEnd = cur;
     // 静态闸：UB 预算 196608 B。实算（伪 UB 逐字节账，g_ub_max 实测同值）：
     //   默认 0 路 DD=2 NB=4864 → 164608 B (83.7%) / DD=3 NB=3840 → 164352 B (83.6%)
@@ -1000,6 +1029,13 @@
     LocalTensor<float>    qy2 (TPosition::VECCALC, oQY2, (uint32_t)(DD == 3 ? QM : 1));
     LocalTensor<uint32_t> qct (TPosition::VECCALC, oQCT, (uint32_t)QM);
     LocalTensor<uint32_t> qfl (TPosition::VECCALC, oQFL, (uint32_t)QM);
+    // [v382] 写端攒批暂存与落盘目标（形态逐字来自第 162 炮 v372-burstsink，真机 8/8 Pass）
+    LocalTensor<int64_t>  ws0 (TPosition::VECCALC, oWS0, (uint32_t)NB);
+    LocalTensor<int64_t>  ws1 (TPosition::VECCALC, oWS1, (uint32_t)NB);
+    GlobalTensor<int64_t> gWS0;
+    GlobalTensor<int64_t> gWS1;
+    gWS0.SetGlobalBuffer(a.o0);
+    gWS1.SetGlobalBuffer(a.o1);
 
     __gm__ float *xgp = reinterpret_cast<__gm__ float *>(a.x);
     GlobalTensor<float> gx;
@@ -1180,14 +1216,40 @@
                 int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);
                 int64_t nh = (int64_t)selv;
                 if (nh > (int64_t)NB) { nh = (int64_t)NB; }   // 防御：出参异常时不许越读 UB
+                const int64_t cs0 = cntq;
+                const int64_t sb0 = (qbase + q) * kk + cs0;
+                const int64_t re0 = (qbase + q) * kk + kk;
+                const uint32_t lineSlots = 8u; // Diagnostic control: change only this to 4u.
+                const bool canB = (kk & (lineSlots - 1u)) == 0 && re0 - sb0 >= lineSlots
+                               && RadiusCanDmaLines(a, sb0, re0, lineSlots, a0, b0, a1, b1);
+                uint32_t nst = 0u;
+                int64_t tv[lineSlots];
                 for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                     const int64_t g = nbase + (int64_t)sel.GetValue((uint32_t)r);
                     // [v350 · E] ignore_same_index = 取出时逐槽跳过（与 v332 标量内层逐位同口径）
                     if (!(a.ignSame && g == qbase + q)) {
-                        RadiusPut(a.o0, a.o1, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);
+                        if (canB) {
+                            ws0.SetValue(nst, qbase + q);
+                            ws1.SetValue(nst, g);
+                            tv[nst & (lineSlots - 1u)] = g;
+                        } else {
+                            RadiusPut(a.o0, a.o1, sb0 + (int64_t)nst, qbase + q, g, a0, b0, a1, b1);
+                        }
+                        ++nst;
                         ++cntq;
                     }
                 }
+                if (canB && nst > 0u) {
+                    // Own each written 64 B line exclusively via DMA; the tail stays scalar.
+                    const uint32_t nfl = nst & ~(lineSlots - 1u);
+                    if (nfl > 0u) {
+                        RadiusFlushChunk(gWS0, ws0, sb0, sb0 + (int64_t)nfl);
+                        RadiusFlushChunk(gWS1, ws1, sb0, sb0 + (int64_t)nfl);
+                    }
+                    for (uint32_t t = nfl; t < nst; ++t) {
+                        RadiusPut(a.o0, a.o1, sb0 + (int64_t)t, qbase + q, tv[t & (lineSlots - 1u)], a0, b0, a1, b1);
+                    }
+                }
                 qct.SetValue((uint32_t)q, (uint32_t)cntq);
                 if (cntq >= kk) { qfl.SetValue((uint32_t)q, 1u); --remain; }
             }
@@ -1200,6 +1262,7 @@
         for (int64_t q = 0; q < nq; ++q) {
             const int64_t i = qbase + q;
             const int64_t cs = (int64_t)qct.GetValue((uint32_t)q);
+            // Insurance arm: all empty slots follow the baseline scalar path.
             for (int64_t c = cs; c < kk; ++c) {
                 RadiusPut(a.o0, a.o1, i * kk + c, -1, -1, a0, b0, a1, b1);
             }
```
- [事实] `cd 04_sandbox && python3 -B suite.py --kernel work/mine.cpp`：保险版实际 **29/29**。另用带边界断言及写序记录的 CPU shim：+32 基址案例，v384 两个输出行都出现同线 `S,D,S,S,S`；32 B 诊断臂也重现了混写；+0 基址、三个 N 块的刺激中，两个半行臂都出现标量先于 DMA，保险版无混写；+0 基址、每查询 8 命中时保险版确实进入整行 DMA 而不是全量回退；K=2052 空输入邻居集使旧变体写越界，保险版通过。不模拟 cache、事件或真机性能。默认宏下 UB 预算：四实例新增 `2×2048×8=32768` B，最高 `104768+32768=137536<188×1024` B（据 L950–980 逐项 align64 求和），不触发静态路由切换。
- [事实] 这里无新 AscendC 调用形态：MTE3 调用见包内**上过真机的 v372 补丁**（第162炮），v384 重用且目标编过。v373 裸基线无写 DMA，故不能字面做到“裸基线上已出现同一写 DMA”同时又保留它；此补丁仅沿用包中已跑过的形态，未运行 bisheng 或 NPU。
- [推导] **本机唯一变量对照**：下方小补丁叠在保险版上，只把实际对齐及 flush 整数粒度从 64 B 改成 32 B；其他路径相同。这个 32 B 臂是故意暴露共线的本机探针，**绝不提交**。

```diff
--- a/op_kernel/radius.cpp
+++ b/op_kernel/radius.cpp
@@ -1219,7 +1219,7 @@
                 const int64_t cs0 = cntq;
                 const int64_t sb0 = (qbase + q) * kk + cs0;
                 const int64_t re0 = (qbase + q) * kk + kk;
-                const uint32_t lineSlots = 8u; // Diagnostic control: change only this to 4u.
+                const uint32_t lineSlots = 4u; // Diagnostic control: change only this to 4u.
                 const bool canB = (kk & (lineSlots - 1u)) == 0 && re0 - sb0 >= lineSlots
                                && RadiusCanDmaLines(a, sb0, re0, lineSlots, a0, b0, a1, b1);
                 uint32_t nst = 0u;
```
- [推导] **本机判决，0 发，计划 45 分钟。** 三份包：v373 标量写基准、保险版、32 B 探针；编出真实目标后二者与基线逐字节比。固定 fp16 D2、N=256、M=2、K=64、r=1、ign=false、一个 block，仅作为机制刺激：两查询坐标 (0,0)/(100,100)，把 61/8 个参考点分别堆在对应坐标，其他点放 (200,200)；同输入分别给实际 GM 基址低位 +32 和 +0。可用相同分配多留 64 B 后偏移，确认脚本真把地址交给 op。另测基址 +0、N=4100，同一查询在三个 NB 块各以 3/1/4 个点命中（其余点仍为远点），作为多块机制刺激。每一对只改行宽，不改输入；记录 OUTBIN 首差及散布（物理行、row、slot%8、前序 S 操作），用纯 8 命中对照确认保险版有执行 DMA。
- [推导] **若真**：至少一个共线刺激上，32 B 臂在预言的半行丢值、64 B 臂和标量相同，纯整行对照仍过，支持 R6；仅 v384 有错、两个行宽臂都过，要另外隔离空槽 DMA，不能判 R6。**若假**：两臂均对，仅说明这组刺激未复现；若共同在不共线的 DMA 尺寸或查询交界出错，否定“同线是充分解释”，隔离 R3/R4。若修版在任何真实目标对拍失败，止，不补发。若你们拿得到 c3 的实际地址/输出，先在同输入重现这个错误签名；仅合成刺激阳性不能给线上 c3 定案。
- [推导] **写端性能门禁**：在实际可复现输入优先，若只能重建，一律标 [猜]，不得把本机赢当真格预测。用 v373↔保险版同锁交错 `reps×5`，只改命中写后端；看 c4 类 workload 的命中与整行 DMA 覆盖，并保留 c3 类 fp16/D2 回归集。若已拿到真实触发证据且预计 >+0.5，T1 未占窗口时才考虑一发。11 §3、§6：c4 若 −20% 应 ≤1257.942 µs，只有 +0.207 分；仅 c4 贡献 >+0.5 要 <975.622 µs（解 `s(t')=s(1572.428)+4`；需 >37.954%）；c4/c5 同减 24% 合计 +0.510（见同一公式）。判题 c4 若只快 3%，是可辨读但不达写端立项门槛；若不足 20% 且实际 DMA 覆盖了大部分命中，关闭“这一写后端可回收 ≥20%”与“直接拿 35.6 作可省成本”；不能排除被 staging/事件抵消，或写端本身占大头。若覆盖不明，关候选，不关总假设。

### T3：审计与明日发炮账
| 主张 | 判定 |
|---|---|
| C1 / C2 / C3 | [推导] C1 可疑（最小值非地板）；C2 裸数不等式可信、因果不成立；C3 仅对所测尺寸/统计量可信。 |
| C4 / C5 / C6 | [推导] C4 可疑（K 同时改扫描、命中及写入）；C5 可疑（c3 的 M 无真值）；C6 对实际 c4/c5 的“贴 roofline”站不住。 |
| C7 / C8 / C9 | [推导] C7 限已测热路径可信；C8 把同包一次差值当随机分布或上界站不住（c1 已 +3.219）；C9 可疑，见动作 0。 |
| C10 / C11 / C12 | [推导] C10 未核；C11 具体 GridScan 路由可疑（门限 no-op 也可能从未到达、门限同侧或被 UB 闸回退）；C12 在已覆盖 golden 探针上可信，不外推。 |
- [推导] **C10，别浪费明早给不可比的计时差写补丁。** 裁决同动作 0，0 发、计划 10 分钟。一个保留合格历史下的反例即可否定历史最小定义；单调不等于证明。无字段来源则保持未知。
- [推导] **C6，别浪费下一天绕开最安静的 c4/c5。** 0 发、资料齐时计划 20 分钟：对已有真实输入/统计核实际 grid 路由、活动核、nvu×扫描轮数，与同次任务时间对齐；重做 0.156 的分母和指令计数。若下界高于实测，模型错；若实测显著超下界（筛线 5%，00 硬规矩），不能据“贴线”封档；若缺实际工作量，不用重建形状宣称结案。
- [推导] **C4，别浪费再一天改 DMA 并先承诺 1.49 ms。** 0 发、计划 30 分钟：从同一可用真机输入固定每核写槽的地址/值/次序，做仅本机的写回放，两臂除写固定槽流/不写外完全相同；保留可核对的计算路径并检查生成物排除 DCE。交错 `reps×5`，用实际活跃核的临界路径槽数与已知核时钟换算，必要的可读信号 >4 µs（11 §6），不采用重建 c4 绝对耗时。预期约 35.6 cycle/槽且对同布局前缀可复现才支持该量级；若斜率明显更低或随并行/布局变化，不当普适写价。原 1.49 ms 等式隐含 `35.6×3.19e6/(1.49ms×40)=1.91 GHz` 及 40 核均衡（12 定律6），两前提都要核。差值若被 DCE 或同步差污染，实验无裁决力。
- [推导] **以后硬写入判据**：同锁、配对、报首/热不混；形状与触发率没核不报价；一次重发只作门禁不是误差界；动态榜单只用一个 `tbest` 快照重算；一次改一机制，先写反结果。
- [推导] **明日账**：先做 0/1 的零发筛。如果 T1 过门禁，最多 A→B 两发，异常即停，T2 不发；如果 T1 未过，则先做 T2 本机对拍，只有满足正确性、触发率、收益三个门禁才发保险版一发。均不满足即 0/14。没有第二个已被数据锁定的自变量就留第二发；不用 32 B 探针、空核或同包追噪声。
- [推导] **评分更正**：按 11 §3，`Δ=(s(新)-s(旧))/8`，不是反号。S3 单做是 **28.40** 非 27.41；S1=39.09、S1+S3=42.57 可复算。同百分比并不等价：同减 20%，c3 +1.403、c4 +0.207，故“单格 −20% ⇔ +0.5”不成立。只把四个 µs 格都提到 100、其余不变，均分上限 **61.48**（11 §3），不是追前三的完整策略。

## 四、风险与不确定
- [猜测] 最大风险一：B 总包变小而 case 只加载原封不动的单 key 设备段；此时本提交无法制造所需干预。
- [猜测] 风险二：测试方法让首发真实发生而判题完全预热，或者刚好反过来。没有统一时间边界就只认可同平台净收益，不给分阶段归因。
- [猜测] 风险三：c3 可能是事件协议、DMA 长度或编译差而不是 cache；若真实 c3 双行 64 B 对齐且只有一个 N tile，上述“标量先写、DMA 后覆盖半行”的两个具体反例都未命中。
- [推导] 你们可能反对“本机强阳性还不够发”。我仍要求整条门禁，因为 §12 定律9 的 −22%→+40% 与真实触发率有关，不是把 A/B 重复几次就能修掉。

## 五、你认为自己最可能错的地方
[猜测] R6 是结构性危险而非已定位的线上 WA。若 c3 的坏槽不在共线半行，且 32 B 与 64 B 本机对照相同，我会撤回“它是 c3 主因”，而不是把 29/29 或 2.15% 的量级相似当证据。

## 六、需要问我们的问题
1. v04/v177 的 10.893/13.283 各是哪个 case、哪个字段、什么状态？有同版本的计时及榜单聚合定义吗？
2. c3 有实际 `N/M/K`、两行 GM 地址低 6 位或坏槽 OUTBIN 吗？`prec` 的分母是元素、槽还是别的聚合？
3. 你们能从现有构建输出确认每个 key 是独立设备段还是整包映射，并区分首发与热发吗？

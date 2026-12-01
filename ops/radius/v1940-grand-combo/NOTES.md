# v1940-grand-combo —— 四块合一的"总装包"（µs 四格 + c3 一起上）

**sid：未发。** 本包没有任何判题机读数、没有任何设备侧计时；本地读数全部是 hostsim 语义对拍 +
算术自检，**不给 µs**。凡"更快/更好"字样都只作为**预登记判据**出现，不是结论。

> 一句话：把今天四块**各自已验过、互不重叠**的正面机制装进同一个包：
> ① v1923 的 DMA 分块（基座）② v1930 的 `RadiusSmallDirect` 零 `V→S`
> ③ v1933 的 `SMALL_US` 入口直通 ④ v1931 的倍长造表 + fp16 多批向量段。
> 三块 delta 在基坐标系里**互不相交**（生成器 S2 逐 hunk 证明），所以合并是**确定性拼接**，不需要冲突裁决。

---

## 1. 血统、四块来源

| 项 | 值 |
|---|---|
| 基座包 | [`ops/radius/v1930-us4-novs`](../v1930-us4-novs/) |
| 基座 kernel md5 | `3CFA6FDA59B134D94F5640F612729DDC`（155 077 B） |
| 基座的基座 | [`v1923-dma-tiling`](../v1923-dma-tiling/)，sid `6b0ab6e085ad43bbe0181548`，判题 8/8 Pass、均分 **35.60**，kernel md5 `A703FC4A5167EC9583992D0FE14CEFE8` |
| 基座判题读数 | sid `6b0ad07285ad43bbe05d75ff`，8/8 Pass、均分 **35.78**（口径来自 lead 交接；`v1930-us4-novs/NOTES.md` 自身写"未发" ⇒ 该 sid 是包冻结后才发的炮） |

| # | 块 | 来源包 | 该包 sid | 装进来的东西 |
|---|---|---|---|---|
| 1 | DMA 分块底座 | `v1923-dma-tiling` | `6b0ab6e085ad43bbe0181548`（35.60，8/8） | 整份 CORE 段（点 DMA 前移、按块铺 lane、`RadiusRunRange` 路由） |
| 2 | `RadiusSmallDirect` 零 `V→S` | `v1930-us4-novs` | 判题 35.78 / sid `6b0ad07285ad43bbe05d75ff` | 压实到 `tmp0/tmp1` + 定长写回，**取消逐命中 `GatherMask` 计数回读** |
| 3 | `SMALL_US` 入口直通 | `v1933-us4-direct-entry` | **未发**（本地七门绿） | `radius()` 入口里对 `SMALL_US` 直接 `DataCopyPad` 48 B tiling + 12 条 UB 标量读 + `fastOK` 闸 + 直接调 `RadiusSmallDirect`，**跳过 `KernelRadius` 构造 / `SetTiling` 48 B 结构体拷贝 / 接缝计算**；不命中则零写入落回原路 |
| 4a | 倍长安全造表（T1） | `v1931-c3-and-hidden` | **未发**（本地七门绿） | `seed=8` 种子 + `while (L<ntab)` 倍长 `Adds`，**复制长度 `m8 = m & ~7` 向下取整 + ≤7 项标量尾**（不越 `oIXB` 槽冲进 `raw`） |
| 4b | fp16 多批向量段（T2） | 同上 | 同上 | `RadiusRunSegVecF32` → `template <int DD, bool FP16> RadiusRunSegVec`，放开 `FP16 && seg && bx > 1` 的向量段 |

## 2. 为什么必须是一个复合包（"一个变体只改一件事"的论证）

四块**共同作用在同一批 µs 格**上，任何拆分都会让读数**互相掩盖**：

1. v1933 的入口直通**只有在 `SMALL_US == true` 时存在**，而 `SMALL_US` 由 tiling key 决定（µs 四格 `1`、ms 四格 `0`）。
   它省下的正是"进 `RadiusSmallDirect` 之前"的那段（`KernelRadius` 构造 + `SetTiling` + 接缝）；
   若不带 v1930 的 `RadiusSmallDirect`，快路无事可做（`hit==false` ⇒ 100% 落回）⇒ 收益恒 0、还会白付 48 B DMA。
2. v1931-T1 优化的 `ntab` 建表是 **c3 的专有回归点**（`ntab = NB = 2048`），而 c3 是 `SMALL_US == 0`。
   ⇒ T1 与 v1933 **天然正交**（不同的 tiling key 分支），装在一起才能在同一发里既验 c3 又不伤 µs 四格。
3. v1931-T2 只改 `seg ∧ bx > 1` 的 fp16 段（c2/c8 一类），与 v1933 的快路（要求 `bx==1 ∧ by==1`）**互斥**
   ⇒ 合并后必须证明"两边都不抢对方那条"，见 §5 的 C5 冲突面。
4. T1 与 T2 本就出自同一包（v1931），拆开反而要重建两遍同一条 CORE 段。

**反过来**：正因为是复合包，本包**不给任何单块的归因结论**；归因只能用 §1 里各自的父包读数。
本包的判题读数只能回答"四块同时在场时是否仍然变快/不变慢"。

## 3. 合并方式（确定性，可复现）

生成器 [`build/v1940_combo/make_v1940.py`](../../../build/v1940_combo/make_v1940.py)（**S1..S7 自检全过**）：

* 三个 delta 都按 **base = `v1923-dma-tiling` 的行号坐标系**取出 hunk，再做 `ScriptedSplice`：
  v1930 8 个 hunk（base L1886..L2040）/ v1931 7 个（L1006..L2103）/ v1933 6 个（L2500..L2539），
  **两两零重叠**（S2 断言），因此无需三方冲突裁决，结果与拼接顺序无关。
* 生成后立刻自证：S3 行数/LF/标记 token/`RadiusSmallDirect<` 代码行数 == 5；
  S4 无 v1938 残留；S5 无 `tiling->spin` 写；S6 三份未改文件逐字节拷贝 + md5；S7 无 `(float)(<无符号>)`。
* 未改动的三份文件与基座**逐字节相同**（见 §7 表），本次"唯一变量"只准出现在 `op_kernel/radius.cpp`。

## 4. 明确排除、不准再进来

| 排除项 | 理由（读数出处） |
|---|---|
| `v1938-cells-l2sub` 的 cells 臂 / 二级 UB 子格 | 判题机实测 c4 **+9%** / c5 **+12%**（更慢），且 c4/c5 是深坑格 ⇒ 净负 |
| `v1936-mruler` 的 `tiling->spin = spin;` | 计时尺探针专用；判题 host 不写 `spin`（恒 0），写进去只会污染 tiling 语义 |
| v1931 里除 T1/T2 之外的其它改动 | 该包每个 hunk 都有独立读数；只取这两块，其余留在原包 |

排除项在包内**零残留**由 `check_combo.py` C3.2 逐 token 断言（`v1938`/`subPacked2`/`subPacked3`/`qord`/
`二级 UB 子格`/`sub_al`/`tiling->spin = ` 均 0 次）。

## 5. 门禁读数（全部本机实跑，命令见 §8）

### 5.1 常设五门（口径 = `bn=1`，**只证语义**，对三块新机制零覆盖）

| 门 | 读数 |
|---|---|
| `_suite_vec.py` | **PASS**，0 个用例不一致 / 共 **29** |
| `_suite_cells.py` | **PASS**，0 个不一致 / 共 **8** |
| `_suite_seg.py` | **PASS**，0 个不一致 / 共 **13** |
| `v1032_pc.py <包> 40`（判题拓扑 `bn=40`） | **PASS**，0 个不一致 / 共 **8** |
| `_prefire_check.py --parent=ops\radius\v1930-us4-novs` | 见 §5.4（写本文件后才跑） |

### 5.2 三条专项回归（`build/v1940_combo/test_v1940.py` 一键，退出码汇总 **4/4 PASS**）

| 专项 | 覆盖的块 | 读数 |
|---|---|---|
| `test_v1940_smallus.py <包> 1 40` | v1930 零 `V→S` | **PASS（0 处问题）**；22 用例 × `bn∈{1,40}`：`diﬀ 13 / same 8 / skip 1`（skip = `decl-n32-k8`，设计上必然 decline）；P7 每核负载 **12 个 (m,bn) 组合 Σnq == m 全 ok**（`hit == 非空核数` ⇒ 全部核 `ok=1`） |
| `test_v1940_c3hidden.py <包>` | v1931 T1+T2 | **PASS（0 条断言组不一致 / 共 24 组）**；7 条静态断言全 OK；fp16 多批 9 例 `segvecf16>0 ∧ scalarq==0 ∧ vghalf==0`；c3 形状 `grid=40/40`、`tabadds=320`；f32 对照 `segvec=33` |
| `test_v1940_entry.py` | v1933 入口直通 | **PASS（0/22）**；**入口段首次真编译（rc=0）+ 真执行**：11 用例 × `spin∈{0,1}`，`spin=0` 时 `fast + nq0 == bn ∧ fallback == 0`，`spin=1` 时 `fast==0 ∧ fallback==bn`（负对照），两种情形输出**都与 `radius_ref` golden 逐 token 全等**；每核 `mte2 ≥ bn`、`get ≥ 12·bn` |
| `check_combo.py` | 整包 | **PASS**：C1 上传面 / C2 未改动面 / C3 血缘锚点 / C4 算术 / C5 冲突面 |

> **入口专项为什么必须另造**：v1933 改的全部内容在 `[CORE-END]` **之后**（`KernelRadius` 类 + `radius()` 入口），
> 而 `ab2dt.extract_core()` 只抽 `[CORE-BEGIN]..[CORE-END]` ⇒ 五门 29/29、cells 8/8、seg 13/13 **一次都没编译过它**。
> 该专项把入口段逐字拼进 TU 并调用 `radius<DT,true>(...)`，这是 v1933 从 `[UNVERIFIED]` 降为"本机可编译可执行"的唯一一棒。

### 5.3 算术自检（`check_combo.py` C4，不依赖任何 kernel 运行）

* **T1 造表**：`ntab = 1..4096` 逐值模拟"种子 8 + 倍长 + 标量尾"——每个下标**恰好写一次**、写入顺序严格升序、
  **任何一次写入都 `< ntab`**（不越 `oIXB` 冲 `raw`）、所有 `m8` 是 8 的倍数。`ntab=2048` 时 `m8` 序列
  `[8,16,32,64,128,256]`（8 次种子存 + 8 条 `Adds`），与"每核 1024 次标量存 ⇒ 一遍 lane 数"的论证一致。
* **T2 掩码**：`msk = FP16 ? ((DD==3) ? 15 : 7)` 恰 1 处。
* **入口分区**：`bn∈{1,8,20,24,40,48} × m∈{1,8,40,75,1500,2048}` 共 36 组，`Σnq == m` 且互不相交。
* **闸的合取**：`fastOK` 逐 token 断言含 `tvBx==1 ∧ tvBy==1 ∧ tvSpin==0 ∧ n∈[64,2048] ∧ k%8==0 ∧ r>0 ∧ r2 有限
  ∧ (out&63)==0 ∧ (x&31)==0`。

### 5.4 prefire

**读数：`[OK] v1940-grand-combo (0 err / 0 warn)`、`RESULT: PASS（可发）`；差分 = 新增/改动 **185 行**（父包
`v1930-us4-novs`）。**（本包未发炮，sid = 未发。）**

## 6. 预登记判据（发炮前登记，发完按此判真伪）

**比较口径**：一律与**同一夜**的 `v1930-us4-novs`（或同夜重交的基座）**逐格比 µs**，不比均分、不抄旧 `tbest`。

| 格 | 预期 | 兑现判据 | 反证条件（出现即本包机制作废） |
|---|---|---|---|
| c1 / c7（µs，`m=75`，`bn=20`） | 入口直通省 `KernelRadius` 构造 + `SetTiling` + 接缝 ⇒ 每核少几百条串行标量 | `c1 ≤ 基座−0.5 µs` 且 `c7 ≤ 基座−0.5 µs` | `c1` 与 `c7` 同时 `≥ 基座+0.3 µs`，或二者都在 ±0.05 内（未兑现） |
| c2 / c8（µs，`bx>1` / `by>1`） | 入口**必然落回**（`bx>1` 不进 `fastOK`），但落入 v1931-T2 的 fp16 多批向量段 | `c2`/`c8` 与基座同值即算通过（零退化）；若更快则归 v1931-T2 | 任一格 `≥ 基座+1 µs` ⇒ 排除项/回退路径有问题，本包作废 |
| c3（ms，`SMALL_US=0`） | T1 倍长造表：`ntab=2048` 的 1024 次标量 UB 存 ⇒ 8 次种子 + 8 条 `Adds` | `c3 ≤ 基座−1.0 µs`（父包实测该机制 −1.16 ~ −1.48 µs） | `c3 ≥ 基座+0.5 µs` ⇒ T1 在本包布局下不成立 |
| c4 / c5 / c6（ms） | 三块都不碰它们的机身（`SMALL_US=0` 编译掉入口块） ⇒ **不应有系统位移** | 与基座差 `< ±0.5%` 算通过 | 任一格 `≥ 基座+1%` ⇒ 有体积/布局税，需查 `[v1031]` 同类效应 |
| c2 单独看 | c2 是窗口计（同码可漂 18%） | 只有**同时** `c1` 不动而 `c2` 大动时，先怀疑窗口 | — |

**不建议单发定生死**：本包在一个读数上只回答"四块同场是否良性"；单块归因回父包。

## 7. 上传面与未改动面

| 文件 | 字节 | md5 | 说明 |
|---|---|---|---|
| `op_kernel/radius.cpp` | 166 169 | `9E1C379FC55177D17E1916FBC3269FCA` | **唯一被改的文件**（基座 155 077 B ⇒ +11 092 B） |
| `op_kernel/radius_tiling.h` | 1 562 | `1036A15004028CF2B3069319C56A7618` | 与基座**逐字节相同** |
| `op_kernel/tiling_key_radius.h` | 1 146 | `C34C69A6DDB6E9922249C51E8A2A1E88` | 与基座**逐字节相同**（tiling key 轴未动） |
| `op_host/radius.cpp` | 13 440 | `C281F275527B9B83538CD82513BFC720` | 与基座**逐字节相同**；`currentWorkspace[0] = 0;` 在 L166-168 |
| **合计** | **182 317** | — | 上限 399 360 B（390 KB），余量 **217 043 B** |

四条红线（`check_combo.py` C1）：总字节 < 390 KB ✔ / 4 文件 `\r\n == 0` ✔ / 无 `(float)(<无符号表达式>)` ✔ /
`workspace == 0` ✔ / 无 `PRINTF`、`getenv` ✔。

## 8. 复现命令

```powershell
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
python -X utf8 -B build\v1940_combo\make_v1940.py                 # 生成 + S1..S7 自检
python -X utf8 -B build\v1940_combo\check_combo.py v1940-grand-combo
python -X utf8 -B build\v1940_combo\test_v1940.py                  # 三条专项 + 整包自检，4/4
python -X utf8 -B build\_suite_vec.py   v1940-grand-combo          # 29/29
python -X utf8 -B build\_suite_cells.py v1940-grand-combo          #  8/8
python -X utf8 -B build\_suite_seg.py   v1940-grand-combo          # 13/13
python -X utf8 -B build\v1032_pc.py     v1940-grand-combo 40       #  8/8（判题拓扑）
python -X utf8 -B build\_prefire_check.py ops\radius\v1940-grand-combo --parent=ops\radius\v1930-us4-novs
```

日志：`build/v1940_combo/logs/log_{check_combo,smallus,c3hidden,entry}.txt`。

## 9. 结构性事实与边界（本包最重要的一条"别误读"）

1. **入口快路的容量闸是 `m <= 16*bn`**（`nq<=16 ∧ nq·k<=1024`，`k<=64`）。
   * 判题 µs 四格 `bn=20` ⇒ `m <= 320`。c1/c7 的 `m=75` **在界内**；**c2/c8 的 `m` 至今没测出来**（AGENTS §0.3 ④）
     ⇒ 它们在不在界内是**未知**，不许写"c2/c8 一定兑现"。
   * ms 三格 `bn=40` + `m` 上千 ⇒ 结构上超界；但 ms 三格 `SMALL_US=0` ⇒ 整块被 `if constexpr` **编译掉**，**零税**。
   * **本地常设五门跑 `bn=1`** ⇒ 单核 `nq=m`，只要 `m>16` 就超界 ⇒ 五门**永远不会**执行入口快路
     （入口专项用例里 `e-n64-bn20` 就是 `fast=8 + nq0=12`，证明零查询核按契约直接返回）。
2. **`fastOK` 里 `(out&63)==0` 不是"更严的 `&31`"，而是 `Process()` 快路 `off==0` 的同一个条件**：
   基址只 32 B 对齐时 row0 尾段与 row1 头段会同处一条 64 B 行、被两个核写，慢路那整套接缝逻辑正是为它存在。
   入口专项的两组（`spin=0/1`）都在 64 B 对齐基址下跑 ⇒ **未覆盖"32 B 对齐 → 落回"这条路径**（静态断言覆盖）。
3. **v1931-T2 的 fp16 多批段在判题 8 格里触发次数未知**：本地触发 9 例，判题 8 格里 c2/c8 是否 `FP16 ∧ bx>1`
   要等读数；`v1931` 自己的 NOTES 也把这条写成"本地可验、判题未验"。
4. **本机无 NPU、无 CANN** ⇒ 全部读数是 hostsim 语义 + 算术；`MTE2_S` 事件时序、`GatherMask` 尾部是否按 8 lane
   多写、真机 `DataCopyPad` 48 B 的 MTE2 延迟，**一律 `[UNVERIFIED]`**。
5. 入口专项里桩的 `HardEvent` 枚举缺 `MTE2_S`，脚本**只在内存里**补一个枚举名（`MTE2_S=9`），
   `SetFlag/WaitFlag` 语义不变（只计数）；**包内文件一个字节没动**。
6. 若把本包发炮：**一次只读"四块同场是否良性"**；要归因必须回父包（各父包的 sid 与读数见 §1）。

## 10. `[UNVERIFIED]` 清单（不许在别处升级成结论）

* 真机上"入口直通省下的那几百条标量"到底值多少 ns —— 无设备读数。
* v1931-T1 在判题机 `nb=2048` 布局下是否仍 −1.1 µs 量级 —— 只有父包同窗 A/B（v711→v719、v982）的读数。
* c4/c5/c6 是否真的零位移 —— 只有"`SMALL_US=0` ⇒ 入口块编译掉"这一结构性论证。
* c2/c8 的 `m` 与 `FP16∧bx>1` 触发率 —— 判题机未测。

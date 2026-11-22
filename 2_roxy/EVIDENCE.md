# 复核证据

所有路径相对仓库根，命令在 PowerShell 执行。`[UNVERIFIED]` 适用于下文引用的全部历史形状、计时、设备信息及性能预测。字节比较直接读取本地文件，未编译。摘录以文件物理行号为准，`[VT]`、`[BS]` 表示原笔记的控制字符。

## 基线 host 全量匹配

命令 7，原文见末节。

```text
19:        int32_t num_cores_aiv = platform.GetCoreNumAiv();
112:        int32_t block_dim = num_cores_aiv;
113:        if (m > 0 && m < static_cast<int64_t>(block_dim)) {
114:            block_dim = static_cast<int32_t>(m);
135:        int32_t cap = block_dim;
143:        if (cap < block_dim) { block_dim = cap; }
144:        if (block_dim < 1) { block_dim = 1; }
145:        context->SetBlockDim(block_dim);
192:                .SetTiling(optiling::TilingFunc)
```

## 包清单、原始字节与 host 差异

命令 41，原文见末节。

```text
CMakeLists.txt 1 distinct versions
NOTES.md 4 distinct versions
op_host/CMakeLists.txt 1 distinct versions
op_host/radius.cpp 4 distinct versions
op_kernel/CMakeLists.txt 1 distinct versions
op_kernel/radius.cpp 1 distinct versions
op_kernel/radius_tiling.h 1 distinct versions
op_kernel/tiling_key_radius.h 1 distinct versions
v596-bdsmall op_kernel/radius.cpp 140591 578a5f72d1078ab46483e2db7076e1da 140591 578a5f72d1078ab46483e2db7076e1da
v596-bdsmall op_host/radius.cpp 11832 13b104cc2f16e289043421e76ae5e657 11832 13b104cc2f16e289043421e76ae5e657
v597-bd20all op_kernel/radius.cpp 140591 578a5f72d1078ab46483e2db7076e1da 140591 578a5f72d1078ab46483e2db7076e1da
v597-bd20all op_host/radius.cpp 10940 5749e253d60a9bc791fa5aad6d0f933a 10940 5749e253d60a9bc791fa5aad6d0f933a
v598-bd20mix op_kernel/radius.cpp 140591 578a5f72d1078ab46483e2db7076e1da 140591 578a5f72d1078ab46483e2db7076e1da
v598-bd20mix op_host/radius.cpp 11832 c1f261b66c703a3f51878656a391cfd0 11832 c1f261b66c703a3f51878656a391cfd0
v599-bdms20 op_kernel/radius.cpp 140591 578a5f72d1078ab46483e2db7076e1da 140591 578a5f72d1078ab46483e2db7076e1da
v599-bdms20 op_host/radius.cpp 11871 e6e612d9ecfa8ef1aadf099cfc33cbdc 11871 e6e612d9ecfa8ef1aadf099cfc33cbdc
--- v596-bdsmall
+++ v598-bd20mix
@@ -144,3 +144,3 @@
         } else if (tp1_sig && m > 0 && m <= 96) {
-            cap = 25;
+            cap = 20;
         } else if (single_batch && !tp1_sig && dtype_x == ge::DT_FLOAT16 && d == 2 && k >= 64) {

--- v597-bd20all
+++ v598-bd20mix
@@ -134,3 +134,16 @@
         //   c4/c5/c6         : 纯并行（B=1 已证 ×37~39）⇒ 恒 48
-        int32_t cap = 20;
+        int32_t cap = block_dim;
+        // ===== [v596-bdsmall 唯一变量] 小查询数四格按「核数与轮数」重设，内核一字未动 =====
+        //  m<=40 (c2/c8, m=20) : 8 -> 20   说明：m=20 时 block_dim 本已被 min(48,20) 钳到 20，
+        //     cap=20 等价于「回到默认、不再压核」；ceil(20/20)=1 轮，而 8 核要 3 轮。
+        //  tp1_sig (c1/c7, m=75): 16/48 -> 25   说明：ceil(75/25)=3 轮，且派发税 0.121*25=3.03
+        //     低于 0.121*48=5.81；c1 原 16 是 5 轮、c7 原 48 是 2 轮，两者都落在 25 的两侧。
+        //  不动：c3 (fp16 单批 d2 k>=64) 仍 16；c4/c5/c6 仍 48。
+        if (m > 0 && m <= 40) {
+            cap = 20;
+        } else if (tp1_sig && m > 0 && m <= 96) {
+            cap = 20;
+        } else if (single_batch && !tp1_sig && dtype_x == ge::DT_FLOAT16 && d == 2 && k >= 64) {
+            cap = 16;
+        }
         if (cap < block_dim) { block_dim = cap; }

--- v598-bd20mix
+++ v599-bdms20
@@ -147,2 +147,4 @@
             cap = 16;
+        } else {
+            cap = 20;
         }
```

## 逐格算术 [UNVERIFIED]，输入取 BRIEF.md:29–36

命令 52，原文见末节。

```text
1 597-598 -11.540; 597/598 0.4632; 598/597 2.1590; 596/597 1.8717; midpoint 15.727
2 597-598 -8.810; 597/598 0.4486; 598/597 2.2292; 596/597 2.1222; midpoint 11.572
3 597-598 38.960; 597/598 1.5471; 598/597 0.6464; 596/597 0.6496; midpoint 90.691
4 597-598 1289.155; 597/598 1.9681; 598/597 0.5081; 596/597 0.5083; midpoint 1976.184
5 597-598 849.450; 597/598 1.9151; 598/597 0.5222; 596/597 0.5227; midpoint 1352.996
6 597-598 391.274; 597/598 1.9238; 598/597 0.5198; 596/597 0.5174; midpoint 619.205
7 597-598 -3.557; 597/598 0.7440; 598/597 1.3440; 596/597 1.9894; midpoint 12.119
8 597-598 -5.250; 597/598 0.5979; 598/597 1.6725; 596/597 2.3351; midpoint 10.432
```

## 按文件摘出的关键行

命令 64，原文见末节。

```text
build/research/specialize/REPORT.md
101: | bit1 | 2 | `K ≥ 64` | 3、4、5 |
102: | bit2 | 4 | fp16 | 3、5、7、8 |
103: | bit3 | 8 | `D ≥ 3`（即 D=3） | 1、5、7 |
104: | bit4 | 16 | **单批且非 TP1 签名** | 3、4、5、6 |
106: | bit6 | 64 | **TP1 签名 `M·K = 2400`** | 1、7 |
112: | `K≥64` | 0 | 0 | **1** | **1** | **1** | 0 | 0 | 0 |
113: | fp16 | 0 | 0 | **1** | 0 | **1** | 0 | **1** | **1** |
114: | D=3 | **1** | 0 | 0 | 0 | **1** | 0 | **1** | 0 |
115: | 单批∧非TP1 | 0 | 0 | **1** | **1** | **1** | **1** | 0 | 0 |
117: | TP1 签名 | **1** | 0 | 0 | 0 | 0 | 0 | **1** | 0 |
118: | `s` | 73 | 1 | 23 | 19 | 31 | 17 | 77 | 5 |
122: 1. **`bx=by=1` 的是 1、3、4、5、6、7 —— 六个用例，不是两个。**
125:    ⇒ 真正多批的只有 **2**（`bx>1`）与 **8**（`bx=1 && by>1`，第 128 炮正是照这一形态设计的）。

ops/radius/v596-bdsmall/NOTES.md
12:   | c1 | 75 | 16 | **25** | `ceil(75/25)=3` 轮；派发税 0.121×25 = 3.03 µs（16 核要 5 轮、48 核税 5.81） |
13:   | c7 | 75 | 48 | **25** | 同 c1（c7 是 fp16，所以删掉 `dtype_x != DT_FLOAT16`，让两支合一） |
14:   | c2 | 20 | 8 | **20** | m=20 时 `block_dim` 本已被 `min(48,20)` 钳到 20 ⇒ cap=20 **等价于回默认、不压核**；`ceil(20/20)=1` 轮，8 核要 3 轮 |
15:   | c8 | 20 | 8 | **20** | 同 c2 |
16:   | c3 | ≈950 | 16 | 16 | **不动**（这条分支只改了行号，数值没变） |

ops/radius/v587-bd4/NOTES.md
11: ## §2 `v586` 判题读数（本线的证据，sid `6b02d0ff85ad43bbe0c225f2`，`8/8 Pass`，均分 **25.71**）
15: | c1 `m=75` | 20.594 | 19.687 | **+0.91（变差）** | **`m=75` 压到 24 核会亏** ⇒ 恢复 48 |
16: | **c2 `m=20`** | **8.490** | 16.873 | **−8.38** | **跌破历史最好 12.520**；B=8 大幅获利 |
17: | c3 | 73.316 | 72.425 | +0.89 | **不变 ⇒ `m(c3) > 96`** |
18: | c4 | 1335.240 | 1333.543 | +1.70 | **不变 ⇒ `m(c4) > 96`** |
19: | c5 | 930.127 | 929.505 | +0.62 | **不变 ⇒ `m(c5) > 96`** |
20: | c6 | 425.010 | 424.918 | +0.09 | **不变 ⇒ `m(c6) > 96`** |
21: | c7 `m=75` | 17.610 | 15.687 | **+1.92（变差）** | 同 c1 ⇒ 恢复 48 |
22: | **c8 `m=20`** | **9.403** | 14.330 | **−4.93** | **跌破历史最好 12.436** |

AGENTS.md
296: > ④ c2/c8 都是 `m = 20`、`blockDim = 20`（每核 1 条查询，延迟摊不掉）。
623: > ③ **用例 2：填充率 `F/E = 159/160 = 99.375%`（这是比例，与 `E` 无关）**；由 `p = 1 − F/E` 直接得，无需知道 `E`。
624: > 与 `E` 有关的只是**空槽个数** `Z = E/160` 必须是整数 ⟹ **`E₂` 是 160 的整数倍**（`E=80` 已被排除，因为 `p·160 = 1` 是奇数而全 `(-1,-1)` 探针的 matched 必为偶）。**`160` / `320` 仍未分开 ⇒ 人数级换算仍禁止。**

ops/radius/v535-slots/NOTES.md
19: | c3 | 71.146 | 71.240 | +0.094 | 0 | < 262144 |
20: | c4 | 1332.853 | 1331.723 | −1.130 | 0 | **< 262144** |
21: | c5 | 928.517 | 928.283 | −0.234 | 0 | **< 262144** |
22: | c6 | 421.570 | 421.623 | +0.053 | 0 | < 262144 |
26: **8 格全部 0 档 ⇒ `m*K < 262144`（每一格）**。分辨率 262144 槽，1 档 ≈ 70 µs，所以"0 档"是硬结论不是噪声。

build/devlab/notes/PORTAL_STATE.md
348: **① v536 也是空炮，`m < 512` 是 0 台读数。**
349: `build/_mk_v536.py` L29 的 `OLD = "    tiling->spin = spin;"`（消费端赋值），而 `NEW` 的结尾是
350: `    spin = mw;` —— **替换串里没有把 `tiling->spin = spin;` 写回去** ⇒ `tiling->spin` 永远是 0，
354: （对照：v534 / v535 改的是**初始化** `uint32_t spin = 0u;`，整句被换成带初值的语句 ⇒ **它们是有效的**，
355: 所以 `n` 尺（8192 点/权重）与 `m*K < 262144` 这两条读数仍然成立。）

ops/radius/v598-bd20mix/op_host/radius.cpp
19:         int32_t num_cores_aiv = platform.GetCoreNumAiv();
20:         if (num_cores_aiv <= 0) {
21:             num_cores_aiv = 1;
35:         int64_t m = shape_y->GetStorageShape().GetDim(0);
42:         ge::DataType dtype_x = context->GetInputDesc(0)->GetDataType();
44:         ASCENDC_TPL_SEL_PARAM(context, DT_X);
56:         RadiusTilingData *tiling = context->GetTilingData<RadiusTilingData>();
65:         tiling->r = r;
68:         tiling->r2 = (r > 0.0f) ? (r * r) : 0.0f;
83:         uint32_t spin = 0u;
86:     uint32_t mw = (uint32_t)((m > 0 ? m : 0) >> 9);
87:     if (mw > 24u) { mw = 24u; }
88:     spin = mw;
99:         uint32_t qblk = 0u;
100:         const bool single_batch = (bx <= 1 && by <= 1);
101:         const bool tp1_sig = single_batch && ((m * k) == 2400);
102:         if (single_batch && !tp1_sig) {
103:             if (dtype_x == ge::DT_FLOAT16) {
104:                 qblk = (d >= 3) ? 2u : 8u;
106:                 qblk = (k >= 64) ? 4u : 8u;
109:         tiling->qblk = qblk;
112:         int32_t block_dim = num_cores_aiv;
113:         if (m > 0 && m < static_cast<int64_t>(block_dim)) {
114:             block_dim = static_cast<int32_t>(m);
135:         int32_t cap = block_dim;
142:         if (m > 0 && m <= 40) {
143:             cap = 20;
144:         } else if (tp1_sig && m > 0 && m <= 96) {
145:             cap = 20;
146:         } else if (single_batch && !tp1_sig && dtype_x == ge::DT_FLOAT16 && d == 2 && k >= 64) {
147:             cap = 16;
149:         if (cap < block_dim) { block_dim = cap; }
150:         if (block_dim < 1) { block_dim = 1; }
151:         context->SetBlockDim(block_dim);
154:         size_t *currentWorkspace = context->GetWorkspaceSizes(1);
155:         currentWorkspace[0] = 0;
198:                 .SetTiling(optiling::TilingFunc)

ops/radius/v598-bd20mix/op_kernel/radius_tiling.h
9: struct RadiusTilingData {
19:     float r;            // 原始 r（r <= 0 时整段 -1，见题面维度约束）
22:     uint32_t spin;
27:     uint32_t qblk;
28: };

ops/radius/v598-bd20mix/op_kernel/radius.cpp
2026:         args_.o0 = reinterpret_cast<__gm__ int64_t *>(out);
2029:         td_ = td;
2075:         args_.qblk = static_cast<int64_t>(td.qblk);   // [v325] 查询分块（0 = 逐查询扫描，v324 行为）
2076:         args_.o1 = args_.o0 + args_.m * args_.k;   // C8: row1 起点
2091:     const int64_t bn = static_cast<int64_t>(GetBlockNum());
2092:     const int64_t bid = static_cast<int64_t>(GetBlockIdx());
2104:     if (td_.spin != 0u) {
2105:         const int64_t iters = static_cast<int64_t>(td_.spin) * 30000LL;   // 1 权重 ≈ 30k 次乘加
2118:     const int64_t off = static_cast<int64_t>(reinterpret_cast<uint64_t>(args_.o0) & 63u);
2125:     if (off == 0 && (kk & 7) == 0) {
2129:         const int64_t q0 = m * bid / bn;
2130:         const int64_t q1 = m * (bid + 1) / bn;
2146:         const int64_t ph0 = ((64 - off) & 63) >> 3;
2147:         const int64_t ph1 = (ph0 - (e & 7)) & 7;      // row1 相位（差 e 个槽）
2148:         const int64_t qs0 = m * bid / bn;
2149:         const int64_t qs1 = m * (bid + 1) / bn;
2160:             lo0 = qs0 * kk + ((ph0 - qs0 * kk) & 7);
2171:             lo1 = qs0 * kk + ((ph1 - qs0 * kk) & 7);
2214:         if (ph1 > 0 && hi0 == e && lo0 < hi0) {
2219:             s1.q0 = 0;
2230:         if (d3) { RadiusRunSegs<3, true>(args_, s0, s1); } else { RadiusRunSegs<2, true>(args_, s0, s1); }
2232:         if (d3) { RadiusRunSegs<3, false>(args_, s0, s1); } else { RadiusRunSegs<2, false>(args_, s0, s1); }
2244:     KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0);
2245:     (void)workspace;
2247:     GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);
2250:     op.SetTiling(tiling_data);
2251:     op.Process();

ops/radius/v597-bd20all/op_host/radius.cpp
135:         int32_t cap = 20;
136:         if (cap < block_dim) { block_dim = cap; }
137:         if (block_dim < 1) { block_dim = 1; }
138:         context->SetBlockDim(block_dim);

ops/radius/v599-bdms20/op_host/radius.cpp
146:         } else if (single_batch && !tp1_sig && dtype_x == ge::DT_FLOAT16 && d == 2 && k >= 64) {
147:             cap = 16;
148:         } else {
149:             cap = 20;
150:         }
153:         context->SetBlockDim(block_dim);

ops/radius/v599-bdms20/NOTES.md
27: **本包把 c3 固定在 16（与 `v598` 同），只把 ms 三格压到 20。于是：**
31: | 四个 µs 格回到 **≈10 / 7 / 10 / 8** 且 ms ≈ 2620/1778/815 | **H1 成立（因果）** ⇒ 均分 **≈29.5**（新纪录），且证明「ms 压核」能换来小格翻倍 |
32: | 四个 µs 格回到 **≈21 / 16 / 14 / 13** 且 ms ≈ 2620/1778/815 | **H1 被否** ⇒ `v597` 是快窗口（H2）；均分 ≈21.7 |
48: ## §4 读数
50: **发出时刻 2026-11-22 21:1x（门禁：`v598` 20:57:21 + 10 min）**

build/shots_pending.tsv
242: v586-bdshape	6b02d0ff85ad43bbe0c225f2		2026-11-22T19:24:46
250: v596-bdsmall	6b02e1fb85ad43bbe0edbe63		2026-11-22T20:37:14
251: v597-bd20all	6b02e45985ad43bbe0f423a4		2026-11-22T20:47:20
252: v598-bd20mix	6b02e6b385ad43bbe0fab194		2026-11-22T20:57:22
253: v599-bdms20	6b02e96c85ad43bbe001fda0		2026-11-22T21:09:00

build/shotlog.tsv
260: 2026-11-22 19:24:47	v587-bd4	6b02d0ff85ad43bbe0c225f2	Pass prec=1 20.594us	Pass prec=1 8.490us	Pass	3-7=PPPPP 8=P@9.403us
261: 2026-11-22 19:33:43	v587-bd4	6b02d31785ad43bbe0c71de1	Pass prec=1 21.290us	Pass prec=1 16.540us	Pass	3-7=PPPPP 8=P@13.130us
266: 2026-11-22 20:11:26	v591-refire	6b02dbee85ad43bbe0dd913c	Pass prec=1 18.463us	Pass prec=1 15.590us	Pass	3-7=PPPPP 8=P@18.130us

build/bd40/REPORT.md
119: [BDENV] GetCoreNum=48 GetCoreNumAic=24 GetCoreNumAiv=48 GetCoreNumVector=0 GetSocVersion=1
123: **`npu-smi info`**：`| 5   910B2    | 0000:02:00.0 | 3452/65536 MB | AICore 0% |`、`Version=26.1.1`、`Innerversion=V100R001C10SPC009B220`
124: ⇒ **这台是 910B2，不是 910B3/B4。** `GetCoreNumAiv = 48`。

build/tabslim/REPORT.md
115: 3. **`m=200 K=64 n≥4096` 这类夹具**在 fp32 上会被 L1903 的 `RadiusBucketScan` **短路**（`if (BucketScan(...)) return;`）⇒
116:    `RadiusGridScan` 整段不执行。**用它做 A/B，读到的恒等于 no-op。** 改 `GridScan` 的包必须用 `m=75 K=8` 这类形状做对照。

build/route_bd/REPORT.md
3: > 仪器：`ops/radius/v580-bdknob`（内核 = `v373-ntab` 逐字节未改 `7CB9B829…`，host 加 `RDIM` 只降旋钮）；
5: > **本机共享时段 single-point 重复性 ±5 µs、双峰**（同期 `load≈11.7`）⇒ 跨格只认 best-of-3 的 `min`（ubdeep 标定）。
17: 0. **⚠️ 本节 1~3 条已被 §5 的悬崖扫削掉一大半**：`B ∈ 24…48` 在 n=4096 上是**平坦**的（`m` 不变时 24 块与 48 块同速）

ops/radius/v598-bd20mix/NOTES.md
65: | µs | 21.497 | 15.977 | 71.211 | **1331.606** | **928.271** | **423.568** | 13.897 | 13.057 |
72: | c2 | **20 / 20 / 20** | 15.210 | **7.167** | 15.977 | 同配置，2.2× 差 ⇒ 窗口 |
73: | c8 | **20 / 20 / 20** | 18.230 | **7.807** | 13.057 | 同配置，2.3× 差 ⇒ 窗口 |
74: | c1 | 25 / 20 / 20 | 18.637 | 9.957 | 21.497 | 噪声带内 |
75: | c7 | 25 / 20 / 20 | 20.570 | 10.340 | 13.897 | 噪声带内 |
81: ### §5.1 「快窗口」定量
82: [VT]597 把四个 µs 格同时砍半，而**同一发里 ms 三格严格按 1/B 变慢（20→40 的 2.00×，无任何时钟加速痕迹）**
83: ⇒ 那不是节点整体变快（否则 ms 格会一起变快），而是**框架侧/调度侧的每-launch 开销偶发归零**。
```

## 实验回执与范围

`build/shots_pending.tsv:253` 已登记 v599 的 SID 和时刻。检查时 `ops/radius/v599-bdms20/NOTES.md:48–50` 只有时刻占位。命令 61 在 build、data、该包和 2_roxy 中按完整 SID 搜索，当时唯一命中 pending 表。`build/shotlog.tsv:266` 为台账末行。没有查询平台。

首次写文件前运行下列只读检查，旧基线为 2026-11-20T20:19:30+0800，报告 198 项越界，`RESULT: FAIL`。`handoff/gpt/tools/check_scope.py:199–207` 的允许列表没有本任务授权的 `2_roxy/`。本任务只写报告与证据。命令 42 另存了写入前、排除 `2_roxy` 后的 Git 状态摘要用于交付前比对。摘要覆盖 Git 所报告的路径和状态码，无法检测既有脏文件内的进一步改字。

```powershell
$env:PYTHONIOENCODING='utf-8'; python -B handoff/gpt/tools/check_scope.py --check | Select-String '基线时间|越界改动|RESULT|2_roxy'
```

## 复核命令原文

第一条读取简报。其后按实际调查顺序编号。命令 48–51 首次遇到进程启动失败，52–55 是成功重试。带 `Select-Object -First` 的探索性检索只供定位。报告采用上文的逐文件摘录及原始代码。

```powershell
Get-Content -Raw -Encoding UTF8 -LiteralPath '2_roxy/BRIEF.md'
```

**1**

```powershell
rg --files --hidden 2_roxy
```

**2**

```powershell
rg -n '^#|check_scope|\[UNVERIFIED\]|c2/c8 都是|形状普查' AGENTS.md
```

**3**

```powershell
rg -n '^' ops/radius/v596-bdsmall/NOTES.md ops/radius/v597-bd20all/NOTES.md ops/radius/v598-bd20mix/NOTES.md
```

**4**

```powershell
rg -n '^' build/tabslim/REPORT.md build/bd40/REPORT.md build/route_bd/REPORT.md
```

**5**

```powershell
rg -n '^' build/research/specialize/REPORT.md
```

**6**

```powershell
rg -n 'v574|v586|v59[0-9]' build/shotlog.tsv; rg -n 'def |write|open\(|subprocess|--check' handoff/gpt/tools/check_scope.py
```

**7**

```powershell
rg -n 'block_dim|SetBlockDim|GetCoreNumAiv|SetTiling|SetWorkspace' ops/radius/v590-bdstable/op_host/radius.cpp
```

**8**

```powershell
rg -n '^' ops/radius/v598-bd20mix/op_host/radius.cpp | Select-Object -First 205
```

**9**

```powershell
rg -n 'GetBlock(Num|Idx)|qblk|q0 =|q1 =|block_dim|SetTiling|workspace|args_\.q[01]|REGISTER_TILING|GET_TILING|RadiusRunRange\(' ops/radius/v598-bd20mix/op_kernel/radius.cpp | Select-Object -Last 94
```

**10**

```powershell
rg -n '^' ops/radius/v598-bd20mix/op_kernel/radius_tiling.h ops/radius/v598-bd20mix/op_kernel/tiling_key_radius.h
```

**11**

```powershell
rg -n 'm=|M=|m ≈|K=|k=|2/17|910B|核数悬崖' build/route_bd/REPORT.md build/bd40/REPORT.md build/tabslim/REPORT.md | Select-Object -First 65
```

**12**

```powershell
rg --files build docs ops/radius | rg -i '(shape|fingerprint|case_shape|profile|bd20|bd8|/v586|\\v586)' | Select-Object -First 160
```

**13**

```powershell
rg -n '^' ops/radius/v590-bdstable/op_host/radius.cpp | Select-Object -Skip 134 -First 18
```

**14**

```powershell
rg -n '^' ops/radius/v598-bd20mix/op_kernel/radius.cpp | Select-Object -Skip 2076 -First 177
```

**15**

```powershell
rg -n 'c[3456].*(m∈|m ∈|m=|m≈|m ≥|m <|m 在|m 的|M∈|M=|M≈)' ops/radius -g 'NOTES.md' -g 'v*/**' --max-columns 360 | Select-String 'v5[23456789][0-9]' | Select-Object -Last 55
```

**16**

```powershell
rg -n 'c[1-8]|TP[1-8]' docs/research/shape_recon.md | Select-Object -First 35
```

**17**

```powershell
rg --files --hidden ops/radius | rg 'v5(36|37|38|39|86|99)|v60[0-9]' | rg '(NOTES|REPORT)'
```

**18**

```powershell
rg -n '^' ops/radius/v599-bdms20/NOTES.md
```

**19**

```powershell
rg -n 'c[1-8]|用例|\[|∈' ops/radius/v536-mruler/NOTES.md ops/radius/v538-whyprobe2/NOTES.md | Select-Object -Last 54
```

**20**

```powershell
rg -n '精确|已钉|c[3-6].*(512|1023|153[56]|5119|1024|12288|数尺|m ≥|m≥)|m∈' build docs ops/radius -g '*.md' --max-columns 340 | rg '(ruler|mruler|m_ruler|census|c3_hunt|WHY|METER|probe536|v536|shape|反解)' | Select-Object -First 100
```

**21**

```powershell
rg -n 'c2|c8|8.490|9.403|cap =' ops/radius/v586-bdshape/NOTES.md; rg -n '^' build/shotlog.tsv | Select-Object -Last 11
```

**22**

```powershell
rg --files --hidden data build | rg -i '(6b02e[146]|v599|bdms20|m_ruler|mruler|shape_truth|shape_lock|whyprobe)' | Select-Object -First 90
```

**23**

```powershell
rg -n '^' ops/radius/v536-mruler/NOTES.md; rg -n 'spin|mw' ops/radius/v574-reblood536/op_host/radius.cpp ops/radius/v536-mruler/op_host/radius.cpp
```

**24**

```powershell
rg -n 'E.?=.?160|M.?=.?20.{0,25}K.?=.?8|m.?=.?20.{0,25}k.?=.?8|c8.{0,40}K.?=.?8' AGENTS.md docs build/shape build/shapemeter -g '*.md' --max-columns 360 | Select-Object -First 38
```

**25**

```powershell
rg -n 'c[3456].*(m≈|m∈|m ≤|m<|m≥|m∈|m.?≈.?950|m.{0,3}512|m.{0,3}511)' build -g 'REPORT.md' --max-columns 420 | Select-Object -First 42
```

**26**

```powershell
rg -n 'max_num_neighbors|262144|1,?024|1024' data/statements.md | Select-Object -First 30; rg -n '第 131|K≥64|TP1|\| fp16|单批' build/research/specialize/REPORT.md | Select-Object -First 18
```

**27**

```powershell
rg -n 'cap =|block_dim|SetBlockDim|spin' ops/radius/v597-bd20all/op_host/radius.cpp; rg -n 'spin|RadiusGridScan|qblk' ops/radius/v598-bd20mix/op_kernel/radius.cpp | Select-Object -Last 22
```

**28**

```powershell
rg -n 'v599-bdms20|6b02e6b385ad43bbe0fab194' -g '*.tsv' -g '*.md' -g '*.json' -g '!ops/**' -g '!2_roxy/**' -g '!handoff/**' -g '!refs/**' -g '!*.min.json' --max-columns 350 | Select-Object -First 30
```

**29**

```powershell
rg -n 'spin|失联|失效|作废|m 尺|槽尺|n 尺' build/ms_probe/REPORT.md ops/radius/v537-whyprobe/NOTES.md ops/radius/v538-whyprobe2/NOTES.md ops/radius/v574-reblood536/NOTES.md
```

**30**

```powershell
rg -n 'K.?=.?8|M.?=.?20|m.?=.?20' docs/05-radius-复盘-1of8到7of8-20261120.md build/research/specialize/REPORT.md | Select-Object -First 34; rg -n '^' data/statements.md | Select-Object -Skip 280 -First 40
```

**31**

```powershell
rg --files --no-ignore data | rg -i '(6b02e|6b02d0ff|bdms20|v599)' | Select-Object -First 60; rg --files --no-ignore 2_roxy
```

**32**

```powershell
rg -n -i 'aclprof|op_summary|task duration|容器.{0,16}用例|每个用例.{0,16}(进程|容器)|同一.{0,8}(容器|进程)|warm.?up' docs -g '*.md' --max-columns 380 | Select-Object -First 28
```

**33**

```powershell
rg -n '^' handoff/gpt/tools/check_scope.py | Select-Object -Skip 135 -First 121
```

**34**

```powershell
rg -n 'm.?[=≈].{0,4}950|m.{0,4}409[56]|m < 512|m<512|tiling->spin' build -g '*.md' --max-columns 330 | Select-String -Pattern '尺|失效|漏|权重|量出|上界|没写|未写' | Select-Object -First 48
```

**35**

```powershell
rg -n 'm 尺|m.?≈|m ∈|m∈|m≈|m <|m·K|m\*K|c3.*[0-9]00|c6.*[0-9]00|第 24' build/devlab/notes/PORTAL_STATE.md | Select-Object -Last 55
```

**36**

```powershell
rg -n '^' (Get-ChildItem ops/radius/v535-*/NOTES.md).FullName
```

**37**

```powershell
rg -n '^' AGENTS.md | Select-String '^(60[6-9]|61[0-9]|62[0-9]):'; rg -n '定值|K =|M =|m =|k =|m=20|K=8' docs/05-radius-复盘-1of8到7of8-20261120.md | Select-Object -Last 16
```

**38**

```powershell
rg -n '^' ops/radius/v599-bdms20/op_host/radius.cpp | Select-Object -Skip 141 -First 15; rg --files --hidden --no-ignore ops/radius/v596-bdsmall ops/radius/v597-bd20all ops/radius/v598-bd20mix ops/radius/v599-bdms20
```

**39**

```powershell
rg -n '^' 2_roxy/BRIEF.md | Select-Object -Last 44; rg -n 'sid|6b02d0ff' ops/radius/v586-bdshape/NOTES.md ops/radius/v587-bd4/NOTES.md
```

**40**

```powershell
rg -n 'H1|v599|6b02e459|21:1[0-9].*bdms' -g '*.md' -g '*.tsv' -g '!handoff/**' -g '!refs/**' --max-columns 250 build/shotlog.tsv ops/radius/v599-bdms20/NOTES.md
```

**41**

```powershell
@'
from pathlib import Path
from hashlib import md5,sha256
from difflib import unified_diff
roots=[next(Path("ops/radius").glob(f"v{i}-*")) for i in (596,597,598,599)]
def manifest(root):
    return {p.relative_to(root).as_posix():p.read_bytes() for p in root.rglob("*") if p.is_file()}
sets=list(map(manifest,roots))
for p in sorted(set.union(*(set(x) for x in sets))):
    print(p, len({s.get(p) for s in sets}), "distinct versions")
for r,s in zip(roots,sets):
    for p in ("op_kernel/radius.cpp","op_host/radius.cpp"):
        b=s[p]; lf=b.replace(b"\r\n",b"\n"); print(r.name,p,len(b),md5(b).hexdigest(),len(lf),md5(lf).hexdigest())
for a,b in [(0,2),(1,2),(2,3)]:
    print("".join(unified_diff(sets[a]["op_host/radius.cpp"].decode().splitlines(True),sets[b]["op_host/radius.cpp"].decode().splitlines(True),roots[a].name,roots[b].name,n=1)))
'@ | python -B -X utf8 -
```

**42**

```powershell
@'
import subprocess,hashlib
p=subprocess.check_output(["git","--no-optional-locks","status","--porcelain=v1","-z","--untracked-files=all","--",".",":(exclude)2_roxy/**"])
print("outside 2_roxy status bytes",len(p),"sha256",hashlib.sha256(p).hexdigest())
'@ | python -B -
```

**43**

```powershell
rg -n '^' ops/radius/v587-bd4/NOTES.md | Select-Object -First 28; rg -n '^' build/research/specialize/REPORT.md | Select-Object -Skip 98 -First 29
```

**44**

```powershell
rg --files ops/radius | rg 'v5[34][0-9].*NOTES'; rg -n 'm 尺|m尺|m.?>>.?[0-9]|m/512' ops/radius -g 'NOTES.md' --max-columns 330 | Select-String 'v5[4-9]|v60' | Select-Object -First 42
```

**45**

```powershell
rg -n '^' build/devlab/notes/PORTAL_STATE.md | Select-Object -Skip 345 -First 18; rg -n '^' data/statements.md | Select-String '^(28[0-9]|29[0-9]|30[0-6]):' | Select-Object -First 18
```

**46**

```powershell
rg -n 'tiling->spin|mw' ops/radius/v535-slots/op_host/radius.cpp; rg -n 'td_ =|o0 =|o1 =|td_\.spin' ops/radius/v598-bd20mix/op_kernel/radius.cpp
```

**47**

```powershell
rg -n '^' build/route_bd/REPORT.md | Select-Object -First 20; rg -n 'B=1|1 核|半机' ops/radius/v584-bd1full/NOTES.md | Select-Object -Last 9
```

**48**

```powershell
Get-ChildItem -Force -Directory -Name | Sort-Object
```

**49**

```powershell
rg -n '^' ops/radius/v590-bdstable/op_host/radius.cpp | Select-Object -First 45; rg -n '^' ops/radius/v535-slots/op_host/radius.cpp | Select-Object -Skip 81 -First 8
```

**50**

```powershell
@'
a=[18.637,15.210,71.571,1332.003,929.298,421.578,20.570,18.230]
b=[9.957,7.167,110.171,2620.761,1777.721,814.842,10.340,7.807]
c=[21.497,15.977,71.211,1331.606,928.271,423.568,13.897,13.057]
for i,(x,y,z) in enumerate(zip(a,b,c),1):
    print(i, "597-598 %.3f; 597/598 %.4f; 598/597 %.4f; 596/597 %.4f; midpoint %.3f"%(y-z,y/z,z/y,x/y,(y+z)/2))
'@ | python -B -
```

**51**

```powershell
rg --files -g '*599*' -g '!*.cpp' -g '!handoff/**' | Select-Object -First 40; rg -n 'tiling->spin|memset|GetTilingData' ops/radius/v596-bdsmall/op_host/radius.cpp ops/radius/v597-bd20all/op_host/radius.cpp ops/radius/v598-bd20mix/op_host/radius.cpp
```

**52**

```powershell
@'
a=[18.637,15.210,71.571,1332.003,929.298,421.578,20.570,18.230]
b=[9.957,7.167,110.171,2620.761,1777.721,814.842,10.340,7.807]
c=[21.497,15.977,71.211,1331.606,928.271,423.568,13.897,13.057]
for i,(x,y,z) in enumerate(zip(a,b,c),1):
    print(i, "597-598 %.3f; 597/598 %.4f; 598/597 %.4f; 596/597 %.4f; midpoint %.3f"%(y-z,y/z,z/y,x/y,(y+z)/2))
'@ | python -B -
```

**53**

```powershell
Get-ChildItem -Force -Directory -Name | Sort-Object
```

**54**

```powershell
rg -n '^' ops/radius/v590-bdstable/op_host/radius.cpp | Select-Object -First 45; rg -n '^' ops/radius/v535-slots/op_host/radius.cpp | Select-Object -Skip 81 -First 8
```

**55**

```powershell
rg --files -g '*599*' -g '!*.cpp' -g '!handoff/**' | Select-Object -First 40; rg -n 'tiling->spin|memset|GetTilingData' ops/radius/v596-bdsmall/op_host/radius.cpp ops/radius/v597-bd20all/op_host/radius.cpp ops/radius/v598-bd20mix/op_host/radius.cpp
```

**56**

```powershell
rg --files --no-ignore build | rg -i '(6b02e[146]|6b02d0ff|bdms20|v599|shots_20261122|2026-11-22)' | Select-Object -First 70
```

**57**

```powershell
rg -n '19:24|6b02d0ff|v599|6b02e6b3' -g '*.json' -g '*.tsv' -g '*.log' -g '*.txt' --no-ignore data build -l | Select-Object -First 55
```

**58**

```powershell
rg -n '^' ops/radius/v598-bd20mix/op_kernel/radius.cpp | Select-Object -Skip 2027 -First 15; rg -n '^\s*(136|137|138|139)' 2_roxy/BRIEF.md; rg -n 'c3.*[Mm]|M ?[≈=]' build/c3_hunt/REPORT.md | Select-Object -First 15
```

**59**

```powershell
rg -n 'v59[5-9]|6b02d0ff|6b02e' build/shots_pending.tsv | Select-Object -Last 15; rg -n -o '6b02(e1fb|e459|e6b3|d0ff)[a-f0-9]{16}' build/shots_cache.json | Select-Object -Last 10
```

**60**

```powershell
rg -n 'v599|cap =|single_batch' ops/radius/v599-bdms20/NOTES.md ops/radius/v599-bdms20/op_host/radius.cpp | Select-Object -Last 17; rg -n 'RESULT|git\(' handoff/gpt/tools/check_scope.py | Select-Object -First 18
```

**61**

```powershell
rg -n --hidden --no-ignore -l '6b02e96c85ad43bbe001fda0' build data ops/radius/v599-bdms20 2_roxy | Select-Object -First 40
```

**62**

```powershell
rg -n '^' build/shots_pending.tsv | Select-Object -Last 22; rg -n '^' 2_roxy/BRIEF.md | Select-Object -First 46
```

**63**

```powershell
rg -n 'workspace|GetBlockNum|bid / bn|bid \+ 1\) / bn|off == 0|td_\.spin' ops/radius/v598-bd20mix/op_kernel/radius.cpp | Select-Object -Last 13; rg -n 'per.case|逐 Case|逐用例|以 CannJudge' data/statements.md | Select-Object -Last 8
```

**64**

```powershell
@'
from pathlib import Path
sources={
"build/research/specialize/REPORT.md":[101,102,103,104,106,112,113,114,115,117,118,122,125],
"ops/radius/v596-bdsmall/NOTES.md":[12,13,14,15,16],
"ops/radius/v587-bd4/NOTES.md":[11,15,16,17,18,19,20,21,22],
"AGENTS.md":[296,623,624],
"ops/radius/v535-slots/NOTES.md":[19,20,21,22,26],
"build/devlab/notes/PORTAL_STATE.md":[348,349,350,354,355],
"ops/radius/v598-bd20mix/op_host/radius.cpp":[19,20,21,35,42,44,56,65,68,83,86,87,88,99,100,101,102,103,104,106,109,112,113,114,135,142,143,144,145,146,147,149,150,151,154,155,198],
"ops/radius/v598-bd20mix/op_kernel/radius_tiling.h":[9,19,22,27,28],
"ops/radius/v598-bd20mix/op_kernel/radius.cpp":[2026,2029,2075,2076,2091,2092,2104,2105,2118,2125,2129,2130,2146,2147,2148,2149,2160,2171,2214,2219,2230,2232,2244,2245,2247,2250,2251],
"ops/radius/v597-bd20all/op_host/radius.cpp":[135,136,137,138],
"ops/radius/v599-bdms20/op_host/radius.cpp":[146,147,148,149,150,153],
"ops/radius/v599-bdms20/NOTES.md":[27,31,32,48,50],
"build/shots_pending.tsv":[242,250,251,252,253],
"build/shotlog.tsv":[260,261,266],
"build/bd40/REPORT.md":[119,123,124],
"build/tabslim/REPORT.md":[115,116],
"build/route_bd/REPORT.md":[3,5,17],
"ops/radius/v598-bd20mix/NOTES.md":[65,72,73,74,75,81,82,83]
}
for p,ids in sources.items():
    lines=Path(p).read_text(encoding='utf-8-sig').split('\n')
    print('\n'+p)
    for i in ids:
        s=lines[i-1].replace('\x0b','[VT]').replace('\x08','[BS]').rstrip('\r')
        print(f'{i}: {s}')
'@ | python -B -X utf8 -
```

## 交付前补录：v599 已有跨包读数 [UNVERIFIED]

前面的完整 SID 搜索只命中 pending 表。随后工作区出现后继包 v600；它按包名记录 v599，不含 v599 的完整 SID。实际八格引用以该文件第 19–28 行为准。本文没有调用平台或设备。

```text
ops/radius/v600-c3full/NOTES.md
19: | 格 | v597（全 20） | v599（c3=16、ms=20、小格 20） | 复现差 |
21: c1    9.957      9.885
22: c2    7.167      6.804
23: c3  110.171    109.175
24: c4 2620.761   2620.298
25: c5 1777.721   1777.423
26: c6  814.842    814.849
27: c7   10.340     10.258
28: c8    7.807      7.278
42: 笔记给出 c3 的 k=64、m·k=60800。对照 v596 笔记第 16 行只给 m≈950。

ops/radius/v600-c3full/op_host/radius.cpp
147:            cap = block_dim;   // c3: 不压核（回到默认 40）
149:            cap = 20;
153:        context->SetBlockDim(block_dim);
```

补录时的只读命令原文：

```powershell
rg -n '60800|60,800|60 800' build docs ops/radius -g '*.md' --max-columns 340 | Select-String 'c3|950|K=64|m·k' | Select-Object -First 35
```

```powershell
rg -n '^' ops/radius/v600-c3full/NOTES.md | Select-Object -First 62; rg -n 'cap = block_dim|cap = 20|SetBlockDim' ops/radius/v600-c3full/op_host/radius.cpp
```

```powershell
rg -n '9\.885|109\.175' build/shots_cache.json build/shotlog.tsv ops/radius/v598-bd20mix/NOTES.md ops/radius/v599-bdms20/NOTES.md
```

```powershell
Get-ChildItem ops/radius -Directory -Name | Where-Object { $_ -match '^v6\d\d-' } | Sort-Object
```

边界脚本在写入前报 198 项，写入两份文档后报 200 项、RESULT: FAIL。两次采用同一条 --check 命令（见上文）。排除 2_roxy 的 Git 状态摘要也由 25432 字节变为 25808 字节，期间观察到了 v600-c3full，因此不能给整棵共享工作树签发 SCOPE OK。此次写操作目标只有 2_roxy/EVIDENCE.md 与 2_roxy/REPORT.md。

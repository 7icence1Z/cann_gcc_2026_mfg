# C 部分：单核 vs 多核写回差分（本文件由 build/localdiscrim/hostsim_mc.py 生成）

- 生成时刻 `2026-11-18 16:06:02`；运行 64 次 hostsim 调用，总耗时 71 s
- `tools/radius_ref.py` md5 `7451A646E7C85C8993F1444273626FF2`；`tools/radius_hostsim.py` md5 `F4F99CBFB0B6487509D80886DB162AD6`
- 内核 md5：`q0mark` = `698B9F60C1E7D9F6F25ACF74606E40BA`；`v260` = `7D612DDE73EF4F8DAA5C9CD1AAEA4725`；`v260_probeon` = `AE56C78284F34B3619DDC61297104067`；`v261` = `D3319CBA9A2B3EDEA3E8696B29A70D88`；`v261_probeon` = `8E1A0A14B98E267E3D80F8B3E1EA3FFF`

## C0 先问"那条分支跑了吗"：hostsim 的 IO 模式能执行到哪一行

读源码的结论（`tools/radius_hostsim.py` L341–349，`ops/radius/v260-q2ref/op_kernel/radius.cpp` L53/L336）：

1. IO 模式（也含 `--all`）**直接调自由函数** `RadiusRunRange<DD,FP16>(a)`，`RadiusCoreArgs` 是驱动手工填的；
2. `args_.probe` 只在 `Process()` 里由 `td_` 计算（L336），而 `Process()` 依赖 `SetTiling()`；**两者都没被调用**；
3. 于是 `a.probe` 恒等于它的结构体默认值 `bool probe = false;`（L53）⇒ **`if (probe)` 那一段（L192–202，哨兵锚点尺）在本地永远不执行**。

下面用一个"同输入同包"的实验把这条钉死：两个包唯一的差别就在 `if (probe)` 里面。

| 内核 | 用例 | bn | 输出与 `wrap` 格逐元素相同 | 出现 `row1 == -2`（哨兵） |
|---|---|---|---|---|
| v260 | C-min-bx3 | 1 | YES | 0 |
| v260 | C-min-bx3 | 40 | YES | 0 |
| v261 | C-min-bx3 | 1 | YES | 0 |
| v261 | C-min-bx3 | 40 | YES | 0 |

⇒ `v260` 与 `v261` 在 IO 模式下**逐元素相同**（差异 0 个元素），而两个包唯一的源码差别是 `if (probe)` 里的标记区（`[0,3m/8)` vs `[3m/10,2m/5)`）。
⇒ **这条"相同"是死代码造成的，不是语义相同的证据。** 反过来说：本地 hostsim **无法**验证 v260/v261 的任何锚点尺读数。

## C1 控制：`seg` 分支是活的（同一组坐标，bx 3→1 换窗）

| 用例 | bx | 与 `wrap` 格相同 | 与 `full` 格相同 | 与 `closed` 格相同 | 与 `suffix` 格相同 |
|---|---|---|---|---|---|
| C-min-bx3 | 3 | True | False | False | False |
| C-min-bx1 | 1 | True | True | True | True |
| C-grid-k8-bx3 | 3 | True | False | False | False |
| C-grid-k8-bx1 | 1 | True | True | True | True |

同一组点、同一条 kernel，只把 `bx` 从 3 改成 1：2 查询的用例差 **2 个元素**，20 查询的用例差 **76 个元素**（`out` 一共 320 个元素）。
`bx=3` 时输出只等于 `wrap` 格（`closed/suffix/full` 三格全不等）；`bx=1` 时四格本来就互相重合（见 `partAB.md` 的 A-single，四格互异类数 = 1）⇒ 输出等于四格中的任何一个都说明**扫描窗（池 + 起点）确实被 `a.seg = (bx>1)` 切换了**，这条门控不是死代码（AGENTS §8.5 的先决条件）。


## C2 单核 bn=1 vs 多核 bn=40：同包同输入逐元素差分

40 核的块划分（`run_kernel` 的 `q0 = m*bid/bn`）在 `m=20, bn=40` 时是「偶数 bid 空、奇数 bid 恰好 1 个查询」⇒ 实际用到 20 个非空核，1 核 ↔ 1 查询，正好是「两个核往同一片 GM 写」最容易出问题的形状。

| k | v260 bn1 vs bn40 | v261 bn1 vs bn40 | 与 `wrap` 格相同 | 归属违例槽 | 残留 777 元素 | 非空核数 |
|---|---|---|---|---|---|---|
| 1 | 0 | 0 | YES | 0 | 0 | 20 |
| 2 | 0 | 0 | YES | 0 | 0 | 20 |
| 3 | 0 | 0 | YES | 0 | 0 | 20 |
| 4 | 0 | 0 | YES | 0 | 0 | 20 |
| 5 | 0 | 0 | YES | 0 | 0 | 20 |
| 6 | 0 | 0 | YES | 0 | 0 | 20 |
| 8 | 0 | 0 | YES | 0 | 0 | 20 |
| 32 | 0 | 0 | YES | 0 | 0 | 20 |

「归属违例槽」= 槽 `s` 的 `row0[s]` 既不是属主查询 `s//k`、也不是未命中标记 `-1` 的个数（bn=1 与 bn=40 两份输出合起来数）；「残留 777」= hostsim 的 `out.assign(2E, 777)` 预填值没被写回覆盖掉的元素个数（0 ⇒ 每个元素都被写到了）。

块大小不是单一取值时也一样（同一个 k，换成 3 核 / 7 核）：

| k | bn=1 vs bn=3 | bn=1 vs bn=7 |
|---|---|---|
| 1 | 0 | 0 |
| 2 | 0 | 0 |
| 4 | 0 | 0 |
| 8 | 0 | 0 |

## C3 控制：把 `probe` 默认值改成 true（只改一个 token），同输入再跑

`controls/v260_probeon.cpp` / `controls/v261_probeon.cpp` = 各自真包把`bool probe = false;` 改成 `bool probe = true;`（各改 1 处，其余一字不动）⇒ `if (probe)` 段第一次在本地真正执行。预测由源码直接算出：标记区内 `row0 = i`、区外 `row0 = -3`，`row1` 恒 `-2`，`k` 个槽**全写**。

| 内核 | m | 标记区（查询号） | bn=1 与预测逐槽相符 | bn=40 与预测逐槽相符 | bn1 vs bn40 | 越出预测的槽 |
|---|---|---|---|---|---|---|
| v260_probeon (k=2) | 20 | `[0,7)` | True | True | 0 | 0 |
| v260_probeon (k=8) | 20 | `[0,7)` | True | True | 0 | 0 |
| v261_probeon (k=2) | 20 | `[6,8)` | True | True | 0 | 0 |
| v261_probeon (k=8) | 20 | `[6,8)` | True | True | 0 | 0 |

⇒ 同一输入、同一 `m=20`：**两个控制包输出差 14 个元素**（标记区 `[0,7)` vs `[6,8)`）；而真包 `v260` / `v261` 在**同一输入**上差 **0** 个元素。

⇒ `v260` 与 `v261` 的源码差别确实只落在 `if (probe)` 里；真包在本地相同，原因是那一段**没有执行**，不是两个包语义相同。⇒ **本地 hostsim 不能验证这两包的锚点尺读数。**

## C4 控制：`--io-bn` 真的传进 kernel 了吗（`q0mark`，依赖块划分）

`v260_q0mark` = `v260_probeon` 再把标记区左端 `(a.m >> 2)` 换成 `(a.q0)`（一个 token）。`a.q0` 是核的查询区间起点 ⇒ 输出直接依赖块划分。

| k | bn=1 与 bn=40 差异元素数 | 首个差异元素下标 | 槽 | 行 | 该查询 | 槽内位次 | 相邻两槽 |
|---|---|---|---|---|---|---|---|
| 1 | 18 | 2 | 2 | 0 | 2 | 0 | 1,3 |
| 2 | 36 | 4 | 4 | 0 | 2 | 0 | 3,5 |
| 3 | 54 | 6 | 6 | 0 | 2 | 0 | 5,7 |
| 4 | 72 | 8 | 8 | 0 | 2 | 0 | 7,9 |
| 8 | 144 | 16 | 16 | 0 | 2 | 0 | 15,17 |

⇒ `--io-bn` 确实改变了 kernel 的行为（差异数 > 0），所以 C2 里"bn=1 与 bn=40 相同"不是"bn 参数被忽略"造成的假读数。

## C5 32 B 写粒度模型：哪些 k 让两个核写同一行

这一节是**模型推演**（Python 计算），不是 hostsim 读数：hostsim 的驱动是`for bid in 0..bn-1` 的**顺序循环**，没有真并发，本地不可能复现写回冲突（AGENTS §4.1 也写明"本地 hostsim 没有对齐规则，会 100% 全绿"）。

模型口径：`out` 是 `(2,E)` 的 int64，元素 `8 B` ⇒ 一行 32 B 装 **4 个 int64**；查询 `i` 的槽基线是 `i*k`（第 0 行）与 `E + i*k`（第 1 行）。按 `m=20, bn=40` 的块划分（1 核 ↔ 1 查询）统计"每一行有几个写者核"。

| k | E=M*k | 有写入的 32B 行数 | 被 ≥2 个核写的行数 | 相邻查询共线 | E 非 4 的倍数（行边界错位） |
|---|---|---|---|---|---|
| 1 | 20 | 10 | **10** | 15/19 处 | no |
| 2 | 40 | 20 | **20** | 10/19 处 | no |
| 3 | 60 | 30 | **30** | 15/19 处 | no |
| 4 | 80 | 40 | **0** | 0/19 处 | no |
| 5 | 100 | 50 | **30** | 15/19 处 | no |
| 6 | 120 | 60 | **20** | 10/19 处 | no |
| 7 | 140 | 70 | **30** | 15/19 处 | no |
| 8 | 160 | 80 | **0** | 0/19 处 | no |
| 16 | 320 | 160 | **0** | 0/19 处 | no |
| 32 | 640 | 320 | **0** | 0/19 处 | no |

⇒ **不共线的 k = [4, 8, 16, 32]**；**共线的 k = [1, 2, 3, 5, 6, 7]**。
⇒ 判据：**`k % 4 == 0` ⇔ 相邻查询的槽不共 32 B 行**（`k*8 % 32 == 0`），此时 `E = M*k` 也必是 4 的倍数，行尾与第 1 行行首也不会错位。`k % 4 != 0` 时，每 `k` 个槽就有一个跨界行被两个核各写一半；`k = 1,2,3` 时**整个输出块还不到一行**（`k*8 < 32`），`m=20` 时 `k=1` 的一行里坐着 4 个不同查询。

若硬件按 32 B 整行落盘（`Duplicate`/向量写的实测粒度，见 AGENTS §4.1），则两个核写同一行时，后写者的整行写回会把先写者的那 2 个 int64 一起覆盖成自己的值（或触发 `ACL error 507035`）⇒ 受害槽是"上一查询的末 `k mod 4` 个槽"或"下一查询的首 `4-(k mod 4)` 个槽"。这部分在本地无法观测，只能作为真机风险登记。

## C 部分结论

1. **`v260` 与 `v261` 在本地 IO 模式下逐元素相同（差异 0 个元素）**，但这是死代码造成的：两个包的唯一差异在 `if (probe)` 内部，而 `probe` 只由 `Process()` 置位，hostsim 不走 `Process()`。一旦把 `probe` 默认值改成 true（控制内核），两个包立刻分道（预测与实测逐槽相符）⇒ **本地不能用来验证这两包的锚点尺读数。**
2. **单核 bn=1 与 40 核 bn=40 的输出逐元素相同**（全部 8 个 `k`、两个包，差异元素 0 个），且"归属违例槽数 = 0"⇒ 在顺序驱动下没有跨核写回串味。**但这条不能推出真机也相同**：冲突需要真并发 + 32 B 整行写粒度，两者本地都没有。
3. **让两个核写同一 32 B 行的 `k` 是 `k % 4 != 0`**（含 `k=1,2,3` 这种整块不足一行的情形）；`k % 4 == 0` 时每个查询的槽区间与 32 B 行边界对齐，任意两个核都不共行。判题若真的出现多核写回差分，第一步就该去看 `K % 4`。

## 附：逐次运行溯源（每个 `out/*.txt` 由哪个内核 md5 产生）

统一命令形态：`python tools/radius_hostsim.py --io-case build/localdiscrim/cases/<case> --io-out build/localdiscrim/out/<out> --io-bn <bn> --kernel <kernel>`，子进程环境里剥掉了全部 `RADIUS_*` 变量。

| 输出文件 | 内核 | 内核 md5 | bn | 生成时刻 | 耗时 |
|---|---|---|---|---|---|
| `v260_C-min-bx3_bn1.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 1 | 16:06:04 | 1.2 s |
| `v260_C-min-bx3_bn40.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 40 | 16:06:05 | 1.1 s |
| `v261_C-min-bx3_bn1.txt` | v261 | `D3319CBA9A2B3EDEA3E8696B29A70D88` | 1 | 16:06:06 | 1.1 s |
| `v261_C-min-bx3_bn40.txt` | v261 | `D3319CBA9A2B3EDEA3E8696B29A70D88` | 40 | 16:06:07 | 1.1 s |
| `v260_C-min-bx1_bn1.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 1 | 16:06:08 | 1.1 s |
| `v260_C-grid-k8-bx3_bn1.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 1 | 16:06:09 | 1.1 s |
| `v260_C-grid-k8-bx1_bn1.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 1 | 16:06:10 | 1.1 s |
| `v260_grid_k1_bn1.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 1 | 16:06:11 | 1.1 s |
| `v260_grid_k1_bn40.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 40 | 16:06:12 | 1.1 s |
| `v261_grid_k1_bn1.txt` | v261 | `D3319CBA9A2B3EDEA3E8696B29A70D88` | 1 | 16:06:14 | 1.1 s |
| `v261_grid_k1_bn40.txt` | v261 | `D3319CBA9A2B3EDEA3E8696B29A70D88` | 40 | 16:06:15 | 1.1 s |
| `v260_grid_k2_bn1.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 1 | 16:06:16 | 1.1 s |
| `v260_grid_k2_bn40.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 40 | 16:06:17 | 1.1 s |
| `v261_grid_k2_bn1.txt` | v261 | `D3319CBA9A2B3EDEA3E8696B29A70D88` | 1 | 16:06:18 | 1.1 s |
| `v261_grid_k2_bn40.txt` | v261 | `D3319CBA9A2B3EDEA3E8696B29A70D88` | 40 | 16:06:19 | 1.1 s |
| `v260_grid_k3_bn1.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 1 | 16:06:20 | 1.1 s |
| `v260_grid_k3_bn40.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 40 | 16:06:21 | 1.1 s |
| `v261_grid_k3_bn1.txt` | v261 | `D3319CBA9A2B3EDEA3E8696B29A70D88` | 1 | 16:06:22 | 1.1 s |
| `v261_grid_k3_bn40.txt` | v261 | `D3319CBA9A2B3EDEA3E8696B29A70D88` | 40 | 16:06:24 | 1.1 s |
| `v260_grid_k4_bn1.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 1 | 16:06:25 | 1.1 s |
| `v260_grid_k4_bn40.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 40 | 16:06:26 | 1.1 s |
| `v261_grid_k4_bn1.txt` | v261 | `D3319CBA9A2B3EDEA3E8696B29A70D88` | 1 | 16:06:27 | 1.1 s |
| `v261_grid_k4_bn40.txt` | v261 | `D3319CBA9A2B3EDEA3E8696B29A70D88` | 40 | 16:06:28 | 1.1 s |
| `v260_grid_k5_bn1.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 1 | 16:06:29 | 1.1 s |
| `v260_grid_k5_bn40.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 40 | 16:06:30 | 1.1 s |
| `v261_grid_k5_bn1.txt` | v261 | `D3319CBA9A2B3EDEA3E8696B29A70D88` | 1 | 16:06:31 | 1.1 s |
| `v261_grid_k5_bn40.txt` | v261 | `D3319CBA9A2B3EDEA3E8696B29A70D88` | 40 | 16:06:32 | 1.1 s |
| `v260_grid_k6_bn1.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 1 | 16:06:33 | 1.1 s |
| `v260_grid_k6_bn40.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 40 | 16:06:35 | 1.1 s |
| `v261_grid_k6_bn1.txt` | v261 | `D3319CBA9A2B3EDEA3E8696B29A70D88` | 1 | 16:06:36 | 1.1 s |
| `v261_grid_k6_bn40.txt` | v261 | `D3319CBA9A2B3EDEA3E8696B29A70D88` | 40 | 16:06:37 | 1.1 s |
| `v260_grid_k8_bn40.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 40 | 16:06:38 | 1.1 s |
| `v261_grid_k8_bn1.txt` | v261 | `D3319CBA9A2B3EDEA3E8696B29A70D88` | 1 | 16:06:39 | 1.1 s |
| `v261_grid_k8_bn40.txt` | v261 | `D3319CBA9A2B3EDEA3E8696B29A70D88` | 40 | 16:06:40 | 1.1 s |
| `v260_grid_k32_bn1.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 1 | 16:06:41 | 1.1 s |
| `v260_grid_k32_bn40.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 40 | 16:06:42 | 1.1 s |
| `v261_grid_k32_bn1.txt` | v261 | `D3319CBA9A2B3EDEA3E8696B29A70D88` | 1 | 16:06:43 | 1.1 s |
| `v261_grid_k32_bn40.txt` | v261 | `D3319CBA9A2B3EDEA3E8696B29A70D88` | 40 | 16:06:44 | 1.1 s |
| `v260_grid_k1_bn3.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 3 | 16:06:46 | 1.1 s |
| `v260_grid_k1_bn7.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 7 | 16:06:47 | 1.1 s |
| `v260_grid_k2_bn3.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 3 | 16:06:48 | 1.1 s |
| `v260_grid_k2_bn7.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 7 | 16:06:49 | 1.1 s |
| `v260_grid_k4_bn3.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 3 | 16:06:50 | 1.1 s |
| `v260_grid_k4_bn7.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 7 | 16:06:51 | 1.1 s |
| `v260_grid_k8_bn3.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 3 | 16:06:52 | 1.1 s |
| `v260_grid_k8_bn7.txt` | v260 | `7D612DDE73EF4F8DAA5C9CD1AAEA4725` | 7 | 16:06:53 | 1.1 s |
| `v260_probeon_k2_bn1.txt` | v260_probeon | `AE56C78284F34B3619DDC61297104067` | 1 | 16:06:54 | 1.1 s |
| `v260_probeon_k2_bn40.txt` | v260_probeon | `AE56C78284F34B3619DDC61297104067` | 40 | 16:06:55 | 1.1 s |
| `v260_probeon_k8_bn1.txt` | v260_probeon | `AE56C78284F34B3619DDC61297104067` | 1 | 16:06:57 | 1.1 s |
| `v260_probeon_k8_bn40.txt` | v260_probeon | `AE56C78284F34B3619DDC61297104067` | 40 | 16:06:58 | 1.1 s |
| `v261_probeon_k2_bn1.txt` | v261_probeon | `8E1A0A14B98E267E3D80F8B3E1EA3FFF` | 1 | 16:06:59 | 1.1 s |
| `v261_probeon_k2_bn40.txt` | v261_probeon | `8E1A0A14B98E267E3D80F8B3E1EA3FFF` | 40 | 16:07:00 | 1.1 s |
| `v261_probeon_k8_bn1.txt` | v261_probeon | `8E1A0A14B98E267E3D80F8B3E1EA3FFF` | 1 | 16:07:01 | 1.1 s |
| `v261_probeon_k8_bn40.txt` | v261_probeon | `8E1A0A14B98E267E3D80F8B3E1EA3FFF` | 40 | 16:07:02 | 1.1 s |
| `q0mark_k1_bn1.txt` | q0mark | `698B9F60C1E7D9F6F25ACF74606E40BA` | 1 | 16:07:03 | 1.1 s |
| `q0mark_k1_bn40.txt` | q0mark | `698B9F60C1E7D9F6F25ACF74606E40BA` | 40 | 16:07:04 | 1.1 s |
| `q0mark_k2_bn1.txt` | q0mark | `698B9F60C1E7D9F6F25ACF74606E40BA` | 1 | 16:07:05 | 1.1 s |
| `q0mark_k2_bn40.txt` | q0mark | `698B9F60C1E7D9F6F25ACF74606E40BA` | 40 | 16:07:07 | 1.1 s |
| `q0mark_k3_bn1.txt` | q0mark | `698B9F60C1E7D9F6F25ACF74606E40BA` | 1 | 16:07:08 | 1.1 s |
| `q0mark_k3_bn40.txt` | q0mark | `698B9F60C1E7D9F6F25ACF74606E40BA` | 40 | 16:07:09 | 1.1 s |
| `q0mark_k4_bn1.txt` | q0mark | `698B9F60C1E7D9F6F25ACF74606E40BA` | 1 | 16:07:10 | 1.1 s |
| `q0mark_k4_bn40.txt` | q0mark | `698B9F60C1E7D9F6F25ACF74606E40BA` | 40 | 16:07:11 | 1.1 s |
| `q0mark_k8_bn1.txt` | q0mark | `698B9F60C1E7D9F6F25ACF74606E40BA` | 1 | 16:07:12 | 1.1 s |
| `q0mark_k8_bn40.txt` | q0mark | `698B9F60C1E7D9F6F25ACF74606E40BA` | 40 | 16:07:13 | 1.1 s |

本表共 64 次独立编译运行；`v260` 与 `v261` 的 md5 不同（`7D612DDE` vs `D3319CBA`），且缓存键含内核 md5 ⇒ 不存在"两个包共用一份结果"的串味。


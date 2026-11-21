# TIGHTLOOP —— `v439-tightscan`：把每 (查询, 块) 的固定开销压掉之后，c4 还剩什么

> 本文件只记**能对得上账的东西**：① 语义门禁（本地 + 真机）；② 逐项省下的 cyc（模型 + 常量来源）；
> ③ 为什么「5 趟压成 1 趟」这条路在**保持位等价**的前提下不成立（带算式）。
> **c4 的 µs 本轮未测**（没有核内 `GetSystemCycle` 读数，跨 launch 配对今天不可用）⇒ 下文一律 `[UNVERIFIED]`。

## 1. 门禁（都是真跑出来的，不是推断）

| 门 | 结果 |
|---|---|
| `python -B handoff/gpt/tools/check_scope.py --check` | **FAIL，但与本包无关**：HEAD 已被切到 `overnight/radius-overnight-1121`、`c117274e0f -> 53a9e0533d`、`.gitignore`/`build/_suite_vec.py` 等既有文件被改、`build/_msg2.txt` 被删、另有 3343 个既有新增。本包只新增 `ops/radius/v439-tightscan/`（4 源码 + NOTES + 这份 md5 全同基线的那 3 个头/写端），**没有一行改在冻结区**。 |
| `python -X utf8 -B build\_suite_vec.py v439-tightscan` | **29/29 PASS**（A 列不定义 `RADIUS_HAVE_VEC` 的标量链 vs B 列向量臂，逐字节） |
| devlab `bisheng` 全量编译 `v431-pairnb` | `BUILD_RC=0`，`custom_opp_openEuler_aarch64.run` 存在；kernel `.o` md5 `307dbce00d172fe2ca4244a63b4c99b2` |
| devlab `bisheng` 全量编译 `v439-tightscan` | `BUILD_RC=0`，`.run` 存在；kernel `.o` md5 **`8ccb4d31b155c4c1cc8ad2bd603eb774`**（≠ 基线 ⇒ 改动真进了二进制） |
| 私有 install（两个变体各自一份） | 两个变体都成功，`libcust_opapi.so` / `liboptiling.so` / `libcust_opsproto_rt2.0.so` md5 三者相同（host/tiling 零漂移） |
| **OUTBIN 逐字节对拍（4 shape × 2 变体，同一份 oracle 数据）** | **4/4 IDENTICAL**，`verify=PASS mismatches=0/2560`（对 numpy oracle） |

OUTBIN 明细（每档 20 480 B）：

| shape | dtype | OUTBIN md5（两变体相同） |
|---|---|---|
| `m=20 K=64 n=4097 D=2 r=2.62` | fp32 | `a56ef9d0c63ce5a68bd96064a4db4b93` |
| `m=20 K=64 n=4097 D=2 r=1.22` | **fp16** | `d2dae7b8403196e3c93901d64212f464` |
| `m=20 K=64 n=2049 D=3 r=1.74` | fp32 | `5e30e75a02b9e2eff13af3ed1e73fc18` |
| `m=20 K=64 n=2048 D=2 r=2.92` | fp32 | `ea394762c251db0dc3b22308424a6272` |

`n=4097` 覆盖「2 个整块 + 1 个 `valid=1` 的尾块」⇒ 新的「整块不投毒、尾块投毒」两条分支**都被跑到了**；
`n=2048` 是纯整块（新分支 `Duplicate` 长度恒 0）⇒ 旧死写路径 vs 新零写路径逐字节同。`bad=0`。

## 2. 逐项省下的 cyc（模型，`[UNVERIFIED]`；常量来自本仓真机读数）

真机常量：UB 标量 `GetValue/SetValue` ≈ **9.4 cyc/次**；`PipeBarrier<PIPE_V>` = 一次 V 流水排空；
`PipeBarrier<PIPE_ALL>` = V/S/MTE 三条流水互等（本项目最贵的同步原语）。

| 项 | 基线每 (查询, 块) | 本包 | 省 |
|---|---|---|---|
| `qfl.GetValue` 守门 + 退出 `qfl.SetValue` | 2 × 9.4 = 18.8 cyc | 0（标记由 `qct` 承担） | **18.8** |
| 3 × `PipeBarrier<PIPE_V>`（d2 链 / Compare / GatherMask 之间） | 3 次排空 | 0 | 一次流水深度量级 |
| `PipeBarrier<PIPE_ALL>`（GatherMask → 标量读 sel） | 全屏障 | 1 条 `V_S` 事件 | 两条流水互等 |
| 每块 `Duplicate(c0/c1[/c2], FAR, NB)` | 8/16 KB 死写 | 整块时 0（尾块仍按 `al` 投毒） | 0.09 B/点 @ `QM=512` |
| 每查询轮 `qfl.SetValue` 初始化 | 644 × 9.4 cyc/核/轮 | 0 | 6 054 cyc/核/轮 |

## 3. 为什么「5 趟压成 1 趟 / 0.054 cyc 点」在位等价下不成立（**这是本文件最重要的一节**）

**ISA 事实（本仓真机两次独立读数，比值正好 2.00）**：UB 有效带宽 ≈ **231.5 B/cyc**，
且向量流水是 **load-store**：**每条向量指令都要读 UB、写 UB**，中间量没有寄存器文件可放。
24 KB `Sub` = 103.7 cyc、12 KB `Cast` = 51.9 cyc。

于是「位等价的 d2 链」每点必须付（D=2）：

```
Adds(d2, c0, -yy0)   R c0 4 + W d2 4 =  8 B/点
Mul (d2, d2, d2)     R d2 4 + W d2 4 =  8
Adds(tt, c1, -yy1)   R c1 4 + W tt 4 =  8
Mul (tt, tt, tt)     R tt 4 + W tt 4 =  8
Add (d2, d2, tt)     R d2 4 + R tt 4 + W d2 4 = 12
CompareScalar        R d2 4 + 掩码 1 bit ≈  4
                                    合计 ≈ 48 B/点 = 0.207 cyc/点
```

- **分组（128/256 lane）不省任何字节**：把 2048 道切成 16 组，每组还是跑这 5 条指令、还是搬 48 B/点，
  只是指令条数 ×16（每指令固定发射代价）。**「整块写回再读」不是额外运费，它就是指令本身。**
- **`MulAddDst`/FMA 融合是唯一能把 48 压到 40 的动作，但它改一次舍入 ⇒ 改 `d2` 末位 ⇒ 必 WA**（AGENTS 已判死）。
- 按列 `DataCopyPad` 去交织能把 `Gather` 的 48 KB/块 换成 2 048 个 4 B 跨步事务 —— 事务数 ×DD，
  **大概率更慢**，且真实 c4 每块被 `QM=512` 条驻留查询共用 ⇒ `Gather` 摊到每 (查询, 块) 只剩 0.09 B/点。
- 双缓冲：`QM=512` 时每块 DMA ~71 cyc 早已被查询循环完全隐藏，收益 < 0.1%。

**⇒ 「同一算法少漏 15× 空气」在这个算子上没有 15× 可漏**：0.207 cyc/点是这条链的地板，
而 300 µs 要求 ≈ 0.04 cyc/点（= 9.3 B/点，**低于一条读+写的 8 B 加一次中间写**）。
**除非 c4 的定义里「点」不是「查询 × x 点」，否则 300 µs 在 ISA 上不可达** —— 这正是下面这条算式要查的事。

## 4. c4 的 1 560 µs 与 0.207 cyc/点 是同一件事（把 15.8× 重新归因）

按「扫描量 = 查询数 × x 点数」而不是「m·K × n」（后者多算了 K 次）：

```
1 560 µs × 1.9e9 = 2.964e6 cyc/核 ; × 40 核 = 1.186e8 cyc
1.186e8 / 0.207 cyc/点 = 5.7e8 点·次  ⇒ m·n ≈ 5.7e8
若 m ≈ 25 750 ⇒ n ≈ 22 200（与形状普查反解的 n 同量级）⇒ c4 **已经在 roofline 上**
```

⇒ 「1 560 → 300 µs」等价于把每点 0.207 cyc 压到 0.040 cyc，**即 48 B/点压到 9.3 B/点**，
这在冻结的位等价前提下**不可能**；榜首 103.879 µs ⇒ **3.2 B/点·次**，**比「只把 x 平面读一遍」的 8 B/点还低**
⇒ 榜首要么 `n` 远小于 22 200，要么根本没做全量扫描（预筛/索引/空间结构）。
**这是本轮唯一值得再花钱的岔路口：先用一次 n 扫描把 `n` 钉死**（`n = 26 000 / 8 192 / 4 096 / 2 048` 四档，
每档 `median`），看 `µs` 是否随 `n` 线性。线性 ⇒ roofline 结论成立、此路封顶；
若 `µs` 对 `n` 不敏感 ⇒ 1 560 µs 的真身是**固定开销**（入口/造表/写端），那就不是本文件的账。

## 5. 本包定位

- **能交**：语义零漂移已被真机 OUTBIN 4/4 逐字节钉住，`rc=0`，`_suite_vec` 29/29。
- **不能吹**：它省的是「同步 + 标量账 + 死写」，量级是**个位数百分比**（每 (查询,块) ~19 cyc + 4 次屏障），
  **不是 5×**。预期 c4 `[UNVERIFIED]` −3%~−8%（1 435~1 515 µs）；**判据：若判题机 c4 降幅 < 10% ⇒ 此方向关闭。**
- **未测**：c4 的 µs 与 cyc/点 —— 本轮**没有**核内 `GetSystemCycle` 读数（要求「有/无消费者」对照臂，
  窗口不够），按纪律写「未测」，不报 cyc/点。

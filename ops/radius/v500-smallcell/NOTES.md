# v500-smallcell —— 表长 `T = 256` + 装载段按 `T` 分块（本包唯一变量）

> 生成器：手工落地 —— `cp -r ops/radius/v468-mixaiv ops/radius/v500-smallcell`，只改
> `op_kernel/radius.cpp` 与 `NOTES.md`，`op_host/` 一字未动。
> **未上机、未发射。** sid = **未发**。全部时间/收益一律 `[UNVERIFIED]`（预期值 + 依据 + 反证条件）。
> 设计规格 = [`build/research/smallcell/PATCH_v500.md`](../../../build/research/smallcell/PATCH_v500.md)，
> 机制依据 = [`build/research/smallcell/REPORT.md`](../../../build/research/smallcell/REPORT.md)。

## ⛔ 0. 结论先行：本机 CPU 语义门 **FAIL（16/29）**，且这是 PATCH 与源码的**结构性分歧**

`python -X utf8 -B build\_suite_vec.py v500-smallcell` ⇒ `RESULT: FAIL (16 个用例不一致 / 共 29)`。

**根因不是尾块对齐、也不是 `vc < T`，而是「一张表顶两张」的第二个消费者**：

`RadiusGridScan` 里的字节偏移表 `ix`（`oIXB` 槽）有两个读点，PATCH §0 L13–L14 只算了第一个：

| 读点 | 现行代码 | 读表范围 | 分块后还需要吗 |
|---|---|---|---|
| ① 拆平面 `Gather` | `Gather(c0, raw, ix, 0u, nvu)`（原 L1221–L1223） | `ix[0 .. vc)` | 只要 `T` 项 ✔（改点 B 让它 ≤ `T`） |
| ② 命中压实 `GatherMask` | `GatherMask(sel, ix.ReinterpretCast<int32_t>(), mk8…, true, **nvu**, {1,1,0,0}, selv)`（原 L1273） | `ix[0 .. nvu)`，`nvu = valid ≤ NB`（**512 或 2048**） | **需要整块 `valid` 项** ✘ |

`g = nbase + (int64_t)(sel.GetValue(r) / (int32_t)(DD*4))`（原 L1281）⇒ 表项必须是 `p*(DD*4)`，`p` 取遍**整块** `[0, valid)`。
`GatherMask` 的 `calCount = nvu` 是**扫描段**，本任务的硬约束（扫描段 / `CompareScalar` / `GatherMask`
一律不许改）**禁止**把它分块 ⇒ 改点 A（`ntab = min(n, T)`）在本仓约束下**不可落地**。
本仓 v373 自己的注释（原 L1105–L1106）已经把这两个读点写清楚了，PATCH §0 只引了前一半。

> ⇒ 按派单规则「PATCH 与源码对不上就停下并写清分歧点」，本包**保持与 PATCH 逐行一致的形态**
> （便于一次命令复现证据），但**明确声明不可发炮**；可落地性与后续路线见
> [`build/research/smallcell/IMPL_NOTES.md`](../../../build/research/smallcell/IMPL_NOTES.md)。

## 1. 血统与 md5

| 项 | 值 |
|---|---|
| 血统包 | `ops/radius/v468-mixaiv` |
| 血统内核 md5 / 字节 | `473BE1DA0185CCBD90AF6C8BBD6CC6F2` / 107 792 B（1 719 行） |
| **本包内核 md5 / 字节** | **`667BCB5AFAE5CB700A68914B8F41772A` / 112 930 B（1 767 行，+48 行全是注释与两处改写的形态）** |
| 血统 `op_host/radius.cpp` | `8C80F94C845FDD5418C2F08B4BF946E2` / 8 842 B |
| 本包 `op_host/**` | **字节未变**（4 个文件全部与血统逐字节相同） |
| `CMakeLists.txt` / `README.md` / `radius_tiling.h` / `tiling_key_radius.h` | **字节未变** |

## 2. 唯一变量（两处 hunk，同一件事：表长 `T`）

| hunk | 血统行号 | 本包行号 | 内容 |
|---|---|---|---|
| **改点 A** 表长 | `op_kernel/radius.cpp:1109`（1 行） | `:1110–1123`（14 行注释 + 2 行代码） | `constexpr int64_t T = 256;` + `ntab = (n < T) ? n : T`（原为 `(n < NB) ? n : NB`） |
| **改点 B** 装载段分块 | `op_kernel/radius.cpp:1201–1224`（`#else` 分支体，24 行） | `:1215–1271`（57 行） | 3 次 `Duplicate` 提到 `cbase` 循环外一次；循环内 `DataCopy`/`Cast` → 3 次 `Gather(dst+cbase, base∈{0,4,8}, vc)`；循环尾 `PipeBarrier<PIPE_V>` + **`SetFlag<HardEvent::V_MTE2>(0)` / `WaitFlag<…>(0)`** |

**`V_MTE2` 配对的理由（PATCH §2 L55–L57 指定的唯一新增依赖）**：分块后**下一块的 `DataCopy` 会整段覆盖
`raw`（fp16 还有 `rawH`），而上一块的 `Gather` 还在读 `raw`** ⇒ 必须 V 等 MTE2（WAR）。原代码每个 `nbase`
块只 load 一次，靠块尾的 `PipeBarrier<PIPE_ALL>` 与 `SetFlag<V_S>` 顺带隔开；分块把「一次 load」变成
「每块一次 load」⇒ 这条配对从「块间」变成「**循环内**」。形态不是新的：同文件 L615–L616（稠密臂）、
L803–L804（fp16 门控臂）、L1337–L1338（扫描尾部）已有 3 对，且 **L615 的注释逐字就是同一个理由**：
「WAR：下一块的 DataCopy 不得覆盖 raw（Gather 是 raw 最后读者）」。漏掉它 = 读到半覆盖的 `raw` = 偶发 WA。

**其余一律未动**（逐字节）：扫描段（`CompareScalar`/`GatherMask`/`sel`/`RadiusPut2`/空槽收尾/攒批落 GM）、
写端（`RadiusGridSink`/`RadiusPut`/`RadiusPut2`）、`RadiusVecGateScan`、`RadiusVecGateScanHalf`、
`RadiusRunRangeBlocked`、路由（`(!a.seg || a.bx == 1) && a.n >= 256` 等）、`op_host/**`、两个 tiling 头。

## 3. 为什么不是已封方向（PATCH §0 三条，逐条对齐）

- **不是 `NB=512`**（台架实测 c4 +98% / c5 +111% 那条）：那条**连扫描粒度一起改**（每块的 `valid` 变小
  ⇒ 分块数 ×4）。本改法**只切装载段**，扫描仍用整块 `nbase`/`NB`，`valid`/`alu`/`GatherMask` 的分块宽度
  一个字节都没动 ⇒ 扫描侧的分块数与基数完全不变。
- **不是免表**（`NRC_GM_PLANE=1`，实测 0.29×/0.41×/0.81× 那条）：不引入任何跨步 `DataCopyPad`，
  仍是「一次连续 `DataCopy` + `Gather` 拆平面」。
- **不是向量化造表**（4 个 API 连续 RE 那条）：仍是**标量** `SetValue` 造表，只是**少写 896 次**
  （`ntab/2`：2048 → 1024 写降到 256 → 128 写）。不引入 `CreateVecIndex`/`Muls`/`ArithProgression`。
- **语义本应零漂移**：`Gather` 的 `base ∈ {0,4,8}` 与表项 `e*(DD*4)` 逐位不变，只是 `Gather` 侧 `e` 的
  定义域从 `[0,2048)` 缩到 `[0,256)`，由 `dst` 偏移 `cbase` 元（= `cbase*4` B）承接。表项最大值
  `255*12 = 3060 B` ≪ 已证上限 `2047*12 = 24 564 B`（v332/NB=2048）⇒ 比现状更保守。
  ⚠️ **这一条只对读点 ① 成立；读点 ② 不成立**，见 §0/§6。

## 4. 预期收益 `[UNVERIFIED]`

**依据**：REPORT §1 的每核真活账 —— c1 每核 3 条查询，造表 `ntab/2 = 1024` 次标量 `SetValue` 占
**9 600 cyc = 5.33 µs（真活 7.9 µs 的 68%）**，斜率 **5.2 ns/写**（`[V]` c3 的 `v419 → v429` 单变量：
−3072 次写 ⇒ c3 92.935 → 76.996）。本改法把 1024 写压到 128 写 ⇒ −896 写 ≈ **−4.67 µs / 核**。

| 格 | 现行 µs（`[V]` v468 发） | 预期 `[UNVERIFIED]` | 依据 |
|---|---|---|---|
| c1 | 18.163 | ~13.5 | −4.67 造表，扣 ~0.14 µs 的 7 道新增 sync |
| c7（fp16） | 17.933 | ~13.3 | 同 c1；fp16 侧 `Cast` 由 1 次变 8 次，但总 lane 数不变 |
| c8 | 19.157 | ~15.7 | 同 c1（`n ≥ 256` 才进稠密臂） |
| c3 | 71.334 | ~67.6（−5.2%） | 唯一有分辨率的读判格（±2.4%） |
| c2 | 15.440 | no-op | 走逐查询标量链，不进 `RadiusGridScan` |
| c4/c5/c6 | 1342.673 / 937.005 / 457.719 | ±1% 内 | 机制只作用在每核一次的造表上，ms 级格摊薄 |

均分预期 **+1.0 ~ +1.4**（`score = 100/(1+ln(t/tbest)/ln1.5)`，c1/c7/c8 各砍 3.5–4.7 µs）。
⚠️ 上式 c7/c8 的 2 行是 REPORT §5 的口径，本行**未做修正**：本包没有 `[V]` 读数。

**反证条件（按 PATCH §3 L70–L73 原样继承，供将来若解禁扫描段后使用）**：
1. 本机积压尺 `HBK=8`、`RUNS=6`：**c3 必须 71.3 → ≤ 68.5（−4%）**；不降 ⇒ 5.2 ns/写的模型错，
   整条线就地作废，**不要再去调 `T`**。
2. c4/c5/c6 任一 > +1% ⇒ `T` 给 `n ≫ NB` 的格子引入了额外分支 ⇒ 退 `T=512`。
3. 出现 WA ⇒ 尾块 `vc = valid − cbase < T` 的 64/16 对齐没处理（本包已按原规则补到 8 元素 / 16 half，
   见改点 B 注释）。
4. c2 变动 > 1% ⇒ 说明 c2 其实进了向量臂，须记进档案。

> ⚠️ **实测提醒**：`_suite_vec` 只证语义、不证性能；并且 v383/v384 的教训是
> **`_suite_vec` + 真机 `rc=0` 双绿仍可能 WA** ⇒ 任何改在 `RadiusGridScan` 里的包，上机前必须有一次
> **OUTBIN 与血统逐字节对拍**。

## 5. 门禁状态

| 门 | 命令 | 结果 |
|---|---|---|
| 本机 CPU 语义门 | `python -X utf8 -B build\_suite_vec.py v500-smallcell` | ⛔ **FAIL（16 个用例不一致 / 共 29）**，逐格见下 |
| 边界自检 | `python -B handoff/gpt/tools/check_scope.py --check` | ⚠️ `RESULT: FAIL`，但**153 条 FAIL 全部落在 `ops/` 之外**（见下） |
| devlab 真机 `rc=0` + OUTBIN 对拍 | — | **未跑**（本机无 NPU；且见 §0，未通过语义门不进真机） |
| 台上 8 格 | — | **未发**（sid = **未发**） |

**29 格结果（`A` = 不定义 `RADIUS_HAVE_VEC` 的标量链，`B` = 向量臂；判据 = 逐字节相同）**

- **PASS（13）**：`n256-d2-k8`、`n257-d3-k32`、`n1025-d3-k8`、`n4097-d3-k64`、`dense-d2-n4097`、
  `dense-d3-n1025`、`dense-f16-d2-n4097`、`fullk8-d2-n4097`、`fullk64-d3-n1025`、`r0-d2-n4097`、
  `r0-d3-n1025`、`m75-k64-d2-n256`、`m75-k128-d2-n256`
- **FAIL（16）**：`n1025-d2-k8`、`n1025-d3-f16-k32`、`n2048-d2-k8`、`n2049-d2-k16`、`n4097-d2-k8`、
  `n4097-d3-k8`、`n4097-d2-f16-k8`、`n16385-d2-k32`、`ign-d2-n1025`、`ign-d3-n1025-f16`、
  `f16-d3-n4097-k32`、`f16-d2-n2049-k4`、`sparse-k64-d2-n2049`、`sparse-k128-d2-n2049`、
  `packmix-d2-n4097`、`packofl-d2-n4097`

**通过/失败的分界与 `T` 严格吻合**：`n = 256` 的三格全 PASS（`ntab = 256 = valid`，表恰好造满）；
`n > 256` 的 26 格里，只有「**被消费**的命中全部落在块内位置 < 256」的那些 PASS ——
`r0-*` 零命中、`dense-*`/`fullk*` 前 `K` 个命中就在低位（`for (r < nh && cntq < kk)` 早退）、
`n4097-d3-k64` 的 64 个槽在低位填满。凡是「稀疏 + 扫到高位命中」的格子全 FAIL。

**单变量隔离实验（决定性）**：把上述两处改动里的**改点 A 一行**回退成血统的
`ntab = (uint32_t)((n < NB) ? n : NB)`，**只保留改点 B（装载段分块）** ⇒
`RESULT: PASS (0 个用例不一致 / 共 29)`。
⇒ ① **改点 B 本身语义零漂移**（分块 `Gather` 的拼接与原整块 `Gather` 逐位相同，`V_MTE2` 配对足够）；
② **16/29 的 FAIL 100% 归因于改点 A**。

### 5.1 边界自检为什么是 FAIL（**与本包无关，是共享工作区的既有状态**）

`check_scope.py --check` 的**基线时间 `2026-11-20T20:19:30`**，而工作区在这之后被其它会话推进过：
分支从 `main` 切到 `overnight/radius-overnight-1121`、HEAD 从 `c117274e0f` 跳到 `3aa8c8673a`
（非基线后继），外加 `.gitignore`、`.secret/`、`build/` 下约 150 个文件被改/删。
**153 条 FAIL 逐条核对后：`ops/` 下 0 条** —— 分布是 `build/research/2dtile/_suite/` 86、
`build/cell_diff/` 38、`build/` 17、`.secret/` 3、`.gitignore` 2、`2dtile/`/`bign/` 各 2。

本包的全部新增在报告里都记 `[INFO] 新增`（9 个包文件 + `build/research/smallcell/IMPL_NOTES.md`
+ 62 个套件产物），且**本包没有触发「新变体包缺 `NOTES.md`」这条 WARN**。
⇒ 我这边**没有**越界；FAIL 只能由「回退其它会话的改动 / 重置分支」来消，那超出了本子代理的权限
（且那些文件里 `build/_suite_vec.py`、`build/research/2dtile/_case.txt` 是冻结件 —— 后者是
`_suite_vec.py` 每次运行的固定落点，**任何一次跑语义门都会改写它**）。**未做任何回退/重置。**

## 6. 失败的算术指纹（根因证据，非推测）

对 `n4097-d2-k8`：`row0` 差异 **0** 个槽，`row1` 差异 57 个槽；把每个错槽的 `(A, B)` 对出来：

```
A=(0,1880) B=(0,1536)     A=(1,792)  B=(1,512)      A=(2,3369) B=(2,3072)
A=(4,2319) B=(4,2048)     A=(5,308)  B=(5,0)        A=(9,1917) B=(9,1536)
```

⇒ **`B = floor(A / NB) * NB` 逐槽成立**（这几格 `DD==2 ∧ !FP16 ∧ k<64 ⇒ NB = 512`：
1880→1536、3429→3072、308→0、792→512、1344→1024 …）。`n16385-d2-k32` 同形（4478→4096、8467→8192 …）。

这正是 `ix[p] = 0` 的指纹：`g = nbase + ix[p]/(DD*4)`，而 `ix[256 .. NB)` **从未被写**（桩里
`static unsigned char g_vec_ub[192*1024]` 是零初始化的 ⇒ 读出来是 0）⇒ `g = nbase`。
**位置 ≥ 256 的命中全部被记成「块首」**。⇒ 若上台，形态是「稀疏格偶发 WA、`n=256` 及稠密格全对」——
即 PATCH §4 兜底表里「WA / 尾块对齐」那格，但真因不是对齐。

## 7. 如果要把 `T` 救活（需 lead 授权扩围，本包未做）

唯一可行路径是**把扫描段也按 `T` 分块**（`GatherMask(…, vc, …)` + `g = nbase + cbase + sel[r]/(DD*4)`），
那就不再是「扫描段一字不动」。逐行方案与代价写在
[`build/research/smallcell/IMPL_NOTES.md`](../../../build/research/smallcell/IMPL_NOTES.md) 的「方案 B」。
在那之前，本包**只能作证据，不得发炮**。

## 8. 发炮三要素

| 项 | 值 |
|---|---|
| 炮号 | **未发** |
| sid | **未发** |
| 用例 1 / 用例 2 | — |

**本包只写自己这一炮的 sid（未发）。** 文中引用的其它炮一律只给包名/文件名，不给 sid。

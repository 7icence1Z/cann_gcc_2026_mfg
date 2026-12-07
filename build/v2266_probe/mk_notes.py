# -*- coding: utf-8 -*-
"""生成 `ops/radius/v2266-c2-revert/NOTES.md`（唯一交付文本）。UTF-8 + LF。"""
import io
import math
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
TB = 4.460          # c2 的 tbest（build\_read_shot.py 2026-12-03 当场打印的那套）
T_CUR = 7.243       # v2221 / v2265 的 c2 读数
LN15 = math.log(1.5)


def score(t):
    return 100.0 / (1.0 + math.log(t / TB) / LN15)


s0 = score(T_CUR)
rows = []
for t in (6.90, 6.80, 6.70, 6.61):
    s = score(t)
    rows.append('| `%.2f` | %.2f× | %.2f | **%+.2f** | **%+.3f** |'
                % (t, t / TB, s, s - s0, (s - s0) / 8.0))

body = u"""# v2266-c2-revert —— 把 `v2136` 抢走 c2 路由的那一行关掉（唯一变量：1 行）

> **状态：`sid = 未发`**（本包只有本地读数，**没有任何平台读数**；以下一切收益预期都是 `[UNVERIFIED]`）。
> 血统：`ops/radius/v2265-c5-postS-ign/`（T85 冠军包，`sid 未发`）**整目录复制**，只改 1 行。
> 为什么从 `v2265` 复制而不是 `v2221`：`v2265` 是最新机身，合包时无缝；两者 `RadiusSmallDirect` 机身 md5
> 同为 `58b234127a`，改的是同一行。

---

## 1. 唯一变量（精确到文件与行）

`op_kernel/radius.cpp`，`RadiusSmallDirect()` 内 **L2309**（父包行号）：

```diff
--- a/ops/radius/v2265-c5-postS-ign/op_kernel/radius.cpp
+++ b/ops/radius/v2266-c2-revert/op_kernel/radius.cpp
@@ -2308,3 +2308,4 @@
     const bool gate322 = ((a.bx > 1) || (a.by > 1)) && (FP16 || kk >= 64 || DD >= 3) && (n < 131072);
-    const bool segA = a.seg && (a.bx > 1) && (a.by > 0) && (DD == 2) && (!FP16) && (kk < 64) && (!gate322);
+    const bool segA = false;   // [v2266] v2136 夺路由致 c2 +0.45 us（21 读数 ≥7.10 vs 8 包 ≤6.90）；关掉即退回 RadiusRunSegVec
+    (void)gate322;            // [v2266] gate322 原本只被 segA 消费；segA 恒 false 后保留一次引用，防 -Wunused
     // ===== [v2031 · µs4 止血] 撤销 v2030 的 `uniWin`（`by == 1 ∧ px[0] == 0`）放宽 =====
```

- `difflib` 全文件对比：**1 个变更块、2 行**（`+167 B`），没有第二个改动。
- 第 2 行 `(void)gate322;` **零语义、零生成代码**，只为「`gate322` 这个 `const bool` 在 `segA` 恒 false 后
  变成未用变量」留一次引用 —— 平台编译器是否开 `-Wunused` 未知，这是**零成本的保险**，不是第二变量。
- 载体为什么选**字面 `false`** 而不是删掉 `segA` 那段 92 行死代码：最小的 diff 最安全。`segA` 恒 false 后
  编译器自己 DCE 掉整个 `if (segA)` 臂，效果与手删等价，但**不产生第二处改动面**。

## 2. 为什么这不是已封方向（`AGENTS.md` §0.5 / 速查 ⑰）

| 已封方向 | 本包为什么不是它 |
|---|---|
| blockDim（§0.5②） | 一行没碰 `blockDim`／host；`v1943-us4-bd8` 与 `v1702-bd20all` 已判死，本包不重启 |
| 造表向量化（§0.5①） | 一行没碰 `ix` / `Gather` / 表 |
| 屏障 / 流水（§0.5③） | 没删没加任何 `PipeBarrier` / `SetFlag` |
| 写端攒批（§0.5④） | 没碰落盘 |
| 空间索引 / query-tile | 没碰候选顺序，没碰扫描序 |

**它是撤销一次被判题机读数钉死的代码退化**：`v2129 → v2136` 的唯一 µs4 改动就是加这条 `segA` 臂（删 1 增 92），
此后 **21 发**的 c2 读数**全部 ≥ `7.10`**，而这 21 发之前的 **8 发包**（同机身）**全部 ≤ `6.90`**，两组不重叠
（`max(前) 6.900 < min(后) 7.100`，约 4σ）；且 `v2140-csr-stage4`（`v2136` 之后一小时）用的仍是**旧机身**，
c2 读到 **`6.61`** ⇒ 排除"窗口平移"。逐包读数与 md5 分档见
`build/us4_revert_audit/REPORT.md` §2–§3。

## 3. 文件与红线自检（本机静态，全部实数）

| 文件 | 字节 | md5(前 12) | CRLF |
|---|---|---|---|
| `op_host/radius.cpp` | 22 801 | `3a9117f4cbec` | 0 |
| `op_kernel/radius.cpp` | 343 352 | `92c5b654cd9b` | 0 |
| `op_kernel/radius_tiling.h` | 1 562 | `1036a1500402` | 0 |
| `op_kernel/tiling_key_radius.h` | 3 430 | `afada4ae46bf` | 0 |
| **4 个上传文件合计** | **371 145 B** | — | 裸 `\\r` = 0 |

- 前 3 个文件与 `v2265` **逐字节相同**（md5 一致）；只有 `op_kernel/radius.cpp` 变（`94fe62d95b3e → 92c5b654cd9b`，`+167 B`）。
- 源码总量 `371 145 B < 390 000 B`（余量 18 855 B）；无 `PRINTF`、无 `getenv`、`workspace[0] = 0` 未动。

## 4. 语义与路由证据（本机 `g++` + shim，**只证语义/路由，不证性能**）

### 4.1 冻结门禁 `build/v2202_suite/run_suite.py v2266-c2-revert` ⇒ **34/34 PASS**

```
用例 34/34 PASS      排序链覆盖: Sort32>0 的用例 11 个；MrgSort>0 11 个；RadiusSortPoolG>0 3 个
单元自检(Sort32/MrgSort 语义, 绕过 kernel): PASS      总编译 9.59 s + 总运行 2.17 s      RESULT: PASS
```

> ⚠️ **但这 34 例对薄路径（`RadiusSmallDirect`）零覆盖，必须说清楚**：该套件的驱动写的是
> `RadiusRunRange<DD, FP16>(av[bid])`，而 `SMALL_US` 的默认模板实参是 **`false`**
> ⇒ `if constexpr (SMALL_US)` 整个薄路径**一次都不跑**。实测：不加干预时，连 `v2265`（未改）的
> `thin_ent` 都是 **0**。所以「34/34 PASS」只证明**没把别的臂带坏**，对 c1/c2/c7/c8 的机身是**零证据**。
> ⇒ 本包另写 `build/v2266_probe/route_probe.py`（**新建脚本**，不改进冻结门禁），把驱动显式实例化成
> `RadiusRunRange<DD, FP16, **true**>`，才真正跑到四格机身。

### 4.2 插桩取证（4 颗原子计数器，`bn = 1 / 20 / 40`）

计数器：`thin_ent` = 以 `seg ∧ bx>1` 形状进薄核；`rej` = 被入口闸 `return false`；`thin_ok` = 过闸、机身真跑；
`runseg` = 进 `RadiusRunSegVec`。用例 `c2thin-d2k32-f32-bx2by2`（`n=1024, m=448, k=32, D=2, f32, bx=2, by=2`，
`m*k = 14336 < 65536 ∧ n < 8192 ⇒ SMALL_US=1`，是**唯一能同时满足薄闸与 `segA` 条件**的形状）。

| 包 | bn | thin_ent | rej | thin_ok | runseg | golden |
|---|---|---|---|---|---|---|
| `v2265`（`segA` 原式） | 1 | 1 | 0 | 1 | 1 | OK |
| `v2265` | 20 | 20 | 0 | 20 | 20 | OK |
| `v2265` | 40 | 40 | 0 | **40** | **0** | **DIFF（15 token）** |
| `v2266`（本包） | 1 | 1 | **1** | **0** | **1** | OK |
| `v2266` | 20 | 20 | **20** | **0** | **20** | OK |
| `v2266` | 40 | 40 | **40** | **0** | **40** | OK |

**结论（这是本包要的那张表）**：本包 40 核**每一个**都被入口闸拒（`rej == thin_ent == 40`），
**一次白干都不发生**，全部落到 `RadiusRunSegVec`（`runseg == 40`），且 golden 逐字节 OK。
即：**c2 的路由确实回到了 `RadiusRunSegVec`**，`bn = 40`（判题拓扑）也被插桩确认，不是 `bn=1` 的门禁想象。

同时暴露 `segA` 臂的两个真实性质（`v2265` 那一侧）：
1. **它会「进闸 → 白干 → 中途 `return false`」**：`bn=1/20` 时 `thin_ok > 0` 且 `runseg > 0`
   ⇒ 机身跑了一段又被 `L2323 if (nq > 16) { return false; }` 踢回厚路径。这正好是 0.45 µs 的形状：
   **不是"算得慢"，是"算了一段再丢掉"**。（`[UNVERIFIED]`：这条机制归因不是平台读数，是插桩 + 代码结构的本机证据。）
2. **`L2323` 的 `nq > 16` 反过来给出 c2 形状的新约束**：薄路径入口闸要求 `(!entryFull && (kk & 7) != 0)` 直接拒，
   而唯一的调用点 `L3474` **不传** `entryFull` ⇒ 薄路径内恒 `kk8 == kk` ⇒ 走 `L2323` 那一支。
   ⇒ 若判题 c2 真的被 `segA` 臂吃下并付出 0.45 µs，则它必须 **`nq ≤ 16` ⇒ `m(c2) ≲ 320`**（`blockDim = 20`）。
   这与 `FACTS.md` §0.3 ④「`m(c2) > 20`」合起来把 c2 的 `m` 夹进 **`(20, ~320]`** —— `[UNVERIFIED-推论]`，
   但它**可证伪**：若本包在平台兑现 0.45 µs，则这条推论**必然成立**（否则那 0.45 µs 无处产生）。
3. **潜在正确性隐患（本机形状）**：`bn=40` 且薄臂真跑时，`v2265` 的 c2 输出与 golden **差 15 个 token**
   （`q235..q444` 的 `s0` 槽），本包 **OK**。判题机 21 发 c2 全 Pass ⇒ 该 bug 不是形状无关的；
   但它证明**这条臂是靠 8/8 Pass 侥幸活下来的**，本包顺手把它拆掉。`[UNVERIFIED]`：判题 c2 形状是否会踩到。

### 4.3 其余 7 格：源码级本来就动不到

`segA` 的原式对另外七格**恒 false**（c1/c7 是 `D=3`/`FP16`、c8 是 `!a.seg`、c3–c6 是 `ms` 档不进薄路径）
⇒ 这 7 格的路由与语义**不可能**变。插桩复核（`c1thin-d3k8-f32` / `c7thin-d3k8-f16` / `c8thin-d2k8-f16-by2`，
三档 `bn`）：两版**完全相同的计数**（`thin_ok = 1/20/40`、`runseg = 0`、`rej = 0`）、golden 全 OK，
且两版**输出逐字节相同**（12 组里 11 组相同，唯一不同的一组就是 4.2 里 `v2265` 自己错掉的那组）。

> ⚠️ `[UNVERIFIED]`：删掉这条 92 行的臂会**释放 UB / 栈**，理论上可能让**别的格**的 UB 布局移位
> （`AGENTS.md` §5 第 5 条的反向形态：删代码也可能惩罚没碰的 shape）。⇒ 见 §6 的 c1 护栏。

## 5. 预期收益（`[UNVERIFIED]`，全部是本地模型账，不是平台读数）

c2 的 `tbest = 4.460`，现行 `7.243`（`v2221`/`v2265` 同读）⇒ `__S0__` 分。按读数落点算：

| 兑现的 c2 读数 | 倍数 | c2 单格分 | 单格 Δ | **均分 Δ（÷8）** |
|---|---|---|---|---|
__ROWS__

- 中位预期（c2 落回旧机身的 `6.80` 一带）≈ **`+0.43` 均分**，区间 **`+0.33 ~ +0.65`**。
- **诚实记账：`+0.43 < +0.5` 发炮门**。lead 已知情并决定：`v2264-c3-stream` 若赶上 T87 就由它发，
  本包顺延合入；若赶不上，T87 直接发本包 —— **先把这 0.46 分落袋**，不按"门禁"卡这一发。
- 风险面：c2 是**窗口计**（`AGENTS.md` §0.6，同码 ±18%）。若开跑时窗口本身在下沿，本包的收益会被窗口吃掉，
  读数落进"不确定带"（§6）。

## 6. 预登记判据（先写死，不许事后解释）

| 判据 | 阈值 | 结论 |
|---|---|---|
| **兑现** | c2 **≤ `6.95`** 且 8 格 **8/8 Pass**（无 WA/RE/TLE） | 恢复成功，退化归因成立 |
| **不确定带** | `6.95 < c2 < 7.10` | 本发不能定论（窗口污染）⇒ 需同日第二发，不许直接改口径 |
| **反证** | c2 **≥ `7.10`** | 那 0.45 µs **不是**这一行造成的 ⇒ 本线关闭，`segA` 臂不是 c2 退化的原因 |
| **护栏（防止误伤）** | c1 `7.040 ± 0.10`；c7 `7.413 ± 0.15` | 超出即视为 UB 布局移位伤了别的格 ⇒ 停发、重新审 |
| c8 | `7.217` ± 同码散布（`0.19~0.66`） | c8 只做"没崩"检查，不做判据（窗口太宽） |
| ms 四格 | 各自相对 T85 同窗口 ±1% | 本包不碰 ms 路径；动了就是事故 |

## 7. `[UNVERIFIED]` 清单（交付前必须留着的标记）

1. 全部性能结论（`+0.33 ~ +0.65` 均分、0.45 µs 可复原）—— **本机无 NPU，一条平台读数都没有**。
2. §4.2 第 1 条的「白干」机制归因 —— 本机插桩 + 代码结构证据，不是判题读数。
3. §4.2 第 2 条的 `m(c2) ≲ 320` —— 由第 1 条推出，未独立验证。
4. §4.2 第 3 条的 bug 是否会在判题 c2 形状上触发 —— 判题 21 发全 Pass 说明大概率不会。
5. §4.3 的 UB 布局移位风险 —— 只能靠平台 c1/c7 读数回答。
6. `(void)gate322;` 是否必要 —— 取决于平台编译器是否开 `-Wunused`（未知，零成本所以留着）。

## 8. 复现命令（本机，全部只读既有包 + 新建脚本）

```bash
python -B build/v2202_suite/run_suite.py v2266-c2-revert      # 34/34 PASS（注意 §4.1 的覆盖警告）
python -B build/v2266_probe/route_probe.py                     # 路由/语义插桩（§4.2/§4.3 的表）
python -B build/v2266_probe/c2thin_diff.py                     # v2265 在 bn=40 的 15-token 差异细节
```
"""

body = body.replace("__S0__", "%.2f" % s0).replace("__ROWS__", chr(10).join(rows))
p = os.path.join(ROOT, 'ops', 'radius', 'v2266-c2-revert', 'NOTES.md')
with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
    f.write(body)
b = open(p, 'rb').read()
print('写入 %d B  CRLF=%d  裸CR=%d' % (len(b), b.count(b'\r\n'), b.count(b'\r')))
print('c2 现分 %.2f' % s0)
print('4 文件合计 %d B' % (371145 + len(b)))

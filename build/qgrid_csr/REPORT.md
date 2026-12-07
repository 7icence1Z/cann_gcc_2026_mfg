# v576-qgrid-csr 实测报告（门 1/2/3，devlab 910B3 + CANN 9.2.1）

> 路线：**查询侧 CSR 网格 + X 点序外层 + 分组对齐写回**（用户 2026-11-22 18:3x 指定，未自创）。
> 包：[`ops/radius/v576-qgrid-csr/`](../../ops/radius/v576-qgrid-csr/NOTES.md)（血统 `v511-f2cast`，
> 内核 md5 `5F66E910024CE81DFB64B9621DA9DCA3`）。本目录只放脚本与日志；包内只改 `op_kernel/radius.cpp` 一个文件。
>
> **一句话判决：本线不发。** 门 1、门 2 全绿（编译零错 + 臂在真机上**真的执行了**且 OUTBIN 与血统逐字节相同），
> 门 3 是**慢 4.9 倍**：唯一开得了的形状上 `73.72 → 374.82 µs`。而判题关心的 c4 那一类稠密形状上，
> 本臂从几何上就**开不了**（`cand = 10 < 32`）。

## 1. 交付物与血统

| 项 | 值 |
|---|---|
| 血统 | `ops/radius/v511-f2cast`（8/8 Pass，均分 25.399；c4 = 1332.853 µs），内核 md5 `578A5F72D1078AB46483E2DB7076E1DA` |
| 本包 | `ops/radius/v576-qgrid-csr`，唯一改动文件 = `op_kernel/radius.cpp`（+22.6 KB / 2624 行），本地 shim md5 归一后 `5F66E910…` |
| 唯一变量 | 在向量臂前**增加**一个带闸调用 `RadiusQGridCsr`（`NRC_QGCSR=1`）；闸不过 ⇒ `return false` 且**未写一个字节** |
| 真机内核 md5 | `5f66e910024ce81dfb64b9621da9dca3`（私有树 `ab/proj_qq` → `pinstall/q576`，`build rc=0 / install rc=0`） |
| A 臂（血统） | 同树重建 `pinstall/f511p`，`build rc=0 / install rc=0` |

## 2. 门 1：语义（本地 shim 双列逐字节）—— **PASS**

```
python -X utf8 -B build\_suite_vec.py v576-qgrid-csr
⇒ RESULT: PASS (0 个用例不一致 / 共 29)
```

A 列（不定义 `RADIUS_HAVE_VEC`，血统逐查询标量链）与 B 列（定义，向量臂 + 本包新臂）逐字节相同——
**在 `probe` 闸修正前后各跑一次，都是 29/29**。

## 3. 门 2：真机编译 + OUTBIN 逐字节 —— **PASS，且这一次臂真的跑了**

1. **编译**：私有构建树（`ab/proj_qq`，**不碰共用的 `ab/proj_ub`**）`build rc=0`、`install rc=0`、零 `error:`。
   血统 A 在**同一棵树**里重建（排除"拿别人装的包当基线"）。staged 内核 md5 与本地逐字节一致（stage 阶段逐文件校验）。
2. **OUTBIN 逐字节**：8 个夹具 A/B 全同 —— `c4like / c4ms / c4sh / d2n2048 / c5like / c2n4096 / c8n1024`（回归组）
   + `qgOpen`（臂真开组）。零 RE、零 WA。
3. **诊断探针（本任务最关键的一步）**：19:5x 用两个不进包的探针构建证明
   **旧版这一臂在真机上从未执行过**——被**自家闸** `if (a.probe || a.bhead) return false;` 拦住（负码 `-4`），
   因为同一个 kernel 的 tiling 写 `args_.probe = !(bx<=1 && by<=1 && m*k == 2400) && !gate322`
   ⇒ **除 TP1 签名 `m·k == 2400` 外 `probe` 恒真**。血统向量臂从不看 `probe`（它只影响逐查询标量链）
   ⇒ 删掉 `a.probe` 是安全的，`bhead` 保留（只在 `bx>1 || by>1` 为真）。修正后 md5 `5F66E910…`。
4. **修正后的验证**：`qgOpen` 上计时从 73.72 → **374.82 µs**（+394%，OUTBIN 仍逐字节相同）
   ⇒ **① 臂确实执行了；② 它在真机上算对了；③ 它慢 4.9 倍。**
   ⚠️ 教训：**「A/B 逐字节相同」在臂不自开时是零证据** —— 旧版读数就是这种空证据（当时 A/B 也相同、计时差在噪声内）。

## 4. 门 3：真机交替配对计时（A,B,A,B…，每轮 20 reps）

| 夹具 | 形状 | 臂 | A（血统） | B（本包） | Δ（3 对） | 中位差 |
|---|---|---|---|---|---|---|
| `qgOpen` | `m=1600 K=8 n=4096 D=2 r=12` | **开** | **73.72 µs** | **374.82 µs** | +301.10 / +309.50 / +295.84 | **+394%（4.9× 慢）** |
| `c4like` | `m=4096 K=64 n=16384 D=2` | 拒 | 402.14 | 425.96 | +23.82 | +5.9%（布局噪声） |
| `c4ms` | `m=20000 K=64 n=2000` | 拒 | 705.12 | 712.28 | +7.16 | +1.0% |
| `c4sh` | `m=600 K=64 n=4000` | 拒 | 106.54 | 109.64 | +3.10 | +2.9% |
| `d2n2048` | `m=26000 K=64 n=2048` | 拒 | 2868.70 | 2891.82 | +23.12 | +0.8% |
| `c5like` | `D=3 fp16` | 拒 | 609.36 | 582.66 | −26.70 | −4.4% |
| `c2n4096` | `bx=by=2` | 拒 | 223.88 | 221.06 | −2.82 | −1.3% |
| `c8n1024` | `n=1024` | 拒 | 24.34 | 16.04 | −8.30 | −34.1%（24 µs 小格噪声） |

- **臂开的那一格输了 5 倍**，符号一致、幅度远超噪声（3 对都 +300 µs 上下）。
- 其余七格（臂拒）的差都在布局噪声量级（`v378` 定律：±3~7 µs、符号随机），**不是机制收益**。
- 判据：`≤ −25%` 达标 / `−10%~−25%` 报数 / `< −10%` 关闭 ⇒ **+394% 落在关闭区**。

## 5. 每核查询数与 c4 形状（实测，非推测）

| 形状 | `m` | `K` | `n` | `D` | 每核查询数 `nq` | `kk` | `NC` | `nslot` | 臂 |
|---|---|---|---|---|---|---|---|---|---|
| `c4like`（按 c4 重建，shim `bn=40`） | 4096 | 64 | 16384 | 2 | **102 / 103** | 64 | 4096 | **6528 / 6592** | **拒**（`cand = 10 < 32`） |
| `qgOpen`（造来让臂开，真机实测） | 1600 | 8 | 4096 | 2 | **40** | 8 | 1024 | 320 | **开**（真机 374.82 µs） |

判题 c4 的真实 `m` / `n` / `r` 未知 ⇒ `nq = m / min(40, m)`：`m ≥ 5041` ⇒ `nq > 126` ⇒ 闸不过、纯回退；
`m ≤ 5040` ⇒ `nq ∈ [nq_min, 126]`，但仍要过 `cand ≥ 32`（见 §6）。

## 6. 为什么这条线**结构上**打不过 1.7×（两条独立理由）

1. **几何律（对判题 c4 类形状是致命的）**：粗筛正确性要求格边 `s ≥ r` ⇒ `nx = floor(extm/r) = cand`
   ⇒ `NC ≤ cand²`；「每点只扫可能命中的查询」要求 `NC ≥ 9·nq` ⇒ **`nq ≤ cand²/9`**；
   而建表税要求 `nq ≥ 32`（且 `nx ≥ 32` 闸要 `cand ≥ 32`）。
   对顶满 K 的均匀稠密形状 `cand ≈ sqrt(π·n/K)` ⇒ **要 `cand ≥ 32` 就得 `n ≥ 326·K`**：
   `K=64` ⇒ `n ≥ 20 864`。判题 c4（`D=2, K≥64, n ≤ 16384`）⇒ **结构性开不了**（实测 `cand = 10`）。
2. **即使开得了也输（真机实测 §4）**：血统扫描腿是**向量**的（`0.156 cycle/点`），本臂内层是**逐点标量**
   （格号解码 + 9 邻掩码 + 每候选查询一次 `GetValue`/比较）⇒ 每点约 64× 成本 ⇒ `qgOpen` 上慢 4.9 倍。
   ⇒ 要救它必须把内层向量化，那是另一个算法，不是本包改一个闸/一个常数能到的。

## 7. 未验证 / 诚实清单

1. 判题机读数 **无**（本包未发，`NOTES.md` §9 写「未发」）。
2. 判题 c4 的真实 `m` / `n` / `r` 未知 ⇒ §6 的几何律是按「均匀稠密 + 顶满 K」推的；但 §4 的实测已经把
   「就算开了也是慢」这条独立钉死，所以结论不依赖那个推测。
3. `qgOpen` 的 `verify` 是 `FAIL`（12800 槽里 oracle 只认 12350）：这是**血统口径**上的已知不一致项
   （`bx==1` 的回绕细节），A 臂在同一 fixture 上同样 FAIL；门 2/门 3 用的是 **A/B 逐字节相同**，不受它影响。
4. `_probe/`、`_probe2/` 两个探针包**不进交付**（只在 `build/qgrid_csr/` 下，用于定位闸）。

## 8. 复现命令

```powershell
# 门 1
python -X utf8 -B build\_suite_vec.py v576-qgrid-csr

# 真机：私有树重建本包 + 重建血统 A
powershell -NoProfile -ExecutionPolicy Bypass -File build\qgrid_csr\_build_q576.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File build\qgrid_csr\_build_a.ps1

# 门 2（7 夹具逐字节）+ 门 3（qgOpen 臂真开 3 对 × 20 reps）
powershell -NoProfile -ExecutionPolicy Bypass -File build\qgrid_csr\_gate3b.ps1

# 探针（定位「臂开没开」；需先把闸里的 probe 探针再插回去，见 _probe*/ 与 _mk_probe2.py）
powershell -NoProfile -ExecutionPolicy Bypass -File build\qgrid_csr\_gate2probe.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File build\qgrid_csr\_gate2probe2.ps1
```

日志（本目录）：`_suite_v576.log`、`_build_q576.log`、`_build_f511p.log`、`_runs.log`、
`_runs_qgOpen.log`（旧版）、`_runs_qgOpen2.log`（**最终版，含 +394% 那一行**）、`_probe.log`、`_probe2.log`。

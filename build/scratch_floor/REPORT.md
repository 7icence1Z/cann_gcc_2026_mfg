# build/scratch_floor —— 「结构税归零」重写包的本地证据与拆账

> 交付物：`ops/radius/v572-scratch-floor/`（内核 + host + tiling + 3 个 CMakeLists）。
> 本目录只放**分析脚本与证据**，一个字都不进包。
> **全部 µs / 分数都是预期值 `[UNVERIFIED]`**：本机没有 NPU、没有判题额度，本包从未提交。

---

## 1. 我做了什么（一句话）

把「每核每次启动都要无条件执行的标量活」从 `2 × min(2048,n)` 次 `SetValue`（基线的造表）
压到 **64 次**（dd 维字节偏移表），内核从 98 056 B 重写成 16 899 B，**其余一切不动**：
写端机制、剔除规则、空槽填法、`d2 <= r*r`、前 K 截断、槽位布局，全部与基线同一份语义。

按 AGENTS §0 的三段拆账，基线 c1 的 22.340 µs 里 **10.3 µs 就是这段标量活**；
本包把它换成 0.3 µs ⇒ µs 级四格（c1/c2/c7/c8）应该整体下移 10 µs 量级，ms 级三格基本不动。

## 2. 语义侧证据（只证语义，不证性能）

`sim_alg.py`：把内核算法逐行转写成 numpy（`kernel_alg`），同时写一份**暴力定义**（`spec`）与
**冻结格 oracle**（`tools/radius_ref.py` 的 `wrap-attr-global-scan-beyondclamp`）三方对拍。

```
RESULT: ALL PASS   37 checks
```

覆盖：c1/c3/c7 档 × c2 档（`bx=2,by=2,m=20`）× c8 档（`bx=1,by=2`）× `ign` 开/关（fp32+fp16）×
稠密/稀疏/`k>n`/`n=1`/`r=0` × 三种 `cp`（1024 / 256 / 100000，即分块数 1 / 多 / 0）。

- 全部比较都用**同一个冻结格**（`wrap-attr-global-scan-beyondclamp`）；
  用 `closed-none-global-scan`（`beyond='empty'`）会在 c8 上假失败 —— 那个格的 `beyond` 是 `empty`，
  而真机被证过的行为是 `clamp_last`。这一点已在本仓 `v368-bxone/NOTES.md` 钉死。
- `assert filled <= k` 曾在稠密用例上假失败（`filled = max(cnt, cw)` 可以 > k），
  已改成显式写清「上界不参与判定」。

## 3. 编译侧证据（只证能编，不证能跑）

`chk_compile.py` + `shim_compile.h`：用本机 `g++ -c -O0 -std=c++17` 把内核**真编一遍**，
`float` 与 `half` 两个 dtype 各显式实例化一次（即所有模板分支都被实例化，含 `RunOne`/`RunFlat`/`MaskChunk`）。

```
=== v572-scratch-floor compile rc=0  tu=19495 B
   errors = 0
```

**桩的签名全部取自一手材料**，不是凭记忆：
- `DataCopyPad(local, gm[off], copyParams, DataCopyPadParams{true,0,0,0})`、`DataCopyPad(gm[off], local, p)` ←
  `build/refhunt/_driving/kernels__op_kernel__radius.cpp` L97–L126、L165（官方 265 行内核真机形态）；
- `Adds/Mul/Add/PipeBarrier<PIPE_V>/CompareScalar(u8,f32,scalar,CMPMODE,count)/Duplicate/ReinterpretCast<uint32_t>()` ← 同一文件 L142–L155；
- `Gather(dst, src, srcOffset, srcBaseAddr, count)` 的**字节域**偏移 ← `API_CHEATSHEET §5.1`；
- `GlobalTensor::SetValue` ← `API_CHEATSHEET §8`「第一手-A（celu）L229/L234 ⇒ GlobalTensor 也有 `GetValue/SetValue`」。

⚠️ **这道门的边界**：桩只保证「名字/参数个数/类型」对，**不保证真机语义**（尤其 `Gather` 的字节域与吞吐、
`CompareScalar` 的 1 bit/元素排布）。历史上三发 RE 全是在这个缝隙里发生的，所以本包把它标成 `[UNVERIFIED]`。

## 4. 两处「本可以踩、改了写法避开」的坑

| 坑 | 官方/本仓证据 | 我的规避 |
|---|---|---|
| **UB→GM `DataCopyPad` 的 UB 源必须 32 B 对齐**（`v382` RE、`v383`/`v384` WA） | AGENTS §0「四件新硬事实」第 1 条 | 本包**没有任何 UB→GM 的 `DataCopyPad`**：写端仍逐槽 2 次 `outGm_.SetValue`（与基线同机制） |
| **`DataCopyPad` 的 GM 源不要求对齐** | 官方内核 L124/L126 用任意点号做 GM 源 | 本包 GM 源 = `(base+tg)*dd*sizeof(DT_X)`，形态与官方逐字相同 |
| 尾段「向上取整、稍后必被覆盖」 | `v383`/`v384` 双 WA，直接禁止这类论证 | 本包尾部**按精确 `nv` 位掩码**（`(1u<<(nv&31))-1u`）收口，不做任何「稍后覆盖」的假设 |
| `DataCopyPad` 的 UB **源**在非 32 B 偏移 | `v382` RE | `Gather`/`Cast` 的落点恒在各自 buffer 的**偏移 0 或 `d*cp` 的整 4 B 倍数**，不上 `DataCopyPad` |

## 5. 三段式拆账（本报告的核心，也是唯一可能被推翻的部分）

```
c1 22.340  =  9.163 固定  +  10.3 结构税  +  2.9 真活
```

| 段 | 基线 | 本包 | 依据 | 反证条件 |
|---|---|---|---|---|
| 固定 | 9.163 | 9.163 | 判题机 `v471`「读完 tiling 即 return」；本机同型探针 = 15.40/16.09（配对差 −0.03） | 若本包 c1 < 9.2 ⇒ 这段里有随 `blockDim`/tiling 大小变化的部分 |
| 结构税 | +10.3（n=1025）<br>+16.7（n=2048）<br>+19.1（n=4097） | **+0.3** | AGENTS `ENTRY_DECOMP`：`造表后即 return` 的增量 ≈ 4~5 ns/表项 × `2×min(2048,n)`；本包 64 项 | 若 c1 只到 18~19 ⇒ 那 10.3 µs 不是造表，这一枪空 |
| 真活 | 2.9 | 2.6~3.0 | 向量臂 0.588 ns/点、空槽 35.5 cyc（c6 档差 2.0%，可外推）、`DataCopyPad` ≈0.2 µs/次 | 若 c1 真活 >5 µs ⇒ 见 §6-③（`Gather` 吞吐） |

对 c4/c5/c6（ms 级）：17~19 µs 的造表税只占 1572/1024/593 的 **1~3%**，
所以这三格的预期就是**「与基线持平、不 TLE」**（Δ 分 ≈ ±0.2）。若写端 35.5 cyc/槽 的真值明显偏高，
我的扫描（0.078 cyc/点向量 + 0.31 cyc/点字读）比基线（0.156 cyc/元素）便宜，这三格才有可能真赢；
**在这条没被真机裁决之前，本包对 c4/c5/c6 只报「平」**（AGENTS：写端理论现在不能当主攻依据）。

## 6. 三个最不确定的点（按风险排序）

1. **`ignore_same_index` 用全局号还是批内号。** 本包取全局号（题面 L279 正文 + 冻结格 `excl='attr'` 的解析）。
   只有 c2 能看出来。反证：c2 WA 且误差槽 = 「本应剔除但没剔」的那批。
2. **「头 = 全数组前 c 个」vs「纯回绕」。** 本包取纯回绕（冻结格）。AGENTS §0① 的散文写的是前者。
   两者只在「窗口之前有命中」时分岔 ⇒ **c2 是唯一可能分岔的格**（其余 7 格 `xb=0` 时两者恒等，已用 `sim_alg.py` 逐元素证过）。
3. **`Gather` 吞吐未知。** 最坏 1 元素/cyc ⇒ c1 反交错 0.5 → 2.6 µs（c1 预期 12.2 → 14.3，分 42.6 → 36.9）。
   缓解是本包的结构选择：反交错只在 `RunFlat` 里按趟付一次，且 c4/c5/c6 的 `cp < n` 也只有 2~4 趟。

## 7. 本目录文件

| 文件 | 作用 |
|---|---|
| `sim_alg.py` | 语义对拍（numpy 转写 vs 暴力定义 vs 冻结格 oracle），**37/37 PASS** |
| `chk_compile.py` | 本机 `g++` 语法/类型门（双 dtype 实例化），**rc=0** |
| `shim_compile.h` | 只给签名的 AscendC 桩（不进包、不参与语义） |
| `calc_table.py` | 每格 `cp` / UB 占用 / 预期 µs / 预期分 的算术（`radius_tiling.h` 算式的手抄转写） |
| `_patch1.py`…`_patch5.py` | 一次性改写脚本（PowerShell 处理 CJK heredoc 不可靠，故一律走 .py） |

# v2533-maskreuse

血统：`ops/radius/v2523-c4dbl`（kernel **349 317 B / 6 215 行 / md5 `4fa010aeff5dc90dec3d899bebf56e37`**）
本包：kernel **351 277 B / 6 247 行 / md5 `75b6e9462f0e25202107fbd20466fab6`**；`\r\n`=0、裸 `\r`=0、控制字符=0、`U+FFFD`=0。
唯一变量：`RadiusCellExactFast` 的「查询批内距离算术」由 count 形态改成 **高维切分 + `isSetMask=false` 全局掩码复用**（`SetVectorMask<float>(64)` 一配、`2*Tb+3` 条 op 复用）。
未碰 host / tiling / 新 tiling key / `RadiusGlobalCSR`（死码）/ `RadiusGridScan`。

---

## 1. 第一步：源码级数掩码配置点（基线 `v2523` 行号）

### 1.1 `RadiusCellGroup`（`<DD,FP16>`，定义 L2081；`RadiusQueryCells` 的格内主干，L2188 调用）

| 行 | 调用 | `count` | 所在循环 |
|---|---|---|---|
| L2110 | `Maxs(v,u.plane(d),lo[d],al)` | `al` | `for st`（点块，L2103）× `for d`（L2108） |
| L2112 | `Mins` | `al` | 同上 |
| L2114 | `Sub(u.work,u.plane(d),v,al)` | `al` | 同上 |
| L2116 | `Mul` + `Add` | `al` | 同上（`d>0`） |
| L2117 | `Mul` | `al` | 同上（`d==0`） |
| L2120 | `Adds(u.work,u.serial,(float)st,al)` | `al` | `for st` |
| L2121 | `CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,al)` | `al` | `for st` |
| L2128 | `GatherMask(...)`（count 探针） | `len` | `for st`，仅 `used>packet` |
| L2139–L2147 | 回滚分支重复 L2110–L2121（`Maxs/Mins/Sub/Mul/Add/Adds/CompareScalar`） | `al` | 中途 flush 才走 |
| L2155 | `GatherMask` ×DD（逐平面压实） | `len` | `for st` |
| L2157 | `GatherMask`（序号平面） | `len` | `for st` |

`al = (len+63)&~63`（L2105），`len = min(u.slab, n-st)`，`u.slab = 2048`（`RadiusCellUB` L1683）⇒ **满块 `al=2048` 恒定；只有最后一块 `al` 变**。
DD=2 每个点块的 count 形态向量调用 = 9（clamp 算术）+ `Adds` + `CompareScalar` = **11 条**；DD=3 = **16 条**。

### 1.2 每查询的精确复核（`RadiusQueryCells` 同一调用链里的两个函数）

- `RadiusCellExact`（L1811）：每查询 `for d` 的 `Adds/Mul/Add`（L1835/L1837/L1839，`count=al`）+ `CompareScalar`（L1841）+ `GatherMask`（L1844）。DD=2 **6 条**，DD=3 **8 条**。
- `RadiusCellExactFast`（L1925，`fastOk && cleanSinglePass` 时的主路）：每批 `2*Tb+3` 条算术（L1966/L1969/L1971，`al` 或 `tt=Tb*stride`）+ `CompareScalar`（L1991，`tt`）+ 每查询 `Duplicate`/`GatherMask`（L1996/L2004）+ 收尾 8 条宽 op（L2049–L2058，`tot=rem*kk`）。

### 1.3 每查询掩码配置次数（c4：`n=24025, m=7585, nc=80`；c5 同构）

- 点块数 `⌈24025/2048⌉ = 12`。**但这 12 个点块是「每格一次」**：`RadiusQueryCells` 按 `Zone` 分 80 格（L2194），`RadiusCellRows` 把查询分到格，`RadiusCellGroup` 对**整格**（L2255 `first += 512`，c4 每格 ≈ `7585/80 = 95` 条查询）扫全部 12 个点块 **一遍**。
  ⇒ 12×11 = 132 次/格，全 m 共 80×132 = 10 560 次 ⇒ **每查询仅 1.39 次**（不是 132 次）。
- 精确复核（快路）：每批 `Tb`（`Tb = min(4, 4096/al)`，c4 常见 `Tb=4`）= 11 条算术 + 1 `CompareScalar` + 4 `Duplicate` + 4 `GatherMask` = 20 次 / 4 查询 = **5.0 次/查询**；收尾 8 条宽 op / 4 = **2.0 次/查询**。
- **合计 ≈ 8.4 次/查询**，×4 cycle = **33.6 cycle/查询** ⇒ 190 查询/核（`7585/40`）× 33.6 = 6 384 cycle ≈ **3.5 µs**，占 c4 415.463 µs 的 **0.85 %**。

> **与任务书算式的分歧（必须记）**：任务书「12 点块 × 7 op × 若干 CompareScalar ≈ 60.7 万次 ⇒ 34 µs」把 12 点块当成了**每查询**。源码里它是**每格**（`RadiusCellGroup` L2103 的 `for st` 在 `nq` 外层、`RadiusQueryCells` L2255 每次喂 ≤512 查询）⇒ 被 `nq≈95` 摊销，每查询只剩 1.39 次。**60.7 万 / 7585 ≈ 80 次/查询 是分母错**；真值 ≈8.4 次/查询。这一条独立于本包是否有效，先记下来。

### 1.4 `isSetMask`：显式还是默认？

- 我们上调用的 **count 形态没有 `isSetMask` 参数**：`Adds(dst,src,scalar,calCount)`、`CompareScalar(dst,src,scalar,mode,calCount)`（`build/research/cann-api/API_CHEATSHEET.md` L266–269，`CompareScalar` 5 参）。
- 高维形态才有，**默认 `true`**：官方 `Cast` 原型逐字 `template <typename T, typename U, bool isSetMask = true>`（`build/cb01/root/_Cast_official.md` L56/L63/L75）；`Compares<T,U,isSetMask>` 7 参（`API_CHEATSHEET.md` L273–274）。
- 语义：`isSetMask=false` 时掩码实参必须占位（`MASK_PLACEHOLDER`），生效值来自外部 `SetVectorMask`；且**只有 `isSetMask=false` 时 `SetVectorMask` 才生效**（`build/cb01/prim/REPORT.md` L470–505）。
- `GatherMask` **没有** `isSetMask`（`build/doc-api/CANN_API.md` GatherMask 段，字符 ~30 280；7 参里无模板 bool）⇒ 本杠杆只覆盖算术/比较，不覆盖 `GatherMask`。
- 「4 接口各 1 cycle、180 次 `Adds` 省 720 cycle」= 官方 `mask_reuse_optimization` 页口径（`build/gitcodemine/REPORT.md` §1.4，URL 见该页）。

---

## 2. 唯一变量（具体到行）

改后文件：
- **L1260–1281**：`#if defined(FPGATE_LAND)` 块内新增本地 shim（`SetVectorMask/ResetMask/UnaryRepeatParams/BinaryRepeatParams` + `Adds/Mul/Add` 的高维重载）。**只对本地 g++ 门禁生效，判题机不定义 `FPGATE_LAND`**（`build/v2202_suite/run_suite.py` 在 TU 里 `#define FPGATE_LAND 8`）。与包内既有 `[v2063]`/`[v2335-us4-fma]` 同一模式。
- **L1985–2003**：`RadiusCellExactFast` 的 `while (canB && qq+Tb<=rem)` 批内：
  - 新增 `SetVectorMask<float>(64)`、`repA=(uint8_t)(al>>6)`、`repT=(uint8_t)(tt>>6)`；
  - `Adds/Mul/Add` → `Adds<float,false>/Mul<float,false>/Add<float,false>(..., MASK_PLACEHOLDER, rep, {…})`。
  - `CompareScalar`（L2018 一带）**保持 count 形态不动** ⇒ 它自己配掩码，下批开头我们再 `SetVectorMask` 复位，不依赖任何跨调用掩码状态。

**为什么掩码在本循环内不变（逐行证据）**：
- `al` 在 L1927 一次算出，`while` 体内**无写**（L1961–2003 只读）⇒ 同一批的 `repA` 恒定。
- `stride`/`tt` 在 L1941/L1943 一次算出、体内无写 ⇒ `repT` 恒定。
- `u.packed(d)`/`dB`/`tB` 的基址与 `t*stride` 在体内不变 ⇒ 每个 `dst` 都是 64 元素对齐的连续段（`stride = as` 为 256 倍数或 `al` 为 64 倍数）。
- `PipeBarrier<PIPE_V>` 只做同步，不改掩码寄存器。

**哪些地方 count 会变、绝不能复用**（本包一律没碰）：
- `RadiusCellGroup` 的最后一块：`len = n-st < 2048` ⇒ `al` 从 2048 变到 `(len+63)&~63`（L2104–2105）；跨点块复用会拿 2048 的掩码去算 256 lane 的尾块 ⇒ 越界/错 lane。
- `RadiusCellExact`/`ExactFast` 的**收尾宽 op**（L2049–L2058，`tot=rem*kk`）与 `tt` 不同域，不能共用 `repT`。
- `GatherMask`（L1844/L2004/L2043）的 `calCount=used` 不是 64 倍数，且它本来就没有 `isSetMask`。

---

## 3. 两道门（本机实跑）

```
python -X utf8 -B build\v2202_suite\run_suite.py v2533-maskreuse      -> 用例 34/34 PASS   RESULT: PASS
python -X utf8 -B build\uslean2\harness_uslean32.py v2533-maskreuse --bns=40 -> 用例 102/102 PASS  RESULT: PASS
```

**门禁覆盖边界（必须写）**：`canB` 分支要求 `Tb≥2 ∧ nq≥Tb ∧ DD∈{2,3} ∧ used>0`；c4/c5 用例满足，但**本地没有插桩计数证明新分支真的执行**——若它不执行，本包与基线逐位相同、门禁照样全绿（AGENTS ⑳ 的告诫）。⇒ 记为 `[未证-执行计数]`，不写成"机制已跑通"。
本地 shim 只是把高维形态**语义等价**地折回 count 形态，**不建模真机掩码寄存器** ⇒ 门禁只证"公式等价"，不证 `SetVectorMask` 在 A2 上的周期与副作用。

---

## 4. 收益（全部 `[推断]`，四步：比值 → ÷0.405465 → +1 → 100÷）

本包只换掉快路批内的 `2Tb+3` 条算术（c4 `Tb=4` ⇒ 11 条，原每条 4 cycle 掩码配置、现 1 次 `SetVectorMask` + 1 次复位）：
`Δ ≈ (4×11−2)/4 = 10.5 cycle/查询` ⇒ 190 查询/核 ⇒ 1 995 cycle ≈ **1.1 µs**（c4 `[推断]`）。c5（DD=3，多 `Tb` 条）≈ **2.0 µs**。

| 格 | 旧读数 µs | `[推断]` 新读数 | 比值 r=新/旧 | ln r ÷0.405465 | +1 | 100÷ 单格 | 均分=单格÷8 |
|---|---|---|---|---|---|---|---|
| c4 | 415.463 | 414.36 | 0.99735 | −0.006545 | 0.993455 | 100.659 | **+0.082** |
| c5 | 196.578 | 194.58 | 0.98983 | −0.025211 | 0.974789 | 102.586 | **+0.323** |

（`单格` 是「以旧读数为 1.00 基准」的归一化值，不是判题绝对分；判题绝对分要 `tbest`，本机拿不到。）
**上限**：即使把 c4 全部 8.4 次/查询的掩码配置都删掉，也只值 **3.5 µs = 0.85 %** ⇒ **c4 到不了 400 µs**。

---

## 5. 预登记判据（发炮前写死）

| 结果 | 判定 |
|---|---|
| 8/8 Pass + 精度全 1 | 仪器有效 |
| c4 ≤ 400 µs（省 ≥15 µs） | 杠杆兑现 ⇒ 再改 c3（`RadiusGridScan`） |
| c4 400–410 µs | 部分兑现 |
| c4 ≥ 410 µs 且 c3 也不动 | 记闭线「全局掩码复用在我们这条臂上不成立」 |

**本包源级 `[推断]` 预判**：c4 ≈ 414.4 µs（≥410）⇒ 落**闭线档**。原因不是官方结论错：官方「4 接口各 1 cycle」在 A2 上成立；是**我们的调用密度只有 ~8.4 次/查询**（12 点块被 80 格 × nq≈95 摊销），不是官方例子里的 180 次。也**不是"我们已经复用了"**——本包之前一次都没用 `isSetMask=false`。
⇒ 闭线措辞应写：「官方 1 cycle/接口 成立，但本臂每查询只有 ~8.4 次掩码配置，天花板 3.5 µs（0.85 %），不足以兑现 15 µs。」

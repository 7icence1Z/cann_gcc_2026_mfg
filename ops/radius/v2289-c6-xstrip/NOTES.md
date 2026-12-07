# v2289-c6-xstrip —— 查询侧 X 条带分组 + 单趟窗压实（c6 专用臂）

> **状态：未发炮。** 本包从未提交平台，包内所有性能数字一律 `[UNVERIFIED]`（依据 + 反证条件见 §4）。
> 生成器：`build/v2289_arm.py`（幂等）。门禁：`build/v2289_gate.py`（29/29）、`build/v2289_armprobe.py`（53/53，`bn=40`）。

## 1. 血统与唯一变量

| 项 | 值 |
|---|---|
| 血统父包 | `ops/radius/v2278-c6-rowdirect`（kernel md5 **`1f7dc1a88d490dcbb7f4cbbad4a6c066`**，生成器内 `assert` 校验） |
| 本包 kernel | `op_kernel/radius.cpp` md5 **`292ce605581f7d4c6f0747cf9df41406`**（358 503 B / 6 453 行 / CRLF=0） |
| 四文件合计 | **386 296 B**（硬上限 390 000，余 3.7 KB；`op_host` 22 801 / `radius_tiling.h` 1 562 / `tiling_key_radius.h` 3 430） |
| `workspace` | `currentWorkspace[0] = 0`（`op_host/radius.cpp` L265，原样继承） |

**唯一变量**：在 `op_kernel/radius.cpp` 里新增一个 `RadiusC6XStrip` 臂（286 行，插在 `template <int DD, bool FP16, class SyncFn>` 之前），
并在 `RadiusGlobalCSR` 签名之后插入一行调用：

```cpp
if constexpr (DD == 2 && !FP16) { if (RadiusC6XStrip(a)) { return true; } }
```

**臂外一个字节未动**（生成器只做两处字符串插入，其余逐字节等同父包）。臂内**零 `SyncAll`**、零 `PRINTF`、零 `getenv`、
零 `Muls<int32>`/`ArithProgression`/`CreateVecIndex`/`Duplicate<int64_t>`、零 `unsigned↔float` 强转（唯一 `(float)` 是 `(float)nb`，`nb` 为 `int32_t`）。

## 2. 为什么不是已封方向

本仓闭掉的只有**三种具体实现**：块级 AABB 预筛（跳过率恒 0）、一维 F2 桶（`v511-f2cast` c4 无收益）、标量 qgrid 内层（`v576` 本机 4.9× 慢）。
本包三者都不是：

1. **不改扫描序**：候选按 id 升序压实（块内 `GatherMask` 保序 + 块按 id 递增追加），first-K 截断语义不变；
2. **查询侧分组**（不是点侧重排）：只对**查询**做 1D X 桶排序（标量计数排序，`nq ≤ 256`），点数组保持原序 ⇒ 不需要 4 B 下标表，也不付排序点的代价；
3. **向量压实**取代标量内循环：窗内候选由 `CompareScalar` + `GatherMask` 一次取出，逐查询只跑 8 条向量算术（与 T93 同形），不碰标量 qgrid。

## 3. 机制（三级退化，永不比 T93 慢）

```
门：!a.seg ∧ bx==1 ∧ by==1 ∧ 0 < n ≤ 8192 ∧ 1 ≤ k ≤ 64 ∧ r > 0 ∧ !probe      否则 return false（走父包原路）
  ① nq > 256 ⇒ 不分桶，退化成单窗全扫（等价 T93，只多一次 |dx|≤∞ 判定）
  ② 窗内候选 > 2048 ⇒ 该桶退回全扫（`span = pad64`，即 T93 的 4×2048 块路径）
  ③ x 跨度 ≤ 0 ⇒ 不分桶
```

建窗（每桶一次，块内 2048 lane 一趟）：

```
mid = (bmn - r + bmx + r)/2 ; wid = (bmx + r - (bmn - r))/2
Adds(sc, px[块], -mid) → Abs(d2, sc) → CompareScalar(mk, d2, wid, LE) → GatherMask(hb, ix4, mk)
→ Adds(hb, hb, 块基*4) → 8 对齐追加进 hi2（补位用哨兵 id = n，指向 UB 内毒尾）
```

- **单趟窗测试**：`|px - mid| ≤ wid ⟺ lo ≤ px ≤ up`。`Adds`（负数常量）+ `Abs` + 一次 `CompareScalar` 就得到双侧窗
  ⇒ 只付 3 次 lane 操作。`Abs` 是有真机先例的 API（`refs/others/code/op_kernel/pinv_compact.h` L159/L184/L300）。
- **8 对齐追加**：`DataCopy` 的目标偏移必须是 32 B 的倍数，故每块贡献先补到 8 的倍数（补位写哨兵 `id = n`），
  哨兵坐标取自 `px[n]/py[n]` 的 `-1e30` 毒尾（`pad64 = (n + 127) & ~63` 恒留 ≥64 槽毒尾）⇒ 距离恒 `inf` ⇒ 永不成为命中，也不破坏 id 升序。
- **早停**：桶内逐查询扫窗，`cnt < kk` 提前跳出；窗 ≤ 2048 lane 时**每查询只进 1 个块**。
- **命中行写**：每个查询 `Cast` + `DataCopyPad` 写 `kk` 个 `int64`（父包 v2278 真机已验证的逐行写法，任意 `kk` 均可）。

## 4. `[UNVERIFIED]` 性能与预登记判据

成本模型（T93 台账：每 2048-lane 块 ≈ `34·ops + 0.0477·lanes` cycle；启动 + prep ≈ 14 µs；c6 每核 `nq ≈ 102.4`；1.8 GHz）：

```
查询 cycle ≈ ⌈span/2048⌉ · 8 · 34 + 8 · span · 0.0477     建窗 ≈ 11 桶 × 4 块 × 5 op ≈ 9 µs
```

窗占比实测（`build/v2289_rsweep.py`，本机驱动 fixture，n=8192，**注意本仓 fixture 无密度梯度**——只改 `r` 窗占比恒 0.078~0.088）：

| 判题 c6 命中率 h/n（未知量） | 窗占比 ≈ 1/11 + 2·√(h/π) | span | 块数 | 预测 µs | 相对 T93(191.7 µs) |
|---|---|---|---|---|---|
| ≤ 2 % | 0.20 ~ 0.25 | ≤2048 | 1 | **52 ~ 60** | 3.2 ~ 3.7× |
| 5 % | 0.34 | 2810 | 2 | ~100 | 1.9× |
| 10 % | 0.45 | 3670 | 2 | ~123 | 1.56× |
| 20 % | 0.60 | 4880 | 3 | ~168 | 1.14× |
| 稠密（`r=1.0/2.0`） | 1.00 | 8192 | 4 | 191.7 + <1 | 1.00×（回退） |

**预登记判据**（发炮后按此判，不事后改）：

1. **兑现**：判题 c6 `t ≤ 140 µs`（≥1.37×）⇒ 机制触发且有效；均分增益 ≈ +0.4 ~ +2.6（取决于 c6 实际密度）。
2. **反证 A（机制未触发）**：c6 `t ∈ [180, 200]` 且 8 格其余不动 ⇒ 判题 c6 的窗 ≥ 3 块或被 `ovf` 全回退 ⇒ 本族在判题密度下无效，**回滚并记负结果**。
3. **反证 B（新回归）**：任何原子格（1/2/3/4/5/7/8）相对父包变慢 > 2 %，或任何一格 WA/RE ⇒ 立即回滚（臂有 `!a.seg ∧ bx==1 ∧ by==1 ∧ n≤8192 ∧ k≤64` 门，理论上零覆盖那几格）。
4. **不许**拿 `arm-*` 本机用例的 µs 当判题证据（本机是 CPU shim，只有语义，没有时间）。

## 5. 门禁证据（本机，只证语义）

| 检查 | 结果 |
|---|---|
| `python -B build/v2289_gate.py`（29 用例，A/B 两列逐字节对拍） | **PASS 29/29，0 不一致** |
| `python -B build/v2289_armprobe.py`（53 用例，`bn=40` 判题拓扑） | **PASS 53/53**，每用例 40/40 核进臂、`Σnq = m`、gold 逐行一致 |
| `build/v2289_rsweep.py`（逐桶插桩） | 稠密档 440/440 桶回退（`span = 8192`）、稀疏档 0 回退（`span ≈ 0.08·n`）⇒ 三级退化按设计工作 |
| CRLF / 体积 / 禁用 API / `workspace` | CRLF=0；四文件 386 296 B；`SyncAll`=0、`PRINTF`=0、`getenv`=0、禁用向量 API=0、`unsigned↔float`=0；`workspace[0]=0` |

**基础设施注记（与本源无关的既存缺口）**：`build/_suite_vec.py` 的 B 列在本 base 上**编不过**，因为冻结的
`build/research/2dtile/shim2dt.h` 早于父包 kernel 里 `#ifdef RADIUS_HAVE_VEC` 那段代码，缺 `HardEvent::MTE2_S`、
`Sort32`、`MrgSortSrcList`、`MrgSort`。**父包 `v2278` 自己同样失败**（已复现），不是本包引入。
`build/v2289_gate.py` 在**内存里**给 shim 补这三个名字（排序 API 用 `abort` 桩）+ 补 `Abs` / int32 `DataCopy`，
不改任何冻结文件 ⇒ 两列都能编、A==B 有校验力。

## 6. 生成与复现

```powershell
python -B build\v2289_arm.py        # 重写包内 op_kernel/radius.cpp（幂等，校验父包 md5、CRLF=0，打印 bytes/lines/md5）
python -B build\v2289_gate.py       # 29 用例 A/B 对拍
python -B build\v2289_armprobe.py   # 53 用例 bn=40 逐核计数
python -B build\v2289_rsweep.py     # 逐桶窗占比/回退插桩
```

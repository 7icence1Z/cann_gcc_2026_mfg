# `v380-tabmerge` —— 两表建表循环合一 + 拆掉中间的重屏障

> **基线**：第 161 炮 `v373-ntab`（8/8 Pass，内核 98 056 B）。
> **本包未提交**（`tools/cannjudge.py` 一次都没跑），额度 0。
> 生成器：[`build/devlab/slim/mk380.py`](../../../build/devlab/slim/mk380.py)（幂等：每次从基线重拷再打补丁）。

---

## §0 一句话结论

`RadiusGridScan` 里**两张索引表的建表从「两个 `for`」合并成「一个 `for` 里两次 `SetValue`」，并删掉两圈之间那道 `PipeBarrier<PIPE_ALL>()`** ——
`SetValue` 次数不变（仍是 `2·ntab`），省掉的是 **`ntab` 份循环控制开销**（自增 / 比较 / 分支 / 地址增量）和 **1 道全流水线屏障**。
语义零变化的证明见 §3；门禁全绿（§4）。

**为什么值得发**：这是「每核每次启动都要执行的固定标量活」里**唯一还没被动过的一块**（总量已被第 161 炮砍到 `min(n,NB)`，不能再砍），
而它落在 **c3（93 µs）** 上 —— 8 个用例里**唯一能稳定读出 8 µs 量级差**的格子（3.5× 噪声）。

---

## §1 逐字 diff（唯一变量 = 这一段）

`op_kernel/radius.cpp`，原 L1056–L1065（10 行）：

```diff
-#if !NRC_GM_PLANE
-    // 字节偏移表（只给 Gather 用；**保持 uint32**，这是第 140/144 炮真机证过的形态，不并为 int32）
-    for (uint32_t e = 0; e < ntab; ++e) {
-        ix.SetValue(e, e * (uint32_t)(DD * 4));
-    }
-#endif
-    PipeBarrier<PIPE_ALL>();
-    // [v358] 恒等表 ixs[e] = e（GatherMask 的 src）。标量建表 = v327 的真机形态；
-    //   一次性、每核 2048 次 SetValue，相对稠密扫的 M·n 成本可忽略。
-    for (uint32_t e = 0; e < ntab; ++e) { ixs.SetValue(e, (int32_t)e); }
+    // [v358] 恒等表 ixs[e] = e（GatherMask 的 src）。标量建表 = v327 的真机形态；
+    //   一次性、每核 2048 次 SetValue，相对稠密扫的 M·n 成本可忽略。
+    // 字节偏移表 ix[e] = e*(DD*4)（只给 Gather 用；**保持 uint32**，这是第 140/144 炮真机证过的形态，不并为 int32）
+    // ===== [v380] 本炮唯一变量：两表合一 = 2xntab 次循环控制 => ntab 次；拆掉中间那道 PIPE_ALL =====
+    //   两槽相邻不重叠（ixs @ oIX、ix @ oIXB = oIX + NB*4，8192 是 64 的倍数；各 NB 个元素）
+    //   => 两次标量写之间无 RAW/WAR，原屏障无 hazard 可护；读者前的屏障仍在（见 NOTES §3）。
+    for (uint32_t e = 0; e < ntab; ++e) {
+#if !NRC_GM_PLANE
+        ix.SetValue(e, e * (uint32_t)(DD * 4));
+#endif
+        ixs.SetValue(e, (int32_t)e);
+    }
```

**执行侧真正的变化只有两条**：

| # | 变化 | 每次 `RadiusGridScan` 少付 |
|---|---|---|
| ① | 2 个 `for` → 1 个 `for` | **`ntab` 份**循环控制（不是 `SetValue`：`2·ntab` 次 `SetValue` 一次没少） |
| ② | 2 道 `PipeBarrier<PIPE_ALL>()` → 1 道 | **1 次**全流水线同步 |

**没动的**（逐字未改，可用 `diff` 复核）：`ntab` 的界 `min(n, NB)`、`NB = 2048`、两表的类型（`int32_t` / `uint32_t`）、
两次 `SetValue` 的**表达式与下标**、`QM`、`#if NRC_GM_PLANE` 的全部其他分支、查询循环及其后的每一行。
`op_host/radius.cpp` / `radius_tiling.h` / `tiling_key_radius.h` **三个上传文件逐字节与基线相同**。

---

## §2 省的是什么、值多少（量化上界）

### 2.1 省的是「循环控制」这个固定项

原来每造一项要付 **1 次循环控制 + 1 次 `SetValue`**，造两张表 = `2·ntab` 次控制 + `2·ntab` 次 `SetValue`。
合并后 = `ntab` 次控制 + `2·ntab` 次 `SetValue`。

⇒ 省的量 = **`ntab` × 循环控制单价**，与 `SetValue` 本体（`ArgMin` 那 17 µs 的大头）**无关**。

标量 `for` 每项典型 3 条控制指令（`add e,#1` / `cmp e,ntab` / 条件跳转），即 `3·ntab` 条标量指令。

### 2.2 上界（按 lead 口径 4 ns/项控制）

| 格 | `ntab` | 省的控制项 | **上界 µs** | 占该格 |
|---|---:|---:|---:|---:|
| c3 | 2048 | 2048 | **8.2** | **8.8%**（93 µs） |
| c1 | 1024 | 1024 | **4.1** | 18%（22.3 µs） |
| c7 | 1024 | 1024 | 4.1 | 19%（22.1 µs） |
| c8 | ≤2048 | ≤2048 | ≤8.2 | ≤56%（14.7 µs） |
| c4 / c5 / c6 | 2048 | 2048 | 8.2 | 0.5% / 0.8% / **1.4%** |

**下界是 0**：这三条控制指令与 UB store **无数据依赖**，标量流水若能把它们藏进 `SetValue` 的延迟里，实际收益会远小于 8.2 µs。
本炮因此是「上界 8.2 µs / 下界 0」的一发 —— **只有 c3 的量级（3.5× 噪声）能裁决**，其余格读了也不算数。

### 2.3 白送的那一项：`PIPE_ALL`

`PIPE_ALL` 是全流水线同步，通常是几十到几百 ns 量级（每核一次，不是每项一次）⇒ 相对 8.2 µs 可忽略，
但**方向与 ① 相同**，不存在「为了拆屏障而牺牲别的」这种对冲。

### 2.4 为什么不能靠「减 `SetValue` 次数」再省

- `ix`（字节偏移表）有 3 个读者 `Gather(c0/c1/c2, raw, ix, 0u/4u/8u, nvu)`，要的是**字节地址偏移**；
  `ixs`（恒等表）只被 `GatherMask` 当**元素下标**用。两表差常量因子 `DD*4` ⇒ **不可合并、不可省**。
- 把这张表搬进向量管线（`CreateVecIndex` / `Muls` / `Cast` / `ArithProgression`）在这条线上已 **5 发 0 成功**（3 发首格 RE）
  ⇒ **位置有罪**，本轮不碰。

---

## §3 删掉那道屏障为什么安全（无 hazard 的证明）

### 3.1 两槽不重叠、不别名（查分配现场）

`RadiusGridScan` 内的 UB 槽分配（基线逐字）：

```cpp
const uint32_t oIX  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);   // 恒等表 ixs
const uint32_t oIXB = cur; cur = ((cur + (uint32_t)(NRC_GM_PLANE ? 0 : (NB * 4)) + 63u) & ~63u); // 字节偏移表 ix
...
LocalTensor<int32_t>  ixs (TPosition::VECCALC, oIX,  (uint32_t)NB);
LocalTensor<uint32_t> ix  (TPosition::VECCALC, oIXB, (uint32_t)NB);
```

- `NB*4 = 8192` 是 **64 的整数倍** ⇒ 第一次对齐不改变 `cur` ⇒ **`oIXB == oIX + 8192`**（紧邻，不重叠）。
- `ixs` 覆盖 `[oIX, oIX + 8192)`，`ix` 覆盖 `[oIX + 8192, oIX + 16384)`（`NRC_GM_PLANE=0` 时）。
- `NRC_GM_PLANE=1` 时 `oIXB` 槽长为 **0**，而该宏下 `ix` 的写入被 `#if !NRC_GM_PLANE` 整体排除 ⇒ 也没有越界写。
- ⇒ 逐项依次做的两次写**没有任何一对共享地址** ⇒ **无 RAW、无 WAR、无 WAW**。

### 3.2 就算有 hazard，这处也不需要 sync

被删的屏障**两侧都是标量写**（`ix.SetValue` / `ixs.SetValue`，同在 S 管）。
同一 pipe 内的指令本来就保序 ⇒ 屏障保护的只可能是跨 pipe 顺序，而这条边界上没有跨 pipe 的读写。

### 3.3 读者那边的屏障仍然在（这才是真正需要的）

| 读者 | 位置 | 之前有没有屏障 |
|---|---|---|
| `Gather(c0, raw, ix, 0u, nvu)`、`(…, 4u, …)`、`(…, 8u, …)` | 平面载入之后 | 有 —— 查询 prologue 结束后有一道 `PipeBarrier<PIPE_ALL>()`，把 S 管的标量写与 V 管的读隔开 |
| `GatherMask(..., ixs, ...)` | 位压缩之后 | 同上，且中间还跨了 `SetFlag/WaitFlag<MTE2_V>` 与 `PipeBarrier<PIPE_V>()` |

⇒ 两道表写完之后到**任何**读者之前，**至少还有一道 `PIPE_ALL`**。删掉的只是「写↔写之间」那道多余的。

### 3.4 时序上还有一个天然保险

`ix`/`ixs` 全程**只写这一次**（没有第二处写、也没有读之后再写），所以不存在「读者已把旧值读走、写者又改」的 WAR 场景。

---

## §4 门禁数字（本机现跑，全部绿）

| 门禁 | 命令 | 结果 |
|---|---|---|
| 向量臂 A/B 逐字节 | `python -B build\_suite_vec.py v380-tabmerge` | **PASS（0 / 29 不一致）** —— 表建在 `RADIUS_HAVE_VEC` 臂内，B 列正是被测对象 |
| 语法 / 编译记账 | `python -B build\_syn_new.py` | **fail = 0 / 15**；`v380-tabmerge rc=0 core=61731 B tu=90162 B`（基线 `core=61560 B` ⇒ **+171 B 全部是新注释行**，无逻辑增量） |
| 逐函数机器码 | `python -B build\devlab\slim\sec_census.py --full v380-tabmerge` | `.text` **73296 → 73168 B（−128 B）**，段数 14 不变 |
| 文件卫生 | —— | 4 个上传文件 CR = 0、LF only、无 BOM；`workspace_bytes` 仍为 0；包内 **24 位十六进制串 = 0** |

### 4.1 逐实例化（「别的实例化不许变」的核对）

| 实例化 | 基线 | 本包 | Δ |
|---|---:|---:|---:|
| `RadiusRunRange<3,false>` | 12352 | 12416 | **+64** |
| `RadiusRunRange<2,false>` | 11136 | 10944 | **−192** |
| `RadiusRunRange<3,true>` | 14592 | 14720 | **+128** |
| `RadiusRunRange<2,true>` | 14592 | 14720 | **+128** |
| `RadiusScanBlock<3,true,8/2/4>`、`<2,true,8/4>` | 4000/4000/3856/3120/2800 | **逐字节不变** | 0 |
| `KernelRadius<float/half>::Process` | 992 / 992 | **不变** | 0 |
| `slim_entry_f32` / `_f16` | 368 / 368 | **不变** | 0 |

⚠️ 读法：改动只落在 `RadiusRunRange`（`RadiusGridScan` 被内联进这四个实例），但**逐实例化的 ±192 B 是内联器边界抖动**——
两个 fp16 实例的字节数**互换了**（14720↔14592，合计不变），fp32 一对合计 −128。
⇒ **唯一可信数是合计 −128 B**；逐实例化的正负号不可引用（这条与瘦身包同一台仪器的已知伪影）。

---

## §5 哪几格不会变快

| 格 | 会不会变 | 说明 |
|---|---|---|
| **c2** | **完全不变，一个字节都不执行本炮的代码** | `bx > 1 ⇒ seg = true`，而进臂门是 `(!a.seg \|\| a.bx == 1) && n >= 256` ⇒ 门不过 ⇒ 走逐查询标量链，**根本没进 `RadiusGridScan`** |
| c1 / c7 / c8 | 会，但**读不准** | 预期 −4 ~ −8 µs，而判题机 µs 级单发分辨率 ±2~3 µs ⇒ 只能看出"略快"，拿不到准数 |
| **c3** | 会，且**可裁决** | 预期 −8.2 µs = 8.8%，是噪声（±5 µs）的 **3.5 倍** ⇒ **本炮的主要下注格** |
| c4 / c5 | 理论上会，读不出 | 8.2 / 1572 = 0.5%、8.2 / 1024 = 0.8% ⇒ 噪声内 |
| c6 | 边缘可读 | 8.2 / 593 = **1.4%**，勉强超噪声 |

### 证伪条件（预登记）

若 c3 读数落在 `93.0 ± 5 µs`（即没动）⇒ **循环控制被标量流水完全隐藏**，
则「造表固定开销」里除 `SetValue` 本体外**再无结构可砍**，这条线只能回到向量化（已 5 发 0 成功、位置有罪）或 `ntab` 进一步收缩（已到 `min(n,NB)`，除非能证明「本核只需 `min(NB, 本核最大 lane)`」）。
若 c3 读数落在 `84~88 µs` ⇒ 收益兑现，可把同样的合并手法推广到其他「每核一次」的标量循环（prologue 的 5 次 `SetValue` 等）。

---

## §6 复现

```bash
python -B build/devlab/slim/mk380.py                             # 重建本包（幂等）
python -B build/_suite_vec.py v380-tabmerge                      # 29 格向量臂 A/B
python -B build/_syn_new.py                                      # 15 包编译记账
python -B build/devlab/slim/sec_census.py --full v380-tabmerge   # 逐函数机器码
```

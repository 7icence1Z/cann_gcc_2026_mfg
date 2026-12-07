# v2268-c2rev-c4soa —— c4 SoA 全批化 ⊕ c2 路由回退（两项 100 % 正交，合包一发）

> **sid = 未发。** 本机无 NPU/CANN ⇒ 下面所有时间/收益一律 `[UNVERIFIED]`，只有 CPU shim 门禁与插桩读数。

| 项 | 值 |
|---|---|
| 血统 | `ops/radius/v2267-c4-soa`（整目录复制，**一字不改**）⊕ `ops/radius/v2266-c2-revert` 的**唯一两行** |
| 两者的共同底盘 | `ops/radius/v2265-c5-postS-ign`（host 22 801 B / tiling.h 1 562 B / tiling_key 3 430 B / kernel 343 185 B = **370 978 B**） |
| 本包 4 文件 | host 22 801 B（逐字节同底盘）/ tiling.h 1 562 B（同）/ tiling_key 3 430 B（同）/ kernel **361 100 B**；**合计 388 893 B**（lead 口径 < 389 000，**余 107 B**；硬红线 < 390 000，余 1 107 B） |
| `CRLF` | 4 个文件全 **0** |
| 补丁器 | `build/v2268_pack/apply_2268.py`（幂等；每次从 `v2267-c4-soa` 整目录重拷后再跑） |

## §1 唯一变量（两项，物理隔离）

### 变量 ①（继承自 v2267）：c4 全批化 SoA

`op_kernel/radius.cpp` 的 8 个区间（详情见 `ops/radius/v2267-c4-soa/NOTES.md` §1/§3）：

* `[oPZ, oPJ)` 上建三张**字节**坡道 `pramp/qramp/pcast`（`SetValue` + 倍长 `Adds<int32_t>`，每核一次）；
* 快路门 `soaBase0 = (DD==2) && (!FP16) && spOK && (!useHalo) && (al <= 256) && (a.k == 64) && (qn >= 8) && (!kW)`，
  再 `&& (!postS) && 坡道自检` ⇒ `soaOK`；
* `soaOK` 时把 8 条查询铺进 2048 lane：`Gather` 广播查询 → 5 条向量算术 → 一次 `CompareScalar` 出一整批掩码
  → 8 次 `GatherMask`（**只有一道** `PIPE_ALL`）→ 一次 `Cast` + `Gather(pcast)` + `Cast(int64←int32)` 算出 8 行；
* `out0` 沿用底盘整行 `Duplicate(row32, qi, nc8) + Cast`；侧行 `-1` 用 float `-1.0f` 预填 + `Cast` 数值转换。

### 变量 ②（本包新增，来自 v2266）：`segA` 常量化为 false

`RadiusSmallDirect`（本包 L2309–2310 / 底盘同号）：

```cpp
    const bool segA = false;   // [v2268 = v2266 v2267] v2136 夺路由致 c2 +0.45 us ⇒ 关掉，c2 退回 RadiusRunSegVec
    (void)gate322;             // gate322 原本只被 segA 消费；保留一次引用，防 -Wunused
```

原式是 `a.seg && (a.bx > 1) && (a.by > 0) && (DD == 2) && (!FP16) && (kk < 64) && (!gate322)`。
关掉后 c2 一类的形状在薄路径入口闸被 `return false`，落回 `RadiusRunSegVec`（v2136 之前的机身）。

### 为什么可以合（正交性）

| | 变量 ① | 变量 ② |
|---|---|---|
| 所在函数 | `RadiusGlobalCSR<DD, FP16, ·>` | `RadiusSmallDirect`（`SMALL_US = true` 的薄核） |
| 编译期守卫 | `DD == 2 && !FP16` ⇒ 只在 `<2,false>` 实例里生成代码 | 只在薄路径实例里 |
| 运行时守卫 | `!seg && spOK && !useHalo && al ≤ 256 && k == 64 && qn ≥ 8`（c4/c6 档） | `a.seg && bx > 1 && by > 0 && DD == 2 && !FP16 && kk < 64`（c2 档） |
| 命中用例 | **只有 c4**（c3/c5/c7/c8 是 D=3/fp16；c1/c2/c6 `k < 64`） | **只有 c2**（且 `kk < 64`，c4 的 `k = 64` 天然不相交） |
| 交集 | 空 | 空 |

⇒ 两者不共享任何变量、任何 UB 落址、任何分支；合包后每格的读数可以**逐格归因**。

## §2 门禁读数（全在最终字节上跑）

### 2.1 `34/34 PASS`

`python -X utf8 -B build/v2202_suite/run_suite.py v2268-c2rev-c4soa` ⇒ `RESULT: PASS`
（34 例；排序链覆盖 `Sort32 > 0` 11 例 / `MrgSort > 0` 11 例 / `RadiusSortPoolG > 0` 3 例；单元自检 PASS）。
⚠️ 这 34 例**不覆盖** c4 的 SoA 快路，也不覆盖 `SMALL_US = true` 的薄核（见 2.3 开头）⇒ 只证「旧路没被碰」。

### 2.2 A/B + 活体计数（`build/v2268_pack/ab_2268.py`，底盘 = `v2265`，`bn = 40` 判题拓扑）

| fixture | ign | 输出对拍 | spOK A/B | poolG A/B | 候选格 | 快路格 | 落回旧路 | 批次数 |
|---|---|---|---|---|---|---|---|---|
| `p8-c4-n24k-m25600` | 0 | **SAME** | 1060/1060 | 1039/1039 | 1063 | **1024** | 39 | **3586** |
| 同上 | 1 | **SAME** | 1061/1061 | 1033/1033 | 1063 | **1018** | 45 | **3592** |
| `p8-c5-n57k-m5120-f16` | 0 | **SAME** | 1653/1653 | 0/0 | 1671 | 0 | 1671 | 0 |
| 同上 | 1 | **SAME** | 1369/1369 | 0/0 | 1668 | 0 | 1668 | 0 |
| `ab-c4-bn8` | 0 | **SAME** | 0/0 | 0/0 | 0 | 0 | 0 | 0 |

⇒ c4 快路 **1024/1018 格命中**（与 v2267 单独跑时逐数相同 ⇒ 变量 ② 对 c4 零影响）、
c5 **0 命中且 `poolG` 与底盘同为 0**、五格**逐字节相同**。

### 2.3 路由取证（`build/v2268_pack/route_2268.py`，复用 `build/v2266_probe/route_probe.py` 的全部插桩）

> ⚠️ 必须先说明：`run_suite.py` 的驱动用默认模板实参 `SMALL_US = false` ⇒ **薄路径一次都不跑**，
> 34/34 对 c1/c2/c7/c8 的机身**零覆盖**。本探针把驱动显式实例化成 `RadiusRunRange<DD, FP16, true>`
> （= 真机 µs 四格的实例化）才真正跑到。

`c2thin-d2k32-f32-bx2by2`（`n = 1024, m = 448, d = 2, k = 32, bx = 2, by = 2`，合成薄形状，不是判题 c2）：

| 包 | bn | thin_ent | thin_rej | thin_ok | runseg | golden |
|---|---|---|---|---|---|---|
| **v2268（本包）** | 1 / 20 / 40 | **1 / 20 / 40** | **1 / 20 / 40** | **0 / 0 / 0** | **1 / 20 / 40** | **OK / OK / OK** |
| v2265（对照） | 1 / 20 / 40 | 1 / 20 / 40 | 0 / 0 / 0 | 1 / 20 / 40 | 1 / 20 / **0** | OK / OK / **DIFF** |

* 本包满足 lead 指定的三条：**`thin_rej == thin_ent`（每个进薄核的形状都被入口闸拒 ⇒ `segA` 确已关掉）、
  `runseg == bn`（每核一次进 `RadiusRunSegVec`）、golden 全 OK**。
* `c1thin-d3k8-f32` / `c7thin-d3k8-f16` / `c8thin-d2k8-f16-by2` 三个形状在两版下都是 `thin_ent = 0`
  （它们本来就不走 `segA`），`thin_ok = bn`，**golden 全 OK** ⇒ 变量 ② 不碰它们。
* **附带发现（本地 shim 口径）**：对照包 `v2265` 在 `c2thin` 的 **`bn = 40`** 上 `runseg = 0` 而
  `golden = DIFF` —— 即 segA 臂在 40 块下**算错了**；同一形状本包 `runseg = 40` 且 golden OK。
  这与 lead 记的「c2 +0.45 µs」同源（v2136 的 segA 臂既慢又在这个拓扑下不可靠），也是
  「两版输出逐字节比对 12 组里唯一 1 组不同」的全部内容（**那 1 组是 control 自己错，不是本包退化**）。

### 2.4 静态红线（`build/v2268_pack/static_2268.py`，8 个截面）`RESULT: PASS`

* 4 文件 **388 893 B < 389 000**（余 107 B）；逐文件 `CRLF = 0`、无 `<0x20` 控制字符；
* `workspace[0] = 0`，host / `radius_tiling.h` / `tiling_key_radius.h` **与底盘逐字节相同**；
* `noinline` 5 = 底盘；`SyncAll` / `DevSyncAll` / `AscendC::SyncAll()` 次数全与底盘一致（**零新增同步**）；
* `PRINTF` / `printf` / `fprintf` / `stderr` / `stdio` / `getenv` / `(float)(unsigned` / `ArithProgression` **全 0**；
  `CAST_FLOOR` / `Select(` / `Muls<int32_t>` / `Duplicate<int64_t>` / `And<*>` / `Or<*>` 与底盘等量且只在注释里；
* **diff 账目**：相对底盘 9 个改动区间、**+231/−2 行**，删除恰 2 行（v2267 换掉的 `ppz` 投毒 + v2266 换掉的 `segA` 原式），
  其余每一行新增都能回指两个补丁器的声明文本（**夹带 0**）；
* `const bool segA = false;` 恰 1 处、`(void)gate322;` 恰 1 处、`segA` 原式已彻底消失；
* 所有 `static_assert(... <= N)` 的 N ≤ 192 512。

## §3 预期增益 `[UNVERIFIED]`

| 格 | 机制 | 预期 | 依据 / 反证条件 |
|---|---|---|---|
| **c2** | 变量 ②：把 c2 从 segA 臂退回 `RadiusRunSegVec` | **−0.4 ~ −0.5 µs**（lead 台账：+0.45 µs 是 segA 的增益反号）⇒ 均分 **+0.43 ~ +0.55** | 依据是同一形状的 21 次历史读数（segA 版 ≥ 7.10 vs 8 包 ≤ 6.90 µs）。反证：若 T88 的 c2 **不降反升**或落在 7.0±0.2 噪声带内 ⇒ 判为窗口漂移，不算兑现，也不回滚（v2266 另有正确性理由）。 |
| **c4** | 变量 ①：SoA 全批化 | **415 µs → 330 ~ 395 µs**；**大概率达不到 ≤ 300** | 见 `v2267` NOTES §7：按 lane 价（`0.036/lane`）批体反而多 ≈ 35 % lane（槽宽 224→256 + 两次广播 `Gather`），收益全靠「每查询 1 次 V→S 降为每 8 条 1 次」与 op 数 9→3.5；另付每格 ≈ 45 cycle 自检 + 2 次池面 `Gather` ≈ 8 cycle/查询。 |
| c3/c5/c6/c7/c8/c1 | — | **0**（编译期折死或门恒假；`v2267` 的 A/B 与 `v2265` 逐字节相同已证） | 若这些格出现读数变化 ⇒ 先怀疑窗口，再查是否 `ppz`/`UB` 落址被踩。 |

**预登记判据（不事后改口）**

| 读数 | 判定 |
|---|---|
| c2 ≤ 6.90 µs（相对同窗口基线） | 变量 ② 兑现，保留 |
| c2 落在 7.0 ± 0.2 | 窗口噪声，不判定；变量 ② 仍保留（正确性理由见 §2.3） |
| c4 ≤ 300 µs | 变量 ① 兑现（+0.25 均分），继续给 c3/c5 做 SoA |
| c4 300–360 µs | 部分兑现；下一步只攻「每格固定价」（合并 `Gather`、去掉 6 次自检读） |
| c4 > 360 µs 或持平/变慢 | 变量 ① 退役（记「lane 价压倒发射价」），本包保留变量 ② 单独重发 |
| 任何格 WA / RE | **整包退役**，先分离变量 ② 单发 |

## §4 风险

1. **体积只剩 107 B**：任何后续补丁都要先跑 `static_2268.py` 看合计行；`v2265` 底盘是唯一可回退点。
2. **SoA 快路只在 CPU shim 上验过语义**：真机的 32 B 写粒度、`GatherMask` 的 `rsvdCnt` 时机、
   `Gather` 的字节偏移契约（本仓 15 处调用点一致）都是 `[UNVERIFIED]`；坡道自检是兜底（不匹配 ⇒ 掉回旧路，不越界）。
3. **`ppz` 在 `<2,false>` 实例里被判为死区**是读出来的结论（该实例里 6 处触及全在 `DD==3` / `f16s` / 无调用点的 helper）——
   已被 5 个 fixture × `bn=40` 的逐字节 A/B 兜住。
4. 两项改动**不能单独归因**在同一发里（c2 的降幅与 c4 的降幅分别落在不同格，可逐格读）；
   若 T88 出现非预期格位变化（c3/c5/c6/c7/c8/c1），必须按 §3 的判据先分离变量再谈机制。

## §5 脚本

| 脚本 | 用途 |
|---|---|
| `build/v2268_pack/apply_2268.py` | 幂等补丁器（`--check` 只查不写），跑完自动装 `NOTES.md` |
| `build/v2268_pack/static_2268.py` | 8 截面静态红线（含 diff 账目/夹带检查） |
| `build/v2268_pack/ab_2268.py` | 底盘 `v2265` vs 本包逐字节 A/B + 快路/落回/批次插桩（`bn = 40`） |
| `build/v2268_pack/route_2268.py` | c2 路由取证（复用 `v2266_probe/route_probe.py` 插桩，`SMALL_US = true` 驱动） |
| `build/v2268_pack/mk_2268.py` | 生成上面两个取证脚本（换包名用） |
| `ops/radius/v2267-c4-soa/NOTES.md` | 变量 ① 的设计、AV 根因、3 处偏差、预登记原文 |

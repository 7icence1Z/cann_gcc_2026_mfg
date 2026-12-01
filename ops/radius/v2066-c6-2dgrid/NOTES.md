# v2066-c6-2dgrid —— 把 c6 路由进 `RadiusGlobalCSR<2,false>`（2D 格），并补上 `k % 8 != 0` 的压实写回

**一句话**：c6（`D=2 / fp32 / 单批 / ignSame=false / 4096 <= n < 8192 / k <= 31 / k%8 != 0 / m*k >= 65536`）
现在跑的是 `RadiusUbDirect` —— **没有任何空间剪枝**，每查询盲扫 512 → 2048 → n 点（≈6 100 cycle/查询，
读数 219.7 µs）。本包把这个形状表**放进 40 核协作的纯逐格 2D grid CSR**（`RadiusGlobalCSR<2,false>`），
使每查询距离计算从 `n` 降到「9 邻格 × 格内点数」；`k%8 != 0` 需要的**行槽 `rst = ceil8(k)` → 紧行 `kk` 压实**
是新写的写回段（kW 档）。**`k%8 == 0` 路径（c4 / c5）一个字节都没动。**

- 血统包：`ops/radius/v2062-csr-prefix`（`haloG` 版 2D 光环 + v2060 的 S1/S2/S4 向量化 + v2062 的 Stage-3 向量前缀和）
- 本包 sid：**未发**（本机无 NPU / 无 CANN / 无判题额度 ⇒ 本文所有时间与收益一律 `[UNVERIFIED]`）
- 体积：4 文件 **396 915 B / 399 360 B**，余量 **2 445 B**；`CRLF = 0`（LF = 5 979）

## 1. 校验和（`md5sum` 口径）

| 文件 | 本包 | 血统包 v2062 | 说明 |
|---|---|---|---|
| `op_kernel/radius.cpp` | **372 832** B `625e42f4b2376c29cc4427afa19a222c` | 374 610 B `b916b0a427512e590727ee61d3f23959` | 唯一实质改动（+105 / −138 行，25 处 hunk；净 −33 行是**注释**瘦身，见 §5） |
| `op_host/radius.cpp` | **19 091** B `44e286f74326b895d7503961bce630d6` | 18 571 B `7183ffb1ed4a26997b8cd76867fe3abb` | 只放宽 `csr_shaped`（+520 B） |
| `op_kernel/radius_tiling.h` | 1 562 B `1036a15004028cf2b3069319c56a7618` | 同 | **逐字节相同** |
| `op_kernel/tiling_key_radius.h` | 3 430 B `afada4ae46bf3485043760dd0bd40bde` | 同 | **逐字节相同**（模板轴 `DT_X / SMALL_US / USE_CSR` 不变） |

## 2. 唯一变量：让 c6 的形状进 CSR

三处改动**不可拆**，理由逐条写在下面（AGENTS §远端规则 5 要求复合改动必须论证）：

### (a) host 侧放宽 `csr_shaped` —— `op_host/radius.cpp` L94–105

父包这一行的语义是 `k >= 32 && k <= 2048 && (k & 7) == 0`（`(k>=32)&&(k<=2048)&&((k&7)==0)` 被压成一句），
所以 **c6 的 `k%8 != 0` 在 host 侧就被挡下**，`USE_CSR = 0` ⇒ kernel 连试都不会试。
本包在原有条件后**追加一个析取支**（原支逐字保留）：

```cpp
const bool csr_shaped = (SMALL_US == 0u) && (bx <= 1u) && (by <= 1u) &&
                        ((d == 2) || (d == 3)) && (num_cores_aiv == 40) &&
                        (n >= 4096) && (n <= 16777216) &&
                        (m >= 1024) && (m <= 131072) &&
                        (((k >= 32) && (k <= 2048) && ((k & 7) == 0)) ||          // ← 父包原样
                         ((dtype_x == ge::DT_FLOAT) && (d == 2) && (n <= 8192) &&  // ← 本包新增
                          (k >= 9) && (k <= 31))) &&
                        (r > 0.0f) && (r * r <= 3.402823466e38f);
```

新支只覆盖 **D=2 / fp32 / `n <= 8192` / `9 <= k <= 31`**；c3 是 fp16 D=2 ⇒ 被 dtype 挡下，c4/c5 是 D=3 ⇒ 走原支，
c1/c2/c7/c8 是 `SMALL_US == 1` ⇒ 第一项就挡下。**新增覆盖面 = c6 那一档。**

### (b) kernel 侧新写 `kW` 档（`k%8 != 0`）—— `op_kernel/radius.cpp`

`RadiusGlobalCSR` 原来假设 `kk = k`：整行写回是一次 `Duplicate(int32,-1,kk8) → Cast(int64) → DataCopyPad(kk*8 B)`，
其中 `kk8 = k` 天然满足 32 B / 64 B 落盘粒度（c4 是 `k=64`、c5 是 `k=64`）。`k%8 != 0` 破坏三条假设：

1. **`kk*8` 不是 32 B 的倍数**（`k=31` ⇒ 248 B）⇒ `DataCopyPad` 的**基址**（`(q)*kk*8`）不再 32 B 对齐 ⇒ 真机 507035；
2. `Duplicate` 按 `calCount` 铺 `-1` 但向量写**按 32 B 落盘**⇒ 行尾会踩下一行；
3. `Cast` 也是整 `kk8` lane，`kk8 = k` 时同样越写。

所以 kW 档的行缓冲按 **`rst = ceil8(k)`** 走（`rst ∈ {16,24,32}`，`rst*4 ∈ {64,96,128} B` ⇒ 32 B 整数倍），
写盘前再用**周期掩码 `GatherMask` 压实**成紧行 `kk`。逐处（行号为本包现编号）：

| 位置 | 内容 |
|---|---|
| L4474–4478 | kW 门：`kW = (k & 7) != 0` ⇒ 只放 `DD==2 && !FP16 && 9<=k<=31 && 4096<=n<=8192`，否则 `return false` |
| L4489–4494 | `rst = kW ? ((kk+7)&~7) : kk`、`kk8 = rst`、`qa = 4/gcd(kk,4)`（`kk` 奇 ⇒ 4、`kk%4==2` ⇒ 2、`kk%4==0` ⇒ 1）、`q0/q1` 按 `qa` 下取整（末核收到 `m`） |
| L4518–4527 | `stB = align32(4*rst*m)`（`o0` 尾部 staging），并入 `oTot`；放不下先摘光环、再不行 `return false` |
| L4542–4543 | `stOff = o; if (kW) o += stB;` ⇒ staging 落在**所有 scratch 之后、`o0` 的死尾巴** |
| L4573–4577 | `gST`（int32 GM 视图）+ `padI`（`DataCopyPadExtParams<int32_t>`） |
| L5267 / L5307 / L5354 / L5392 | 阶段 5 四条写回支：kW 走 `DataCopyPad(gST[qi*rst], row32, rst*4 B)`，`k%8==0` 仍走原 `Cast`+`o1` |
| L5419–5455 | **6a**：`rowB = min(pcap/2/rst, 64)` 再按 `qa` 下取整；`nwp = (rst==24) ? 3 : 1` 造周期掩码 `pat[]`；逐批「staging→UB → `GatherMask` 压实 → `Cast(int64)` → 一次 `DataCopyPad` 落 `o1`」；末尾 **`sync#6`** |
| L5481–5492 | **6b**：`o0` 行同样走 `GatherMask` + `Cast`（`k%8==0` 仍走原 `Cast(row32→row64)` 一支） |

**为什么三处不可拆**：① 只有 host 放行、kernel 没有 kW 写回 ⇒ `kk8` 仍是 `k`，行尾 32 B 越写 ⇒ 输出错；
② 只有 kernel、host 不放行 ⇒ `USE_CSR = 0`，kW 段永不执行（死码）；
③ 没有 (c) 的回退臂 ⇒ CSR 一旦 `return false`，`Process()` 会掉进 `(kk & 7) == 0` 判假之后的**慢路**，
那里对 D=2/fp32 不再有 `RadiusUbDirect`（父包 `USE_CSR==1` 的 UbDirect 实例被 `!USE_CSR` 关掉了）
⇒ 退化成标量 `RadiusScanQuery`。**v2065-t9-combo 的真机读数 219.7 → 688.9 µs 就是这个坑**（+469 µs）。

### (c) 兜底臂保留 + `Process()` 里先试一次 —— `op_kernel/radius.cpp` L3813–3827、L5623–5633

```cpp
// L3827（原来只有 !USE_CSR）
if constexpr (!SMALL_US && (!USE_CSR || (!FP16 && DD == 2))) {   // ← USE_CSR==1 时只保留 D=2/fp32 实例
```

```cpp
// L5623：Process() 里在「快路/慢路」分叉之前先试一次 CSR
if (off == 0 && (kk & 7) != 0) {
    if constexpr (!SMALL_US && USE_CSR) {
        if (td_.d == 2u && td_.isFp16 == 0u) {
            if (RadiusGlobalCSR<2, false>(args_, DevSyncAll{})) { return; }
        }
    }
}
if (off == 0 && (kk & 7) == 0) { …父包原样… } else { …父包原样慢路（含写守卫）… }
```

**为什么加在分叉之前、而不是改那个 `if`**：父包 `(kk & 7) == 0` 的快路要求行首 64 B 对齐（`off == 0`），
c6 永远进不去；把 kW 塞进那条 `if` 会改动 c4/c5 的**每一行**执行路径。现在是**并列前置块**，
`(kk & 7) == 0` 的两个分支连同缩进一字未改 ⇒ c4/c5 的代码路径与父包逐字节相同（本包门禁里 18 个父包用例
A/B 逐字节相同，见 §5）。
`USE_CSR == 1` 的 `RadiusUbDirect` 只对 **D=2/fp32** 重新编译（就是 c6 这一支；c3 是 fp16 ⇒ 不实例化），
所以 c3/c4/c5 的内联预算不受影响。

## 3. 为什么不是已闭方向

- AGENTS §0.5 三条「空间侧已闭」是**三种具体实现**：块级 AABB 预筛（跳过率恒 0）、一维 F2 桶（`v511-f2cast`）、
  **标量** qgrid 内层（`v576-qgrid-csr` 本机慢 4.9×）。本条是**每核协作建表 + 逐格 2D 邻域**的**向量**内层，
  三条都不是它；§0.2 明确写「空间索引**整族**没闭」。
- 本仓已有 `RadiusGlobalCSR` 在 **c4（D=3, n≈20 480, k=64）** 上真机跑通并赢（v648 一轮里 c4 `13.81×`），
  所以「40 核协作建表」这条路本身不是猜测；**未测过的是 `k%8 != 0` 的写回**与**小 n（≈4 096）下的建表摊销**。
- 219.7 µs 的读数不是慢在写回，而是慢在**每查询盲扫**：`RadiusUbDirect` 对 c6 走 512 → 2048 → n 三段盲扫，
  ≈6 100 cycle/查询。空间剪枝把它变成「9 格 × 格内点数」。

## 4. 预登记（发炮前写下，判题回来照这个判）

### 4.1 预期 `[UNVERIFIED]`

| 量 | 值 | 依据 |
|---|---|---|
| c6 现状 | **219.7 µs**（v2065-t9-combo 判题读数，`[REAL PLATFORM]`，来自 `v2065` 的 Sort32 回归） | 已知 |
| c6 参考 `tbest` | 35.7 µs | AGENTS §0.2 那一轮 |
| **本包预期** | **55–85 µs**（目标 `< 80 µs`） | 每查询距离计算 `n(≈4 096) → 9 邻格×格内≈16 点 ≈ 144`（≈28×），减去建表 3 趟 `O(n + m)` 与写回压实 |
| 反证条件 ① | c6 **≥ 180 µs**（只消掉 <20%） | 说明 `m` 落在 staging 预算闸外或网格退化（`pfx=0`）⇒ 方向仍在，但要改 staging 布局/`G`，不是写回 |
| 反证条件 ② | c6 **> 250 µs** | 建表成本超预期（`m` 很大时 4 张查询表 + `m*k` staging 都是 `O(m)` 写） |
| 反证条件 ③ | c6 **WA / RE** | 32 B 基址或掩码位序假设错 ⇒ 先把 `V352_LSB` 翻 0 再发一发（L853，单变量），仍错则撤 |
| 反证条件 ④ | c4 / c5 任一格退化 >2% | 只能来自 L3813 的 UbDirect 实例取舍或代码体积，需回滚 (c) |

### 4.2 engage 窗口（`build/v2066_c6csr_gate/_window.py` 按内核 `oTot` 公式反解，已复算）

门 = `oTot + 32 <= m*k*8`（`oTot` 先试光环、失败摘光环）。**实际生效的是摘光环那一支**：

| n | k=9,10 | k=11 | k=13 | k=16 | k=17 | k=20 | k=24 | k=25 | k=28 | k=31 |
|---|---|---|---|---|---|---|---|---|---|---|
| 4 096 | **永不触发** | 47 272 | 15 760 | 7 880 | 15 760 | 7 880 | 4 728 | 6 760 | 4 728 | **3 640** |
| 8 192 | **永不触发** | 53 416 | 17 808 | 8 904 | 17 808 | 8 904 | 5 344 | 7 632 | 5 344 | **4 112** |

（`m >= 表中值`。`k ∈ {9,10}` 恒不可能：`rst = 16` ⇒ staging 单独就 `4*16*m = 64m` B，加上 `4` 张查询表 `16m` B
已经吃满 `8*k*m <= 80m` B 的 `o0`。）⇒ 判题 c6 若 `k >= 11 且 m >= 约 4 千`（k=31）就进 CSR；
若 `k ∈ {9,10}` 则本包对它**完全无效**（同样 fail-closed，不会变慢）。**这是本包最大的不确定性来源**
（AGENTS §0.3：c6 的 `m` / `k` 仍未实测）。

## 5. 本地验证（**只证语义，不证性能**）

```
python -B build\_prefire_check.py ops/radius/v2066-c6-2dgrid   → [WARN] 0 err / 0 warn → RESULT: PASS
python -X utf8 -B build\v2066_c6csr_gate\gate_v2066.py        → GATE PASSED ON v2066-c6-2dgrid!
```

40 线程真同步 A/B 门禁（`build/v2066_c6csr_gate/gate_v2066.py`，fork 自 `build/v2062_gate/gate_v2062.py`）
**30 用例全过**，判题拓扑 `bn=40`（每核一个线程 + 真 `SyncAll` 计数门），逐用例 `A==B` 逐字节：

- **父包 18 个用例全部保留并通过** ⇒ `k%8 == 0` 路径（c4 光环族 8 例 / c5 两例 / cid fail-open 两例 /
  退化门三例）与 v2062 **逐字节相同**；
- **新增 11 个 `kW-*` 用例**：8 例真进 CSR（向量前缀和探针 `pfx = 80` = 40 核 × 2 次 `RadiusCsrPrefixVec`），
  `ok = 40/40`、`Σnq = m`、`unwritten0 = unwritten1 = 0`、`viol = 0`；
  覆盖 `rst = 16 / 24 / 32` 三档（`k = 15 / 17 / 25,31`）× `r = 0.10 / 0.126` 两密度
  × `n = 4 096 / 8 192` × `ign/same/hot` 三条旁路 × 「光环被预算挤掉」（`kW-k15-hf`，实测 Sort32 排池路真跑 473 次）；
- **4 例 fail-closed**（`ok = 0/40`、`pfx = 0`、`A==B` 仍逐字节相同 ⇒ 回退链正确）：
  `kW-k7-nofit`（kW 门 `k<9`）、`kW-k9-nofit`（预算恒不可行）、`kW-k25-nofit`（staging 放不进 `o0`）、
  `kW-k31-dense-r2`（`r = 2.0` ⇒ `r >= 点云跨度/G` ⇒ 每维只剩 1~2 格 ⇒ `bad` ⇒ 40 核一致退出）。

**密度三档的口径**（AGENTS §0.2 要求）：`r = 0.1 / 0.126` 两档真进 CSR；`r = 2.0` 稠密档**结构上必然退出**
（那种形状网格剪不掉枝，本来也没有收益）—— 但它**照样跑过 A/B 逐字节**，所以「稠密档不退化」是有证据的。

已知门禁盲点（继承自父包，不是本包引入）：

1. `python -B build\_suite_vec.py v2066-c6-2dgrid`：**A 列编译 OK**（`v2066-c6-2dgrid_A.exe`，标量 golden 列），
   **B 列编不过** —— 29 条 `error:`，全是 `'MrgSortSrcList' / 'MrgSort' / 'Sort32' was not declared` +
   `Cast(u.dd, sramp, …)` 重载缺失（诊断函数 `RadiusSortSelfTest` 用的 shim 缺口）。
   **在血统包 `v2062-csr-prefix` 上跑同一脚本得到同样 29 条**（`_suite_parent.log` vs `_suite_run2.log`）
   ⇒ 既有 stub 缺口，与 v2066 无关；**因此语义证据只认 40 线程门禁**（它的 `_out/_tu_B.cpp` 用另一套更完整的 stub，
   本包 kernel 在里面**编译通过并跑过 30 个用例**）。
2. hostsim 不实现「32 B 写粒度」「AICore 禁 `unsigned↔浮点` 强转」两条真机规则（AGENTS §4 第 1/7 条）。
   本包对此的防御是：`(float)` 只作用在 `int32_t`（`(float)(int32_t)cnt` 写法沿用父包）；行落点全部 32 B 对齐，
   证明见 §6.2。
3. `Process()` 本地**不编译**（父包的显式实例化锚只覆盖 `RadiusGlobalCSR` 本体）⇒ L5623 那段前置块只有
   「与父包 L5634 逐字同构」这一条保证，`prefire` 与门禁都不覆盖它。**这是本包发炮前最大的未覆盖点**，
   但它 4 行全是父包已有语句的复制（同 `if constexpr` 守卫、同 `RadiusGlobalCSR<2,false>` 调用形式、同 `DevSyncAll{}`）。

UB 预算：`RadiusCsrUB<2>::ubEnd = 188 928 B`（L4066–4072 的 6 条 `static_assert` 锁死，**kW 一列没加**：
只用 `msk`(512 B) / `row32`(2 048 int32) / `spA`(2 048 float) / `row64`(= `hits` 的 int64 视图)，
四段两两不重叠；`u.dd` 在 6a 里**不被破坏**，因为 `row64` 落在 `hits` 而不是 `dd`）。

体积：4 文件 **396 915 B ≤ 399 360 B**（余量 2 445 B）。本包 kernel 比父包**小** 1 778 B ——
因为新增 ~105 行净代码的同时删了 ~138 行**注释**（`build/v2066_c6csr_gate/_strip_cmt.py`，只删 `//` 注释块，
字节级 `Assert` 过：删掉的块都以 `//` 开头且 ≥300 B）。`handoff/gpt/tools/check_scope.py --strict` 结论见 §7。

## 6. 风险与兜底（每条都是真机才会兑现的假设）

### 6.1 `sync#6` 在 `if (kW)` 里 —— 违反「`SyncAll` 只放最外层」吗？

形式上在内层，**语义上不发散**：`kW` 只由 tiling 标量（`a.k`）推出，40 核读到的是同一个值，
所以 40 个核在**同一个同步点**上以**同一顺序**到达它 —— 与父包 `if (bad) { return false; }`（bbox 退化时 40 核
一致退出）是同一类「一致性条件分支」。真机风险仍记在这里：若 c6 出现 `returncode=-9` / `cpu_timeout`，
第一嫌疑就是它，处置办法是把 6a/6b 合并成「先写 o1、落盘后再写 o0」并把 `sync#6` 提成无条件（代价：
`k%8 == 0` 档多一道 `SyncAll` ≈1.04 cycle，可接受，但会动 c4/c5 的路径 ⇒ 需要单变量再发一发）。

### 6.2 32 B 基址证明（真机唯一会炸的算术）

- staging 表基址 `stOff`：前面每一段都是 `align32`（`histB = 163 840`、`pSE/qStep/htB` 都 `& ~31`）⇒ `stOff % 32 == 0`；
- staging 行基址 `qi*rst*4`：`rst ∈ {16,24,32}` ⇒ `rst*4 ∈ {64,96,128}`，三者都是 32 的倍数 ⇒ 对齐；
- `o1` 落盘基址 `(q0+tb)*kk*8`：`q0,tb` 都是 `qa` 的整数倍，而
  `qa*kk*8 = 32*kk`（`kk` 奇）/ `16*kk`（`kk ≡ 2 mod 4`，`kk` 偶数 ⇒ 32 倍）/ `8*kk`（`kk % 4 == 0` ⇒ `kk*8` 是 32 倍）
  ⇒ **三种情形都 32 B 对齐**（`DataCopyPad` 只要求**基址** 32 B、长度任意，这正是 `qa` 存在的理由）；
- 末核 `q1 = m`（不按 `qa` 下取整但 `q1r = m` 恒成立），`tb` 仍按 `qa` 步进 ⇒ 落点对齐不破。

### 6.3 掩码位序（`V352_LSB`）

压实用的周期掩码是「每 `rst` 个 lane 留前 `kk` 个」，`rst = 24` 时周期 `lcm(24,32) = 96 bit = 3 字` ⇒
`nwp = 3`，`pat[t % 3]`；`rst ∈ {16,32}` 时周期 32 bit ⇒ `nwp = 1`。
bit 序由**单变量开关** `V352_LSB`（L853，默认 1 = LSB-first；`v653-bitscan` 的判题读数已证 `CompareScalar` 是 LSB-first）
控制。若真机 `GatherMask` 的 mask 字是 MSB-first，把这一个 `#define` 翻 0 即可（不改任何其它行）。

### 6.4 staging 生命周期（为什么不像上一版那样「racy」）

上一版把 staging 放在 `o1`/`o0` 的**活区**里，靠「反正没人读」放行 ⇒ 被 A 核写 B 核读打穿。
本版：**阶段 5 只写** staging（各写自己 `qi` 的行）→ **`sync#6`** → 6a **只读** staging（各读自己 `q0..q1` 的行）
→ 6b 才写 `o0`（此时才允许覆写 staging 区，因为 6a 的读已在 `sync#6` 之前完成、6b 在之后）。
staging 区确实与 `o0` 的输出槽重叠（它是 `o0` 的死尾巴），但**重叠被 `sync#6` 严格夹在中间**。

### 6.5 明确不解决的东西

c4 / c5（`k%8 == 0`）一格未动；`k ∈ {9,10}` 恒不触发；稠密 `r = 2.0` 必然退出；
c1 / c2 / c3 / c7 / c8 的路径与父包逐字节相同（`SMALL_US == 1` 或 fp16 或 `k >= 32`）。

## 7. 复现命令

```
python -B build\_prefire_check.py ops/radius/v2066-c6-2dgrid          # 体积 / CRLF / 新增行
python -X utf8 -B build\v2066_c6csr_gate\gate_v2066.py               # 30 用例 40 线程 A/B（约 6 min）
python -X utf8 -B build\v2066_c6csr_gate\gate_v2066.py kW            # 只跑 kW-* 子集（名字前缀过滤）
python -B build\v2066_c6csr_gate\_budget.py                          # 复算 staging 预算
python -B build\v2066_c6csr_gate\_window.py                          # 复算 engage 窗口
```

## 8. 台账

| 项 | 值 |
|---|---|
| 本包 sid | **未发** |
| 母包 | `v2062-csr-prefix`（`b916b0a4…`） |
| 预期 c6 | 55–85 µs（`[UNVERIFIED]`，目标 < 80 µs；现状 219.7 µs） |
| 若兑现 | 均分增益按 `score = 100/(1+ln(t/tbest)/ln1.5)` 两端各算一遍再相减（**不许用斜率外推**） |

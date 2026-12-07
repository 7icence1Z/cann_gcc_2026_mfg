# ARM_MAP_1204 —— 八格真身路由（判题形状代入）

> **写这一页的唯一理由**：2026-12-04 一夜之间，「把任务派进错的函数」发生了三次
> （c2 被派进 `RadiusSmallDirect`、c4 被派进 `RadiusGridScan`、c6 被派进 `RadiusGlobalCSR`）。
> 每次都要靠读源码才发现。**派工前先查这张表。**
>
> 血统：`ops/radius/v2335-us4-fma`（`op_kernel/radius.cpp` 340 492 B，
> md5 `6c4387b2b496c7750af718932ce9b9d9`）。行号一律 Python `split('\n')` 口径。

---

## 0. ⚠️ 真正的第一道门：**tiling key**（不是 kernel 内的 if）

**这一节晚于下面全部章节，也压过它们。** 代码里那些 `if (a.n < 4096) return false;` 是**镜像**，
真正决定「哪个函数被编译出来」的是 `op_host/radius.cpp` L102–112 的 `csr_shaped` → 选 tiling key：

| host 量 | 判据 | 后果 |
|---|---|---|
| `wide_axis`（L64） | `(n >= 8192) \|\| (m*k >= 65536)` | ⇒ `SMALL_US = 0`；否则 `SMALL_US = 1` |
| `csr_shaped`（L104–112，**完整合取式，见下**） | 12 条全真才为真 | ⇒ **key(c) `USE_CSR=1`**；否则 **key(b) `USE_CSR=0`** |

**`csr_shaped` 的完整合取式（host L104–112 逐字，不是摘要）—— `m` 那一条是 c3/c6 的裁决位：**

```cpp
const bool kW_h = ((k & 7) != 0);
const bool f16d2 = (dtype_x == ge::DT_FLOAT16) && (d == 2);
csr_shaped = (SMALL_US == 0u) && (bx <= 1u) && (by <= 1u) &&
             ((d == 2) || (d == 3)) && (num_cores_aiv == 40) &&
             (n >= 4096) && (n <= 16777216) &&
             (m >= (kW_h ? 1024 : 512)) && (m <= 131072) &&          // ★★★ 这一条才是 c3/c6 的裁决位
             ((((f16d2 && (k >= 16)) || (k >= 32)) && (k <= 2048) && ((k & 7) == 0)) ||
              ((dtype_x == ge::DT_FLOAT) && (d == 2) && (n <= 8192) && (k >= 9) && (k <= 31))) &&
             (r > 0.0f) && (r * r <= 3.402823466e38f);
```

> **★ 2026-12-04 18:4x 修正（`uslean32`，本页 §0 原写法错了）**：原文只把 `n ≥ 4096 ∧ k≥32 ∧ (k&7)==0` 当判据，**漏掉了 `m ≥ (kW_h ? 1024 : 512)`**。
> 判题 `k = 32` ⇒ `kW_h = false` ⇒ 下界是 **512**：
> - **c3 `m = 346 < 512` ⇒ `csr_shaped = false` ⇒ `USE_CSR = 0` ⇒ key(b)**（不是 key(c)）；
> - **c6 `m = 15 232 ≥ 512`，但 `n = 1 960 < 4096` ⇒ 同样是 key(b)**（这一条原页写对了）；
> - c4 `m = 7 585` / c5 `m = 1 515` 都 ≥ 512 且 `n ≥ 4096` ⇒ key(c)（原页写对了）。
> ⇒ **「抬 `n` 就能进 CSR」是错的；对 c3 而言 `m` 才是那道门。** 在此之前给 `c4ops` 派的两发都建在"c3 进 key(c)"的错误前提上。
> ⇒ 直接后果（本机已验，见 §0.5 与 `ops/radius/v2466-pcap-c3/NOTES.md`）：**key(b) 下 `RadiusTile4Scan` 一直在被尝试**，
> 它不是"只在 USE_CSR=1 才可达"的死码。

> ~~**注（c3 待定）**~~ **🔴 2026-12-04 18:4x 作废，替换为**：
> c3 `m = 346 < 512` ⇒ host `csr_shaped = F` ⇒ kernel 编进 **key(b) `USE_CSR = 0`** ⇒ `RadiusGlobalCSR` 整块不实例化（`Process()` L5772 `if constexpr`），
> 从 `RadiusRunRange` 入口走：`armWorth < 0` ⇒ 不走 cells；**L3506 因 `!USE_CSR` 为真 ⇒ 先试 `RadiusUbDirect`（本机实测对 c3 返回 false ×40/40 ⇒ 让位）**；
> 然后 **L3523 `if constexpr (!USE_CSR)` 为真 ⇒ 尝试 `RadiusTile4Scan<2,true>`**。本机把 x/y 拷进 64 B 对齐副本后它是 **ret=1 ×40/40，19 道闸全过**
> （`tailCap=51 392 / SEQB=2 304 / PST=288 / MST=64 / ubEnd=108 352 / qchunk=32 / wEnd=182 336 ≤ 192 512`）。
> ⇒ **c3 的判题真身是 `RadiusTile4Scan<2,true>`**，不是 `RadiusGridScan`。
> **🟢 2026-12-04 19:0x 升级：从「条件真身」改成「判题实测真身」。** 原先挂着的两个前提（`m(c3)=346`、`k(c3)=32`）**不再需要**，
> 因为判别器已经用**判题读数**闭环：`v2467-nb4k-c3`（sid `6b129ab585ad43bbe00ddf6e`，18:49:25）把 `RadiusGridScan` 的局部常量
> `NB` 2048→4096（7 处 `WLOT` 同步，代码确实换过臂），判题 c3 = **64.652 µs** vs 基线 **63.763** = **+1.39 %**，
> 而同发未动的 c4/c5/c6 = +0.23 %/+0.75 %/+1.02 %、全表窗口漂移均值 ≈**+1.3 %** ⇒ c3 的"变化"落在窗口里。
> **`NB` 只作用于 `RadiusGridScan` ⇒ 它对 c3 完全无影响 ⇒ c3 不在这条腿上。** 唯一剩下的容器就是 `RadiusTile4Scan`。
> 加上本机对齐后 `t4probe` 的 `ret=1 ×40/40` + 19 闸全过 ⇒ **c3 真身 = `RadiusTile4Scan<2,true>`，实测，不再是推断。**

`tiling_key_radius.h` 三个 key 的注释逐字：**(b) =「ms 但进不了 CSR（c3/c6 这一族）」、(c) =「ms 且能进 CSR（c4/c5 这一族）」**。
`Process()` L5772 `if constexpr (!SMALL_US && USE_CSR)` ⇒ **key(b) 里 `RadiusGlobalCSR` 整块不实例化**。

**⇒ 判题八格按 key 分三组（`k = 32` 判题值）：**
- **key(a) `SMALL_US=1`**：c1 / c2 / c7 / c8
- **key(b) `USE_CSR=0`**：**c3**（`n≥4096` 但 `m=346` 被 kernel L4221 拒 … 实际 c3 的 `csr_shaped` 为 T，见下注）、**c6**（`n=1960<4096`）
- **key(c) `USE_CSR=1`**：c4 / c5

> **注（c3 待定）**：**🔴 已被本页 §0 的 18:4x 修正取代**。一句话：`m = 346 < 512` ⇒ `csr_shaped = F` ⇒ key(b) ⇒ `USE_CSR = 0` ⇒
> `Tile4Scan` 会被尝试且（本机对齐后）接管 ⇒ **c3 真身 = `RadiusTile4Scan<2,true>`**，不是 `RadiusGridScan`。

---

## 1. 派发顺序（`KernelRadius::Process()`）

```
L5772  if constexpr (!SMALL_US && USE_CSR) {
L5774      if (off == 0) {
L5776        !fp16: d==2 → RadiusGlobalCSR<2,false>   L5777
L5778               d==3 ∧ (kk&7)==0 → RadiusGlobalCSR<3,false>   L5779
L5781        fp16 : (kk&7)==0 ∧ d==2 → RadiusGlobalCSR<2,true>    L5784
L5786               (kk&7)==0 ∧ d==3 → RadiusGlobalCSR<3,true>    L5786
          }}}
L5792  if (off == 0 && (kk & 7) == 0) { ... RadiusRunRange ... }
```

**⇒ `RadiusGlobalCSR` 是「先试」的，进不去才落 `RadiusRunRange`。**
`RadiusGlobalCSR` 的准入链（L4199–L4236，`kAny = false` 硬写死在 L4212）：

| 行 | 条件 | 说明 |
|---|---|---|
| L4199 | `a.seg \|\| a.bn != 40` ⇒ false | 必须 40 核、单批 |
| L4221 | `a.m < (kW ? 1024 : 512)` ⇒ false | **c3 就死在这里（m = 346 < 512）** |
| L4225 | `a.n < 4096` ⇒ false | **c6 就死在这里（n = 1 960 < 4096）** |
| L4226 | `a.m > 131072` ⇒ false | |
| L4227–4231 | `kW ? (D2 ∧ !f16 ∧ 9≤k≤31 ∧ 4096≤n≤8192)` : `(k < (f16?16:32) ∨ k > 2048)` ⇒ false | |
| L4233 | `DD == 3 ∧ k > 1024` ⇒ false | |
| L4234 | `!(r > 0) \|\| !(r2 ≤ 3.4e38)` ⇒ false | |
| L4235/4236 | `o0`/`o1` 不 64 B 对齐 ⇒ false | |

`RadiusRunRange`（L3493）内部顺序：

```
L3496  if constexpr (SMALL_US)  → RadiusSmallDirect            ← µs 四格
L3500-3503  (!SMALL_US) && armWorth && bx==1 && by==1 → RadiusQueryCells
L3506-3507  (!SMALL_US) && (!USE_CSR || (!FP16 && DD==2)) → RadiusUbDirect
L3509-3510  seg && bx>1 && by>0 && n≥256 → RadiusRunSegVec
L3512/3521  !FP16 / FP16 分支：
              (!seg || bx==1) && n≥256 → [Tile4Scan] → RadiusGridScan<,FP16> → RadiusVecGateScan[/Half]
```

`armWorth`（L3500–3501，精确）：
```
armWorth = n * (0.156 - 6.0/128) - 1400 - n * 128 / m  > 0
         = n * 0.109125            - 1400 - 128n/m
```

---

## 2. 判题形状代入（`k = 32`，题面 L278）

`k = 32 ⇒ L4219 kW = ((32 & 7) != 0) = false`；`L4220 kAln = ((32 & 3) != 0) = false`。
派生量：`rst = kk = 32`（L4238）、`stB = 0` 无垫存区（L4266）、`qa = 1`（L4240）、`sN = 1`（L4318）。

| 格 | 形状（`build/SHAPE_TABLE_1204.md`） | 准入判定 | **真身** |
|---|---|---|---|
| **c1** | n 476, m 75, D3, f32, k32 | `wide_axis` 假 ⇒ `SMALL_US = 1` | **`RadiusSmallDirect<3,false>`** |
| **c2** | n 349, m 42, D2, f32, k8 | 同上 | **`RadiusSmallDirect<2,false>`**（`segA=false` L2327 ⇒ 不走 SegVec） |
| **c7** | n 424, m 77, D3, f16, k32 | 同上 | **`RadiusSmallDirect<3,true>`** |
| **c8** | n <100, m 43, D2, f16, k8 | 同上 | **`RadiusSmallDirect<2,true>`** |
| **c3** | n 16 540, m 346, D2, f16, k32 | `wide_axis` 真 ⇒ `SMALL_US=0`、`m*k=11 072 < 65 536` 但 `n ≥ 8 192` 故仍为真；**host `csr_shaped = F`（`m = 346 < 512`）⇒ key(b)**；`armWorth = −5 715 < 0` ⇒ cells 拒；L3506 `!USE_CSR` 真 ⇒ 先试 `RadiusUbDirect`（本机 false ×40/40，让位） | **`RadiusTile4Scan<2,true>`**（本机对齐后 ret=1 ×40/40，19 闸全过）—— **判题已实测确认**：`v2467` 改 `GridScan` 的 `NB` 对 c3 中性（+1.39 % ≈ 窗口漂移 +1.3 %）⇒ c3 不在 `GridScan` 上。若 `m(c3) ≥ 512`（真值时）则退回 `RadiusGridScan<2,true>` → `RadiusVecGateScanHalf`，**但这条已被读数排除** |
| **c4** | n 15 350, m 7 585, D2, f32, k32 | L4221 m≥512 ✓ · L4225 n≥4096 ✓ · L4229 `k<32`? 否 · L4233 DD≠3 · `kk&7==0` ✓ | **`RadiusGlobalCSR<2,false>`** |
| **c5** | n 59 050, m 1 515, D3, f16, k32 | L4221 m≥512 ✓ · n ✓ · L4229 f16 档 `k<16`? 否 · L4233 DD3 ∧ k>1024? 否 | **`RadiusGlobalCSR<3,true>`** |
| **c6** | n 1 960, m 15 232, D2, f32, k32 | `L4225 n≥4096` ✗ ⇒ CSR 拒；`armWorth = −1 203 < 0` ⇒ cells 拒；L3506 `!USE_CSR \|\| (!FP16 ∧ DD==2)` **真** ⇒ 先试 UbDirect（决定 87：c6 上 false） | **`RadiusUbDirect<2,false>` → `RadiusGridScan<2,false>`** → `RadiusVecGateScan` |

**⇒ 一句话：`c1/c2/c7/c8 → RadiusSmallDirect`，`c3/c6 → RadiusGridScan`，`c4/c5 → RadiusGlobalCSR`。**

---

## 3. 这张图推翻了哪些「想当然」

1. **c4 不在 `RadiusGridScan` 里。** `qchunk = 2048/kk`（L1292，封顶 32 ⇒ k=32 时恰 32）、
   `NBB = 4096`（L2374）、`Tb = min(4, NBB/as)`（L2584）、`L2334 n>2048` 闸、`as`/`uEnd` ——
   **全部属于 `RadiusGridScan` 或 `RadiusSmallDirect`，与 c4/c5 无关。**
2. **c6 不在 `RadiusGlobalCSR` 里。** 那 45 处 `kW` 站点、`gST` 96 B 落盘（L5363）、
   `stB` 垫存区、`L5351/L5478` 的 `!kW` 分支 —— **c6 一格都不执行。**
   全仓 c6 站点数（`v2402`/`v2412`/`v2414`）是在**既不执行 `kW=true`、也不执行 `kW=false`** 的臂上测的。
3. **c3 不在 `RadiusSmallDirect` 里**（`SMALL_US = 0`，`m*k = 346×32 = 11 072 < 65 536` 但 `n = 16 540 ≥ 8 192` ⇒ `wide_axis` 真）。
4. **`SMALL_US` 本机恒假是驱动所致**：本地 34 例驱动器全调 `RadiusRunRange<DD,FP16>(a)`（三参，`SMALL_US` 取默认 `false`）
   ⇒ `if constexpr (SMALL_US)` 被编译期删除 ⇒ **34 例套件对 `RadiusSmallDirect` 零覆盖**
   （`uslean8`：`351/351` 例 `sl=0`；`uslean32`：`352 runs, 薄路:call = 0`）。
   **判题机上 `c1/c2/c7/c8` 的 `wide_axis` 为假 ⇒ `SMALL_US = 1` ⇒ 四格真走薄路。**
   ⇒ **本机唯一能验薄路的仪器 = `build/uslean2/harness.py`（`--bn=20`）或 `harness_uslean32.py`（`bn∈[1,8,20,40]`）。**

---

## 4. 派工口径（照这张表分活）

| agent 任务 | 该动的函数 | 不该碰的 |
|---|---|---|
| c4 / c5 早退、掩码解耦、落盘 | `RadiusGlobalCSR`（L4198–L5665） | `RadiusGridScan`、`RadiusSmallDirect`、`qchunk`、`NBB`、`Tb` |
| c3 | `RadiusGridScan<2,true>`（L953–L1500）+ `RadiusVecGateScanHalf`（L587+） | `RadiusGlobalCSR`、`RadiusSmallDirect` |
| c6 | `RadiusUbDirect`（L3507 目标）+ `RadiusGridScan<2,false>` + `RadiusVecGateScan`（L452–583） | `RadiusGlobalCSR`（含 `gST`） |
| µs 四格 | `RadiusSmallDirect`（L2301–L2921） | 其余全部 |

**⚠️ `RadiusVecGateScan`（L452–583）与 `RadiusVecGateScanHalf`（L587+）里同一套 `kB`/块宽常量，
`RadiusGridScan` 与 `RadiusVecGateScan` 不是同一个函数 —— 改一处要确认另一处是否同行。**

---

## 0.5 本机盲点：x/y 对齐闸（2026-12-04 18:5x 补，`uslean32` 实测）

> **为什么单列一节**：这一条会让「所有走 `RadiusTile4Scan` 的包在本机恒测到 `RadiusGridScan`」，
> 而症状恰好是「与基线逐位相同」—— `AGENTS §8` 第 5 条点名的那个最危险的读数。

### 闸在哪
`RadiusTile4Scan`（父包 `ops/radius/v2335-us4-fma`，`op_kernel/radius.cpp` L1264 起）**进门 19 道闸**，其中四道是裸指针/偏移对齐：

```cpp
L1286: if (((sbase * 8) & 31) != 0 || ((nslot * 8) & 31) != 0) { return false; }   // sbase = qs0*kk、nslot = nq*kk
L1287: if ((reinterpret_cast<uint64_t>(a.x) & 31u) != 0) { return false; }          // ← 点云 x 基址
L1288: if ((reinterpret_cast<uint64_t>(a.y) & 31u) != 0) { return false; }          // ← 查询 y 基址（本机杀手）
L1289: if ((reinterpret_cast<uint64_t>(a.o0) & 31u) != 0) { return false; }
L1290: if ((reinterpret_cast<uint64_t>(a.o1) & 31u) != 0) { return false; }
```

### 判题机 vs 本机
| | `a.x` / `a.y` 的来源 | 对齐 |
|---|---|---|
| **判题机** | 框架下发的 GM 张量（`ptr_x` / `ptr_y`） | **512 B 对齐**（远强于闸要的 32 B） |
| **本机** | `build/research/2dtile/drv.cpp` L63–64：`__gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xbuf.data());` 同理 `yp = c.ybuf.data()` | **只保证 16 B**（`std::vector<uint8_t>` 的 `data()` 是 `operator new`，`alignof(max_align_t)=16`） |

⇒ 本机 `(a.y & 31) != 0` 由**分配器的运气**决定，与内核无关。实测（c3 形状 fixture，`n=16540 m=346 D=2 k=32 fp16 bn=40`）：
- 原样跑：`L1287 hit ×40 → L1288 hit ×40`，**`[T4] ret=0 ×40/40`**，`[CNT] gs blk=360` ⇒ 走的是 `RadiusGridScan`；
- 把 x/y 拷进 **64 B 对齐副本**后（同一个 TU，只多这一步）：`[ALN] x&63=0 y&63=0` ⇒ **`[T4] ret=1 ×40/40`**，`gs blk=0`、`t4 blk=360` ⇒ 走的是 `Tile4Scan`。

### 修法（不动 `build/` 冻结脚本、不动任何包）
在**生成出来的 TU**（`build/v2202_suite/_out/_tu_<包名>_<tag>.cpp`，本来就是每次重建的临时产物）上做一次文本替换：
把 `drv.cpp` 那两行 `*xp = ...c.xbuf.data()` / `*yp = ...c.ybuf.data()` 换成
「`static std::vector<uint8_t> s_xa, s_ya;` 各 `assign(size+128)` + `memcpy` + 取 `(ptr+63)&~63`」。
实现见 `build/uslean2/t4probe.py::build_aligned()`；参考跑法
`python -B -X utf8 build/uslean2/t4probe.py <包名> --bn=40 --half=400 --r=1.0`（不带 `--noalign` 即对齐版）。

### 影响面（必须写进每条读数）
1. **凡是本地 `bn=1/40` 读数声称"c3 走了 Tile4"的，全部无效** —— 本机上 Tile4 恒被 L1288 拒；
   反过来，**所有声称"c3 = `RadiusGridScan`"的本地读数其实是对的，但它不是判题机的行为**（判题机对齐 ⇒ Tile4 会接管）。
2. **"与基线逐位相同"在这条路上天然成立**：两条腿都被拒 ⇒ 一律落 `GridScan` ⇒ 任何只改 Tile4 的包在本地都会显示 IDENTICAL。
   ⇒ 若某包声称"改 Tile4 且本地逐位相同"，**必须先用本节的修法复测一次**，否则那条证据是零。
3. **本地门禁对 Tile4 这条腿没有校验力**（还有第二个理由）：Tile4 的写回要过 `Sort32/MrgSort` 的池子装配，
   而 `build/research/2dtile/shim2dt.h` **无排序模型**（`AGENTS §7`）。实测对齐后父包在 c3 形状上的
   golden 整表差 = **568 项**（不对齐 = 0 项）⇒ 这个差数**不能**当成内核 bug 的证据，它只说明"shim 判不了这条腿"。
4. **同类盲点第三章**（前两次：`SMALL_US` 本机恒假 ⇒ 34 例对 `RadiusSmallDirect` 零覆盖，见本页 §3 第 4 条；
   `kW` 本机恒假 ⇒ 45 处 `kW` 站点测的是不执行的那一臂）：**本机驱动 → shim 的入参构造，与判题机框架的入参构造不是同一套**，
   凡是 kernel 里对 `a.*` 做**区间/对齐/身份**判定的闸，都要先问"本机给的这个值等于判题机的值吗"。

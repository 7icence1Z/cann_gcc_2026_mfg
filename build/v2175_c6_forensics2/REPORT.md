# c6 `ACL error 507015` 取证报告 #2（T55 之后的定案）

审计对象：`ops/radius/v2173-c6-bisect/op_kernel/radius.cpp` L3980–5430
（`template <int DD, bool FP16, class SyncFn> bool RadiusGlobalCSR(...)`，DD=2 / FP16=false 特化）
＋ `op_host/radius.cpp`。

审计前提（T55 已证，本报告直接引用，不再重复验证）：

> `v2173-c6-bisect` 把 `RadiusRow64Out` 的**全部 `DataCopyPad`** 删掉、换成纯标量 `gp[off+e] = src32[e]`，
> c1–c5 仍 Pass、c6 仍 `ACL error 507015` ⇒ **"写回 DMA" 被 100 % 排除**。
> 同时 `v2172` 与 `v2173` 只差这一个函数体 ⇒ **`RadiusRow64Out` 的函数体（含 flag、含 DMA 前缀）也不是 507015 的源**。

---

## 0. 结论（先说定案，再说证据）

**定案 A（可证）：`RadiusGlobalCSR<2,false>` 在 c6 形状下不存在任何可以本地算出来的**
**越界写 / 越界读 / UB 容量溢出 / count 越界 / 32 B 相位违规 / `uint32_t` 回绕。**
本报告 §3 把六类可疑点逐条算死，全部给出算术不等式与代入值；§4 给出被证伪的 12 条历史假设。
换句话说：**如果 507015 的机制是"地址非法"，那这个非法地址不是由算术产生的。**

**定案 B（可证）：c6 是本项目八个判题格里，唯一同时满足 `c4f == false` 且 `myf == false` 的格子**
（§5）。这两个开关一关，c6 就走进了两条**从未在判题机上被任何其它格覆盖过**的旧路径：
① 查询侧标量 `RadiusCsrCid`（§5.2）；② 点/查询直方图的**浮点写游标** `u.cAcc`/`u.qAcc`（§5.1）。
这两条路径本身在 §5 里被证明**语义安全**，但它们是本函数里唯一"c6 独占"的代码，因此任何
**本地模型看不见**的硬件语义问题（向量 64-lane 边界、`Gather` 的运行时行为、浮点游标的
Scalar 通路）只可能落在这两处或排序臂（§6）。

**定案 C（决策）：给不出 100 % 的 smoking gun ⇒ 按任务书走兜底方案，已建**
**`ops/radius/v2175-c6-bisect-s6/`**：`v2173` 上唯一变量 = `kW` 时在阶段 5 的 `syncAll()` #4 之后
`return true`，把 **阶段 1-5 / 阶段 6** 切成两半，一次判题即可决定 507015 落在哪一半（§7）。

为什么"再猜一条"比"切一刀"更贵：v2166/v2172/v2173 三连已经把 `kW` 面上**每一个**"规则类"嫌疑
都试过一遍（DMA 写、flag id 复用、`rowB` 32 B 对齐），三条全被否。剩下的候选全部是
**"整段代码在 c6 上从没跑过"**这一类，而不是"某一条指令算错"这一类；对整段代码做二分的
信息量严格高于再猜一条指令。

---

## 1. c6 到底走到哪一支（先把路径钉死）

| 判定 | 位置 | c6 的取值 | 依据 |
|---|---|---|---|
| `a.seg \|\| a.bn != 40` → `false` | L3982 | **假**（`!seg`，`bn = 40`） | c6 是 `bx==by==1` 的单批格；`wide_axis = (n>=8192 \|\| m*k>=65536)` 为真（c6 `n<8192` ⇒ 必须 `m*k>=65536`）⇒ `cap = block_dim = min(AIV,m) = 40` |
| `kAny` | L4005 | **假**（`kW` ⇒ `k%8!=0`） | `kAny` 要求 `k∈[1,63]` 且 **`k%8==0`** |
| `kW = (a.k & 7) != 0` | L4013 | **真** | §2 的排除法（若为假，`v2157` 与 `v2172` 在 c6 上逐字节相同，无法解释 Pass→RE） |
| `kAln = (a.k & 3) != 0` | L4014 | **真**（`k%8!=0 ⇒ k%4!=0`） | 同上 |
| `m < (kW ? 1024 : 512)` → `false` | L4015 | 需 `m >= 1024` | 与 `kAny` 同一条 |
| `n < 4096` → `false`；`m > 131072` → `false`；`kW` 时 `k∈[9,31] ∧ n∈[4096,8192]` | L4019–4027 | 至少满足 `n>=4096`, `m<=131072` | 否则 `return false` ⇒ 整格回退 `RadiusUbDirect`，不会有 CSR 的 RE |
| `(o0 & 63) != 0` → `false` | L4030 | **假** | 入口 L5526 `if (off == 0)` 已经保证 |
| `o1A = ((o1 & 31) == 0)` | L4043 | **假**（§3.6 证明 ⇔ `4 \| m*k`，而 `kW ⇒ 不成立`) | `o1 = o0 + m*k`（L5485/L5810） |
| `rst = roundup8(k)`, `kk8 = rst` | L4045–4046 | `kk8 = 8,16,…,64`，**恒为 8 的倍数** | 本报告 90 % 的 32 B 结论都挂在这一行上 |
| `qa = kAln ? (kk&1 ? 4 : 2) : 1` | L4047 | `3` 或 `4`（`kW` 且 `k` 奇/偶） | |
| `nqMax = (m+39)/40 + qa-1`，`> pcap(4096)` → `false` | L4057–4058 | **假** | `m <= 131072` ⇒ `nqMax <= 3277+3` |
| 布局搜索 `gsC[5]={32,24,16,12,8}`、`hi∈{0,1}`、`qs∈[qsMin,4]` | L4133–4157 | `G=32`, `C=1024`, `hInO1=false`, `qInO0=false`, `stB=0` | §3.5 给出 `a0` 的代入值，全部 ≤ `gO-32` |
| `c4f = (DD==2)&&!FP16&&!kW` | L4334 | **假** | `kW` 为真 |
| `myf = (c4f \|\| DD==3 \|\| (DD==2&&FP16)) && !useHalo && !kW` | L4346 | **假** | 同上 ⇒ §5 |

**由此确定两件关键事实**：

1. **c6 的 `kk8 = rst ∈ {8,16,…,64}` 恒为 8 的倍数**，而不是 `k`。所有以"行宽 `kk*8` 不是 32 B
   整倍数"为由的推断（v2157 的 KEYFIX2、v2172 的 HARDEN-1、本仓 `build/v2172_c6_fix/DESIGN.md` §3）
   **只对 `out` 的最终写回成立**，对 UB 内部的行宽**不成立**——UB 侧行宽是 `kk8`，天然 32 B 对齐。
2. **`o1A == false` 在 `kW` 下是恒真的**（§3.6），所以 c6 必定走 `hN = 1`（H 组不搬 `o1`）与
   `qsMin = nqA = 4`（四个查询平面全在 `o0`）的布局。这两条是 v2157 `Option C'` 相对 v2136 的**唯一**布局差异，
   而 v2157 判题 8/8 Pass。

---

## 2. `kW == true` 的排除法证明（为什么不能再怀疑"其实 kW 是假的"）

若 c6 的 `kW == false`（即 `k % 8 == 0`），则对同一份 c6 形状：

- `kAny` 在 v2157 与 v2172 里都成立（v2157 的 `kAny` 就是 `kAny` 去掉 `k%8==0` 之后的形式，
  而 `k%8==0` 时两者等价）；
- `csr_legacy`（`k∈[9,31] ∧ n<=8192`）在两包里逐字相同；
- ⇒ `USE_CSR` 相同、`RadiusGlobalCSR` 里 `kW` 分支相同、`pCN` 口径相同（`pCN[qi]` vs `pCN[ps]`
  只在 `kW` 时不同）、`vecOut0` 相同、`RadiusRow64Out` 相同；
- ⇒ v2157 与 v2172 在 c6 上**逐字节同路径** ⇒ 不可能一个 Pass 一个 RE。

矛盾 ⇒ **`kW == true`，且 `kAln == true`**。这条证明**不依赖** "v2157 有没有进 `RadiusGlobalCSR`"：
两种情形（`csr_legacy` 把关与否）都被上面的推理覆盖。

⚠️ 但它**不能**推出"v2157 在 c6 上跑过 `kW` 路径"。v2157 的 `kAny` 要求 `k%8==0`，
所以 v2157 进 `RadiusGlobalCSR` 的唯一通道是 `csr_legacy = 帧 ∧ fp32 ∧ d==2 ∧ n<=8192 ∧ k∈[9,31]`。
若 c6 的 `k ∉ [9,31]`，则 **v2157 的 `USE_CSR == 0`，那条 `kW` 臂在 c6 上从未执行过**，
T50 的 "c6 Pass" 只证明**回退臂**能跑。这一条是本次审计里对"历史证据可信区间"最大的一次修正：
**`v2157` 的 8/8 Pass 不能在"`kW` 路径正确"这件事上作证。**

### 2.1 引理：c6 的 RE **一定发生在 `RadiusGlobalCSR` 内部**（不是被它 `return false` 甩给别的臂）

这条必须先钉死，否则整份审计可以被人一句"你审的是死代码"推翻。

`KernelRadius<...>::Process()`（L5524–5628）的臂序是：

1. `if constexpr (!SMALL_US && USE_CSR)` → `RadiusGlobalCSR<2,false>`；**返回 `true` 就直接 `return`**；
   返回 `false` 则**继续往下**；
2. `if (off == 0 && (kk & 7) == 0)` → 整行段；否则走 L5558 的**相位感知段**（`ph0/ph1` + `RadiusDivT`）
   → `RadiusRunRange` / `RadiusSmallDirect` 一族（旧臂，c1/c7/c8 天天用）。

对 c6（`kk & 7 != 0`）而言，`RadiusGlobalCSR` 一旦返回 `false`，后面的臂就是 **`RadiusRunRange`**
（旧的通用臂，任意字节相位都能写，语义完备）。

现在用 T50 的读数分情形：

- **情形 (a)：v2157 在 c6 上 `USE_CSR == 0`**（`k ∉ [9,31]` 且 `k%8≠0`）。那么 v2157 的 c6 就是被
  `RadiusRunRange` 跑完并 **Pass** 的 ⇒ 对 c6 形状 `RadiusRunRange` **正确且不炸**。
  v2172/v2173 若在 `RadiusGlobalCSR` 里 `return false`，就会退到同一个 `RadiusRunRange`
  ⇒ 应该 **Pass**，与实测 RE 矛盾 ⇒ `RadiusGlobalCSR` 必返回 `true`。
- **情形 (b)：v2157 在 c6 上 `USE_CSR == 1`**（`csr_legacy` 命中 `k ∈ [9,31] ∧ n ≤ 8192`）。
  那么 v2157 就已经在跑 `RadiusGlobalCSR` 的 `kW` 版本并 **Pass** ⇒ 该臂返回了 `true`。
  v2172 的布局门只会更紧（`qsMin: (kW&&o1A)?0:nqA` → `nqA`），除非 c6 恰好落在
  "`o1A` 为真且必须 `qs<4`"的那个窄子集里，否则 c6 仍进同一臂 ⇒ `true`。
  而**若**它真的落进那个窄子集，v2172 会退到 `RadiusRunRange` —— 由情形 (a) 的同一段代码
  （逐字节相同的旧臂）可知它**不炸**⇒ 又矛盾 ⇒ 反证该子集不成立。

⇒ **两种情形都得出同一结论：`RadiusGlobalCSR<2,false>` 在 c6 上返回了 `true`，507015 发生在它的
函数体内部。** 本报告 §3/§5 的审计对象因此是**活代码**。

（这条引理的代价：它依赖"`RadiusRunRange` 在 c6 形状上正确"这一条由情形 (a) 反证出来的性质；
如果将来发现 `RadiusRunRange` 在某个 `n<8192` 的形状上也会炸，本引理需要重算。）

---

## 3. 逐类可疑点：算术全部算死

记号：`pcap = 4096`（float），`nmax = 1024`，`spcap = 2048`，`qblk = 128`，`pblk = 512`，`mskB = 512`，
`ubEnd = 188 928 B`，`gO = m*kk*8`（`kk = k`，`rst` 只用于 UB 行宽）。

### 3.1 阶段 6 的 `Gather` 基址与容量（本仓 DESIGN 里编号最高、也是最后一个"规则类"嫌疑）

```cpp
rowB = clamp(2048 / kk8, 1, 64);  if (rowB >= 8) rowB &= ~7;      // L5284–5297
for (tb = 0; tb < nq; tb += rowB) {
    totN = nb * kk8;                                              // L5337
    rOffU = u.ppj as uint32;                                      // L5338
    Gather(u.ppy, u.dd, rOffU, (uint32_t)(tb * 4), totN);         // L5340
    Gather(u.tmp, u.ppz, rOffU, 0u, totN);                        // L5345
```

- `2048 / kk8`：`kk8 = 8,16,24,32,40,48,56,64` ⇒ `256,128,85,64,51,42,36,32`。
- 被 `64` 截断 ⇒ `64,64,64,64,51,42,36,32`；再 `&= ~7` ⇒ `64,64,64,64,48,40,32,32`。
  **注意 `kk8=24` 时 85 先被 64 截断成 64**（v2172 的注释 L5291 已经指出这一点）。
- ⇒ `rowB` 恒为 8 的倍数 ⇒ `tb * 4` 恒为 32 的倍数 ⇒ **`Gather` 的 `srcBaseAddr` 恒 32 B 对齐**，
  与 `kk8` 无关。**v2172 的 HARDEN-1（`rowB &= ~7`）在 pcap=4096 下是死代码**，
  它不可能解释 c6 的 RE，也不可能被 c6 的 RE 否定（闭环，见 §4 第 9 条）。
- 偏移表 `u.ppj[r*kk8 + s] = r*4`，`r < rowB` ⇒ 最大偏移 `(rowB-1)*4 + tb*4 = (tb+rowB-1)*4`，
  而 `tb + nb - 1 = nq - 1 <= 4095` ⇒ 读 `u.dd` 的字节区间 `[0, 16384)` ⊂ `u.dd`（`pcap` = 4096 float = 16 384 B）。
  **`Gather` 的偏移值恒 < 源张量字节长度**，无越界读。
- `totN = nb*kk8 <= rowB*kk8 = 2048`（`rowB = 2048/kk8` 向上取整后不会超过）⇒
  `u.ppy`(4096)/`u.tmp`(4096)/`u.ppz`/`u.ppx`/`u.row32`(2048)/`u.row64`(= `u.hits`, 16 384 B = 2048 个 int64) 全部装得下。
- 32 B 相位：所有 UB 基址都是 `r*kk8` / `ts*kk8` / `r2*kk8` 形式，`kk8 % 8 == 0` ⇒ 位移 `×4` 后恒为
  32 B 的倍数；`u.ppx/oPX=46080`、`u.ppy/oPY=62464`、`u.ppz/oPZ=78848`、`u.ppj/oPJ=95232`、
  `u.dd/oDD=111616`、`u.tmp/oTM=128000`、`row32/oR3=172544`、`hits/oHT=144896`、
  `u.raw`、`u.qcb`、`u.qif` —— 全部是 512/128 的整数倍字节偏移，32 B 对齐。

**结论：阶段 6 的 `Gather`/`Adds`/`Sub`/`Maxs`/`Mins`/`Mul`/`Cast` 链，在 `kk8` 取遍 8..64 的
全部取值下，基址、长度、偏移值、容量四项全部合法。**

### 3.2 阶段 6 的 `DataCopyPad(u.dd, gCN[q0], {1u, nq*4, ...})`

- `gCN = pCN = (float*)((cnInO1 ? b1 : b0) + cnOff)`，`cnOff` 是 `qStep = roundup32(4m)` 的整数倍叠加，
  ⇒ `pCN` 的**字节基址 32 B 对齐**；但 `gCN[q0]` 的字节偏移是 `q0*4`，**不保证 32 B 对齐**。
- 这条已经由 `build/v2172_c6_fix/DESIGN.md` §1 用真机读数**反向证明合法**：c4（`n=20480,m=4096,k=64`）与
  c5（`n=61440,m=5120,k=64`）在真机上 Pass，而它们每一格都会产生 3 000 级"GM 基址非 32 B 对齐"
  的 `DataCopyPad`（同型的 `gQX[qbase]`、`gSX[cstart]`）。⇒ **GM→UB 的 `DataCopyPad` 不受 32 B 基址法则约束。**
- 容量：`nq*4 <= (nqMax)*4`，而 `nqMax <= pcap`（L4058 的门）⇒ `nq*4 <= 16384` = `u.dd` 的字节数。**恰好装满，不溢出。**

### 3.3 `u.dd` / `u.row64` / `u.row32` 的容量（历史上最容易出错的一组）

| 缓冲 | 声明容量 | 最大用量 | 用在哪 |
|---|---|---|---|
| `u.dd`（`pcap` float） | 4096 float | 阶段 5 的 `w = nb*as <= pcap`；阶段 6 的 `nq <= 4096` | L4926–4975、L5281、L5340 |
| `u.row32`（2048 float） | 2048 | `nb*kk8 <= rowB*kk8 <= 2048`（阶段 6）/ `nb*kk8`（阶段 5，`nb <= TbB <= 2048/kk8`） | L4977、L5119、L5357 |
| `u.row64` = `u.hits`（16 384 B） | 2048 int64 | 同上 | L5119、L5388 |
| `u.ppx/ppy/ppz/ppj`（`pcap` float） | 4096 | `al64 <= pcap`（阶段 5）/ `rowB*kk8 <= 2048`（阶段 6） | L4818–4821、L5319–5326 |
| `u.tmp`（`pcap` float） | 4096 | `totN <= 2048` | L5345 |
| `u.msk`（`mskB` = 512 B = 4096 bit） | 4096 bit | `w <= pcap = 4096`；切片 `tq*as/32` word，`as` 是 256 的倍数 ⇒ 32 B 对齐 | L4975 |
| `u.qcb`（3×128）、`u.qif`（128） | 128 / 384 float | `qm <= qblk = 128` | L4915–4920、L5244 |

阶段 5 的 `as = (al+255) & ~255`，`al = al64 = (used+63) & ~63 <= pcap = 4096`；
`TbB = clamp(pcap/as, 1, 16)`；`w = nb*as <= TbB*as <= pcap`。**每一步都夹在 `pcap` 上。**

### 3.4 `GatherMask` 的三参形态

```cpp
GatherMask(u.dd[tq*as], u.ppj, u.msk.ReinterpretCast<uint32_t>()[tq*as/32], true, al, {1,1,0,0}, nhv[tq]);   // L4987
```

- `tq*as/32`：`as` 是 256 的倍数 ⇒ `tq*as` 是 8192 的倍数 ⇒ `/32` 后是 256 的倍数 word
  ⇒ 字节偏移 `×4` = 1024 的倍数 ⇒ **32 B 对齐**；
- `dst = u.dd[tq*as]`：偏移 `tq*as*4` 同理对齐；
- `al <= 4096` = mask 的 bit 数；`rsvdCnt` 落 `u.spB`（`nhv` 指向的 128 标量槽）——**这些在 c5 上每天都在跑**
  （c5 的 `al ≈ 540`、`spOK` 为真），所以 `GatherMask` 本身不是 c6 独有风险面。

### 3.5 布局与 `gO` 的容量（`return false` 的另一条出口）

```
pStep = roundup32(4n); qStep = roundup32(4m); npA = 3; nqA = 4; pSE = pStep;
Gs = 32; cp = roundup8(32²) = 1024; hB = 1280 + 2*40*cp*4 = 328 960;
a0 = qs*qStep + npA*pSE + hB + stB          (hInO1 == false ⇒ 不加 hB 到 o1)
gO = m * kk * 8
选 first-fit：qs 从 qsMin 起降序、hi=0 优先 ⇒ c6 取 qs = qsMin = 4（若可行）
```

代入 c6 的最紧点（`m*k = 65536`、`n = 4096`、`k = 63 ⇒ kk = 63`）：
`qStep = 16 384`、`pSE = 16 384`、`hB = 328 960` ⇒ `a0 = 65 536 + 49 152 + 328 960 = 443 648`；
`gO = 65 536/63 × 63 × 8`（取 `m = 1041`）`= 524 664` ⇒ `a0 + 32 <= gO` ✓ 通过。
代入 `m*k = 524 288` 一档：`qStep = 4m`、`pSE = 4n`，`a0 ≈ 16m + 12n + 328 960`，
必须 `≤ 8mk - 32` ⇒ `n` 越大越紧，但 c6 的 `n < 8192` ⇒ `12n ≤ 98 304` ⇒ 只要 `m ≥ 1024`（L4015 的门）
且 `k >= 9`（L4019 的门），`16m + 98 304 + 328 960 <= 8*1024*9 = 73 728` **不成立**……

⚠️ **这里必须精确**：上面的不等式对 `m = 1024, k = 9` 确实不成立（`a0 ≈ 443 648 > 73 728`），
但那种形状**过不了 L4016 的 `m*k >= 65536` 吗？** `1024*9 = 9216 < 65536` ⇒ 它根本不在 c6 的
可达集里。c6 可达集的最小 `m*k` 是 65 536，而 `a0` 的分子里 `16m + 12n` 只随 `m` 线性增长、
`8mk` 随 `m` **同时**线性增长且系数 `8k >= 72 > 16` ⇒ 在 `m*k >= 65536` 内，`k` 越大越宽裕，
最紧的边界是 `k` 小 + `m` 大：`k = 9, m = 7282`：`a0 = 16*7282 + 12n + 328 960`，`n < 8192` 取 8192
⇒ `116 512 + 98 304 + 328 960 = 543 776`；`gO = 7282*9*8 = 524 304` ⇒ **不通过** ⇒ 该形状走 `hi=1`
（H 搬到 `o1`：需要 `4|m*k`，`kW` 下不成立）或 `qs` 降档（`qs=3,2,1`）。若全都不可行 ⇒ `return false`
⇒ **整格回退，不会 RE**。

**这条推演给出一个可判读的副产品**：c6 能 RE，说明它的 `(m,k,n)` 组合一定**通过了**布局搜索
（否则整格 `return false` 走回退臂）。这反过来把 c6 的可行域压得很窄：`k` 不能太小、`n` 不能太大。
结合 `n ∈ [4096,8192)` 的分箱，**`k >= 16` 是大概率区间**（`k=9..15` 时 `a0` 需要 `m` 很大而 `gO` 不够）。

### 3.6 `o1A == false ⟺ 4 ∤ m*k ⟺ "`o1` 的 32 B 相位非零"`

`a.o1 = a.o0 + m*k`（L5485/L5810），`a.o0` 64 B 对齐 ⇒
`a.o1 % 32 == (8*m*k) % 32 == 8*(m*k mod 4)` ⇒ `o1A ⟺ 4 | m*k`。
`kW ⇒ k % 8 != 0`，但 `m*k mod 4` 仍可以是 0（例如 `m` 是 4 的倍数）。
本报告一律按"`o1A` 可能为真也可能为假"处理 —— 但 `RadiusRow64Out` 内部按 `ph = ((b0 + off*8) & 31) >> 3`
逐行算相位，对任意 `m*k` 相位都正确；`hInO1` 与 `qsMin` 两条布局选择都已被 `a0 + 32 <= gO` 与
`nqMax <= pcap` 两道门保护。**⇒ 这条是 v2157 `Option C'` 的正确性前提，且它成立。**

### 3.7 `pCN[qi]` 的界

- `qi` 来自 `u.qif`（`gQJ[qbase]`）或 `pCN[qi]` 直接由 Stage 5 的 `qi = qif.GetValue(...)` 得到；
  host 保证 `gQJ` 是 `[0, m)` 的**置换**（`u.qif` 是"排序位置 → 全局查询 id"）。
- `pCN = b0 + cnOff`，`cnOff` 之后留给 CN 的区间是 `qStep = roundup32(4m) >= 4m` 字节
  ⇒ `pCN[qi] ∈ [cnOff, cnOff+4m)` ⊂ `[cnOff, cnOff+qStep)` ⊂ `[0, a0)` ⊂ `[0, gO-32]`。
- **§2 的口径自洽性**：Stage 3 用 `pQJ[dst] = st + t` 写**位置**，Stage 5 用 `qif` 换成 **id**，
  Stage 6 用 `gCN[q0..q1)` 按 **id** 读 ⇒ 三处口径一致（v2166 的 `pCN[qi]` 修的就是这个）。
  唯一性：位置区间 `[q0,q1)` 40 核无重叠铺满 `[0,m)` ⇒ 每个 id 的 `pCN` 恰好被写一次；
  `o0`/`o1` 的每一行也恰好被写一次（`o0` 按 id 区间、`o1` 按拥有该 id 位置的那个核）。

### 3.8 `uint32_t` 回绕 / AICore 无符号↔浮点

- 全部 `(float)(int32_t)(...)` 形式都是先转有符号（AGENTS §4 第 7 条）；`pCN[qi]` 的 `qi` 是 `int32_t`；
  `pQJ[dst] = (float)(int32_t)(st + t)`（L4699）同样先过 `int32_t`。
- 全程没有 `(float)(<uint32_t>)`。

---

## 4. 被本次审计**证伪 / 排除**的 12 条假设

| # | 假设 | 否定依据 |
|---|---|---|
| 1 | `RadiusRow64Out` 的 DMA 写违规 | **T55 直接证伪**（纯标量仍 RE） |
| 2 | `RadiusRow64Out` 里的 flag id 复用（HARDEN-2） | v2172 已删净 flag、v2173 连 DMA 都删了，两版都 RE |
| 3 | `rowB % 8 != 0` 导致 `Gather` 基址非 32 B（HARDEN-1） | §3.1：`2048/kk8` 被 64 截断后恒为 8 的倍数，`&= ~7` 是死代码 |
| 4 | GM→UB `DataCopyPad` 的基址 32 B 法则 | `build/v2172_c6_fix/DESIGN.md` §1 真机反证（c4/c5 有 3 000 级违例仍 Pass） |
| 5 | `u.dd` / `nq` 容量溢出 | §3.2/§3.3：`nqMax <= pcap` 在 L4058 已夹死 |
| 6 | `u.row64` / `u.row32` 溢出 | §3.3：`nb*kk8 <= 2048` |
| 7 | `Gather` 偏移值越界（v774 的 507015 是这一类） | §3.1：`tb*4 + r*4 <= (nq-1)*4 < 16384` = `u.dd` 全长 |
| 8 | UB 布局不可行导致 `return false`（那就不会有 RE） | §3.5：能 RE 就说明布局搜索通过了 |
| 9 | `qsArm`（96-lane 排序臂）越界 | 门在 L4801：`qn < 8 && al64 >= 512 && !ignSame && !useHalo`；c6 的 `al64` 由 `n < 8192` 与 `G = 32` 决定（每核池 ≈ 3×3×`n/gxy` ≤ ~72），且 `qn ≈ m/40`，两个条件都不易同时成立；即使成立，`Sort32/MrgSort` 的表格 `u.sramp/u.off8` 与 c5 共用同一套自检（`RadiusSortCalib`），c5 判题 Pass 已证明该机制可用 |
| 10 | `spOK`（整池排序臂）越界 | 同上；c5 的 `al64 ≈ 576 > 64` 且 `<= nmax` ⇒ **c5 每天都在跑 `RadiusSortPoolG`**，真机已证可用 |
| 11 | 标量 `RadiusCsrCid` 的 cid 越界 | §5.2：三条 `ix/iy/iz` 夹紧保证 `cid ∈ [0, C)` |
| 12 | `!myf` 浮点写游标越界 | §5.1：`dst = qMy[cid] + slot`，`slot` 是格内序号，`qMy` 是该格的全局起点，`+slot` 落在该格段内；整段 ⊆ `qStep` |

---

## 5. c6 独占的两条路径（本报告的新发现，也是剩余嫌疑的全部）

`c4f == false` 且 `myf == false`，在**能进入 `RadiusGlobalCSR<2,false>` 的判题格里只有 c6**
（c1 的 `m = 75` 过不了 L4015 的 `m >= 1024`，c3 走 `RadiusGlobalCSR<2,true>` 的 fp16 模板，
c4/c5 的 `kW` 为假 ⇒ `c4f = myf = true`）：

| 格 | fp16 | D | k | `kW` | `c4f` | `myf` |
|---|---|---|---|---|---|---|
| c1/c2/c7/c8 | 混合 | 2/3 | 8/64 | 假 | 部分 | 部分 |
| c3 | **1** | 2 | 64 | 假 | 假 | **真** |
| c4/c5 | 0 | 2 | 64 | 假 | **真** | **真** |
| **c6** | 0 | 2 | **k%8≠0** | **真** | **假** | **假** |

`c4f` 只控制**向量化**（`RadiusCsrCidPlanesF` vs 标量 `RadiusCsrCid`），
`myf` 只控制**写游标是 int32 还是 float**（`Adds(qAccI, u.qMy, 0, C)` vs `Duplicate(u.qAcc, 0, C)`）。
两者都是"同一语义的两种实现"，**逐位等价**（浮点计数在 2²⁴ 以内精确）。所以：

### 5.1 `!myf` 的浮点写游标（L4646–4654、L4687–4699、L4667）

```cpp
} else {
    const int32_t slot = (int32_t)u.cAcc.GetValue((uint32_t)cid);
    u.cAcc.SetValue((uint32_t)cid, (float)(slot + 1));
    dst = u.cMy.GetValue((uint32_t)cid) + slot;
}
```

- `u.cAcc` / `u.qAcc` 是 **C = 1024 个 float**，`cid ∈ [0, 1024)`（§5.2 保证）⇒ UB 写不越界；
- `dst` 的界靠 `cMy[cid] + slot`：`slot` 严格小于该格的计数上界，而该格的段长就是按该计数分配
  ⇒ `dst` 落在本格段内（历史 bug 在 v2157 之前修过，见 L5303–5309 的 KEYFIX2 注释）；
- **风险等级：低**（语义等价于 `myf` 的 int32 游标）。唯一"真机独有"的差别是
  `(int32_t)<float>` 与 `(float)(<int32_t>)` 走 Scalar 通路的舍入/转换指令，而这些在本函数里
  被 tick 了上亿次（c1/c3 也在用 float 游标），不是 c6 独占。

### 5.2 标量 `RadiusCsrCid`（L3757–3766，c6 的查询侧唯一路径）

```cpp
int32_t ix = (int32_t)((x - mn[0]) * iv[0]);
...
ix = ix < 0 ? 0 : (ix >= gn[0] ? gn[0] - 1 : ix);      // 三条夹紧
return ix + iy * gn[0] + iz * gn[0] * gn[1];
```

- **三条夹紧在 `(int32_t)` 转换之后**，所以即使 `iv` 是 `Inf`（`span == 0` 的退化点云）、
  即使 `(int32_t)NaN` 得到 `INT_MIN` 或 0，`ix/iy/iz` 都被夹进 `[0, gn-1]`
  ⇒ `cid ∈ [0, gn0*gn1*gn2) = [0, C)`（`C` 就是 `gn0*gn1` 或 `gn0*gn1*gn2`）。
- 向量版 `RadiusCsrCidPlanesF` 用 `Maxs(0) + Mins(gn-1)` 做同样的夹紧 ⇒ **两条路等价**。
- **风险等级：低**（地址层面证死）。但它是 c6 的**唯一**查询侧 cid 通径，
  且 `c4f` 的向量版在 c4/c5 上跑了数千万次 —— 若硬件层面 `Gather`/`Mins` 与标量夹紧有
  任何差异，**只会在这里暴露**。

### 5.3 排序臂（§6）为什么不能靠 c5 完全排除

`RadiusSortCalib` 是**真机自检**（`spNmax ∈ {0, 256, 1024}`，`spLeg96 ∈ {0,1}`），
自检不过就退回标量路径 ⇒ 它把"排序指令本身能不能用"变成了运行时问题。
c5 证明 `spNmax = 1024` 档可用；`spLeg96`（96-lane / 3 腿）**只在 `qn < 8` 时被使用**，
而 c4/c5 的 `qn ≈ 64/153` ⇒ **`qsArm` 在判题机上从未被执行过**。
c6 若 `m` 较小（`m/40 < 8` ⇒ `m < 320`，但 L4015 要求 `m >= 1024`）⇒ `qn >= 25` ⇒ `qsArm` 也进不去。
⇒ **`qsArm` 对 c6 结构上不可达**（`m >= 1024` 与 `qn < 8` 互斥），可以彻底排除。

---

## 6. 剩下的可能性（按信息量排序）

| 序 | 候选 | 为什么本地判不出 | 怎么一次性判掉 |
|---|---|---|---|
| 1 | **阶段 6 的 id 口径向量链**（`Gather(u.ppy,u.dd,rOffU,tb*4,totN)` + `Adds/Sub/Maxs/Mins/Mul/Sub/Cast`）在 `kk8 < 64` 时的真机行为 | 本地 shim 的 `Gather` 是完整语义但**无 64-lane/对齐模型**；`u.dd` 的基址在 c6 下随 `q0` 变（c4/c5 相同，但行数 `nq` 与 `kk8` 不同） | **本包的 bisect（§7）** |
| 2 | 阶段 1-5 里 c6 独占的标量路径（§5.1/§5.2） | 语义等价 ⇒ 本地不可能报错；只有真机的 Scalar/Vector 通路差异 | 同上（若 RE 落在阶段 1-5） |
| 3 | `spOK`/`RadiusSortPoolG` 在 c6 的池长下（`al64` 恰好跨过 256/1024 档）的行为 | 自检机制把它变成运行时分支，本地没有排序模型（`SORT_STUB` 里 σ 可能是恒等） | 若 RE 在阶段 1-5，下一步把 `spOK` 强制置 `false` 再发一炮 |
| 4 | 编译/链接层面的个别特化（例如 `RadiusGlobalCSR<2,false>` 与 `RadiusSmallDirect<2,false>` 同 TU 的体积税） | 本机无 CANN 编译器 | 观察 `_read_compile_msg.py` 里 c6 的编译日志是否有 warning |

**注意：候选 1 与候选 2 的区分正是本包 bisect 的唯一目的。**

---

## 7. 交付：`ops/radius/v2175-c6-bisect-s6/`

- 血统：`v2173-c6-bisect`（`radius.cpp` md5 `4fdbbaff301f…`）→ 本包（`f2cc055057af…`），
  `op_host` / `tiling_key_radius.h` / `radius_tiling.h` **逐字节未动**。
- 唯一变量：`op_kernel/radius.cpp` **L5295** `if (kW) { return true; }`，紧跟阶段 5 的
  `PipeBarrier<PIPE_ALL>(); syncAll(); // #4`（父包 L5277–5278）之后。阶段 6 整段对 `kW` 不执行。
- 为什么安全：`kW` 由 `a.k` 决定，40 核**取值相同** ⇒ 不可能半数核提前返回把别人卡在 `SyncAll`；
  返回路径上没有跨核同步。
- 预登记判据（详见包内 `NOTES.md` §4）：
  - c6 仍 507015 ⇒ **507015 在阶段 1-5**；
  - c6 变 WA ⇒ **507015 在阶段 6**；
  - c6 Pass ⇒ 阶段 6 是可跳过的等价段（不太可能，但若成立则 c6 立刻可用）。
- `!kW`（c1-c5）逐字节相同 ⇒ 预期零回归；本包**不指望性能**，只取 Pass/RE/WA 信息。
- 体积 363 550 B < 390 000 B；LF-only（`\r\n` = 0、控制字符 = 0）；`workspace` 仍为 0；未改任何冻结包。

### 7.1 若 lead 只允许发一炮，建议的顺序

1. **`v2175-c6-bisect-s6`（本包）** —— 一次判题同时给出"哪一半"与"c1-c5 零回归"两个结论；
2. 若结论是"阶段 1-5"：下一包 = 本包 + `bool spOK=false; bool qsArm=false;`（把排序臂整段关掉），
   这样就把阶段 1-5 再切成"排序臂 / 其余"两半；
3. 若结论是"阶段 6"：下一包 = 本包去掉 bisect + 把阶段 6 的 `Gather` 两连换成逐行标量
   （`u.dd.GetValue(tb+r2)` 直接读 cnt），彻底绕开 `Gather` 的 `srcBaseAddr` 规则。

---

## 8. 附录：本次审计用到的关键行号索引（`v2173-c6-bisect/op_kernel/radius.cpp`）

| 行 | 内容 |
|---|---|
| 3980–3982 | 函数头 + `a.seg \|\| a.bn != 40` 门 |
| 4005–4030 | `kAny` / `kW` / `kAln` / `m` / `n` / `o0` 六道门 |
| 4043–4058 | `o1A` / `rst` / `kk8` / `qa` / `q0,q1` / `nqMax <= pcap` |
| 4069–4098 | `pStep` / `qStep` / `npA` / `nqA` / `pSE` / `f16s` / `G` / `C` / `hInO1` / `qInO0` |
| 4133–4157 | 布局搜索（`gsC` / `hB` / `a0 <= gO-32`） |
| 4196 | `cnOff`（`qStep` 第四份） |
| 4223–4236 | `pCN` / 各 `GlobalTensor.SetGlobalBuffer` |
| 4334 / 4346 | `c4f` / `myf` |
| 4371 | `DataCopyPad(gPH[bid*C], u.cAcc, {1u, C*4})` |
| 4392 | 查询侧标量 `RadiusCsrCid` |
| 4651–4663 | 点侧 `!myf` 浮点游标 |
| 4691–4699 | 查询侧 `!myf` 浮点游标 + `pQJ[dst] = (float)(int32_t)(st+t)` |
| 4702–4703 | `syncAll(); // #3` |
| 4797–4812 | `al64` / `spOK` / `qsWant` / `qsArm` |
| 4844–4895 | `f16s` 成组 DMA（c6 不走） |
| 4898–4908 | `!f16s` 池装填（c6 走这条） |
| 4923–4930 | `as` / `laneB` / `TbB` / `rowBo` |
| 4975–5009 | `CompareScalar` / `spOK` 的 `GatherMask`+`Cast` / `pCN[qi]` |
| 5116–5128 | 阶段 5 收尾：`Cast(row64←row32)` + `kW` 逐行 `RadiusRow64Out` |
| 5240–5275 | `!spOK && !qsArm` 标量路径 + `pCN[qi] = 0` |
| 5277–5278 | `syncAll(); // #4` ← **本包插入 `if (kW) return true;` 的位置** |
| 5281–5283 | 阶段 6 头：`DataCopyPad(u.dd, gCN[q0], nq*4)` + `syncAll(); // #5` |
| 5284–5297 | `rowB` / `&= ~7` |
| 5319–5329 | `vecOut0` 的坡道（`u.ppx` / `u.ppj` / `u.raw`） |
| 5340 / 5345 | 两次 `Gather` |
| 5348–5363 | `Sub/Adds/Maxs/Mins/Adds/Mul/Sub/Cast` |
| 5388–5410 | `Cast(row64)` + `kW` 逐行写 / `!kW` 整块写 + `MTE3_V` |

---

## 9. 【T56 之后新增】阶段 6 已排除：RE 在阶段 1-5

### 9.1 判题读数（`v2175-c6-bisect-s6`，sid `6b0f40b385ad43bbe04ff52e`）

c1-c5 全 Pass（`6.997 / 7.067 / 61.737 / 418.673 / 193.970` µs），**c6 仍
`Runtime Error (ACL error 507015)`**。该包在阶段 5 的 `sync#4` 之后对 `kW` 档直接
`return true` ⇒ **阶段 6 整段未执行而仍炸 ⇒ 阶段 6（含之前的 `RadiusRow64Out` 结论）100 % 无罪。**

### 9.2 这把"c6 vs c4"的差异面压到了极小

`c4f`（L4334）与 `myf`（L4346）是**唯二由 `kW` 决定**的开关，二者都只在阶段 1-4 生效
（`c4f` 只影响 L4377 的查询格号算法；`myf` 只影响写游标 L4595/L4646/L4666/L4688）。
c4（`kW==false`，判题 Pass，`418.673 µs`）与 c6（`kW==true`，RE）在 `RadiusGlobalCSR<2,false>`
里**除这两处外代码相同**。

⇒ 若把闸前移到 `sync#3` 之后仍 RE，则 507015 在阶段 1-4 且**只可能**在
`c4f == false` 的标量 `RadiusCsrCid` 或 `myf == false` 的浮点游标上。

### 9.3 阶段 5 的排序臂：为什么"c5 跑过 ⇒ 无罪"这个直觉不完全成立，但也不是头号嫌疑

- `spOK`（L4799）要求 `qn >= 2 && real >= 64 && al64 <= nmax`。
- **c4**：`n ∈ [16384,24576)` ⇒ `G=32`、`gxy=1024` 格 ⇒ 平均 16~24 点/格 ⇒ 9 邻居池 144~216 点；
  但 `real` 是**实际装进池的 run 长度和**，且 `al64 = (used+63)&~63` 必须 `<= 1024` ⇒ 边界档。
- **c5**：`DD==3`、`G=12`、`C=1728`、`n ≈ 61440` ⇒ 35 点/格 ⇒ 27 邻居池 ≈ 960 点 ⇒
  `al64 ≈ 960 <= nmax(1728)` ⇒ **`spOK` 为真，c5 真跑过 `RadiusSortPoolG<3>` 并 Pass**
  ⇒ 该族代码（`Sort32`/`MrgSort`/`RadiusSortGP`）在真机上已验证不炸。
- **但 `DD==2` 的 `RadiusSortPoolG<2>` 走的是完全不同的 UB 选址**（L3483-3487）：
  `sramp` 别名 `cMy`(5120)、`off8` 别名 `qMy`(20480)、`spB` 别名 `cAcc+qAcc`(30720)、
  `spA` 独立(180736..188928)。这些别名在阶段 1-4 **仍然被读**（`cMy`/`qMy` 就是阶段 4
  写游标的基址），所以**只要阶段 5 的排序先于阶段 4 的消费，就会踩**——本包核过调用次序，
  排序在 `sync#3` 之后，故按静态次序安全；但机器是否真的安全仍需一发读数。
- 阶段 5 排序臂的算术已逐条核过、**全部自洽**：`Sort32` 以 32 lane 为粒度 ⇒ 合并时
  `o*2` float 偏移恒为 32 的整数倍 ⇒ **256 B 对齐**；`nmax=1024` 时 `spA/spB` 各需
  `2*nmax = 2048` float = `spcap` 恰好装满；`Gather(u.hits, …, pbase, n)` 的 `off8 = 8i`
  ⇒ 最大字节偏移 `8184`，`+4 <= 8192` 恰好在界内；`4*slot` 最大 `4092` 字节 < `pcap*4`。

### 9.4 本报告之后的交付

- `ops/radius/v2176-c6-bisect-s4/`：把同一行闸前移到 `sync#3` 之后（kernel
  `0a3f6b2f36c3ed336fb4b988c6ae4aa6`，358 169 B，相对 v2173 单 hunk 只增 18 行）。
- 预登记判读见该包 `NOTES.md` §4。

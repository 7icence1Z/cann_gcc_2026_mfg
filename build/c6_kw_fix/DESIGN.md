# `c6 · kW`（`k % 8 != 0`）落进 40 核 `RadiusGlobalCSR` 的根因与修复方案

> 送出人：`c6-kw-csr-designer`（子代理）　交回人：`lead`
> 对象包：`ops/radius/v2157-c6-csr-optc`（父包 `v2136-c2-thin-unlock`）
> 本文**只做调研与方案设计**：没有改动任何冻结包，没有提交平台，没有 `git` 动作。
> 所有结论都能在下面给出的**文件 + 行号**上逐字复核。
> **§11 是本地实证**：补丁已在一份副本上打完（`build/c6_kw_fix/pkg/`），68 例 40 线程矩阵
> **`RESULT: PASS`**，原先错行 `c6-k9/k15/k31` 全部翻成逐字节 `A==B`。

---

## 0. TL;DR（先看这六条）

1. **v2157 的 `kW` 失败不是"拿不到稳定 id"，是口径用错了一层。** `out` 的两个面都按**全局查询 id** 索引，
   而 `kW` 路径把「`pCN` 写哪一维」和「阶段 6 的行内容/落点用哪一维」**同时**改成了**排序位置**。
   两边一致 ⇒ 整片 `o0` 变成"按位置排序"的一份拷贝 ⇒ `σ = gQJ` 不是恒等置换时整段错行。
2. **`!kW` 之所以全对，不是因为「`k%8==0` ⇒ σ 是恒等置换」**（`NOTES.md` §5 那句是**错的**），
   而是因为它的 `pCN[qi]` 和阶段 6 的 `q0+tb+r2` **恰好都在 id 口径上**（`kk8 == kk` 只是附带条件）。
3. **"阶段 6 里读 `gQJ` 拿 id"这条路在结构上就是死路**：`gQJ` 就住在 `o0` 自己的字节区间里
   （`qInO0 == 4` 时 4 张查询平面全在 `b0`），阶段 6 的 `o0` 行写正好把它覆盖 ⇒ **use-after-free**。
   这一条解释了 `NOTES.md` §5 记的 4 次失败（含"加打印就全对"的海森堡现象）。
   所以正确解只有一个：**让 `gCN` 自己带上 id，阶段 6 完全不需要 σ**。
4. **修法 = 把 `kW` 从"位置口径"整体翻回"id 口径"**，`!kW` 的选中值与指令序列**逐字不变**：
   5 处 `pCN[kW ? pos : qi]` → `pCN[qi]`、阶段 6 落点 `(q0+tb+r2)*kk`（行内容原本就是 id 值）、
   `qsMin := nqA`（`kW` 不许把查询平面搬进 `o1`，否则阶段 5 写 `o1` 行会踩别的核还在读的 `gQJ/gCN`）、
   两道门去掉 `(k & 7) == 0`。**零新增 UB、零 GM scratch、`workspace_bytes` 仍为 0。**
5. **32 B / 507015**：`kW` 的 `o0` 落盘改走**已上机验证过**的 `RadiusRow64Out`（`L3945-3965`），
   它只在相位为 0 时发 `DataCopyPad`（长度 `(n*8)&~31`，基址与长度都是 32 B 整倍数），其余走 ≤63 次标量 GM 存
   （标量存不受 32 B 约束）⇒ **结构上不可能触发 507015 / 507035**。
   `o1` 已经在用同一个函数（`L5114/L5155/L5200/L5229`），行为不变。
6. **另外发现一个**在 `v2157` 里**今天就能命中**的潜在 WA（不是漏优化）：旧门 `csr_legacy` 的第二支
   `(fp32 ∧ d==2 ∧ n≤8192 ∧ k∈[9,31])`（host `L120-121`）**不要求 `k%8==0`** ⇒
   `n≥4096 ∧ m≥1024 ∧ k∈[9,31] ∧ k%8≠0` 这些形状**今天就会进 CSR 臂并写出错结果**。
   本修复顺手把它一起治好（同一个变量）。

---

## 1. 事实表：谁在哪个索引空间

| 量 | 今天 `kW`（`k%8≠0`） | 今天 `!kW` | 修复后 |
|---|---|---|---|
| `out1`（`o1`）行落点 | `qi * kk`（**id**）`L5114/L5155/L5200/L5229` | 同左（**id**） | 不变 |
| `gCN` / `pCN` 的下标 | `qbase+q`（**排序位置**）`L4993/L5099/L5159/L5204/L5234` | `qi`（**id**） | **一律 `qi`（id）** |
| `u.dd[i]`（阶段 6 开场 DMA `L5247`） | `gCN[q0+i]` = **位置** `q0+i` 的 `cnt` | = **id** `q0+i` 的 `cnt` | **恒 = id 的 `cnt`** |
| 阶段 6 行内容里的"行号" | `q0+tb+r2`，且 `u.dd` 也按位置取 ⇒ **位置对位置** | `q0+tb+r2` 本来就是 **id** | 不变（它本来就是 id） |
| `o0` 行落点 | `(q0+tb)*kk` 连续整块（**位置**）`L5346-5348` | 同式，但语义是 **id** 连续块 | **`(q0+tb+r2)*kk` 逐行（id）** |
| 行宽 | `kk8 = roundup8(k) > kk` | `kk8 == kk` | 不变 |

一句话：`kW` 的整条链都自洽地活在**位置**口径里，而 `out` 的两个面是 **id** 口径 ⇒ σ 插在中间，缺的就是它。

---

## 2. 根因（两层，必须一起看）

### 2.1 第一层：`pCN` 用了排序位置

`kAny` 被收缩（kernel `L3992-3993` / host `L126-129`）时，作者把 `gCN` 的写入改成了

```cpp
// kernel L4989-4993（同一句话在 L5099 / L5159 / L5204 / L5234 各重复一次）
// [v2157 · KEYFIX] `gCN` / `gST` 都是**排序位置**口径（阶段 6 按位置读回），
//   只有 `gO1` 那一半是**全局查询 id** 口径 ⇒ CN 必须写位置。
const int64_t ps = (int64_t)(qbase + q + tq);
pCN[(uint32_t)(kW ? ps : qi)] = (float)(int32_t)cnt;
```

这个改动是**为了让"阶段 6 读 `gQJ` 拿 id"能跑**而做的配套（把 `gCN` 改成位置，就能用位置直接索引）。
但阶段 6 读 `gQJ` 这条路根本走不通（见 2.3），于是它留下的唯一后果就是：
**`gCN` 变成了位置口径，而它服务的 `out` 是 id 口径。**

### 2.2 第二层：阶段 6 的行内容与落点也一起用了位置

`kW` 走的仍是 `vecOut0` 那条向量链（`L5271-5319`），它把每行行号算成

```cpp
Adds(u.ppz, u.raw, (float)(int32_t)(q0 + tb), nb8);   // L5298 行号 = 排序位置 q0+tb+r2
```

然后用**整块一次** `DataCopyPad` 落到 `(q0+tb)*kk`（`L5346-5348`）：

```cpp
RPAD((int64_t)(q0 + tb) * (int64_t)kk * 8, (int64_t)nb * (int64_t)kk8 * 8);
DataCopyPad(gO0[(uint32_t)((q0 + tb) * kk)], u.row64(),
            {1u, (uint32_t)(nb * kk8 * 8), 0u, 0u, 0u});
```

两层合起来 = "把位置 `p` 的（`cnt`，内容行号 `p`）写到 `o0` 的第 `p` 行" ⇒ **`o0` 是 `o1` 的位置序重排**。
`σ` 非恒等 ⇒ `out[0]` 整片错行（本地读数就是 `NOTES.md` §6 记的 `KNOWN-LEGACY c6-k9/k15/k31 A!=B`）。

> 顺带两条**代码与注释不一致**（不产生 bug，但会把人带错方向，建议新包里改掉）：
> - `L5253-5256` 注释说"`o0` 也改成逐行按 id 写了、周期掩码整块删除"——**代码里没有逐行写**，`L5346-5348` 仍是整块 `DataCopyPad`；
> - `L5269-5270` 注释说"`kW` 禁用 vecOut0"——`L5271` 的 `vecOut0 = (rowB*kk8 <= 2048)` **没有 `&& !kW`**，
>   而这个条件在 `pcap=4096` 下**恒真**（证明见 §6.3）⇒ 那个 `else` 分支是**死码**，
>   里面 `L5326` 的 `u.qif.GetValue(r2)` 读的是阶段 5 某次载入的**残值**（cell 局部窗口），双重错位且永不执行。

### 2.3 为什么"修一半"必然失败：`gQJ` 住在 `o0` 里

布局（`L4169-4183`）：

```cpp
uint64_t o = hInO1 ? 0ull : (phOff + 2ull * histB);   // L4169  o0 平面起点
const uint64_t qxOff = qxInO1 ? o1 : o; ...           // L4179-4183
const uint64_t qjOff = qjInO1 ? o1 : o; ...
const uint64_t cnOff = cnInO1 ? o1 : o; ...
```

`pQJ` / `pCN` 的基址是 `b0`（= `a.o0`，`L4209-4210`），容量闸是 `a0 + 32 <= gO`（`L4137-4139`，
`gO = m*kk*8`，`L4087`）⇒ **`qInO0 == 4` 时 4 张查询平面整张落在 `o0` 的前 `4*qStep + plA + hB` 字节里**。
而阶段 6 用 40 个核把**整个 `[0, m*kk*8)`** 都写一遍（`[q0,q1) × kk*8`，40 段首尾相扣）。
⇒ 阶段 6 里任何一次 `gQJ[...]` / `gCN[...]` 的**重读**都是"读自己正在覆盖的区域"，
**哪个核先写、写了多少，是运行期决定的** ⇒ 结果不确定。

这一条精确解释了 `NOTES.md` §5 的 4 次失败：

| NOTES 记的尝试 | 实际发生了什么 |
|---|---|
| ① 逐行 `u.qif.GetValue(r2)` | `u.qif` 是**别的阶段**的残值（且下标是批内局部量）⇒ 行号是野值 ⇒ `o0 + 2^34` 级野写（`FAULT`，`dst` 恒 `o0+0`） |
| ② 每批重载 `u.qif`（`int32_t ida[64]`） | 重载的源就是 `gQJ`，而它**已被本核/别核的 `o0` 行写覆盖** ⇒ 随机丢行（`unwritten0 != 0`） |
| ③ 改 `gCN` 为位置口径 + 标量回读 | **能跑**（不再读 `gQJ`），但整片按位置 ⇒ 位置/ id 错行（这正是今天的代码） |
| ④ 加打印就全对 | 打印改变了"先写还是先读"的时序 ⇒ 典型的 use-after-free 海森堡表征 |

**结论：任何"阶段 6 需要 σ"的设计都不可行**，除非另外付 `16 KB UB`（`nqMax ≤ 4096` 个 id）在 `sync#5` 之前把 σ 搬进 UB。
那条路比本方案多一整套容量/越界约束，**不推荐**。

### 2.4 顺便推翻 `NOTES.md` §5 的"σ 是恒等置换"

`!kW` 的正确性与 σ **完全无关**：`pCN[qi]` 写 id 维、阶段 6 行号 `q0+tb+r2` 也是 id 维 ⇒ 天然对齐。
`!kW` 的 40 线程矩阵里 σ 到底是不是恒等，既没有测过，也不需要测。
**不要再用那句话论证任何事**（它会把下一个人引回"只要 σ 恒等就没事"的死路）。

---

## 3. 现网风险（这一条比性能更要紧）

host `L115-121`：

```cpp
const bool csr_legacy = csr_frame && (n >= 4096) && (n <= 16777216) &&
                        (m >= (kW_h ? 1024 : 512)) && (m <= 131072) &&
                        ((((f16d2 && (k >= 16)) || (k >= 32)) && (k <= 2048) && ((k & 7) == 0)) ||
                         ((dtype_x == ge::DT_FLOAT) && (d == 2) && (n <= 8192) &&
                          (k >= 9) && (k <= 31)));          // ← 这支不要求 k%8==0
```

⇒ **`fp32 ∧ D=2 ∧ n∈[4096,8192] ∧ m≥1024 ∧ k∈[9,31] ∧ k%8≠0` 今天就会进 CSR 臂**，
并走 §2 的位置口径 ⇒ **错结果**。
`NOTES.md` §6 把它记成 "`KNOWN-LEGACY`、与母包 v2136 逐位相同"，但这只是"本地拿着错结果去比对母包"，
**不能**由此推出"判题机上没问题"：v2136 也有同一条旧门、同样的位置口径（`v2136 L5168-5211` 也按 `(q0+tb)*kk` 落盘），
它判题 8/8 只说明**判题机 c6 的 `k` 落在这条支之外**（多半 `k%8==0`，从而走 `!kW`），不能说明这条支是对的。
⇒ 本修复对这条支是**从 WA 到正确**，不是从慢到快。

---

## 4. 修复方案 P0（推荐先发这一版：`v2166-c6-csr-kw`）

> 唯一变量 = **「`kW` 的 `gCN` 与 `o0` 落盘改回 id 口径」**（`kAny` 放开 `(k&7)==0` 是同一变量的准入面，
> 不放开门就永远进不到这条路径，所以必须同一包）。

### 4.1 逐处改动（7 处，全部给出前后代码）

**① kernel `L3992-3993`（放开准入）**

```cpp
// before
const bool kAny = ((DD == 2) && !FP16 && ((a.k & 7) == 0) && (a.k >= 1) && (a.k <= 63) &&
                   (a.n >= 256) && (a.n <= 8192));
// after
const bool kAny = ((DD == 2) && !FP16 && (a.k >= 1) && (a.k <= 63) &&
                   (a.n >= 256) && (a.n <= 8192));
```

**② host `L126-129`（镜像，必须同步改，否则 40 核准入不一致 ⇒ `cpu_timeout`）**

```cpp
// before
const bool kAny_h = csr_frame && (dtype_x == ge::DT_FLOAT) && (d == 2) &&
                    ((k & 7) == 0) && (k >= 1) && (k <= 63) &&
                    (n >= 256) && (n <= 8192) &&
                    (m >= 512) && (m <= 163840);
// after
const bool kAny_h = csr_frame && (dtype_x == ge::DT_FLOAT) && (d == 2) &&
                    (k >= 1) && (k <= 63) &&
                    (n >= 256) && (n <= 8192) &&
                    (m >= 512) && (m <= 163840);
```

**③ kernel `L4133`（`kW` 不许把查询平面搬去 `o1`）**

```cpp
// before
const int32_t qsMin = (kW && o1A) ? 0 : (int32_t)nqA;
// after
const int32_t qsMin = (int32_t)nqA;   // [v2166] 查询平面一律留 o0（理由见 §4.2）
```

**④ 五处 `pCN` 下标（`L4993 / L5099 / L5159 / L5204 / L5234`）**

```cpp
// before                                      // after
pCN[(uint32_t)(kW ? ps : qi)] = ...;            pCN[(uint32_t)qi] = ...;
pCN[(uint32_t)(kW ? (int64_t)(qbase + q + tq) : qi)] = ...;   → pCN[(uint32_t)qi] = ...;
pCN[(uint32_t)(kW ? (int64_t)(qbase + q) : qi)] = ...;        → pCN[(uint32_t)qi] = ...;
pCN[(uint32_t)(kW ? (int64_t)(qbase + t0 + t) : qi)] = ...;   → pCN[(uint32_t)qi] = ...;
```

> `qi` 在这 5 处都已在作用域内（分别来自 `L4981 / L4998 / L5137 / L5180 / L5227`，都是
> `(int64_t)(int32_t)u.qif.GetValue(...)` = **全局查询 id**）。
> `L4993` 上方的 `ps` 定义随之变成未使用（`-Wunused` 但 `-w` 编译，可顺手删掉）。

**⑤ kernel `L5341-5349`（`o0` 落盘：`kW` 逐行按 id）**

```cpp
        {
            Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            if (kW) {
                //   [v2166] `gCN` 已按 id 索引 ⇒ 本批就是 **id 连续块** [q0+tb, q0+tb+nb)，
                //   逐行落到 `o0 + id*kk`。行宽 `kk*8` 不是 32 B 整倍数（`kW` 的定义），
                //   所以整块 DMA 只在 `kk % 4 == 0` 时才合法 ⇒ 走 `RadiusRow64Out`（任意相位安全）。
                for (int32_t r2 = 0; r2 < nb; ++r2) {
                    RadiusRow64Out(gO0, a.o0, (int64_t)(q0 + tb + r2) * kk,
                                   u.row64()[(uint32_t)(r2 * kk8)], (int32_t)kk);
                }
            } else {
                RPAD((int64_t)(q0 + tb) * (int64_t)kk * 8, (int64_t)nb * (int64_t)kk8 * 8);
                DataCopyPad(gO0[(uint32_t)((q0 + tb) * kk)], u.row64(),
                            {1u, (uint32_t)(nb * kk8 * 8), 0u, 0u, 0u});
            }
        }
```

`!kW` 时 `kk8 == kk`，`else` 里的三条语句与改前**逐字相同**（`RPAD` 只是被移进了 `else`）。

**⑥ kernel `L5326-5327`（死码里那处残值读，防御性修正）**

```cpp
// before
const int64_t qi = kW ? (int64_t)(int32_t)u.qif.GetValue((uint32_t)r2)
                      : (q0 + tb + r2);
// after
const int64_t qi = q0 + tb + r2;   // [v2166] 本分支不可达（见 §6.3）；`u.qif` 此处是阶段 5 残值，绝不能读
```

**⑦ 注释清理（可选，无 codegen 影响）**：`L3986-3991`、`L4989-4991`、`L5253-5256`、`L5257-5266`、`L5269-5270`
这几段现在描述的是一个**已经不存在**的状态（"`kW` 逐行按 id 写""`kW` 禁用 vecOut0""`gCN` 是位置口径"），
新包必须按本文 §2 重写，否则下一个人会重走 4 次弯路。

### 4.2 为什么 `qsMin := nqA` 是**必须**的（第三条隐藏 bug）

若 `qInO0 < 4`，`cnInO1/qjInO1` 为真（`L4177-4183`）⇒ `gCN`/`gQJ` 落在 **`o1`** 里。
而 `kW` 的 `o1` 行是在**阶段 5**逐行写的（`L5114/L5155/L5200/L5229`，起点 `b1 + qi*kk`），
阶段 5 内部**没有**任何屏障能保证"别的核已经读完 `gQJ/gCN`"（`#4` 在阶段 5 末尾）⇒
**写 `o1` 行的核会踩掉别核还要读的 `gQJ/gCN`** ⇒ 又一个运行期不确定的错。
（`!kW` 从来不会这样：`qsMin == nqA` 恒成立，这是父包遗留下来的安全边界。）

修复后 `qInO0 ≡ nqA`，`qxInO1..cnInO1` 恒假，`L4174-4183` 那套 `o1` 溢出机制成为死码（可以后续删，本包只改一行门）。

### 4.3 `!kW` 为什么逐字节不变（回归论证）

- ①④：`kW == false` 时旧表达式求值就是 `qi` ⇒ **同一个表达式**，选中值/指令序列不变；
- ③：`!kW` 时旧式 `(kW && o1A) ? 0 : nqA` 恰等于 `nqA` ⇒ 枚举元组顺序、`picked` 结果完全不变；
- ⑤：`!kW` 走 `else`，三条语句逐字相同；
- ②：host 的 `kAny_h` 变宽只影响"多出来的形状",`!kW` 形状在改前改后都命中同一个 `USE_CSR=1`；
- ⑥⑦：死码/注释。

⇒ 预期：29 例 `us4` 回归 + `bn=40` 全绿，且 c3/c4/c5 读数与 v2157 逐格相同。

---

## 5. 32 B / 507015 / 507035 论证表

| 写 | 基址 | 长度 | 相位来源 | 合法性 |
|---|---|---|---|---|
| `o1` 单行（`kW`）`RadiusRow64Out` | `a.o1 + qi*kk*8`，`ph = (gp+off*8)&31` | `ph==0` 时 DMA `(kk*8)&~31` B，其余 ≤7 个标量 | `qi` 任意 ⇒ `ph ∈{0,8,16,24}` | **合法**：DMA 只在 `ph==0` 发，长度按 32 B 下取整；标量 GM 存不受粒度约束 |
| `o0` 单行（`kW`，本修复）| `a.o0 + id*kk*8`，`o0` 本身 64 B 对齐（host 门） | 同上 | `id*kk mod 4` 周期 | **合法**（同上，`n=kk≤63` ⇒ 标量 ≤63 次） |
| `o0` 整块（`!kW`）| `(q0+tb)*kk*8`，`kk8==kk` 且 `8|kk` ⇒ 64 B 整倍数 | `nb*kk8*8`，`nb*kk8 ≤ 2048`、`kk8%8==0` ⇒ 32 B 整倍数 | 恒 0 | **合法**（未改动） |
| `gCN` 标量写 `pCN[qi]` | — | 单元素 | — | 标量 GM 存，天然合法 |
| `u.dd` 开场 DMA `L5247` | UB `oDD`（32 B 对齐） | `nq*4`（可非 32 B 整倍数） | — | **未改动**；`DataCopyPad` 的 pad 语义覆盖尾块，与今天同形 |

探针口径：`RPAD`（id 24 = `blockLen % 32 != 0`）只包住 DMA 分支 ⇒ 修复后 `aln32` 必须仍为 **0**；
`RadiusRow64Out` 的标量分支不过 `RPAD`（正确：它不是 DMA 写）。

**结论：本修复不引入任何新的整块 DMA 写，`kW` 的两个面都收敛到"已验证过的单行落盘器"⇒ 与 507015/507035 无关。**

---

## 6. 零风险证明（四条不变量）

### 6.1 覆盖 / 不重不漏
- 40 核的行区间 `[q0,q1)`：`q0 = floor(m·bid/40/qa)·qa`、`q1 = floor(m·(bid+1)/40/qa)·qa`（`bid<39`），
  `bid=39` 取 `m`（`L4035-4036`）⇒ 40 段**首尾相扣且无重叠**，并集 `[0,m)`（`L4038` 已查 `nq>0`）。
- 阶段 6 每批 `nb` 行写到 `(q0+tb+r2)` ⇒ 恰好覆盖本核区间，一次且仅一次（`tb` 步进 `rowB`，`nb = min(rowB, nq-tb)`）。
- `pCN[qi]` 的下标域：`qi ∈ [0,m)`（`gQJ` 是 `[0,m)` 上的双射，`pQJ[dst] = id`，`L4575+`）；
  `gCN` 平面容量 `qStep ≥ 4m` B ⇒ `float[m]` 装得下 ⇒ **不越界**。
- 每个位置 `p` 只被**一个**核、**一次**处理（阶段 5 按格拥有，`m` 条查询各属一格）⇒ `pCN[qi]` 每个 id 恰好被写一次。

### 6.2 同步
- 阶段 5 所有 `pCN` 写 → `#4`（`L5244`）→ 阶段 6 开场 `u.dd = gCN[q0..q0+nq)`（`L5247`）→ `#5`（`L5249`）→ `o0` 行写。
  `#5` 的作用是"先把 `cnt` 读进 UB 再覆盖 `o0`" ⇒ 修复后 `gCN` 与 `o0` 行**在同一个字节区间**，
  `#5` 仍然是必需的且充分的（读在 `#5` 前、写在 `#5` 后）⇒ **屏障数不变（仍 5 处 + 条件 `#2b`，全在最外层）**。
- 修复后阶段 6 **不再读** `gQJ` ⇒ use-after-free 消失。

### 6.3 `vecOut0` 恒真 ⇒ `else` 是死码（顺带证明 ⑥ 无风险）
`rowB = clamp(pcap/2/kk8, 1, 64)`、`pcap = 4096`（`RadiusCsrUB<2>::pcap`，`L3458`）：
- `kk8 ≤ 32` ⇒ `rowB = 64` ⇒ `rowB*kk8 ≤ 2048`；
- `kk8 ∈ [33,64]` ⇒ `rowB = floor(2048/kk8) ∈ [32,63]` ⇒ `rowB*kk8 ≤ 2048`。
⇒ `vecOut0` 恒为真，`L5320-5340` 死码；`D=3` 档 `pcap=2048` 同理恒真。

### 6.4 准入一致（40 核必须同进同退）
`kAny`（kernel）与 `kAny_h`（host）**只读 `(k, n, m, DD, FP16, dtype)`**，不含 `bid`；容量搜索的判据
`a0 + 32 <= gO` 也只含 `(m, n, k)`（`L4137-4139`）⇒ 40 核同值。
`qsMin` 改成常量后更是与 `o1A`（GM 指针）无关 ⇒ 一致性**加强**（原来 `o1A` 依赖 `a.o1` 的对齐，
虽然 host 已保证 `o1 & 63 == 0`，但常量更稳）。

---

## 7. 门禁计划（给新包 `v2166-c6-csr-kw` 的验收口径）

1. **STATIC**：4 文件、`CRLF==0`、总字节 `< 390 000`（v2157 = **349 862 B**，余量 40 KB）、
   `workspace[0]==0`、0 个禁用 API、`RadiusGlobalCSR` 内 `syncAll()` 恰好 5 处（+ 条件 `#2b`）且都在最外层、
   host/kernel 两道门字面量集合相等。
2. **`python -X utf8 -B build\v2157_verify.py`（改 `PKG` 指向新包）≈5 min**：
   - `EXEC` 网格里 **`k ∈ {9,15,31}` 且 `(n,m) ∈ {(4096,2048),(8192,4096)}`**（原本 `A!=B` 的 `KNOWN-LEGACY` 行）
     必须翻成 **`A==B`**、`unwritten0/1 == 0`、`ok == 40`、`nqsum == m`、`aln32 == 0`；
   - 新放开的 `k%8≠0` 行（`k ∈ {2,5,6,7,12,13,20}` 的 (4096,2048)/(8192,4096)）同样全绿；
   - `!kW` 行（`k ∈ {8,16,24,32,48,56}` 与 c3/c4/c5 全部）读数与 v2157 **逐格相同**（回归）；
   - `(512,512)`/`(2048,1024)` 的小 `k`（1..7）应仍然 `ok==0`（容量不装 ⇒ 合法回退），
     **这是"没扩大容量"的正控，不是失败**。
3. **`bn=40`**（AGENTS §9 ⑳）：本改动全部依赖 `bid`（`q0/q1`、`nqsum`）⇒ 必须报 `ok=40/40` 与 `Σnq == m`。
4. **负控建议**：把 `⑤` 里 `kW` 分支的 `RadiusRow64Out(..., (int32_t)kk)` 改成 `kk8`（写越界一行的尾巴）
   ⇒ 必须看到 `A!=B` 或 `unwritten`，否则说明这条分支没被执行（防止"门禁对它零覆盖"）。
5. **`python -B build\_suite_vec.py v2166-c6-csr-kw`**：29 例（注意 shim 缺 `MrgSort*`，v2136 上也会报错 ⇒ 已知盲点）。
6. `_suite_vec` 之后才谈发炮；**同时盯 c3/c4/c5/c6 四格**（AGENTS §5 第 11 条：加代码会惩罚没碰的 shape
   ⇒ 必须与同夜基线逐格比）。

### 7.0 ⚠️ 门禁**必须派生**：`build/v2157_verify.py` 里写死了 v2157 的**错误期望**

这三处如果不改，新包会被门禁判红，而且红得**莫名其妙**（读数全对却 FAIL）：

| 位置 | 内容 | 为什么必须改 |
|---|---|---|
| `L214-215` | `if 'const int32_t qsMin = (kW && o1A) ? 0 : (int32_t)nqA;' not in KSRC: fails.append(...)` | 断言的是**旧字面量**；本修复改了它 ⇒ STATIC 必红 |
| `L713-715` | `legacy_kw = ...; if kw and not legacy_kw: exp = 0` | 这是 v2157"故意回退"的**期望值**：`kW` 非 legacy 形状被要求 `ok==0`。修复后它们**进臂**（`ok==40`）⇒ `ok != exp` ⇒ 每条都 FAIL |
| `L55-61` | `ROOT/PKG/KERNEL/HOST/OUTD` | 派生副本若放在 `build/c6_kw_fix/` 下，`ROOT` 少一层 ⇒ 找不到 `build/v2121_verify.py` |

> 注意：bench 里的**模型** `gate_model()`（`L292-293`）**本来就是对的**（它的 `kAny` 没有 `(k&7)==0`），
> 也就是说**门禁的语义模型一直是"kW 该进"，只是被 `exp = 0` 那三行豁免掉了**——
> 这反过来证明：作者当年的收缩是**对模型的妥协**，不是模型的选择。

本目录的 `make_poc.py` 已把这三处（外加两条 id 口径正断言）写成可复用补丁，
`build/c6_kw_fix/v2166_verify.py` 就是派生好的副本（可直接作为新包的 `build/v2166_verify.py` 起点）。

---

## 8. 性能：P0 够不够？不够再上 P1（建议独立成 `v2167`）

### 8.1 P0 的代价（可精确估计）
`kW` 的 `o0` 每行最多 `kk` 次标量 GM 存（相位非 0 时；`kk ≤ 63`，1/4 的行相位为 0 ⇒ 走 DMA）。
按本仓口径 **GM 标量存 ≈ 20~24 cycle/次**：

```
T_scalar ≈ nq · (0.75·kk) · 22 cycle      (nq = 本核行数 ≈ ceil(m/40))
```

| c6 假设 | `nq` | `kk` | 估算 |
|---|---|---|---|
| `m≈8192, k=9` | 205 | 9 | 205·6.75·22 ≈ **30 k cycle ≈ 21 µs** |
| `m≈8192, k=31` | 205 | 31 | ≈ 105 k cycle ≈ **75 µs** ← 偏贵 |
| `m≈163840, k=9` | 4096 | 9 | ≈ 610 k cycle ≈ **435 µs** ← 不可接受 |

⇒ **小 `m`/小 `k` 可以只发 P0；大 `m` 或大 `k` 必须配 P1。**
判题 c6 的 `m`/`k` 至今没测出来（AGENTS §0.3），所以 P0 的收益上界不确定——
但它对 `!kW`（含今天能进 CSR 的全部 c3/c4/c5）**零影响**，对 `kW` 是"错→对"或"回退→进臂"，
**方向单调不变差**，这一条足以支持先发 P0。

### 8.2 P1：周期掩码压实 + 三段落盘（母包 `v2136 L5168-5211` 的机制，已上机跑过）

`kW` 的 `o0` 批次是 **id 连续块** ⇒ 只差"把 `kk8` 跨步压成 `kk` 跨步"和"32 B 相位"。
用**母包已经验证过的 `GatherMask` 周期掩码**（`nwp = rst/gcd(rst,32)`、`pat[p>>5]`，`v2136` 原文）
把 `nb*kk8` 压成 `nb*kk`，再 `Cast` 成 int64，最后三段落盘：

```cpp
// 每核一次（kW 且 vecOut0）：周期掩码写进 u.msk（512 B = 128 word，够 (2048+31)/32 = 65 word）
//   保留 lane p ⇔ (p % kk8) < kk，周期 nwp = kk8/gcd(kk8,32) word
// 每批：
const uint32_t nT = (uint32_t)(nb * kk);
GatherMask(tmpI32, u.row32, maskU, true, (uint32_t)(nb * kk8), {1, 1, 0, 0}, nh);   // 压成 [0, nT)
PipeBarrier<PIPE_V>();
Cast(u.row64(), tmpI32, RoundMode::CAST_NONE, nT);
RadiusBlock64Out(gO0, a.o0, (int64_t)(q0 + tb) * kk, tmpI32, u.row64(), (int32_t)nT);
```

`RadiusBlock64Out`（新增 ≤ 20 行，与 `RadiusRow64Out` 同构，把"尾巴标量"扩成"头+尾标量"）：

```cpp
__aicore__ inline void RadiusBlock64Out(GlobalTensor<int64_t> gt, __gm__ int64_t *gp, int64_t off,
                                        const LocalTensor<int32_t> &src32,
                                        const LocalTensor<int64_t> &src64, int32_t n) {
    const int32_t ph = (int32_t)((((uint64_t)gp + (uint64_t)off * 8ull) & 31ull) >> 3);  // 0..3
    int32_t h = (ph == 0) ? 0 : (4 - ph); if (h > n) { h = n; }
    int32_t bd = (n - h >= 4) ? ((n - h) & ~3) : 0;
    if (bd > 0) {
        RPAD((off + (int64_t)h) * 8, (int64_t)bd * 8);
        DataCopyPad(gt[(uint32_t)(off + (int64_t)h)], src64[(uint32_t)h], {1u, (uint32_t)(bd * 8), 0u, 0u, 0u});
        SetFlag<HardEvent::MTE3_V>(0); WaitFlag<HardEvent::MTE3_V>(0);
    }
    if (h > 0 || h + bd < n) {
        SetFlag<HardEvent::V_S>(0); WaitFlag<HardEvent::V_S>(0);
        for (int32_t e = 0; e < h; ++e)        { gp[off + (int64_t)e] = (int64_t)src32.GetValue((uint32_t)e); }
        for (int32_t e = h + bd; e < n; ++e)   { gp[off + (int64_t)e] = (int64_t)src32.GetValue((uint32_t)e); }
        SetFlag<HardEvent::S_V>(0); WaitFlag<HardEvent::S_V>(0);
    }
}
```

- **UB 账**：`u.msk`（已有、阶段 6 死）、`u.tmp`（已有、构行后即死，做压实输出）、`u.row32`、`u.row64` ⇒ **零新增**。
- **每批代价**：1×`GatherMask`(≤2048 lane) + 1×`Cast` + 1×DMA + **≤6 次**标量 GM 存
  （`h ≤ 3`、尾巴 `≤ 3`；`kk%4==0` 或 `qa | nb` 时两者皆 0）。
- **仍不碰 32 B 规则**：DMA 基址按 `h` 对齐到 4 元素（=32 B），长度 `bd*8` 是 32 B 整倍数。
- `nh` 必须等于 `nT`（40 核逐批断言一次，探针 id 另开一个）：`nh != nb*kk` 说明掩码周期算错 ⇒ 立即回退。

**顺序建议**：P0 先发（正确性，风险≈0）；P1 单独成包，用 `--model`/40 线程矩阵把 `kW` 的 µs 读数与 P0 逐格比。
**不要把 P0+P1 塞进同一包**（AGENTS 远端规则 5：一个变体只改一件事）。

---

## 9. 不做的事（红线复述）

- 不动 `ops/radius/` 里任何已存在的包（本文所有锚点都是"读"出来的）；
- 不提交平台、不 `git add/commit`；
- 不引 GM scratch、不改 `workspace_bytes = 0`、不加 `PRINTF`/`getenv`；
- 不在 AICore 里写 `(float)(<无符号表达式>)`（本方案无此形态；`(int64_t)(q0+tb+r2)*kk` 全是有符号）；
- 不用 `Duplicate<int64_t>` / `And<>` / `Select(` / `CAST_FLOOR`（本方案一个都没用）；
- 不新增 `noinline`（本方案只加 `inline`，或干脆不加函数；`v2157` 已有 5 个 `noinline` 是上限口径）。

---

## 11. 本地实证（PoC 已完成，`build/c6_kw_fix/`，**未碰冻结包**）

> 做法：`make_poc.py` 把 `ops/radius/v2157-c6-csr-optc` **复制**到 `build/c6_kw_fix/pkg/`，
> 用 `patch_kw.py` 打上 §4.1 的 ①~⑥（`PKGROOT` 指向副本），再用派生门禁
> `build/c6_kw_fix/v2166_verify.py`（= `v2157_verify.py` + §7.0 的三处口径更新 + 两条 id 正断言）跑 68 例 40 线程矩阵。
> 复现命令：
> ```
> python -X utf8 -B build\c6_kw_fix\make_poc.py --rebench
> $env:PKG='v2166-c6-csr-kw'; $env:PKGROOT=(Resolve-Path build\c6_kw_fix\pkg).Path
> python -X utf8 -B build\c6_kw_fix\v2166_verify.py
> ```

**补丁体积**：kernel `320 408 → 321 260 B`（+852）、host `24 462 → 24 408 B`（−54）、
4 文件合计 **350 660 B**（红线 390 000，余量 39.3 KB）。`CRLF=0`、`noinline=5`、`workspace[0]=0`、
禁用 API 0 处、`(float)(<unsigned>)` 0 处、`syncAll()` 7 处（6 个外层 + `DD==2` 门内 1 个）全部保持。

### 11.1 关键读数：**原先错的三行变成了逐字节正确**

| case | n | m | k | 修复前（`NOTES.md` §6） | **修复后** |
|---|---|---|---|---|---|
| `c6-k9` | 8192 | 65536 | 9 | `A!=B`（KNOWN-LEGACY，行序按位置） | **`A==B` · `ok=40/40` · `nqsum=m` · `unw=0/0` · `aln32=0`** |
| `c6-k15` | 8192 | 65536 | 15 | `A!=B` | **同上全绿** |
| `c6-k31` | 8192 | 65536 | 31 | `A!=B` | **同上全绿** |
| `c6-k3/k4/k5/k7` | 8192 | 65536 | 3/4/5/7 | 被 `kAny` 排除 ⇒ 回退标量链 | **`A==B` · `ok=40/40`（新进臂且正确）** |
| `c6-k63` | 8192 | 65536 | 63 | `A==B`（`!kW`） | `A==B`（**逐格不变**） |
| `c6-k8/k32` | 8192 | 65536 | 8/32 | `A==B`（`!kW`） | `A==B`（**逐格不变**） |
| `g3…g15` ×(n=512/2048) | — | 随 k | `kW` 族 | 多数回退 | **全 `A==B` · `ok=40/40`** |

- **`kW` 大面积进臂且正确**：`kW` 形状里 `ok=40/40` 的行从 3 条（只剩 legacy 那 3 条错行）变成 **20+ 条**。
- **`!kW` 零回归**：`c6-k8/k32/k63`、`c4-k64-f32`、`c5-d2-k64` 逐格 `A==B`，与 v2157 读数同。
- **29 例 us4 基准矩阵 @ `bn∈{1,40}`（58 条）：`diff != 0` 的 **0** 条** ⇒ c3/c4/c5 逐字节回归门通过。
- **模型段**：52 组形状里 **37 组进臂且全部不变式成立**，其余 40 核一致回退（`Σnq == m` 恒等）。

### 11.2 剩下 6 条 `MODEL-OPTIMISTIC` 是什么（**不是回归**）

```
c6-k2 / g2-n512 / g2-n2048 / b-m4096-k3 / b-m5120-k3 / d-n2048-k3-r20
```
六条全是 `eq=True, ok=0/40, nqsum==m, unw=0/0, viol=0, aln32=0`：
**模型认为装得下、内核 40 核一致回退，两边输出逐字节相同**。
根因是**容量**而不是口径：模型允许查询面溢进 `o1`（`qs < nqA`），而 §4.2 把 `qsMin` 钉成 `nqA` 后不再允许。

> ⚠️ 也就是说：v2157 在这六条上会**溢进 `o1` 并进臂**，而那正是 §4.2 里那条"阶段 5 的 `o1` 行写踩掉别核
> 还在读的 `gQJ/gCN`"的竞态 ⇒ 本修复把"可能错"换成"确定对但慢"。
> 想把这六条救回来，只有两条路（**都不建议塞进 v2166**）：
> ① 在阶段 5 的 `o1` 行写前加一道 `syncAll()`（屏障数 6→7，且必须仍在最外层）——风险中等；
> ② 压 `pcap` 让 `plA` 变小——会伤到所有形状。
> 先让它们回退是**正确的取舍**（`AGENTS` §5 第 6 条：一个 WA 不是速度数据点）。

### 11.3 负对照给了"新分支真的执行了"的插桩证据

负对照把 `RadiusRow64Out` 里的 `RPAD(..., hd*8)` 强制短 8 B，要求探针 24 点亮（`resid==24`）：

| case | k | 结果 | 说明 |
|---|---|---|---|
| `c6-k5` / `c6-k7` / `c6-k9` / `c6-k63` | ≥4 | **`fired=1`、`resid=[24]`** | `kW` 的 `o0`/`o1` 行写**真的走到了 DMA 分支** ⇒ 那条新循环确实在跑（`AGENTS` §9 ⑳ 要求的执行计数） |
| `c6-k3` | 3 | `fired=0` | **结构性无 DMA**：`kk*8 = 24 < 32 ⇒ hd = ((n*8)&~31)>>3 = 0`，助手整行走标量存 ⇒ 这类形状本来就没有 32 B 风险 |

（v2157 的门禁把 `kW` 非 legacy 例子的 `expect_fire` 恒置 `False`，所以这条证据以前一直是死的。）

### 11.4 结论

```
RESULT: PASS  (静态红线 0 / 门镜像一致 / 6 道屏障 / 模型 40 核不变式全过 / A==B 逐字节 /
               ok 与模型逐形一致 / nqsum==m / unwritten=0 / viol=0 / aln32=0 /
               负对照 resid=24 / us4 29×2 全等)
```
46 个形状 `ok=40/40`；7 条 `MODEL-OPTIMISTIC`（容量回退，逐字节仍 `A==B`，含 `!kW` 的稠密 `d-n2048-k8-r20`）；
`KNOWN-LEGACY` **归零**（v2157 里那三条错行已消失）。

**P0 可以发。** 它把 `kW` 的形状从"错行 / 拒之门外"变成"进臂且逐字节正确"，
`!kW`（含 c3/c4/c5 全部）与 58 条 us4 基准逐字节不变，`kAny` 放开后 40 核准入仍严格一致。
风险面只有一处需要盯：`kW` 的 `o0` 现在是**逐行标量+部分 DMA**，成本 ≈ `nq·0.75·kk·22 cycle`
（§8.1 表），大 `m`/大 `k` 时靠 P1 收。

---

## 12. 落地记录（2026-12-02 03:04–03:11）

| 步骤 | 结果 |
|---|---|
| 落包 | `ops/radius/v2166-c6-csr-kw/`：`op_kernel/radius.cpp` **321 260 B** `md5=77bbd5b991c6`、`op_host/radius.cpp` **24 408 B** `md5=fb8dd3c10cf2`、`radius_tiling.h` `1036a1500402`（未改）、`tiling_key_radius.h` `afada4ae46bf`（未改）、`NOTES.md`（重写）。四文件合计 **350 660 B**、`CRLF=0` |
| 门禁落地 | `build/v2166_verify.py`（默认 `PKG=v2166-c6-csr-kw`、`OUTD=build/v2166_verify_out`，支持 `PKG=`/`PKGROOT=` 覆盖） |
| 对真包实跑 | **`RESULT: PASS`** —— 静态红线 0 / 门镜像一致 / `noinline=5` / `workspace[0]=0` / 禁用 API 0 / 6 道屏障 / `pCN[(uint32_t)qi]=5` / `RadiusRow64Out(gO0,…)=1` / 模型 40 核不变式全过 / `A==B` 逐字节 / `nqsum==m` / `unw=0/0` / `aln32=0` / 负对照 `resid=24` / us4 29×2 全等 |
| 冻结包 | `v2157-c6-csr-optc` 四文件 md5 与开工时**逐字节相同**（`29a9080a0dd2` / `3308c23d2c09` / `1036a1500402` / `afada4ae46bf`），`NOTES.md` 未动 |
| `check_scope.py --check` | **FAIL，但与本包无关**：该工具锚在 **2026-11-23T21:49** 的快照，而本仓今天在 `main`（快照记的是 `overnight/radius-overnight-1121`）、HEAD 已前进 1 个提交（`cc2792ecab`，3319 文件）、另有 **21 235** 条"越界"全部来自 9 天里累积的 `build/**`（含 `AGENTS.md`/`README.md`/`build/research/f2/**` 等 11-23 之后就改过的文件）。**日志里 `v2166` / `v2157` / `c6_kw_fix` / `v2166_verify` 0 命中**，`[WARN] 新变体包缺 NOTES.md` 也没有 v2166 ⇒ 本包没有被判越界。 |
| 替代合规证明 | ① 我零 `git` 动作（无 add/commit/checkout/stash/reset）；② 新文件全落在允许区 B（`ops/radius/vNNN-*`）与 C（`build/**`）；③ `git status` 里两处 tracked 改动 `build/radius_half.cpp`（12-01 22:23）、`build/shots_pending.tsv`（12-02 02:44）**mtime 早于我的第一次写入（03:04:20）**，非本会话所为；④ 冻结包 md5 已逐一核对 |

> ⚠️ **本机环境坑（会咬到每个 agent）**：`GIT_CONFIG_COUNT=10` 存在但 `GIT_CONFIG_KEY_*` 全缺 ⇒ **任何** `git`
> 调用都报 `error: missing config key GIT_CONFIG_KEY_0` / `fatal: unable to parse command-line config`。
> 修法（只影响单个进程，不改仓库）：`Get-ChildItem Env: \| Where-Object { $_.Name -like 'GIT_CONFIG_*' } \| ForEach-Object { Remove-Item ("Env:" + $_.Name) }`。
> 之前 `git status` / `check_scope.py` 的失败都是这个，不是仓库坏了。

---

`build/c6_kw_fix/patch_kw.py`（本文同目录）—— 逐处锚点替换 + 计数断言 + `CRLF==0` 自检 +
字节数对比，`PKG=<新包名> python -X utf8 -B build/c6_kw_fix/patch_kw.py` 一次落完 §4.1 的 ①~⑥。
脚本**拒绝**目标是 `v2157-c6-csr-optc`（冻结包保护）。

## 附录 B：复核锚点清单（给 review 用）

| 事实 | 位置 |
|---|---|
| `kAny` 收缩 | `op_kernel/radius.cpp:3992-3993` / `op_host/radius.cpp:126-129` |
| `kW` / `kAln` / `qa` 定义 | `op_kernel/radius.cpp:4000-4001, 4032-4034` |
| 行区间与 `nqMax` | `op_kernel/radius.cpp:4035-4045` |
| 容量搜索（`qsMin` / `qInO0`） | `op_kernel/radius.cpp:4133-4143` |
| 平面布局（`gQJ/gCN ⊆ o0`） | `op_kernel/radius.cpp:4169-4183, 4206-4217` |
| `pCN` 五处 | `op_kernel/radius.cpp:4993, 5099, 5159, 5204, 5234` |
| 阶段 6 开场读 `gCN` | `op_kernel/radius.cpp:5247-5249` |
| `vecOut0` 构行（行号=位置） | `op_kernel/radius.cpp:5295-5319` |
| 死码 `else` + 残值 `u.qif` | `op_kernel/radius.cpp:5320-5340`（`5326` 是那处读） |
| `o0` 整块落盘（位置） | `op_kernel/radius.cpp:5346-5348` |
| `RadiusRow64Out` | `op_kernel/radius.cpp:3945-3965` |
| `csr_legacy` 的 `kW` 支 | `op_host/radius.cpp:115-121` |
| 母包同形缺陷（对照） | `v2136-c2-thin-unlock/op_kernel/radius.cpp:5168-5211` |

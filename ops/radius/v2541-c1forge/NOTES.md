# v2541-c1forge

**一句话**：在薄路径 `RadiusSmallDirect` 与入口 `radius()` 上**净删 10 条已发的串行 op**
（12→6 次入口 tiling 取数、4→1 条预填 `Duplicate`、4→3 条 `qv` 装配），
假设判题机按**条数**给一条串行 op 计价（宽度无关的 73 cycle 地板）⇒ c1 的 µs 应当变短。

- **未发炮**（sid：未发）。本包只做到"两门全绿 + 主机自检"，设备侧一律 `[UNVERIFIED]`。
- 作者：c1forge（单格突击，目标格 = **c1**）。

---

## 1. 血统与逐文件 md5

| 文件 | 父包 `v2523-c4dbl` md5 | 本包 `v2541-c1forge` md5 | 改了吗 |
|---|---|---|---|
| `op_kernel/radius.cpp` | `4fa010aeff5dc90dec3d899bebf56e37`（349 317 B / 6 215 行） | `2694f2d0c601ab004cdf743a98da3601`（354 805 B / 6 286 行） | **改了** |
| `op_host/radius.cpp` | `3a9117f4cbec71b55c9dc38203abcd38` | `3a9117f4cbec71b55c9dc38203abcd38` | 否（逐字节同） |
| `op_kernel/radius_tiling.h` | `1036a15004028cf2b3069319c56a7618` | `1036a15004028cf2b3069319c56a7618` | 否（逐字节同） |
| `op_kernel/tiling_key_radius.h` | `afada4ae46bf3485043760dd0bd40bde` | `afada4ae46bf3485043760dd0bd40bde` | 否（逐字节同） |

- 字节增量 **+5 488 B，全部是注释**（新代码只有一条 `if` 判断 + 六条 8 B 取数替换十二条第 4 B 取数）。
- 提交面体检：`CRLF = 0`、裸 `CR = 0`、控制字符（除 `\n\t`）= 0、`U+FFFD = 0`；
  单文件 **354 805 B < 390 KB**；`op_host` 未动 ⇒ `workspace` 仍为 0、`tiling->spin` 仍恒 0。
- 父包八格读数（判题机）：c1 **6.887** / c2 7.000 / c3 66.439 / c4 415.463 / c5 196.578 / c6 184.527 / c7 7.300 / c8 7.240，均分 38.02。

---

## 2. 唯一变量

> **变量 = 已发串行 op 的「条数」，不改字节数、不改算法、不改任何形状常量。**

一句话依据：`LEDGER_1205` §3.2 的价格律是
`每条向量 op 的价 = max(73 cycle, 字节数 / 231.5)`，`AGENTS.md` §0.7 第 5 条又把它写成
"税按每查询/每（查询,块）净增的**串行操作数**计，不按字节"。
⇒ 在 `≤ 231.5 × 73 = 16 901 B = 4 225 lane` 以下，**一条 op 的价与它铺多宽无关**。
⇒ 同一个字节量，换成更少的 op 就是纯赚。三个站点都只做这件事。

### 站点① `op_kernel/radius.cpp` **L6094 – L6136**（入口 tiling 取数，每核一次）

改前（父包 L6049 – L6065，逐字）：

```cpp
const __gm__ uint32_t *tg = reinterpret_cast<__gm__ uint32_t *>(tiling);
tvN    = tg[0];
tvM    = tg[1];
tvD    = tg[2];
tvK    = tg[3];
tvBx   = tg[4];
tvBy   = tg[5];
tvFp16 = tg[6];
tvIgn  = tg[7];
union { uint32_t u; float f; } cvR2;
cvR2.u = tg[8];
tvR2   = cvR2.f;
union { uint32_t u; float f; } cvR;
cvR.u  = tg[9];
tvR    = cvR.f;
tvSpin = tg[10];
tvQblk = tg[11];
```

= **12 次 4 B GM 标量读**。

改后（本包，同一 48 B 块，成对读）：

```cpp
if ((((uint64_t)(uintptr_t)tiling) & 7u) != 0u) {
    /* ↑ 非 8 B 对齐时，逐字保留父包的 12 次 4 B 读，一字未改 */
} else {
    const __gm__ int64_t *tg8 = reinterpret_cast<__gm__ int64_t *>(tiling);
    const uint64_t w0 = (uint64_t)tg8[0];   // 槽 0(n) | 槽 1(m)
    ...                                      // w1..w5 同形
    tvN    = (uint32_t)(w0 & 0xFFFFFFFFULL);
    tvM    = (uint32_t)((w0 >> 32) & 0xFFFFFFFFULL);
    ...
}
```

= **6 次 8 B GM 标量读**（对齐路由），否则退回 12 次 4 B 读（与被改前一模一样）。

**为什么每一对槽位必在同一个 8 B 窗口**：本函数 L6008 – L6020 的 12 条
`static_assert(__builtin_offsetof(RadiusTilingData, …))` 已把
`n=0 / m=4 / d=8 / k=12 / bx=16 / by=20 / isFp16=24 / ignoreSame=28 / r2=32 / r=36 / spin=40 / qblk=44`
钉死，而 L6008 又钉了 `sizeof(RadiusTilingData) == 48u` —— 相邻两槽恒差 4 B，
故槽 `2i`/`2i+1` 恰好占满 `[8i, 8i+8)`。这是**编译期已证**的，不是运行时假设。
`r2`/`r` 是浮点槽，但本块只做位重解释（`union { uint32_t u; float f; }` 这条写法**父包本来就在用**，
同样依赖小端），没有任何 `unsigned ↔ 浮点` 强转 ⇒ 不吃 `AGENTS.md` §4 第 7 条那条禁令。
取数形态也不是新原语：`__gm__ int64_t` 标量读在本文件有活体消费者（`a.px[…]` / `a.py[…]`，
标量支 L3296 – L3314、segA 支 L2747 – L2756）。

### 站点② `op_kernel/radius.cpp` **L2711 – L2718**（尾部空槽预填，每批一次）

改前（父包 L2686 – L2698 的循环体，逐字）：

```cpp
for (int32_t t = 0; t < rem; ++t) {
    if (!batchMask) { PipeBarrier<PIPE_V>(); CompareScalar(mk8, d2[t * asw], a.r2, CMPMODE::LE, al); PipeBarrier<PIPE_V>(); }
    if (!segA) {
        Duplicate(tmpf[t * asw], -1.0f, kk8i);   // 尾部空槽 -1（只 kk8 格，1 repeat/查询）
    } else {
        Duplicate(cS[(uint32_t)((q0 + (int64_t)t) * kk8)], -1.0f, kk8i);
    }
}
```

= **`rem` 条**窄 `Duplicate`。

改后（本包）：

```cpp
if (!batchMask) { for (int32_t t = 0; t < rem; ++t) { /* CompareScalar 循环逐字保留 */ } }
if (!segA) {
    Duplicate(tmpf, -1.0f, (int32_t)(rem * asw));      // 1 条，覆盖 rem 段
} else {
    for (int32_t t = 0; t < rem; ++t) { /* cS 预填逐字保留 */ }
}
```

= **1 条**宽 `Duplicate`。判题格 c1 的 `rem` **= 4**（`nq = 4 = Tb`，一整批）⇒ 4 → 1。

- **逐位等价**：`tmpf[t*asw + i]` 对 `i ∈ [0, kk8)` 是
  `Adds(cS[rowOff], tmpf[t*asw], 0.0f, kk8i)`（L2731，纯位拷贝）的唯一读取窗口，
  而 `[t*asw, t*asw+kk8) ⊂ [t*asw, (t+1)*asw)` ⊆ 新写入的整段 ⇒ 被读的那 `kk8` 格全是 `-1.0f` 的同一个位型；
  `kk8` 之后那些格随后被 `GatherMask` 覆写，多填它们不改任何输出位。
- **为什么不越界**：`rem ≤ Tb = min(4, NBB/as)` ⇒ `rem*asw ≤ Tb*as ≤ NBB = 4 096` = `tmpf` 的容量
  （L2587 `LocalTensor<float> tmpf(TPosition::VECCALC, oTT, NBB)`）；`asw = as = ceil256(al)` 是 256 的倍数 ⇒ 起点 0、长度都满足 32 B 粒度（`AGENTS.md` §4 第 1 条）。
- **为什么不与掩码打架**：`mk8` 在 `oMK = 0`、`tmpf` 在 `oTT = 41 472`，两块不相交 ⇒ 先把 `CompareScalar` 全做完再预填，既无 RAW 也无 WAW。
- ⚠️ 这**不是**被父包 L2684 – L2685 注释否掉的 v2068：那版把预填长度取成 `tl`（每查询白填 `tl` 格、**条数一条没省**）；
  本包长度 = `rem*asw`、条数 `rem → 1`。

### 站点③ `op_kernel/radius.cpp` **L2848 – L2854**（`qv` 装配，每核一次）

改前（父包 L2816 – L2818，逐字）：

```cpp
for (int64_t q = 0; q < nq; ++q) {
    Duplicate(qv[(uint32_t)(q * kk8)], (float)(int32_t)(qs0 + q + 1), (uint32_t)kk8i);
}
```

= **`nq` 条**窄 `Duplicate`。

改后（本包）：

```cpp
Duplicate(qv, (float)(int32_t)(qs0 + 1), (uint32_t)kk8i);
for (int64_t sp = 1; sp < nq; sp <<= 1) {
    const int64_t cnt = ((nq - sp) < sp) ? (nq - sp) : sp;
    PipeBarrier<PIPE_V>();
    Adds(qv[(uint32_t)(sp * kk8)], qv, (float)(int32_t)sp, (int32_t)(cnt * kk8));
}
PipeBarrier<PIPE_V>();
```

= **`1 + ceil(log2 nq)` 条**。判题格 c1 的 `nq ∈ {3,4}`（`m = 75`、`blockDim = 20`）⇒ `nq = 4` 时 4 → 3，`nq = 3` 时 3 → 3（不变）。

- **逐位等价**：`qv[q*kk8 + i]` 恒为 `(float)(int32_t)(qs0 + q + 1)` = "段号 + 同一常数"，是**等差**的
  ⇒ 第 `q` 段 = 第 0 段 + `q`。`qs0 + q + 1 ≤ m ≤ 2^20 ≪ 2^24` ⇒ 这些浮点加**逐位精确**，
  写进去的位型与父包那条 `Duplicate` 完全相同。
  倍长写法里源段恒在目的段之前、`cnt ≤ sp` ⇒ 目的区间 `[sp*kk8, (sp+cnt)*kk8)` 与源 `[0, cnt*kk8)` 不相交。
- `nq == 1` 时循环不进 ⇒ 逐字退化成父包那 1 条 `Duplicate`。
- `1 + ceil(log2 nq) ≤ nq` 对一切 `nq ≥ 1` 成立 ⇒ **任何形状都不会变多**。

### 2.4 为什么三处合并成一炮（以及它们其实可拆）

三个站点**彼此独立、可以单独拿掉任何一个**——这一点不藏着。合并的唯一理由是：
它们验的是**同一条假设**（"一条串行 op ≈ 73 cycle、与宽度无关"），
而按 `AGENTS.md` §0.6，一发额度只该买一次对这个量的回答；三个站点各自只值 −0.04 ~ −0.24 µs，
拆开发就得排三次队、花三发。三者又都是**逐位等价变换**（无交互风险、无叠加副作用），
所以"分开测"除了多花额度不增加任何信息。
**反证后果也说清**：若判题机给出的是"条数不吃紧"的负结果（§8 的反证线），
那么这三个站点应当**一起判死**，不是逐个再试。

---

## 3. 成本核算（数条数，不数字节）

时钟按 1.8 GHz（1 cycle ≈ 0.5556 ns）。

| 站点 | 位置 | 条数 改前 → 改后 | 省 | 单价 | 省 cycle | 省 µs |
|---|---|---|---|---|---|---|
| ① | `radius()` 入口取数 | 12 → 6 | **−6** | 73 cycle（GM 标量读） | −438 | −0.243 |
| ② | `tmpf` 预填 | 4 → 1 | **−3** | 73 cycle（向量 op 地板） | −219 | −0.122 |
| ③ | `qv` 装配 | 4 → 3 | **−1** | 73 cycle（向量 op 地板） | −73 | −0.041 |
| | **合计** | | **−10** | | **−730** | **−0.406** |

**新增的成本也记账**（不许只算收益）：

| 新增项 | 量 | 价 | 记 |
|---|---|---|---|
| ① 的 8 B 对齐判断（`ptrtoint` + `and` + 分支） | 每核 1 次，3 条标量 op | ≈ 3 cycle | +0.002 µs |
| ③ 多出的 `PipeBarrier<PIPE_V>` | `ceil(log2 nq) − 1 = 2` 道（`nq=4`） | 1.04 cycle/道（`FACTS` §24 律 1） | +0.001 µs |
| 源码体积 | +5 488 B（**全是注释**） | 税按串行 op 数计不按字节 | 0 |
| ② 在 `rem = 1` 时的宽度变化（32 lane → `as` = 512 lane） | 1 条 op，lane 数 +480 | 仍 < 16 901 B ⇒ **仍是 73 cycle 地板** | 0 |

**净账：−725 cycle ⇒ −0.403 µs**（模型口径）。

**宽度到底免不免费，也做了双向核**：如果真实价是"发行 + lane/64"而不是纯地板，账仍是负的——

- ②（`rem=4`）：改前 `4 × (73 + 32/64) = 294`；改后 `1 × (73 + 2 048/64) = 105` ⇒ **−189 cycle**，仍是赢。
- ③（`nq=4`）：改前 `4 × (73 + 0.5) = 294`；改后 `(73+0.5) + (73+0.5) + (73+1) = 221` ⇒ **−73 cycle**，仍是赢。
- ①：与宽度无关。

⇒ "减条数"的收益不依赖"宽度完全免费"这个强假设。

---

## 4. 预期收益（三种单价口径，两列）

基准 `tbest(c1) = 5.130`、父包 `t(c1) = 6.887` ⇒ 单格 57.92、均分 38.02。
`score = 100 / (1 + ln(t/tbest)/0.405465)`，均分 = 单格 / 8。

| 单价口径 | 依据 | Δµs(c1) | 改后 µs | 单格 | **Δ均分** |
|---|---|---|---|---|---|
| **73 cycle/op**（模型） | `LEDGER_1205` §3.2 + `OPLAW` §2（v886 的 68/78、celltab 的 73.4） | **−0.403** | 6.484 | 63.39 | **+0.68** |
| **48 cycle/op**（实测锚） | v2522 换掉的那次 GM→UB 往返实测 +0.32 µs ÷ 12 次读 ≈ 48 cycle | −0.265 | 6.622 | 61.37 | **+0.43** |
| **40 cycle/op**（prep 反推） | `v2488-prepfloor` 的 prep 段 ≈ 40 cycle/op | −0.221 | 6.666 | 60.76 | **+0.36** |
| **悲观**（GM 读被 MTE2 掩盖 ≈ 免费，V op 40 cycle） | 只有 ②③ 的 4 条兑现 | −0.086 | 6.801 | 58.97 | **+0.13** |

**报账取中心值：Δµs ≈ −0.25（区间 −0.09 … −0.40），Δ均分 ≈ +0.40（区间 +0.13 … +0.68）。**

⚠️ **诚实标注**：中心值 **+0.40 在 +0.5 的发炮判据线之下**，只有模型口径 +0.68 在线之上。
这一炮"骑在判据线上"，发不发由 lead 定；本包不含任何凑数探针，方向（少发 op）是确定的，
不确定的只有每条 op 的实价。

---

## 5. 门禁（两道，都是原文输出）

> **并发警告（已按 lead 的提醒处理）**：`run_suite.py` 把 TU / exe / 逐例 dump 全写进**同一个**
> `build/v2202_suite/_out/`，并在结尾 `for f in os.listdir(OUTD): os.remove(…)` **整目录清空**（L599–L602），
> 且 `_tu_unit.cpp` / `_unit.exe` 是**跨包固定的文件名**（L279–L280）
> ⇒ **多 agent 同时跑门禁会互相删文件**（另一格刚因此 `PermissionError` 崩在 `_out\…txt`）。
> 下面这两段输出取自**单独一次干净复跑**（`build/c1forge2541/final_gateA.txt`、
> `final_gateB.txt`），并对两份日志做了脏标记扫描：
> `Traceback|PermissionError|FileNotFound|FAIL` **命中 0 条**。
> 本轮早先那两次 PASS 已作废、不再引用。

**门禁 A**：`python -X utf8 -B build\v2202_suite\run_suite.py v2541-c1forge`

```
用例 34/34 PASS
排序链覆盖: Sort32>0 的用例 11 个；MrgSort>0 的用例 11 个；RadiusSortPoolG>0 的用例 11 个
最强一发: csr-c3-d2k64-f16         Sort32 348 次 / 185920 proposal；MrgSort 2099 次 / 505920 proposal
单元自检(Sort32/MrgSort 语义, 绕过 kernel): PASS  编译 0.43 s + 运行 0.15 s
总编译 14.38 s + 总运行 2.10 s
RESULT: PASS
```

**门禁 B**：`python -X utf8 -B build\uslean2\harness_uslean32.py v2541-c1forge --bns=40`

```
用例 102/102 PASS（golden 整表 == + 逐核 ok=B/B + 派生分区无缝 + 薄路 Σnq==m）  总运行 3.8 s
RESULT: PASS  （4.0 s）
```

薄路计数器（判题拓扑 `bn=40`）：**102 例里 88 例进了薄路径**且
`Σnq == m` 逐例成立；14 例 `ok=0` 是设计内的回退
（`r0-n128` 因 `r=0` 的整段早退，`bound-n2049`/`bound-n4096`/`big-*` 因 `n > 2048` 被薄路闸拒，
`seg-*` 因 `segA`/多批被拒）。

### 5.1 每个站点**在哪几道门里真的跑了**（这是本包最要紧的一张表）

| 站点 | 门禁 A（34 例） | 门禁 B（102 例，`bn=40`） | 依据 |
|---|---|---|---|
| ① 入口取数（`radius()`） | **不编译、不执行** | **不编译、不执行** | `[CORE-END]` 在本文件 **L5818**，而 `radius()` 在 **L6022 起** ⇒ `extract_core` 取不到它；`run_suite` / `harness` 都只编译 `[CORE-BEGIN]…[CORE-END]` |
| ② `tmpf` 预填 | **不实例化、不执行** | **88/102 例真执行** | 门禁 A 的驱动 `build/research/2dtile/drv.cpp` 调 `RadiusRunRange<DD,FP16>(a)`，第 3 个模板参 `SMALL_US` 默认 **false** ⇒ `if constexpr (SMALL_US)` 把薄路径**编译期剔除**；门禁 B 用 `rs.INJ` 把那个锚点改成无条件块（harness L73–L79）⇒ 判题机语义 |
| ③ `qv` 装配 | **不实例化、不执行** | **88/102 例真执行** | 同上 |

**站点①的替代证据（主机自检，不是设备实测）**：
`build/c1forge2541/mk_site1_hostcheck.py` 把 `op_kernel/radius.cpp` **L6094 – L6136 原文**剪贴成
一个 `__gm__` 定义为空宏的 g++ TU（`build/c1forge2541/site1_hostcheck.cpp`），
`g++ -std=c++17 -O2 -Wall -Wextra` **零警告零错误**，运行结果：

```
OK 20000 次 8 B 路 + 20000 次 4 B 路，十二槽位全部逐位相同
```

⇒ 证明了：(a) 这段代码是合法 C++（作用域、`uint64_t` 移位、两处同名 `union`、`uintptr_t` 强转都对）；
(b) 12 个槽位**在所有 32-bit 位型下（含 ±0/denormal/inf/NaN 的位型）逐位还原**；
(c) 非对齐回退路径返回同一组值。
⇒ **没有**证明：AICore 对 8 B GM 标量读只发一条 load；也没有证明设备上 tiling 指针一定是 8 B 对齐
（这一点由 §2 站点① 的 `static_assert` 链 + 运行时 `& 7u` 守卫兜住，**不靠假设**）。
（MinGW 无 `libubsan` ⇒ 无法用 UBSan 区分"非对齐时是否误走 8 B 路"；
该分支选择是 `(ptr & 7) != 0` 这几字符本身的语义，只能靠读。）

### 5.2 站点②③ 在各本地用例上跑成什么样

判题格 c1 的关键形状 `nq = 4 ⇒ rem = 4`（一整批）在本机 102 例里只有 **`ign-n200`**
（`n=200, m=200, d=2, k=32, f16, bn=40` ⇒ 每核 `nq = 5`，首批 `rem = 4`、次批 `rem = 1`）打得出来：

| 本地用例 | `m` | 每核 `nq` | 站点② | 站点③ |
|---|---|---|---|---|
| `ign-n200` | 200 | 5（4 + 1） | `rem = 4` **真跑**（宽 Duplicate 4 段）+ `rem = 1` | `nq = 5` ⇒ 1 + `Adds(1)` + `Adds(2)` + `Adds(1)` = 4 条（改前 5 条） |
| `ign-n128` | 128 | 3 / 4 | `rem = 3` / `rem = 4` | `nq = 3`（不变）/ `nq = 4`（4 → 3） |
| `full-n128` / `sp-*-m75-*`（12 例） | 75 | 1 / 2 | `rem = 1` / `rem = 2` | `nq = 1`（退化）/ `nq = 2`（不变） |
| `sp-*-m42-*`（12 例） | 42 | 1 / 2 | 同上 | 同上 |
| `sp-*-m20-*`（12 例） | 20 | 1 | `rem = 1` | `nq = 1`（退化） |

⇒ **`rem = 4`（c1 的真实批宽）与 `nq = 5`（奇数、大于 4）都在本机被真跑过并且 golden 逐字节相同**；
门禁 B 的 `薄路 Σnq == m` 逐例硬判据同时证明分区没有被改动。

### 5.3 变异体自证（"门绿只证明别处没动" ⇒ 必须把改动改错，用例得掉）

三个变异体各自把一处站点改坏，跑完立刻从
`build/c1forge2541/pristine_radius.cpp`（md5 `2694f2d0…`）原样拷回并复核 md5。

| 变异体 | 改坏什么 | 门禁 A | 门禁 B | 结论 |
|---|---|---|---|---|
| **MUT-A** | 站点② 合并后的 `Duplicate(tmpf, -1.0f, rem*asw)` ⇒ `-2.0f` | **34/34 PASS**（薄路未实例化） | **16/102 PASS / RESULT: FAIL**，`q0[s0] got(-2,-2) gold(-1,-1)` | 站点② 真执行且值到输出 |
| **MUT-B** | 站点③ 基段 `(qs0 + 1)` ⇒ `(qs0 + 2)`（`qi` 整体 +1） | —（同 A 的理由） | **49/102 PASS / RESULT: FAIL**，`q0[s0] got(1,965) gold(0,965)`、`q8[s0] got(9,276) gold(8,276)` | 站点③ 真执行、逐位精确 |
| **MUT-C** | 站点① `tg8[0]` ⇒ `tg8x[0]`（**未声明标识符，纯编译错误**） | **34/34 PASS** | **102/102 PASS** | **两道门都不编译 `radius()`** —— §5.1 的盲点从"推断"变成"实测" |

MUT-A 同时把 §5.1 里"门禁 A 不实例化薄路径"这条从论证变成了实证：
两个变异体在门禁 A 上都是 34/34 全绿，在门禁 B 上分别掉 18 例与 53 例。
MUT-C 是本包**唯一一条真正的风险证据**：入口里写一个不存在的名字，两门照样全绿
⇒ 站点① 的"能不能编译"在设备之前**没有任何本地护栏**，只有 §5.1 那段 g++ 主机自检顶着。

---

## 6. 为什么另外 7 格不受损（逐格）

`SMALL_US` 由 host L64–L65 决定：`wide_axis = (n >= 8192) || (m*k >= 65536)`、`SMALL_US = wide_axis ? 0 : 1`。

| 格 | 走哪条路 | 站点② | 站点③ | 站点① | 结论 |
|---|---|---|---|---|---|
| **c1**（n=476, fp32, D=3） | `RadiusSmallDirect<3,false>` | `rem=4` ⇒ −3 op | `nq=4` ⇒ −1 op | −6 load | **本炮的目标格** |
| c2（fp32, 多批） | `RadiusSmallDirect<2,false>` | 同样 `rem ≤ 4 ⇒ 条数只减不增` | `1+⌈log2 nq⌉ ≤ nq` 恒成立 | −6 load | 只可能变快或中性 |
| c7（fp16, D=3, n≈424） | `RadiusSmallDirect<3,true>` | 同上 | 同上 | −6 load | 同 c1 |
| c8（fp16, D=2, `by>1`） | `RadiusSmallDirect<2,true>` | 同上 | 同上 | −6 load | 同上 |
| c3 / c4 / c5 / c6（ms 四格） | `SMALL_US = 0` ⇒ 薄路径**编译期不存在** | 0 | 0 | −6 load | 只吃站点①（t ≤ 415 µs 时 ≤ 0.5%，噪声内），**结构不变** |

三条"不会变慢"的硬理由：

1. 站点② 的宽度上限 `rem*asw ≤ NBB = 4 096` lane = 16 384 B < `231.5 × 73 = 16 901 B`
   ⇒ **合并后的那一条仍然落在 73 cycle 地板**，对任何形状都不比原来的 `rem` 条贵。
2. 站点③ 的条数 `1 + ⌈log2 nq⌉ ≤ nq` 对一切 `nq ≥ 1` 成立 ⇒ 不可能变多。
3. 站点① 是同一个 48 B 块、同样 12 个槽位，只是取数宽度变了；非对齐时逐字退回父包。
   ⇒ 对 ms 四格只是"少 6 条入口标量读"，没有新增分支以外的东西。

**已知未知**：c3–c6 的 `SMALL_US = 0`，本包对它们的唯一影响是站点①（`radius()` 里、无条件编译），
量级 ≤ 0.5% 且低于各格噪声 ⇒ 报账时**不承诺** ms 四格有任何增益。

---

## 7. 已封方向自查（本包不碰）

- 不碰造表（12 条 `Adds<int32>` / 3 条 `Gather` / 3 条毒 `Duplicate`）——`LEDGER_1205` §3.5 已闭。
- 不碰 12 条窄 `Adds`、不碰 `Muls<int32>`、不碰 `int↔float Cast`、不碰 UBB 布局、不碰 `blockDim`/`B`/`Tb`/`as`/`al`。
- 不碰写端（2 条 `Cast` + 2 条 `DataCopyPad`）、不碰魔数链的 5 条算术（只动它**前面**装配 `qv` 的那几步）。
- 不碰 `op_host`（`workspace = 0`、`spin = 0` 原样）、不碰 `tiling_key_radius.h`。
- 无形状硬编码：三处只用 `rem` / `nq` / `kk8` / `as` 这些**运行期已有变量**，没有 `if (n == …)`。

---

## 8. 预登记判据（发炮前写死，事后按这个判）

`tbest(c1)` 以 `build\_read_shot.py` 当场打印的那套为准（下表按 5.130 写，实测换了就按同式重算）。

**确认（三站点全部成立）**
- c1 判题 µs **≤ 6.83**（即至少 −0.05 µs，是 c1 ±0.05 噪声的 1 倍以上），且 8/8 Pass；
- 且 c2 **不劣于 +0.18 µs**（c2 是全表最灵敏的窗口计，`AGENTS.md` §0.6）；
- 且 c3–c6 逐格在各自噪声内（c4/c5/c6 允许 ±0.5%）。

**半确认（只兑现了一部分条数）**
- c1 ∈ (6.83, 6.94] ⇒ 单价低于 48 cycle/op ⇒ 本族降级为"低价杠杆"，
  只值得在**已经要改薄路径**的包里顺手带上，不再单独发。

**反证（整族判死）**
- c1 **≥ 6.94**（+0.05 以上，与 v2522 的 6.890 → 6.887 同类量级）⇒ "**按条数计价**"在判题机上不成立
  （至少对 GM 标量读与窄向量 op 不成立）⇒ 站点①②③ 一起判死，
  `LEDGER_1205` §3.2 的 73 cycle 地板必须改写成"按 lane 或按字节"，
  并回写 `AGENTS.md` §0.7 第 5 条。
- c1 完全不动（|Δ| < 0.05）而 c2 也不动 ⇒ 单价 < 20 cycle/op ⇒ 同上，且"删 op"这条路从"首选"降到"最后手段"。

**灾难线（与机制无关）**
- 任一格 Compile Error / Runtime Error ⇒ 先查站点①（它是唯一没有本地编译覆盖的一段，
  见 §5.1）；`radius()` 是 8 格共用的入口，故这里出错会**八格全炸**。

---

## 9. 最大风险（写在这里免得被埋）

**站点① 所在的 `radius()` 没有任何本地门禁在编译它**（`[CORE-END]` 在 L5818，函数在 L6022 起）。
它是**八格共用**的入口 ⇒ 这里一个语法/类型错误就是整发 Compile Error，八格全丢一发额度。
镇压力度：本块只用
① `(uintptr_t)` 强转（抄自本文件 L2361 的既有写法）、
② `__gm__ int64_t` 标量下标读（本文件 `a.px[…]`/`a.py[…]` 的活体写法）、
③ `union { uint32_t u; float f; }` 位重解释（父包原位就有）、
④ 纯整数位运算（不碰 `unsigned ↔ 浮点` 禁令）；
并且已用 g++ 把**同一段原文**编过并跑过 40 000 次逐位比对（§5.1）。
仍未消除的风险：AICore 上 8 B GM 标量读发几条 load、以及它是否真的比两条 4 B 读便宜——
这两点**只能由判题机回答**。

次要风险：站点② 把预填从 32 lane 加宽到 `rem*asw` lane。若真实价不是地板而是"发行 + lane/64"，
`rem = 1` 的形状（本机 12 例 `m=20`、判题机 c1 不是这档）会多 7 cycle/批，可忽略；
`rem = 4` 仍净赚 189 cycle（§3）。

---

## 10. 包内文件清单

- `NOTES.md`（本文件）
- `op_host/radius.cpp`（未改）
- `op_kernel/radius.cpp`（**唯一被改的文件**，三处站点：L6094–L6136 / L2711–L2718 / L2848–L2854）
- `op_kernel/radius_tiling.h`（未改）
- `op_kernel/tiling_key_radius.h`（未改）

包外新增（只读复现用，不属于提交面）：
`build/c1forge2541/final_gateA.txt`（干净复跑的门禁 A 全文）、
`build/c1forge2541/final_gateB.txt`（干净复跑的门禁 B 全文）、
`build/c1forge2541/pristine_radius.cpp`（本包内核的逐字节副本，md5 `2694f2d0…`，变异体回滚用）、
`build/c1forge2541/mk_site1_hostcheck.py`、`build/c1forge2541/site1_hostcheck.cpp`（站点①的主机自检 TU）。

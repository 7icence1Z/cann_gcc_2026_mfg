# v1860-c2direct —— `RadiusSmallDirect` 扩到多批 `c2` + 砍掉每查询的 `a.y` GM 标量读

> **sid = 未发**（本包一次都没提交过判题平台）。
> 全文所有时间/分数一律 `[UNVERIFIED]`：本机没有 NPU、没有判题额度，**只做过语义对拍**。
> 唯一被引用为 `[REAL]` 的数字，全部来自**别的包**已经发过的判题读数（逐条注明来源），不是本包的。

> **🔴 修订记录 r2（复审后重写，当前版本 = md5 `a4fc6450…`）**：第一版（`106940324f…`）有两个
> **真机必炸、本地门禁全绿**的隐患，已修：
> ① `Gather(o1i[rowOff + t1], …)` 的 `dst` 非 32 B 对齐 ⇒ 真机 `ACL 507015`；改标量环序拷贝，
>    同时整块删掉为它服务的"字节恒等表重建"（§4.1）。
> ② 解交错后只 `PipeBarrier<PIPE_V>`，随后标量读 MTE2/V 写的 `qraw` ⇒ `MTE2→S`/`V→S` 竞态；改 `PIPE_ALL`（§3.2）。
> 并把这两类**本地盲点**变成可执行断言：`test_us4.py` 新增 10 个 API 的 UB 偏移陷阱（严格级断言
> `UB_IN == 0`）+ 陷阱存活自检 + 回潮反证（§6.1）。**七道门重跑结果与修前逐格相同。**
> 教训：第一版的 26/26 逐字节 A==B 是真绿，但它对"UB 偏移对齐"和"跨单元同步"**零信息**。

---

## 0. 一句话

把 v1791 的 `RadiusSmallDirect`（**单批、升序、每查询 3 次 GM 标量读 `a.y`**）改成
**多批环序 + UB 预取 y + 容量栅按判题拓扑放宽**，一行新变量也不落在 ms 四格上
（`wide_axis ⇒ SMALL_US = 0 ⇒ 本函数整个不实例化`，见 §7）。

| 杠杆 | 影响的格 | 代码位置 |
|---|---|---|
| **A 环序**（`c2` 才走）：命中表按 `px[min(b,bx-1)]` 掉头旋转 | `c2`（`bx>1`） | L2100–2136 二分环序起点 · L2116–2135 `GatherMask` 压实 + **标量**两段拷贝（**不许 `Gather`**，§4.1） |
| **B y 预取**：1 条 1-D `DataCopy` + 1 次 `Cast`，替掉每查询 3 次 GM 标量读 | `c1/c7/c8/c2` 全部 | L1981–2004 发射 · L2074–2080 `GetValue` · L2047 `PIPE_ALL`（§3.2） |
| **C 容量栅**：`nq ≤ 16 → 128`、`tot ≤ 2048 → 4096`、`UB 132 KB → 175 KB` | 只为让 `c2` 能进（`m(c2)` 未知）；`c1/c7/c8` 在 `bn=20` 下 `nq≈4`，两者无差别 | L1917–1921 · L1932–1954 |

---

## 1. 血统与唯一变量

* 血统包 = `ops/radius/v1791-small-direct-gm`。`op_kernel/radius.cpp` md5 `849c2e251f4bf0b7f8f81b89c2a31285`，147 817 B。
* 本包 **只改一个文件**：`op_kernel/radius.cpp` → **156 926 B**（**+9 109 B**），md5 `a4fc64504a27c9bd2a5bc983409981ae`，`\r\n == 0`。
  （第一版是 155 847 B / md5 `106940324f8cdf2aaedcd612c56f17ec`，复审揪出两处真机隐患后重写：
  见 §3.2 与 §4.1，净 **+1 079 B**、行数 2 598 → 2 599。）
  另三个上传文件与父包**逐字节相同**：

  | 文件 | B | md5 |
  |---|---|---|
  | `op_host/radius.cpp` | 13 440 | `c281f275527b9b83538cd82513bfc720` |
  | `op_kernel/radius_tiling.h` | 1 562 | `1036a15004028cf2b3069319c56a7618` |
  | `op_kernel/tiling_key_radius.h` | 1 146 | `c34c69a6ddb6e9922249c51e8a2a1e88` |

* 源码体量 156 837 B < 390 KB 上限；`workspace` 仍 `0`（host 一字未动）；上传仍是 4 个文件。
* 改动区间：`L1890`–`L2188`（`RadiusSmallDirect` 函数整体重写 + 调用点前后留白）。父包同名函数在 `L1890`。

**为什么三件事合成一炮（AGENTS §5(5) 的例外论证，逐条）**

1. **C 是 A 的前置，不是独立旋钮。** `c2` 的 `m` 未知（`c8` 同批也一样），但 `bn=20` 下 `nq = m/20`；
   父包 `nq ≤ 16` ⇒ 只有 `m ≤ 320` 才进得去 ⇒ **把 A 写完但保留 `nq ≤ 16`，`c2` 等于没改**。
   ⇒ C 与 A 是同一条因果链（`A 需要 c2 的形状 width`），拆开发炮只会得到一发"机制没跑"的白炮
   （AGENTS §9 ⑳ / `v1032-cellgroup` 的原型事故）。
2. **B 与 A 烧的是同一份 UB 布局。** `qraw/qrawH`（3 KB）与 `sel`（8 KB）共 11 KB 是新开销；
   父包峰值 132 KB，两者一起加完 175 KB（`uEnd = 179 456`），仍在 188 KB 内。
   若拆成两炮，先发的那一炮要先把布局推到 175 KB 再被后一炮重排 ⇒ 两次"UB 整体移位"的体积税
   （AGENTS §5(5)）必然记在**错的**那一炮账上。
3. **A/B 的代码在同一个 `for (q)` 循环体内**（`y` 读与行写共用 `rowOff`/`kk`/`kki`）。
   拆开会变成"同一段循环写两遍、第二遍整段替换"，本地逐字节对拍的基线也会跟着漂。
4. **三个杠杆对形状的影响域互不重叠**，所以"复合改动"的经典风险（新代码惩罚没碰的 shape）在这里是**可逐格归因**的：
   A 只在 `rot == true`（`seg ∧ bx>1`，判题只有 `c2`）时执行；B 对所有格生效但只省 GM 读；C 是纯栅门。
   §8 的预期收益就是按这个可归因性逐格列的。

**若要强行单变量拆包**：把 `if ((!rot) || (rb <= 0) || (rb >= n))` 的 `else` 块（L2106–2136）删掉
（保留 B/C）⇒ 得到"只省 y 读"的版本，
`c1/c7/c8` 的预期收益不变、`c2` 回到父包行为。这是唯一无损的拆法。

---

## 2. 多批 `seg` 语义（A 臂的正确性核心）

### 2.1 契约是什么

判题 golden 是**朴素全量扫**、且**不读 `ptr_x`/`ptr_y`**（AGENTS §0.8 第 2 条：右端改 `N` ⇒ 199→13）。
扫描序由本仓标量 oracle `RadiusScanQuery` 钉死（`RadiusRunRange` 传给它的 `xb/xe`）：

```
b  = 查询 i 所属的 y 批（py[b] <= i < py[b+1]，单调前进）
xb = px[min(b, bx-1)]                       # [v318] 越界查询钳到末批
扫描序 = [xb, n)  ++  [0, xb)               # xe = a.n（不是 px[b+1]）
```

⇒ **不是"每个 y 批只扫自己的 x 批"，而是"从 `px[xb]` 起绕一圈扫完全部 n 点"**。
（本仓 `RadiusRunSegVecF32` 的逐批回扫、`RadiusScanQuery` 的两段 pass 都是这个同一件事。）

### 2.2 本包的等价性证明（三步，全部可静态检查）

1. **距离数组与扫描序无关**：`d2[j]` 对全部 `j ∈ [0, n)` 各算一次（L2082–2091），
   顺序只影响"谁先被看到"，不影响值。`ignSame` 的投毒（L2092–2096）也是按**全局号** `qi` 投，与序无关。
2. **压实保序**：`GatherMask(sel, ixi, mk8, ...)` 的 `ixi = [0,1,2,…]`，掩码 bit 序 LSB-first
   （`v653-bitscan` 判题确认）⇒ 输出 `sel[0..cnt)` 是**升序**的命中点号表。
3. **旋转 = 掉头**：二分出第一个 `>= rb` 的位置 `sp2`（L2119–2126），再取
   `[sp2, cnt) ++ [0, sp2)` 作为写入序（L2132–2133 两段**标量拷贝**，不是 `Gather`，见 §4.1）。
   `rb = px[xb]` ⇒ 该序**逐元素等于** `[rb,n) ++ [0,rb)` 的扫描序；
   first-K 是按扫描序截断（题面 L279 口径，不是按距离取前 K）⇒ 取前 `kk` 个 = 标量 oracle 的前 `kk` 个。

> ⇒ `filled = min(cnt, kk)`，且 `rb == 0 / rb >= n / !rot` 时直接走原式升序压实（L2101 的短路）——
> 这一条同时保证了 **`c1/c7/c8`（`bx == 1 ⇒ rb = px[0] = 0`）与父包逐字节同路**，环序分支一分钱不花。

### 2.3 细节契约（逐条对照标量链）

| 项 | 本包 | 依据 |
|---|---|---|
| `b` 初值 | 对 `qs0` 二分（L2053–2062），不是从 0 线性扫 | 与 `RadiusScanQuery` 同一前进规则；省 `O(m)` 次 GM 读 |
| `b` 前进 | `while ((b+1) < by && qi >= bend)`，`bend` 缓存 `py[b+1]` | 逐字照抄标量链，含"空 y 批" |
| `xb` 钳位 | `(b < bx) ? b : (bx-1)` | `[v318]` 原式 |
| `rb` 复用 | `xbCache` 只在 `xb` 变时重读 `a.px[xb]` | 每核省 `nq-1` 次 GM 读 |
| 空 x 批 | 不短路，`[rb,n) ++ [0,rb)` 照跑 | 标量链的 `xe = a.n` 覆盖；`px[b]==px[b+1]` 只让环序退化成一次全扫 |
| `bx < 1` | `return false`（L1922） | `xb = min(b, -1)` 无意义 ⇒ fail-closed |
| `!seg` | 不碰 `b`/`xbCache`/`rb`（`rot` 恒 false） | 题面 L267/L268 钉死单批 `px = [0,n]` |

本机 26 条用例里 `bx∈{1,2,3,4} × by∈{1,2,3}` 全部 `A==B`（§8），其中 `empty-xbatch-mid`
（`px = [0,224,224,448]`，**空 x 批在中间**）与 `empty-ybatch-mid`（`py = [0,30,30,60]`，空 y 批在中间）
是专门打这两条契约的。

---

## 3. B 臂：`a.y` 的 GM 标量读换 UB 预取

**动机（`[REAL]`，来自别的包）**：`v1031-netdel` 的判题读数——把 y 的读取从"每查询 3 次 GM 标量读"
换回标量版本，`c1 +1.947 µs（+22%）`、`c7 +1.974`、`c8 +0.446`。
⇒ 这三次读是**在关键路径上**的（距离链要等 `yy0`），每读 ≈ 0.16 µs ≈ 300 cycle（L2 命中都不够）。

**做法**：每核一次 1-D `DataCopy`，搬 `[qbA, qs1*DD)` 并向上圆整到 32 B；查询循环里改成 UB 标量读
（`v867` 口径 7.4 cycle/次）。

### 3.1 ⚠️ 32 B 对齐陷阱（本包最容易上真机炸的一处）

`DataCopy(LocalTensor, GlobalTensor, count)` 的 **GM 侧基址必须 32 B 对齐**，而
`qs0*DD` 在多核切分（`qs0 = m*bid/bn`）下**几乎不可能是** 8（fp32）/16（fp16）的倍数。原式
`SetGlobalBuffer(a.y + qs0*DD)` 会在绝大多数核上越界/异常。

修法（元素域，与 lead 的点域 `align_pts` 公式等价，已证）：

```cpp
const uint32_t alignE = FP16 ? 16u : 8u;                       // 32 B / sizeof(T)
const int64_t  qoff   = qs0 * DD;                              // 元素偏移
const int64_t  qbA    = qoff & ~((int64_t)alignE - 1);         // 向下取整到 32 B
const uint32_t qpad   = (uint32_t)(qoff - qbA);                // 0 .. alignE-1
const uint32_t qnE    = (uint32_t)(((qs1*DD - qbA) + alignE - 1) & ~((int64_t)alignE - 1));
```

* 读的是 `qraw.GetValue(qpad + q*DD + d)`（L2077–2080），**不是** `q*DD + d`。
* `qnE` 是**长度**（不是绝对偏移）⇒ `bid = bn-1` 时 `qs1 = m` 也不会爆；上界
  `nq*DD + alignE ≤ 128*3 + 16 = 400 ≤ QCAP(512)` ✓。
* 断言在 `build/v1860_us4/test_us4.py`：① Python 重算 `qbA/qpad` 覆盖 `qs0 = 0..3000 × D∈{2,3} × fp16/fp32`，
  验 `0 ≤ qpad < alignE` 且 `qbA*sizeof(T) % 32 == 0`；② **运行期陷阱**：拦截 `DataCopy(Local, Global, count)`，
  只要 `(uintptr_t)src != 0 (mod 32)` 就计数，**要求 26 条用例 `DC_MIS == 0`**。
* 夹具保真（必须记一笔）：`build/research/2dtile/drv.cpp` 用 `std::vector<uint8_t>` 装 x/y、`std::vector<int64_t>`
  装 out，只保证 16 B ⇒ 直接跑会把"夹具的运气"记成内核的对齐 bug。测试脚本**在内存里**把 x/y/out 吸附到
  512 B（真机 GM 基址由框架分配、就是 512 B 对齐），不动任何既有文件。

---

## 3.2 ⚠️ 第二个真机隐患：`MTE2→S` / `V→S` 同步缺口（第一版会随机算错）

第一版在解交错之后只写了 `PipeBarrier<PIPE_V>()`，然后进查询循环用**标量** `qraw.GetValue(qb+d)` 取查询点坐标。
`qraw` 是 **MTE2（`DataCopy`）** 写进去的；fp16 路径上 `qrawH` 是 **V（`Cast`）** 写的。而
`PipeBarrier<PIPE_V>` **只排 V 队列内部的顺序**，不排 MTE2 / V 与**标量单元（S）**之间的关系
⇒ 真机会出现"标量读到旧 `qraw`"的竞态，症状是**偶发、只错几个查询**（本地 shim 是同步 memcpy，永远读不到旧值）。

修法（L2047 附近，紧跟三次平面 `Gather` 之后）：

```cpp
if (DD == 3) { Gather(c2, raw, ix, 8u, nvu); }
// ⚠️ 必须是 PIPE_ALL：qraw 由 MTE2（fp32 DataCopy）与 V（fp16 Cast）写入，下面查询循环第一件事
//    就是标量读 qraw ⇒ 这是 MTE2→S / V→S，PIPE_V 排不住。
PipeBarrier<PIPE_ALL>();
```

代价：每核多一道 `PIPE_ALL` ≈ **1.04 cycle**（`v836` 标定），对 `c1/c7/c8` 可忽略。

同类纪律在本包里还有两处，都已写成 `PIPE_ALL`：`CompareScalar` 之后标量读掩码字 / `selv`（父包原样）、
`d2.SetValue(qi, GRID_FAR)` 前后（脏 `ignSame`）。

---

## 4. UB 字节布局（A+B+C 面）与 32 B 审计

全部 **256 B 对齐**，`static_assert(uEnd <= 188*1024)`，峰值 **179 456 B**（父包 132 KB）。

| 偏移 | 大小 | 变量 | 用途 |
|---|---|---|---|
| 0 | 256 B | `mk8` | `CompareScalar` 掩码（`n ≤ 2048` bit） |
| 256 | 8 KB | `c0` | 解交错后的 x 平面 / `Gather` 源 |
| 8 448 | 8 KB | `c1` | y 平面 |
| 16 640 | 8 KB | `c2` | z 平面（`DD==3` 才用） |
| 24 832 | 8 KB | `d2` | 距离平方 |
| 33 024 | 8 KB | `tt` | 临时 |
| 41 216 | 8 KB | `ixs` / `ix` | `Gather` 点偏移表（步长 `DD*4`）。`rot` 路径**不再**原地重建它（见 §4.1） |
| 49 408 | 8 KB | `ixi` | `GatherMask` 恒等表 `0..n-1` |
| 57 600 | 24 KB | `raw` | 点云 fp32（`2048*3`） |
| 82 176 | 12 KB | `rawH` | 点云 fp16（`2048*3`） |
| 94 464 | 8 KB | `sel` | 环序升序命中缓冲（`int32[n]`） |
| 102 656 | 2 KB | `qraw` | 查询点 y（`QCAP=512` float） |
| 104 704 | 1 KB | `qrawH` | 查询点 y fp16 |
| 105 728 | 16 KB | `o0i` | 输出行 0（`int32[4096]`） |
| 122 112 | 24 KB | `o1i` | 输出行 1（`int32[4096]` + 2 048 防超写） |
| 146 688 | 16 KB | `o0l` | 落盘缓冲（2048 `int64`） |
| 163 072 | 16 KB | `o1l` | 落盘缓冲（2048 `int64`） |
| **179 456** | — | `uEnd` | ≤ 192 512 ✓ |

**32 B 审计（逐条，最关键的是"每一行的每一槽每查询都必须被完整重写"）**

| 动作 | 基址对齐 | 长度 | 结论 |
|---|---|---|---|
| `DataCopy(rawH/raw, gx, nfh/nf8)` | `a.x` 基址（框架 512 B） | `n*DD` 上圆整到 16/8 元素 = 32 B 倍数 | ✓ |
| `DataCopy(qrawH/qraw, gy+qbA, qnE)` | `qbA*sizeof(T) % 32 == 0` | `qnE` 同上 | ✓（§3.1） |
| `GatherMask(o1i[rowOff], ixi, mk8, …)` | `rowOff = q*kk`，`kk%8==0` ⇒ 8 元素界 | 写 `(selv+7)&~7 ≤ al` | ✓ |
| 环序两段**标量拷贝** `o1i.SetValue(rowOff+j, sel.GetValue(…))` | 无（标量 `SetValue` 不受 32 B 约束，逐元素写） | `t1+t2 ≤ kki ≤ 64` | ✓（§4.1；**这里不许用 `Gather`**） |
| `Gather(c0/c1/c2, raw, ix, {0,4,8}, nvu)` | `c*` 是 256 B 对齐常量基址；`base` 是 4 B 倍数（`Gather` 的 base 是**字节**域） | `nvu = n*4` 上圆整到 8 元素 | ✓ |
| `Duplicate(o0i[rowOff], qi, f8)` | `rowOff%8==0` | `f8 = (filled+7)&~7` | ✓ |
| 标量 `-1` 补 `[filled, f8)` | — | ≤7 槽 | ✓（**压实的 32 B 粒度尾巴必须补**，否则上一查询的值残留） |
| `Duplicate(…, -1, kki-f8)` | `rowOff+f8` 8 对齐 | 到 `rowOff+kk` | ✓ |
| `Cast(o0l, o0i[c], …)` + `DataCopyPad(g0[c], o0l, {1,nbytes,0,0,0})` | `&a.o0[sLo]` 由 L1928 **显式查 32 B**，不过就 `return false` | `nbytes = cnt*8`，`cnt ≤ 2048` | ✓ |

`DataCopyPad` 的 `blockCount=1` + 逐核 `tot` 分块（L2154 起）⇒ 超过 2048 槽的核会落 2+ 块，
`tot ≤ 2048` 时与父包逐位同路。

### 4.1 ⚠️ 第一个真机隐患（复审揪出）：`Gather` 的 `dst` 落点必须 32 B 对齐

**第一版写法**（已删除，`git` 里也没有，只在本节的引文里存在）：

```cpp
// 第一版：把环序 [sp2, n) ++ [0, sp2) 用两次 Gather 拼进 o1i
if (t2 > 0u) { Gather(o1i[rowOff + t1], sel, ix, 0u, t2); }   // ← 必炸
```

官方 `_api_Gather.txt` **L204** 明写 `dst` 的 UB 地址必须 **32 B 对齐**，违反 ⇒ 真机
`ACL error 507015`（vector core exception）。而 `t1` 是**任意命中数**（0…kk），
`(rowOff + t1) * 4` 几乎不可能落在 32 B 边界上 ⇒ **真机 c2 必炸，本地 26/26 全绿**
（shim 的 `Gather` 只是逐元素 `p[i] = ...`，不认对齐）。这是本地门禁的**第三类盲点**（§6）。

更糟的是它连"为什么需要它"都是多余的：第一版为了让 `Gather` 的 `base` 走"字节恒等"域，
在 `rot` 分支里把 `ixs` **原地重建**成 `[0,4,8,…]` 的字节恒等表（8 次 `SetValue` + 若干 `Adds`），
只为了配合这个错误的 `Gather` 用法。

**修法**：整块删掉"字节恒等表重建 + 两次 `Gather`"，环序拼接改成**标量拷贝**：

```cpp
for (uint32_t j = 0u; j < t1; ++j) { o1i.SetValue(rowOff + j, sel.GetValue(sp2 + j)); }
for (uint32_t j = 0u; j < t2; ++j) { o1i.SetValue(rowOff + t1 + j, sel.GetValue(j)); }
filled = (int32_t)(t1 + t2);
PipeBarrier<PIPE_ALL>();            // 标量写完 → 后面 Duplicate/GatherMask 的向量读
```

* **正确性**：`SetValue` 是逐元素标量写，不受任何 32 B 粒度约束 ⇒ 任意 `t1`、任意 `filled` 都合法。
* **代价有界**：`t1+t2 = filled ≤ kki ≤ 64`（`c2` 的 `kk == 32`），且每次 UB 标量访问 ≈ **7.4 cycle**
  （`v867` 口径）⇒ `c2` 每查询最多 **≈ 2×32×7.4 ≈ 474 cycle ≈ 0.34 µs**（每核 1 条查询时）。
  同时删掉了 8 次 `SetValue` + ~6 条 `Adds` + 2 道 `PIPE_ALL`（第一版的建表开销）⇒ **净额 ≈ 0 ~ +0.3 µs**，
  落在 `c2` 的重复性（±0.18 µs）边界上。**正确性优先于这点噪声级收益。**
* 注意 `sel` 在 `rot` 分支里是"环序升序命中缓冲"，`sp2` 是二分出来的批边界
  （`px[xb]` 在 `sel` 里的位置）⇒ `[sp2, t1段) ++ [0, t2段)` 正好是 `[rb, n) ++ [0, rb)` 的环序。见 §2.2。

**本地新增的防护**（`build/v1860_us4/test_us4.py`，外挂、不改既有门禁）：
给 `Gather` / `GatherMask` / `Duplicate` / `Adds` / `Muls` / `Add` / `Mul` / `Cast`×2 / `DataCopyPad(src)`
的**每个张量实参**注入 UB 偏移检查，`& 31 != 0` 记一次 `UB_BAD`；**并做陷阱存活自检**
（故意造一个偏移 `+4` 的 `Duplicate`，要求 `UB_BAD >= 1`）⇒ 这条错误类别**不可能再静默通过**。
`tot8192-over` 有一条 `UB_AUX = 2560`，是父包 L1348 `mkseg(oMK + s*4, 1)` 的 4 B 偏移掩码字
（`v648` 段压实，**判题 8/8 Pass 已证掩码偏移不是硬约束**）⇒ 只报不判。

---

## 5. 栅门与 fail-closed（L1917–1930）

```cpp
n ∈ [64, 2048] ∧ kk ∈ (0, 64] ∧ kk % 8 == 0 ∧ nq ∈ (0, 128] ∧ tot = nq*kk ≤ 4096
∧ a.r > 0 ∧ a.r2 有限                       // r=0 时题面要求整段 (-1,-1) ⇒ 交回标量链
∧ !(a.seg && a.bx < 1)
∧ sLo = qs0*kk, sHi = qs1*kk 满足 sLo ≥ a0 ∧ sHi ≤ b0 ∧ sLo ≥ a1 ∧ sHi ≤ b1
∧ &a.o0[sLo], &a.o1[sLo] 均 32 B 对齐
```

**任何一条不满足都 `return false` 且未写一个字节** ⇒ 回到父包原路（`RadiusRunSegVecF32` / `RadiusGridScan` /
标量链），**语义与父包逐字节相同**。这条"未写一字节"是本地可证的：`test_us4.py` 的 `n63-fallback`、
`nq130-over`、`tot8192-over`、`r0-fallback` 四条都要求 `SD_NQ == 0`（一个核都没进）且 `A==B`。

**`Process()` 的快/慢路**：本函数只在**快路**（`off = (uint64_t)o0 & 63 == 0 && (k & 7) == 0`，
单段 `s0 = {q0,q1, 0,e, 0,e}`）下与父包同语义。慢路（`off != 0`）会给出 `s0.a0 > 0` 或 `s1.b1 < e` 的
两段区间，此时上面的 `sLo ≥ a0 ∧ sHi ≤ b1` 栅门**几乎必然失败** ⇒ fail-closed 回旧路。
这是**故意的**：慢路的 8 槽相位吸附与"每行必须整行重写"耦合，本地无法验证（shim 没有 32 B 粒度），
而 `v1791` 的 `c1 8.850 → 8.320` 已经反证判题机上 `off == 0`。

**`a.probe` / `a.bhead` 一概不看**：与 `RadiusGridScan`、父包 `SmallDirect` 一致。
`bhead` 只对 `bx == 1 ∧ by > 1`（`c8`）有意义，而 `bx == 1 ⇒ px = [0,n] ⇒ rb = 0 ⇒ 环序退化为全升序`，
正是 `bhead=false` 那条分支（`RadiusScanQuery` 里 `xb = 0 ⇒ p1end = 0`）；`probe` 只在 `xbe > xb` 时有事做，
`bx == 1/`!seg` 下恒假（L466 的注释逐字就是这条）。

---

## 6. 本地门禁的盲点（这条比本包本身更重要，请 lead 记录）

**五道常设门禁 + `v1032_pc` 从来没有实例化过 `RadiusSmallDirect`。**

`build/research/2dtile/drv.cpp` L91 写的是 `RadiusRunRange<DD, FP16>(a);`，而模板签名是
`template <int DD, bool FP16, bool SMALL_US = false>` ⇒ 走的是 `if constexpr (SMALL_US)` 的**丢弃支**，
`RadiusSmallDirect` 及其 UB 布局**在本地一次都没被编译过**。

⇒ 父包 `v1791` 的 `_suite_vec 29/29` **不能**作为这个函数"编得过/算得对"的证据；
本包新加的 175 KB UB 布局、`Gather` 字节偏移表、`Cast(int64←int32)` 落盘，
在 `build/v1860_us4/test_us4.py` 出现之前**全部是零覆盖**。

（附带纠正一条我自己的错判：`shim2dt.h` 里确实没有 `Cast(int64_t, int32_t)` 重载，
但内核 `L1425–1444` 自带一段 `#if defined(FPGATE_LAND)` 的本地补丁把它补上了，
而 `shim2dt.h` L31 恒 `#define FPGATE_LAND 8` ⇒ 这个重载一直可用。**不是**缺重载，
**唯一**的原因是 `SMALL_US` 取默认值 false。）

`test_us4.py` 的做法：不落盘改任何既有文件，只在内存里把 drv 的调用点换成
`RadiusRunRange<DD, FP16, true>(a)`，并加四个既有工具没有的东西：
① 32 B **GM** 陷阱计数（拦截 `DataCopy(Local, Global, count)` 的 GM 基址）；
② 32 B **UB 偏移**陷阱计数（拦截 10 个向量/搬运 API 的每个张量实参）+ **陷阱存活自检**（§4.1、§6.1）；
③ 每核 `SD_OK`/`SD_NQ` 计数 + 每核 `FALLBACK` 打印（AGENTS §9 ⑳ 要求的"每核 ok=0/1 + Σnq==m"）；
④ 夹具保真（把 x/y/out 吸附到 512 B）。

### 6.1 🔴 盲点第二类：UB **偏移**的对齐没有任何本地规则（第一版就是死在这条）

`shim2dt.h` 的 `LocalTensor` 只存一个 `T *p`，`operator[]` 就是 `p + pos`；
`Gather` / `GatherMask` / `Duplicate` / `DataCopyPad` 的实现全是裸 `memcpy`/逐元素循环
⇒ **"指针落在 UB 的第几个字节"这件事，本地门禁完全看不见**。

第一版因此把 `Gather(o1i[rowOff + t1], sel, ix, 0u, t2)` 写成绿的（真机 `507015`，见 §4.1），
同时还漏了 `MTE2→S` / `V→S` 的 `PIPE_ALL`（§3.2 —— 那是**语义**盲点，`shim` 是同步的，竞态根本不存在）。

⇒ 现在 `test_us4.py` 对 10 个 API 的**每个张量实参**做 `偏移 & 31` 检查，并且：
* **严格级**（真机硬约束）：`*.dst`（向量写按 32 B 落盘）、`Gather.dst`（`_api_Gather.txt` L204）、
  `DataCopyPadOut.src`（MTE3 源）、`DataCopy.dst`（MTE2 写）。**断言 `UB_IN == 0`。**
* **info 级**（读侧实参）：`*.src/.a/.b/.mask/.off`。只报不判 —— 依据是父包 L1348 那个 4 B 偏移掩码字
  在 `v648` 判题 8/8 Pass（真机不按 32 B 读向量源）。
* **分母 `UB_OPS`**：实测 `c1like-f32-d3`（`m=75`）**2 710**、`ign-same-multi-dense`（`m=448`）**8 316**、
  `nq128-cap`（`m=2 560`）**44 220**、`tot8192-over` **48 800**；`n63-fallback` 是 **0**（闸门在第一个向量 op 之前
  就 `return false`，符合预期）。`UB_OPS == 0` 且该格**本应命中** ⇒ 直接判 FAIL
  （防"断言从来没跑过也算绿"）。
* **存活自检**：`tag='T'` 那一份编译里故意插一个偏移 `+4` 的 `Duplicate` ⇒ 要求 `UB_BAD >= 1`（实测 20）。

⚠️ 但这仍**不是**对齐完备的证明：本机没有"32 B 写粒度"的**落盘语义**
（真机 `Duplicate(o0i[filled], -1, k)` 会按 32 B 写整块）。本包的应对不是靠门禁，而是靠
**结构上的"每查询整行重写"**：`Duplicate(o0i[rowOff], qi, f8)` + 标量补 `[filled, f8)` +
`Duplicate(…, -1, kki-f8)` ⇒ 行的每个槽每查询都被完整写一遍（§4 表最后三行），
所以即使硬件偷写 32 B 尾巴也不会残留上一查询的值。这条**只能靠真机验**。

---

## 7. 为什么 ms 四格一字不动（构造性，不是"应该"）

host `op_host/radius.cpp`：

```cpp
const bool wide_axis = (n >= 8192) || ((m > 0) && (m * k >= 65536));
const uint32_t SMALL_US = wide_axis ? 0u : 1u;
ASCENDC_TPL_SEL_PARAM(context, DT_X, SMALL_US);
```

`c3/c4/c5/c6` 全部 `wide_axis = true`（`n` 分箱 `≥ 8192`，或 `m*k ≥ 65536`）⇒ `SMALL_US = 0`
⇒ `if constexpr (SMALL_US)` 丢弃 ⇒ **本包改的那个函数在那四个格子的二进制里根本不存在**。
`c1/c2/c7/c8` ⇒ `SMALL_US = 1` ⇒ 本函数可达，且 cells 臂被 `[v1770]` 编译期裁掉。

**`c2` 的 `m` 有多大？** 我的读法：`m(c2) < 2048`。依据（可复核的算术，不是猜）：
`c2` 的 `blockDim` 是 20（`cap = wide_axis ? block_dim : 20`）；`v1702-bd20all` 把 `cap` 抬到
32/40 时 `c2` 变慢 `+5.2 / +7.3 µs`，而 `t0(40) − t0(20) = 7.267 µs` 是**完全等于**纯启动开销
⇒ 那次扫描量到的只是头开销，**不能**用来否证 `m=20`（AGENTS §0.3 ④ 的"作废"本身建立在这个误读上）。
若 `m(c2) ≥ 2048` 则 `m*k = 65536` ⇒ `wide_axis = true` ⇒ `blockDim = 40`，与实测的 20 矛盾。
⇒ `m(c2) < 2048 ⇒ nq = m/20 ≤ 103 ≤ 128`，`tot = nq*32 ≤ 3296 ≤ 4096`（`kk = 32`、`n = 448` 见 `FACTS.md`）。

---

## 8. 本地门禁结果（**只证语义，不证性能**）

| 门 | 结果 |
|---|---|
| `build/v1860_us4/test_us4.py`（**本包新建**，26 条，唯一实例化 `SMALL_US=true` 的门） | **PASS 26/26**，`DC_MIS == 0` 全程，`UB_IN == 0` 全程，`Σnq == m` 每核 |
| `build/_suite_vec.py v1860-c2direct` | PASS 29/29 |
| `build/_suite_cells.py v1860-c2direct` | PASS 8/8 |
| `build/_suite_seg.py v1860-c2direct` | PASS 13/13 |
| `build/v1032_pc.py v1860-c2direct 20` | PASS 8/8 |
| `build/v1032_pc.py v1860-c2direct 40` | PASS 8/8 |
| `build/_prefire_check.py ops\radius\v1860-c2direct --parent=ops\radius\v1791-small-direct-gm` | **0 err / 2 warn**（两条都是同一个 `MTE3_V(0)` 的"新增 flag"提示：父包在同一位置用的就是 `MTE3_V(0)`，且每块 `Set/Wait` 成对 ⇒ 编号不冲突） |
| 源码 `\r\n == 0` / 156 837 B / 4 个上传文件 | OK |

⚠️ **这七道门在第一版（含 `Gather(o1i[rowOff + t1], …)`）上也是全绿的**，其中 26/26 是逐字节 A==B 的真绿。
⇒ 它们证不了 UB 落点对齐（§6）。修完之后重跑，**结果与修前逐格相同**（26/26、29/29、8/8、13/13、8/8、8/8），
新增的只有 `UB_IN/UB_OPS` 两个计数（`UB_OPS` 每格 2 710…48 800、`UB_IN` 全 0、`UB_BAD` 全 0）与陷阱存活自检 `UB_BAD=20`。

`test_us4.py` 的 26 条覆盖（`C(名字, n, m, D, k, r, ...)`）：

* **多批 `c2` 形状 8 条**：`bx2by2`（dense/sparse/`bn=1`）、`bx3by2`、`bx2by3`（by>bx 钳位）、`bx4by2`（bx>by）、
  `empty-xbatch-mid`、`empty-ybatch-mid`、`ign-same-multi`、`straddle-bn7`（`bn=7` 非整除切分）；
  `f16-multi` 用 `n=1025` 打 fp16 尾巴。
* **不脏尾**：`tail-n513-origin`、`tail-n1025-origin-f16` —— `n` 不是 64 的倍数、`rb` 非 0 时，
  `[n, al)` 车道靠 `GRID_FAR` 投毒 + 掩码越界抓 `j >= n`。
* **`c1/c7/c8` 形状 4 条**：fp32/fp16 × D=3 / bx1by3 / bx1by2。
* **容量闸 4 条**：`n63`（n<64）、`nq128-cap`（正好 128 进得去）、`nq130-over`（130 回退）、
  `tot4096-exact`（正好 4096 进得去）、`tot8192-over`（8192 回退）、`r0-fallback`。
* **逐条检查**：`A==B` 字节相等 · `DC_MIS == 0` · `UB_IN == 0`（严格级 UB 偏移）· `UB_OPS > 0`（陷阱真跑过）·
  该进的分支 `SD_NQ == m` 且 `FALLBACK == 0` ·
  不该进的分支 `SD_NQ == 0` 且每核都打 `FALLBACK` · 无 `424242`（未写哨兵）· 表头 `E == m*k` ·
  `row0` 值域 `i ∈ [0,m)`、`row1` 值域 `j ∈ [-1,n)`。
* **脚本级自检**（不是用例）：`compose(vec=True, tag='T', bad=True)` 故意造偏移 `+4` 的 `Duplicate`
  ⇒ 必须 `UB_BAD >= 1`（实测 20）⇒ **陷阱不是死断言**；`chk_src()` 还做**回潮反证**
  （`{ Gather(o1i[rowOff + t1]` 与 `Adds(ixs[sp], ixs, (int32_t)sp * 4, c8);` 两串一旦重新出现就 FAIL）。

---

## 9. 预期收益 `[UNVERIFIED]`（含反证条件）

**预测来源**：`v1031-netdel` 的判题读数给出"这些 GM 标量读"的价格（`c1 +1.947 / c7 +1.974 / c8 +0.446 µs`），
本包把它们整段删掉、代价换成每核 1 条 1-D `DataCopy` + 1 次 `Cast`。
起点用 `v1791` 的判题读数（`[REAL]`，来自 lead）：`c1 8.850 → 8.320`、`c7 8.983 → 8.930`、`c8 7.297 → 7.273`。

| 格 | 起点（v1791 `[REAL]`） | 预期 | 机制 | 预登记反证条件 |
|---|---|---|---|---|
| `c1` | 8.320 µs | **≈ 6.4 µs** | 删掉 3 次/查询的 GM 标量读（-1.947）+ 1 条 DMA | `c1 > 7.6` ⇒ B 臂没兑现（预取被 flag 往返或 DMA 启动吃掉） |
| `c7` | 8.930 µs | **≈ 7.0 µs** | 同上（fp16 多一次 512 lane `Cast`） | `c7 > 8.2` ⇒ 同上 |
| `c8` | 7.273 µs | **≈ 6.85 µs** | `bx==1` ⇒ 不旋转，只吃 B（-0.446） | `c8 > 7.1` ⇒ 同上 |
| `c2` | 未单独记录 | **7.24 → 6.9~7.2**（**落在噪声里**） | A+B：`m=20、bn=20 ⇒ 每核 1 条查询` ⇒ 结构性收益只有"1 条查询"那一份 | `c2 > 7.4` ⇒ A 臂的 `GatherMask(sel)+`二分`+`环序标量拷贝` 反而贵过它替换掉的东西 |
| `c3/c4/c5/c6` | — | **逐字节不动**（§7） | `SMALL_US = 0` ⇒ 函数不实例化 | 任何一格有非噪声变化 ⇒ 我的模板参数读法错了，立刻停 |

⚠️ **复审修完两处 bug 后的 c2 预期**：多付 `t1+t2 ≤ 64` 次 UB 标量访问（≤474 cycle/查询）、
少付第一版 8 次 `SetValue` + ~6 条 `Adds` + 2 道 `PIPE_ALL` ⇒ **净 0 ~ +0.3 µs**，
比 `c2` 的重复性（±0.18 µs）略大。**含义：不能拿 `c2` 的 ±0.18 µs 变慢否证这条机制**
（机制本身在 `c1/c7/c8` 上是"删 GM 读"，与环序无关）。

**均分口径**（必须走完四步：比值 → `÷0.405465` → `+1` → `100÷`；这里只给量级，`tbest` 需与当日 `_read_shot.py` 同刷）：

| 格 | `t/tbest` 旧→新 | 单格分 旧→新 | 均分 Δ |
|---|---|---|---|
| `c1` | 1.622 → 1.248 | 45.6 → 64.7 | **+2.4** |
| `c7` | 1.718 → 1.346 | 42.8 → 57.7 | **+1.9** |
| `c8` | 1.561 → 1.470 | 47.7 → 51.4 | **+0.46** |
| `c2` | 1.60 → 1.53 | 46.3 → 48.9 | +0.32（噪声内） |

⇒ 合计 **≈ +5.0 均分 `[UNVERIFIED]`**（旧的 `tbest` 取 `[5.130, 5.197, 4.660]`，**必须当日重读**）。
最大的不确定性不是机制，而是 `c1/c7` 的 1.9 µs 这份"GM 标量读"价格是否可搬用
（`v1031` 是从"有"到"无"，本节是从"有"到"无"，方向一致）。

---

## 10. 风险登记

| # | 风险 | 判别 | 兜底 |
|---|---|---|---|
| 1 | 环序旋转的**首段/次段拼接**在 `i`（查询号）跨批边界时错位 | `test_us4` 的 `bx2by3`/`bx4by2`/`empty-xbatch-mid` 已覆盖（`A==B`） | 若真机 WA，把 `rot` 改成 fail-closed（`return false`）⇒ 退回父包性能，零风险 |
| 2 | 32 B GM 基址：本地夹具吸附过，真机 `a.y` 的基址对齐**未在真机验证** | host 侧 `a.y` 是框架分配的 input tensor（512 B） | 已在 L1928 对 `o0/o1` 做运行期 32 B 检查；`a.y` 无法查基址（`SetGlobalBuffer` 只接指针），但 `v1791` 的 x 侧 `DataCopy` 一直这么用 ⇒ 同类 |
| 3 | `nq ≤ 128 / tot ≤ 4096` 把 `c2` 拦在门外（若 `m(c2) ≥ 2048`） | §7 的算术 | 白炮，但没有回归（fail-closed） |
| 4 | `rot` 路径上每查询的标量环序拷贝（`t1+t2 ≤ 64` 次 `SetValue/GetValue`） | `c2` 若变慢 > 0.4 µs（超出 ±0.18 噪声） | 把 `rot` 只在 `rb > 0` 且 `selv > kk` 时才走（现在已是：`rb<=0/rb>=n` 短路 ⇒ `c2` 里 `rb == 0` 的那些核走零成本的升序支）；最坏情况 `rot` fail-closed |
| 4b | **已修**：第一版 `Gather(o1i[rowOff + t1], …)` 的 `dst` 非 32 B 对齐 ⇒ 真机 `507015` | 真机 c2 Runtime Error（本地 26/26 全绿也拦不住） | 已改标量拷贝（§4.1），并加 UB 偏移陷阱 + 存活自检（§6.1） |
| 4c | **已修**：第一版解交错后只 `PIPE_V`，随后标量读 MTE2/V 写的 `qraw` ⇒ `MTE2→S`/`V→S` 竞态 | 真机偶发错几个查询（本地同步 shim 永不出现） | 已改 `PIPE_ALL`（§3.2），代价 ≈1.04 cycle/核 |
| 5 | `Cast(qraw, qrawH, CAST_NONE, QCAP=512)` 会**读** `[qnE,512)` 的未初始化 UB | 与父包 `Cast(raw, rawH, al*DD)` 同类（`[n*DD, al*DD)` 也未初始化） | 若真机对此敏感，改成 `(int32_t)qnE`（1 个 token 的改动） |
| 6 | `sel` 的 `GatherMask` 只写 `(selv+7)&~7`，二分读 `[0,selv)` ⊂ 已写区 | ✓ 已核对 | — |
| 7 | 本地 shim 无 32 B 写粒度、无多核竞争 ⇒ 慢路（`off != 0`）无法本地验证 | 已用 `sLo < a0 / sHi > b1` fail-closed | 见 §5 |
| 8 | `_prefire_check` 的 2 条 WARN 是 diff 噪声（整段重写 ⇒ 所有行算"新增"） | 已核：`MTE3_V(0)` 在父包同一位置存在 | — |

**明确不做的事**（避免被误读成"漏了"）：不改 host、不改 tiling key、不改 `RadiusRunRange` 的路由顺序、
不碰 cells 臂/网格臂/标量链、不加 `workspace`、不引入任何 `PRINTF`/`getenv`、
不做 `unsigned ↔ float` 强转（AGENTS §4 第 7 条，本包新增代码里没有任何 `(float)(unsigned …)`）。

---

## 11. 复现命令

```bat
python -X utf8 -B build\v1860_us4\test_us4.py                       :: 26 条：多批 + 32B 陷阱 + 脏尾 + 容量闸
python -X utf8 -B build\_suite_vec.py   v1860-c2direct
python -X utf8 -B build\_suite_cells.py v1860-c2direct
python -X utf8 -B build\_suite_seg.py   v1860-c2direct
python -X utf8 -B build\v1032_pc.py v1860-c2direct 20
python -X utf8 -B build\v1032_pc.py v1860-c2direct 40
python -X utf8 -B build\_prefire_check.py ops\radius\v1860-c2direct --parent=ops\radius\v1791-small-direct-gm
```

`build/v1860_us4/test_us4.py` 的用法：`python -X utf8 -B build\v1860_us4\test_us4.py [包名] [-v]`，
默认包名 `v1860-c2direct`；编译产物与 26 个输出文件都在 `build/v1860_us4/_out/`（不写任何既有目录）。
它一次编译三份 TU：`_A`（无 `RADIUS_HAVE_VEC`，标量 oracle）、`_B`（有向量实现）、
`_T`（同 `_B` 但故意插一个偏移 `+4` 的 `Duplicate`，用来证明陷阱是活的）⇒ 分别约 20 / 25 / 25 s。

一次性探针（不属于门禁，只为定位 `UB_AUX` 的来源 / 取 `UB_OPS` 实数）：
`python -X utf8 -B build\v1860_us4\_probe_ub.py`（只跑 `tot8192-over`，把 `UBALIGN` 明细打到 `_probe_err.txt`）、
`python -X utf8 -B build\v1860_us4\_probe_ops.py`（跑 4 条用例，打印 `UB_OPS/UB_BAD/UB_IN/UB_AUX`）。
体检脚本：`python -X utf8 -B build\v1860_us4\_stat.py`（四个上传文件的字节数 / md5 / CRLF）。

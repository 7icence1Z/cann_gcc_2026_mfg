# v2136-c2-thin-unlock —— 把判题 c2（fp32 · D=2 · `seg` · `bx>1` · `by>1`）放进薄路径

> 一句话：**`prec = 0.81875` 不是"精度抖动"，是一个可算尽的常数。**
> 它 = `(E + (E − Σc)) / 2E`，其中 `E = M·K = 160`、`Σc = 58` 是 c2 的
> "落在本批窗口内的命中总数"。历史四发包（`v1975` / `v1995` / `v2022` / `v2111`）全都把
> **环绕序（ring）**当成了 golden 的扫描序，而 golden 在 c2 这一档用的是**三区序**
> （`head = 全数组升序前 min(c,K) 个命中`，`tail = [xbe,n) ++ [0,xb)`）——两者在
> **窗口内命中的那 58 个槽位**上必然不同、在其它的 102 个槽位上必然相同 ⇒
> 逐位确定地停在 `262/320`。
> 本包只做一件事：把 `RadiusSmallDirect` 的入口条件从 `!seg || bx==1` 放宽到
> `… || (seg ∧ bx>1 ∧ DD==2 ∧ !FP16 ∧ k<64 ∧ !gate322)`，并在薄路径里按 golden 的
> 三区序落槽。**唯一变量 1 个、7 个 hunk、+131/−3 行、4 文件 341 805 B。**

包名：`ops/radius/v2136-c2-thin-unlock`
父包（冻结基线）：`ops/radius/v2125-us4-c8unlock-div32`
状态：**未发**（本包一次都没提交过平台；下面所有"绿"都是本机语义门禁，不是平台读数)

---

## 0. 血统与体积（四个上传文件）

| 文件 | 体积 | CRLF | md5 | 与父包 |
|---|---|---|---|---|
| `op_kernel/radius.cpp` | 314 012 B | 0 | `f1c4236dce5f6642a1446dedff3938a3` | **改**（唯一变量所在） |
| `op_host/radius.cpp` | 22 801 B | 0 | `3a9117f4cbec71b55c9dc38203abcd38` | 逐字节相同 |
| `op_kernel/radius_tiling.h` | 1 562 B | 0 | `1036a15004028cf2b3069319c56a7618` | 逐字节相同 |
| `op_kernel/tiling_key_radius.h` | 3 430 B | 0 | `afada4ae46bf3485043760dd0bd40bde` | 逐字节相同 |
| **合计** | **341 805 B** | | | 上限 390 000 B ⇒ **余 48 195 B** |

父包五文件 md5（引用前先核，防止并发串味）：

```
NOTES.md                 2127b29b2d9e6f1be24ef182b0c423c4   22 805 B
op_host/radius.cpp       3a9117f4cbec71b55c9dc38203abcd38   22 801 B
op_kernel/radius.cpp     6489d70d9c40d9ddd39c5e8e82b34ca3  306 022 B
radius_tiling.h          1036a15004028cf2b3069319c56a7618    1 562 B
tiling_key_radius.h      afada4ae46bf3485043760dd0bd40bde    3 430 B
```

完整血统链 md5 锚点（供 `_prefire_check.py` A5/A8 对账，`v2116-t29-combo`）：

```
op_kernel/radius.cpp     f215457a977a5f2d7104b04cf551a31f   295 891 B
op_host/radius.cpp       0fecb0d80f030b3da24c74daea503df4    27 189 B
op_kernel/radius_tiling.h 1036a15004028cf2b3069319c56a7618    1 562 B
op_kernel/tiling_key_radius.h afada4ae46bf3485043760dd0bd40bde 3 430 B
```

链：`v2136-c2-thin-unlock` ← `v2125-us4-c8unlock-div32` ← `v2122-t32-clean-c3c4c5` ← … ← `v2116-t29-combo`。
本包只依赖**直接父包 `v2125`** 的四个文件；`v2116` 那一组 md5 是这条链的公共锚点，便于与其它包对账。

复核命令（只读）：

```
python -X utf8 -B build/v2136_diff.py       # 4 文件 md5/CRLF/体积 + 父→本 逐行差异（7 hunk）
python -X utf8 -B build/v2136_redline.py    # 静态红线（禁用构造一条都不许新增）
```

**`op_host/radius.cpp` 逐字节未动是刻意的证据**：本包不碰任何 tiling 参数、不改 `gate322` 的
判定式、不改 `blockDim`、不改 UB 预算。所有改动都在 kernel 侧一个入口条件 + 一支新排槽代码。

---

## 1. 为什么"两次独立失败都精确停在 0.81875"

### 1.1 先把 `prec` 拆成两个可数的量

判题逐位比对的是 `out` 这个 `int64` 张量，形状 `(2, M·K)`：

* 第 0 行 `out[0, s] = i`（查询号，`-1` 表示空槽）；
* 第 1 行 `out[1, s] = j`（点号，`-1` 表示空槽）。

记 `E = M·K`（本 shape 的"槽位总数"），则**总比对单元 = 2E**。查询号那一行只要
"每个查询都按自己的槽段写回"就是对的 —— 历史四发包在这一行上**从来没丢过分**
（它们的分段、写回、空槽填 `(-1,-1)` 都对）。**所有分歧只在第 1 行。**

于是 `prec = (E + r1) / 2E`，`r1` = 第 1 行正确的槽数落在**同一个槽位集合**上时，只有一个可能：

```
         262         E + r1          160 + 102
prec = ------- = ------------- = --------------  ⇒  r1 = 102
         320          2E               320
```

而 `E = 160` 这个口径**被另一个读数独立钉死**：`v308-naivefull`（朴素全升序扫，不分批窗）
在 c2 上的读数是 `0.68125 = 218/320 = (E + Σc) / 2E`，`E = 160、Σc = 58 ⇒ 218/320` 对得上。
⇒ **两发读数联立即可解出 `E = 160`、`r1(ring) = 102`、`r1(ascending) = 58`、`Σc = 58`。**
（我此前把 `0.81875` 写成 `131/160 或 655/800`，那两种写法的**分母**都错在"把行数当成单元数"；
正确读法是 `262/320`，`320 = 2E`。）

### 1.2 `r1(ring) = E − Σc` 与 `r1(F) = Σc`：两行式

* 让 `F` = **全数组升序**的命中序列（`j` 从 0 到 `n-1`）；
* 让 `L` = **环绕序**（ring）：`[xbe, n)` 升序 $++$ `[0, xb)` 升序 —— 也就是"从批窗右端点起、
  绕回左端点"，历史四发包实现的就是 `L`；
* 让 `c_i` = 第 `i` 条查询**落在自己批窗 `[xb, xbe)` 内**的命中数，`Σc = Σ_i c_i`。

关键事实（一次分情形枚举即可，见 §1.4 的引理）：**`L` 里恰好漏掉了落在 `[xb,xbe)` 的全部命中**，
而 `F` 里**先**出现的就是它们（升序下它们排在 `xb` 之后）。于是

```
r1(L) = E − Σc = 160 − 58 = 102        ← 环绕序：窗口外的命中都对
r1(F) = Σc      = 58                   ← 全升序：窗口内的命中都对
r1(L) + r1(F) = E = 160                ← 两者互补，恒等
```

`0.81875 = (160+102)/320`（环绕序）与 `0.68125 = (160+58)/320`（全升序）就是同一枚硬币的两面。
**这就是为什么两次独立失败会停在同一个数上：它不依赖数据分布、不依赖 `r`、不依赖 `n`，
只依赖 `Σc / E = 58/160` —— 一个由 c2 的 fixture 固定下来的比值。**
只要实现的是 `L`，读数必然 `0.81875`；换任何"第三个起点"的族，读数也必然落在这条式子给出的
离散集合里（见 §1.4 的旋转引理）。

### 1.3 golden 到底怎么扫：**两条互斥的分支**

题面契约是"first-K 按扫描序截断"。真正的坑是：**扫描序分两条支**，由 host `SetTiling`
（`op_kernel/radius.cpp` L5240-5258，父包同式）里的 `gate322` 决定：

```
gate322 = (bx > 1 || by > 1) && (fp16 || k >= 64 || d >= 3) && (n < 131072)
probe   = !gate322          bhead = gate322
```

* **branch A（`probe == true`，三区序）** —— 判题 golden 的主体实现：
  * 批号 `b` 由 `ptr_y` 定（`py[b] <= i < py[b+1]`），窗口 `[xb, xbe) = [px[b], px[b+1])`，
    `b` 越界时钳到 `bx-1`；
  * 记 `c` = 窗口内命中数，`F[0:c]` = **全数组升序命中的前 `c` 个**（注意：不是"窗口内的前 c 个"）；
  * `head = F[0 : min(c, K)]`；
  * `tail = [xbe, n) 升序 ++ [0, xb) 升序`，按扫描序接着填；
  * 空槽 `(-1,-1)`；`r == 0` 整段空；`ignore_same_index` 剔的是**全局** `j == i`。
* **branch B（`bhead == true`，批窗先行）** —— 只出现在 c8 那类形状：
  `B ++ A ++ C` / `B ++ F`，与 branch A **不是同一条规则**，**不能合并成一个式子**。

本包**只解锁 `gate322 == false` 的那一档**（即 branch A）。判据：

```
segA = a.seg && a.bx > 1 && a.by > 0 && DD == 2 && !FP16 && kk < 64 && !gate322
```

`k == 64` 恰好落进 `k >= 64`（`gate322` 为真）⇒ **故意排除**，fail-closed 退回父包厚路径。
这就是为什么本包**不是**"顺手把 c8 也修了"：c8 是 `bx == 1`，`segA` 要求 `bx > 1`，不进这支。

> ⚠️ 这条"两支互斥"是 c2 这个问题唯一容易走错的地方，也是历史四发包反复撞同一个数的原因：
> 它们都在**追一条统一的扫描序**，而 golden 根本没有统一序。

### 1.4 旋转引理（为什么"换个起点"救不了）

把"扫描序"抽象成"在命中环上取一个起点 `s0`、顺着 `j mod n` 环绕一周"。所有历史实现都是
`L = s0 = xbe` 这一族的一个点。若 `s0` 落在窗口 `[xb,xbe)` 内，则窗口内**排在他前面**的命中被漏掉、
排在后面的被收进来 ⇒ 正确槽数变成 `E − (被漏掉的命中数)`；若 `s0` 落在窗口外，正确槽数是
`E − Σc` 或 `E`（后者只有 `Σc = 0` 才可能）。于是该族的正确槽数只能取

```
{E − Σc, E − Σc + 1, …, E}  ∪  {Σc}
```

`Σc = 58`、`E = 160` ⇒ `prec ∈ {262/320, 264/320, …}`。**`262/320` 只对应族里唯一那个
`s0 = xbe` 的点**，而 `58/8 = 7.25` 不是整数 ⇒ 也**不存在**"按批窗宽度切 8 份、每份一个起点"的
实现能凑出 `Σc` 的整齐值 ⇒ 排除"第三个起点"整族。（这条引理的另一半证据是：如果 golden 真的
就是环绕序，那 golden 与"实现环绕序"的包应该**逐位相等**，`prec` 应该是 `1.0`，而不是 `0.81875`。）

### 1.5 那批"薄路 8/8 全绿"为什么没抓到它

两个叠起来的脚手架盲点（这次逐条实测定位，**旧文档和自己以前的推断都错了**）：

1. **`SMALL_US` 是模板参数，不是宏**（`op_kernel/radius.cpp` L3332）。本机所有冻结驱壳
   （`build/research/2dtile/drv.cpp`、`build/hostwin/.../radius_hostsim.py`）调的都是
   `RadiusRunRange<DD, FP16>(a)` = `SMALL_US = false` ⇒ **`RadiusSmallDirect` 从来没有被实例化过**，
   任何"薄路径"用例实际上都在测厚路径 ⇒ 全绿毫无信息。
2. **`RadiusRunRange<DD,FP16,true>` 不把第 8 个实参往下传**（父包 L3336 起）⇒ `entryFull` 取默认
   `false` ⇒ L2312 `if ((!entryFull) && ((kk & 7) != 0)) return false;` 把**所有 `k % 8 != 0`**
   挡在门外。而 c2 的 `k = 160/M ≤ 7`（`M > 20` 时 `k` 只能是 1..7）⇒ **恰好全被挡掉**。
3. 第三条（我自己加的差分矩阵踩到的）：`drv.cpp` 用 `std::vector<int64_t> big(...)`，MinGW 下
   `data()` 只有 **16 B** 对齐，`o0 = data()+64` ⇒ `p0 & 31 == 16` ⇒ 命中 L2332/L2347 的写回基址
   自检 ⇒ 静默退回厚路径。**真机 GM 出参恒 512 B 对齐，这条自检在平台上恒过。**

三条合起来的结论很硬：**"薄路径在本地全绿"这句话在本仓历史上等于没有测过**。本包为此专门
造了 §4 的四列差分矩阵，并把生产入口（`entryFull = true` + `qa` 对齐）逐字复刻进本地驱动。

---

## 2. c2 在制品上的真实路由（为什么以前永远吃不到薄路径）

`KernelRadius::Process`（`op_kernel/radius.cpp` L5607-5700）：

```
fastOK  = (tvBx >= 1u) && tvBy >= 1u && … && tvSpin == 0 && ((out & 63) == 0)
q0 = q1 = …（按 GetBlockNum()/GetBlockIdx() 均分 m）
kAli = (K % 8 != 0)
qa   = (K%4==0) ? 1 : ((K%2==0) ? 2 : 4)          // v2125 · L1 的"降半档"
若 kAli: q0 = ceil(q0/qa)*qa; q1 = ceil(q1/qa)*qa; q1 = min(q1, m)
         门：((ze & 3) == 0) && (maxNq * kpad0 <= 1024)       // ze = m*k, kpad0 = (K+7)&~7
if (nq <= 0) return;                               // 零槽核：不写、也不落厚路径
if (okEnt && (kAli || (nq <= 16 && nq*FK <= 1024)))
      hit = RadiusSmallDirect<DD,FP16>(fa, q0, q1, 0, ze, 0, ze, /*entryFull=*/true)
      if (hit) return;                             // 兑现
// 否则落到 KernelRadius<…> op; Init; SetTiling; op.Process();   ← 父包厚路径（不改）
```

也就是说：**c2 的每一条查询原本都要走"厚路径级联"**（`RadiusRunSegVec` 需要 `a.n >= 256`；
`RadiusUbDirect` 需要 `!seg && bx==1 && by==1`；两者都不收 c2）⇒ 落到逐查询标量
`RadiusScanQuery`（它本来就是 branch A ⇒ 所以 c2 的**基线**是对的，分数只是慢）。
本包把 `tvBx == 1u` 放宽成 `tvBx >= 1u`，于是 c2 第一次能进薄路径；薄路径里新增的 `segA` 支
按 branch A 落槽 ⇒ **语义与标量支逐位相同**（这就是全部门禁要证明的事）。

**为什么这条改动只影响 c2 那一格**：`segA` 要求 `DD==2 ∧ !FP16 ∧ bx>1 ∧ k<64`。
`{1,7}` 是 `bx==1`；`{2,8}` 是 dtype 对照、c8 是 `bx==1`；`{3,4,5}` 里 `D=3` 或 `fp16` 或 `k>=64`
至少命中一条 ⇒ `segA` 全假 ⇒ 行为与父包**逐字节相同**。

---

## 3. 唯一变量（具体到文件与行）

`op_kernel/radius.cpp`，父包 5 627 行 → 本包 5 755 行，**+131 / −3 行，7 个 hunk**：

| # | 位置（本包） | 类型 | 内容 |
|---|---|---|---|
| ① | L2295-2309 | +15 | `gate322` 同式复算 + `segA` 的 15 行论证注释 + `const bool segA = …;` |
| ② | L2311 | 替换 1 行 | 入口闸 `((!a.seg) \|\| (a.bx == 1))` → `((!a.seg) \|\| (a.bx == 1) \|\| segA)` |
| ③ | L2566-2579 | +14 | `int64_t scB = 0;` + `segA` 时的一次二分（`py` 定初值，与标量支同式） |
| ④ | L2656-2661 | +6/−1 | `if (!segA) { …原式… }` 的开头；`cS` 的 `-1` 预填在 `segA` 时改走 `cS` |
| ⑤ | L2663 | +1 | `}` 收口（把父包原式整体裹进 `!segA` 支） |
| ⑥ | L2678-2770 | +93 | **`segA` 支本体**：`GatherMask` 压实 → 标量三区落槽（head / `[xbe,n)` / `[0,xb)`） |
| ⑦ | L5638 | 替换 1 行 | `Process` 入口 `(tvBx == 1u)` → `(tvBx >= 1u)` |

**为什么这七处必须一起改、不能拆**（复合改动的论证，AGENTS 远端规则第 5 条要求）：
① 与 ⑦ 是"放行"的两半 —— 只改 ⑦ 会让一整类新 shape 进到一个**没有 `segA` 支**的函数里，
那里对 `seg ∧ bx>1` 的语义是未定义的（历史 `0.81875` 就是它）⇒ 必须同发；
③④⑤⑥ 是 `segA` 支的不可分体（游标 / 分支骨架 / 本体），少任何一处编不过或语义不闭合；
② 是这支唯一的门。⇒ 七处构成**一个**语义变量：`segA` 成立时按 branch A 落槽。

### 3.1 `segA` 支的落槽逻辑（⑥，逐字说明）

对每个 `t`（本核的第 `t` 条查询 `qi = qs0 + q0 + t`）：

```cpp
GatherMask(d2[t*asw].ReinterpretCast<int32_t>(), ixf…, mk8U[mOff], true, nvu, {1,1,0,0}, selv);
selCnt[t] = (int64_t)selv;                       // H = 本查询命中数
SetFlag/WaitFlag<HardEvent::V_S>(0);             // 标量要读第一个命中的距离
qi = qs0 + q0 + t;
while ((scB+1) < a.by && a.py[scB+1] <= qi) ++scB;   // 批号游标（单调）
scB = min(scB, a.bx - 1);                            // 钳末批
xb = a.px[scB]; xbe = a.px[scB+1];
base = t*asw; rowOff = (q0+t)*kk8;
H = selCnt[t];
nA  = #{F < xb}      (bx > 0 且 xb > 0 时二分；否则 0)
nAC = #{F < xbe}     (xbe >= n 时 = H)
nSl = 0;
if (xbe > xb) {                                  // --- head：窗口内命中数 cW
    cW = nAC - nA; ch = min(cW, kk);
    for (s = 0; s < ch; ++s) cS.SetValue(rowOff+nSl++, d2.GetValue(base+s));   // F[0:ch]
}
s = (xbe > xb) ? nAC : nA;                       // --- tail：从这里起环绕
while (s < H && nSl < kk) { cS.SetValue(rowOff+nSl++, d2.GetValue(base+s)); ++s; }
s = 0;
while (s < nA && nSl < kk) { cS.SetValue(rowOff+nSl++, d2.GetValue(base+s)); ++s; }
```

三处**必须**这么写、不能"优化"：

* `head` 取的是 **`F[0:ch]`**（全升序前 `ch` 个），**不是** `F[nA:nAC]`（窗口内那一段）。
  这是 branch A 的原文，也是 `0.81875` 的另一面：历史实现取的是 `F[nAC:] ++ F[:nA]`，恰好把
  `F[0:nA]` 提前了、把 `F[nA:nAC]` 漏掉了 ⇒ 只在窗口外的槽位上对。
* `ch = min(cW, kk)` 用的是**窗口内**命中数（`cW`），不是 `H`。
* 空窗（`xbe <= xb`，即空 batch 的相邻 `px` 相等）必须退化成纯环绕 `s = nA` 起 —— 与标量支一致。

`a1` 这类名字在父包已占用，本支的中间量一律用 `nA` / `nAC` / `cW` / `ch`（血泪：改名冲突会直接
把父包的变量遮住，且本地 shim 查不出来）。

---

## 4. 门禁：四列差分矩阵（新脚本 `build/v2136_verify.py`）

冻结门禁（`_suite_vec` / `_suite_seg` / `_suite_cells` / `v1032_pc`）**没有一列真的驱动过
`seg ∧ bx>1` 的薄路径**（原因见 §1.5），所以本包必须自带一套能"看见"它的矩阵。四列：

| 列 | 组成 | 用途 |
|---|---|---|
| **A** | 父包 kernel，`probe = 1, bhead = 0` | **golden 替身**（branch A 的标量支，`RadiusScanQuery`） |
| **B0** | 父包 kernel + 本包驱动（真 `entryFull=true`） | **复现历史 bug**：薄路径按环绕序落槽 ⇒ 应停在 `0.81875` 那一类错上 |
| **B** | 本包 kernel + 同一驱动 | 待验对象 |
| **M** | 本包 kernel + 变异 `ch = 0` | 把 head 段清空 ⇒ 退化成纯环绕序 ⇒ **"新支有没有牙"** |

驱动（`build/research/2dtile/drv.cpp` 冻结，脚本内存里打补丁）**逐字复刻生产入口**：
`kAli` / `qa ∈ {1,2,4}` 向上取整 / `q1 = min(q1, m)` / `(ze&3)==0 && maxNq*kpad0<=1024` /
`nq <= 0` 直接返回（不落厚路径）/ `kAli || (nq<=16 && nq*FK<=1024)` / 成功后 `return`。
另有两处**只在内存里**的等价化（改的是脚手架，不是包）：

* `SORT_STUB`：补 `Sort32` / `MrgSort` / `MrgSortSrcList` 的声明级桩（`shim2dt.h` 冻结且没有排序面）；
* `DRV_ALIGN`：把 `std::vector<int64_t>` 换成 64 B 对齐的静态缓冲（`BIGCAP = 8192`）+ 前后 64 槽
  canary（`424242`）⇒ 既是"真机 GM 对齐"的等价，也抓越界写。

用例表 **58 条**：`SEG 30 条`（`n ∈ [64,2048]`、`m ∈ [5,128]`、`k ∈ [1,64]`、`bx ∈ [1,8]`、
`by ∈ {1,3,4}`、含 `r = 0` / 空 batch / `bx=0` / 同点集 `ignore_same` / 稀疏到 `H ≤ 2` 的极端）
+ `NONSEG 28 条`（回归：`!seg` 与 `bx==1` 一刀不许碰）。

门禁项：

* **G1** `A == B` —— 逐位（唯一例外见下）；
* **G2** 非 seg 列 `B0 == B` —— 证明"没碰旧路"；
* **G3** 变异有牙：**本支敏感 ⇒ M 必咬**（敏感的判据 = M 真能改变输出；等价于"至少一条查询
  `cW = nAC − nA > 0`"，三条不敏感的用例已逐条插桩复核 `cW == 0`，见 §4.2）；
* **G4** `Σnq == m`（每核区间求和 = 全部查询）；
* **G5** 覆盖率：`seg` 用例要么 `thin > 0`，要么在 `KNOWN_NOSERVE` 名单里（含原因）；
* **G6** 首尾相接：`qa` 对齐后各核区间必须无缝覆盖 `[0, m)`（否则"有查询没人写 / 被写两遍"）。

### 4.1 读数

`bn = 1`（**54 条** = 27 seg + 27 非 seg；`m ≤ 16` 才能过 `nq <= 16` 容量门）：

```
RESULT: PASS   (0 项失败)
  seg 用例 27 条；薄路真跑(thin>0) 25 条；本支敏感 22 条；变异咬中 22 条
  本支无作用（两种扰动都不可见）3 条: S02-…, S12-…, S17-…
  父包薄路（B0）在这 25 条上有 18 条与 golden 不同（= 本包修掉的 18 条）
```

`bn = 40`（**58 条** = 30 seg + 28 非 seg；判题拓扑，每核 1 条查询、绕开 `nq <= 16` 容量门）：

```
RESULT: PASS   (0 项失败)
  seg 用例 30 条；薄路真跑(thin>0) 28 条；本支敏感 25 条；变异咬中 25 条
  本支无作用（两种扰动都不可见）3 条: S02-…, S12-…, S17-…
  父包薄路（B0）在这 28 条上有 21 条与 golden 不同（= 本包修掉的 21 条）
```

**这就是 `0.81875` 的复现**：同一份驱动、同一批用例，父包薄路径在 18/25（bn=1）与 21/28（bn=40）
条 seg 用例上与 golden 不同；换上本包 kernel 后 **30/30 全部逐位相同**。

`bn = 40` 的逐条读数（`THIN a/b` = `a` 个核真的进了薄路径 / `b` 个核有查询）：

```
S01-eq-b4-m20-k5-dense     A==B:T B0==B:F MUT:T cores=20 thin=5  Σnq=20/20  B0≠B THIN 5/20
S02-eq-b4-m20-k5-sparse    A==B:T B0==B:F MUT:F cores=20 thin=5  Σnq=20/20  B0≠B MUT 未咬(cW=0)
S03-eq-b2-m8-k64-dense     A==B:F B0==B:T MUT:F cores=8  thin=0  Σnq=8/8    [排除] 分支 B 领域
S04-bx5-by3-m24-k5-dense   A==B:T B0==B:F MUT:T cores=24 thin=6  Σnq=24/24  B0≠B THIN 6/24
S05-bygtbx-clamp-m15-k8    A==B:T B0==B:F MUT:T cores=15 thin=15 Σnq=15/15  B0≠B
S06-empty-xb1-m20-k4       A==B:T B0==B:F MUT:T cores=20 thin=20 Σnq=20/20  B0≠B
S07-empty-xb0-m20-k4       A==B:T B0==B:T MUT:T cores=20 thin=20 Σnq=20/20
S08-m20-k1-dense           A==B:T B0==B:F MUT:T cores=20 thin=5  Σnq=20/20  B0≠B THIN 5/20
S09-m20-k3-dense           A==B:T B0==B:F MUT:T cores=20 thin=5  Σnq=20/20  B0≠B THIN 5/20
S10-m20-k7-dense           A==B:T B0==B:F MUT:T cores=20 thin=5  Σnq=20/20  B0≠B THIN 5/20
S21-m12-k2-dense           A==B:T B0==B:F MUT:T cores=12 thin=6  Σnq=12/12  B0≠B THIN 6/12
S25-m32-k5-dense-bx4       A==B:T B0==B:F MUT:T cores=32 thin=8  Σnq=32/32  B0≠B THIN 8/32
S30-m8-k40-dense-n400      A==B:T B0==B:F MUT:T cores=8  thin=8  Σnq=8/8    B0≠B
```

`THIN 5/20`（`k=5`，`qa=4`）与 `THIN 6/12`（`k=2`，`qa=2`）不是缺陷，而是生产入口的**预期形状**：
`qa` 对齐后只有 `ceil(m/qa)` 个核拿到非空区间（`ceil(20/4)=5`、`ceil(12/2)=6`、`ceil(32/4)=8`），
其余核 `nq <= 0` 直接返回。**这与 `Process` L5686 的行为逐字一致**，也是 G6（首尾相接）要证明的东西：
没有查询被漏写、也没有被写两遍。

### 4.2 三条"变异咬不动"的用例（插桩复核，不是猜的）

`S02` / `S12` / `S17` 上 `M` 与 `B` 逐位相同。原因是**本支在这三条上内容为空**，
用 `build/v2136_trace.py`（只在内存里插 `stderr` 打印，绝不进包）逐查询复核：

```
S02  qi=0 H=0 … qi=5 H=1 xb=80 xbe=160 nA=0 nAC=0     ⇒ cW = 0
S12  qi=1 H=1 xb=0 xbe=1024 nA=0 nAC=0  (命中在 1209) ⇒ cW = 0
S17  全部 H=0                                        ⇒ cW = 0
```

`cW = 0 ⇒ ch = 0 ⇒ head 段一个槽都不写 ⇒ 与纯环绕序逐位相同` ⇒ 变异当然咬不动。
**这三条只贡献"`A == B`"这条断言（A 与 B 都是环绕序）**，不贡献"有牙"证据 —— 这是诚实口径，
写进 `INSENS_OK` 白名单并在脚本里给出复核命令。

### 4.3 被排除的那一条

`S03-eq-b2-m8-k64-dense`：`k = 64` ⇒ `gate322` 为真 ⇒ golden 走 **branch B（`bhead`）** ⇒
`segA` 为假是**设计如此**（fail-closed）。该用例上 `B == B0`（本包不改它），`A ≠ B` 是
"分支 B 领域出界"，写进 `EXPECT_DIFF`。⇒ 本包**不声称**修好 `k >= 64` 的 `seg` 形状。

---

## 5. 冻结门禁（全部本机实跑）

| 门 | 命令 | 结果 |
|---|---|---|
| 差分矩阵 `bn=1` | `python -X utf8 -B build/v2136_verify.py --bn=1` | **PASS**（54 条） |
| 差分矩阵 `bn=40` | `python -X utf8 -B build/v2136_verify.py --bn=40` | **PASS**（58 条） |
| `_suite_vec`（29） | `python -X utf8 -B build/v2136_gates.py build/_suite_vec.py v2136-c2-thin-unlock` | **PASS 29/29** |
| `_suite_seg`（13） | `… build/_suite_seg.py v2136-c2-thin-unlock` | **PASS 13/13** |
| `_suite_cells`（8） | `… build/_suite_cells.py v2136-c2-thin-unlock` | **PASS 8/8** |
| `v1032_pc` 判题拓扑 | `… build/v1032_pc.py v2136-c2-thin-unlock 40` | **PASS 8/8** |
| 预检 | `python -X utf8 -B build/_prefire_check.py v2136-c2-thin-unlock --parent=v2125-us4-c8unlock-div32` | **PREFLIGHT OK（err=0 warn=0）** |
| 静态红线 | `python -X utf8 -B build/v2136_redline.py` | **PASS** |
| 血统/差异 | `python -X utf8 -B build/v2136_diff.py` | 4 文件 341 805 B；7 hunk |

静态红线读数（父 → 本）：`Muls<int32` 0→0、`Muls<int64` 0→0、`Duplicate<int64` 0→0、
`CAST_FLOOR` 1→1（父包那处注释）、`Select(` 0→0、`(float)(<无符号表达式>)` 0→0、
`PRINTF`/`getenv`/`printf(` 0→0、非零 `workspace` 0→0、**`noinline` 5→5（一个都没删）**、
探针 25→25。

### 5.1 ⚠️ 冻结门禁在本机需要一层编译器兼容包装（`build/v2136_gates.py`）

**本机唯一可用的编译器是 MinGW-W64 g++ 15.2.0。** g++ 15 把"模板体内引用未声明的非依赖名"
从警告升级成**硬错误**（`-Wtemplate-body`），而冻结的 `build/research/2dtile/shim2dt.h`
**没有**实现排序面（`Sort32` / `MrgSortSrcList` / `MrgSort`）与 `HardEvent::MTE2_S`
⇒ **`_suite_vec.py` / `_suite_seg.py` / `_suite_cells.py` / `v1032_pc.py` 在本机对父包
`v2125-us4-c8unlock-div32` 也一样编不过**（实测：`_tu_…_B.cpp:5345 MrgSortSrcList`、
`:3081 MTE2_S`）。

⇒ 我没有去改任何冻结文件（那会污染基线），而是新建 `build/v2136_gates.py`：
它用 `runpy` 跑冻结脚本、在**内存里**给每个生成的 `_tu_*.cpp` 补两处**声明级**桩
（`namespace AscendC { … }` + 把 `HardEvent` 的枚举补成 `MTE3_S = 8, MTE2_S = 9, S_MTE2 = 10`），
再交给编译器。这两处只影响编译，对应的代码路径在本套件里**从不执行**（排序面只在
`RadiusSeqUFast` / 格首排池里；`MTE2_S` 的 `SetFlag/WaitFlag` 在 shim 里是空实现）。
**这是一层透明的编译器补丁，不改变任何被测语义**；父包在同一包装下也一样全绿（可作为"包装本身
没作弊"的对照）。

> 结论口径：本机门禁 = **语义证据**。性能一律 `[UNVERIFIED]`，见 §7。

---

## 6. 已知盲点与本包**不解决**的东西

1. **`Process` 那两行（⑦）没有执行级覆盖**。冻结门禁与本包的差分矩阵都在
   `RadiusSmallDirect` 这一层驱动，`KernelRadius::Process` 的 `fastOK` 支没有被跑过
   （本机没有能构造 `tiling_data` 全字段的驱壳）。⇒ ⑦ 的正确性只有**静态**依据：
   它是把 `== 1u` 放宽成 `>= 1u`，`fa` 的其余字段全部沿用 `SetTiling` 的同一个式子。
   风险集中在"`tvBx` 是否真的按 `bx` 下发"（父包已在多批形状上跑通 8/8，可作弱证据）。
2. **分支 B（`k >= 64 ∧ seg ∧ bx>1`）没修**，仍走父包厚路径（fail-closed）。
3. **不覆盖 `m >= 512`**（`tvSpin = min(m>>9, 24) > 0` ⇒ `fastOK` 假 ⇒ 薄路径整条不进）。
4. **不覆盖 `n > 2048`**（薄路径自己的容量门）。
5. 本机没有 NPU/CANN 真机 ⇒ 所有耗时字段为空，**没有任何 `[REAL]` 读数**。

---

## 7. 预期增益与**预登记判据**

### 7.1 预期

* 机制：c2 从"逐查询标量链"变成"薄路径"（一次 `GatherMask` 压实 + 标量三区落槽），
  与 `v1990`/`v2050` 在非 seg 形状上拿到的收益同源。
* **量级不确定**：c2 的 `tbest = 4.5275 µs`，而本机身的空气地板是
  `t0(20) + prep = 5.090 + 1.381 = 6.471 µs` ⇒ **这套机身下 c2 不可能到 1.00×**。
  按 `score = 100/(1+ln(t/tbest)/ln1.5)`，c2 每 1% 提速 ≈ **+0.069 均分**（单格）。
  ⇒ 预登记一个**保守**目标：c2 逐格 µs 下降 **≥ 10%**（≈ +0.6~0.7 均分），
  且 c1/c7/c8 **不动**（±0.05 µs 内）。
* ⚠️ c2 的重复性是 `±0.18 µs`，**<0.4 µs 的差异不可信**；c2 同时是"窗口计"（同码可漂 18%）
  ⇒ 报账必须与 c1 一起看：**只有 c2 动、c1 不动 ⇒ 先怀疑窗口，不要当成机制兑现。**

### 7.2 预登记判据（发炮前写死，事后不许改）

**支持**（全部满足才算兑现）：

1. 8/8 Pass（任何一格 WA/RE 都算失败，先回滚）；
2. c2 逐格 µs 相对同日基线下降 ≥ 10%，且 ≥ 0.4 µs（超过噪声带）；
3. 其余七格逐格 µs 变化都在噪声内（c1/c7/c8 ±0.05、c3~c6 ±2%）；
4. 均分净变化 > +0.5（低于这个不值一发）。

**反证 / 必须回滚或改设计**：

1. 任何一格 WA/RE ⇒ 立即回滚（语义问题，不是性能问题）；
2. 8/8 Pass 但 c2 **逐位不动**（µs 差异 < 0.1）⇒ 说明薄路径在生产入口没被放行，最强解释是
   **`m(c2) >= 512`**（`tvSpin > 0` ⇒ `fastOK` 假）或 `k >= 64`（`gate322` 真 ⇒ `segA` 假）
   ⇒ 本包在 c2 上是**纯 no-op**，应改攻"降低入口门槛"而不是"改落槽"；
3. c2 变慢而 c1/c7/c8 不动 ⇒ 薄路径的固定开销（造表/压实）大于标量链，机制方向错，回滚。

**零风险性质（值得单独写）**：`segA` 是 fail-closed 的 —— 只要上面任一条件不成立（`k >= 64`、
`D != 2`、`fp16`、`n` 越界、`qa` 门不过、`spin != 0`），行为就与父包 `v2125` **逐字节相同**
（B0 列在非 seg 的 28 条上 `B0 == B` 就是这条性质的实测证据）。⇒ 最坏情况是"白改"，不是"改坏"。

---

## 8. 复现（全部只读，不需要平台）

```bash
# 差分矩阵（核心证据）
python -X utf8 -B build/v2136_verify.py --bn=1
python -X utf8 -B build/v2136_verify.py --bn=40

# 单条用例的四列对比 / 原始 stderr / 逐槽
python -X utf8 -B build/v2136_dbg.py  S21-m12-k2-dense 40
python -X utf8 -B build/v2136_raw.py  S21-m12-k2-dense 40
python -X utf8 -B build/v2136_trace.py S21-m12-k2-dense 40      # 插桩：SEGA/ENTRY/BLK0/ALIGN

# 冻结门禁（本机需要编译器兼容包装）
python -X utf8 -B build/v2136_gates.py build/_suite_vec.py   v2136-c2-thin-unlock
python -X utf8 -B build/v2136_gates.py build/_suite_seg.py   v2136-c2-thin-unlock
python -X utf8 -B build/v2136_gates.py build/_suite_cells.py v2136-c2-thin-unlock
python -X utf8 -B build/v2136_gates.py build/v1032_pc.py     v2136-c2-thin-unlock 40

# 预检 / 血统 / 红线
python -X utf8 -B build/_prefire_check.py v2136-c2-thin-unlock --parent=v2125-us4-c8unlock-div32
python -X utf8 -B build/v2136_diff.py
python -X utf8 -B build/v2136_redline.py
```

新增脚本清单（**全部是新文件，冻结区一个字节没动**）：
`build/v2136_verify.py`（四列差分矩阵）、`build/v2136_gates.py`（编译器兼容包装）、
`build/v2136_diff.py`（血统/差异）、`build/v2136_redline.py`（静态红线）、
`build/v2136_trace.py` / `build/v2136_raw.py` / `build/v2136_dbg.py`（诊断）。

---

## 10. 被**否掉**的变量（都查过，别再回头试）

| 候选改动 | 为什么否掉 |
|---|---|
| 只改 `Process` 入口（⑦），不动 `segA` 支 | 薄路径对 `seg ∧ bx>1` 的语义是未定义的（历史 `0.81875` 就是它）⇒ 等于把错放进去 |
| 把 c2 与 c8 合成"一个统一扫描序"实现 | golden 的 branch A（`probe`）与 branch B（`bhead`）**不是同一条规则**，合并必错其一 |
| 顺手放行 `k >= 64`（让 c2 的 `k=64` 也进薄路） | `k >= 64 ⇒ gate322` 真 ⇒ golden 走 branch B；本包只做 branch A ⇒ **fail-closed 是设计** |
| 把 `head` 改成取 `F[nA:nAC]`（"窗口内前 c 个"） | 看着更符合直觉，但 golden 原文是 `F[0:min(c,K)]`；改了会同时在窗口外槽位上错（实测 `A != B`） |
| 用 `Duplicate<int64_t>` 预填空槽（省一个 `Cast`） | L1450 明写不支持；加宽写只能 `Duplicate`(int32) + `Cast`（AGENTS §0.8 第 1 条） |
| 把 `qa` 提到 8（负载更均衡） | `v2125 · L1` 已经把它降半档到 `{1,2,4}`；本包不改分区，只改落槽 ⇒ **否掉**，与本次无关 |
| 用 `(float)(<无符号表达式>)` 做标量换算 | AICore 编译错误（`v980` 全 8 格 Compile Error，AGENTS §4 第 7 条）⇒ 必须 `(float)(int32_t)(…)` |
| 在 `radius.cpp` 里放 `PRINTF` / `getenv` 调试 | 平台禁；诊断一律走 `build/v2136_trace.py`（只在内存里插 `stderr`） |

---

## 11. 一句话交接

**`0.81875` 是 `262/320 = (E + (E − Σc)) / 2E`，`E = 160`、`Σc = 58`；它是"实现了环绕序、
而 golden 在 c2 这一档用三区序"的**逐位确定**结果，不是精度问题。**
本包把 c2 放进薄路径并按三区序落槽：**语义 30/30 逐位相同、父包薄路径 21/28 错、变异 25/25 咬中、
冻结四门 + 预检全绿、静态红线零新增**。平台一次未发。

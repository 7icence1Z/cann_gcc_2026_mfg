# v1997-c6-sort32-anyk —— c6 排序臂（格内排序取 first-K，任意 `k`）

> **一句话**：把 `RadiusUbDirect` 的「per-query 候选窗里逐点比较、按扫描序压实、再写回」换成
> **「候选窗整段取出 → `Sort32`+`MrgSort` 按 `-payload` 降序（= payload 升序 = 扫描序）→ 只取前 `k` 个」**，
> 让 c6（`n < 8192`、`k % 8 != 0`）从 `297.6 µs` 量级往下走。
> **本包 = 新目录，父包 `v1996-all8-d2gmask` 与 `v1932-c6-sort32-fix` 一个字节都没动。**

---

## 0. 状态

| 项 | 值 |
|---|---|
| 平台 sid | **未发**（本机无 NPU/CANN，`_devlab.py ping` 恒坏 —— AGENTS §7） |
| 真机读数 | **无**。所有性能数字一律 `[UNVERIFIED]` |
| 本地证据 | ① `build/_suite_vec.py` 29/29、`_suite_cells.py` 8/8、`_suite_seg.py` 13/13、`v1032_pc.py 40` 8/8（**在 `RADIUS_V1997 0` 的 OFF 副本上**，见 §7）；② **`bn=40` 判题拓扑专用探针 6/6 PASS**（见 §6）；③ `_prefire_check --parent=` 仅剩「缺 NOTES.md」一条 ERROR（本文件即修复） |

---

## 1. 血统

| 角色 | 包 | `op_kernel/radius.cpp` |
|---|---|---|
| **父包（唯一基座，4 个提交文件从这里整目录复制）** | `ops/radius/v1996-all8-d2gmask` | `245447 B` / `f919ad40021b8ce4f2fa2fa0cc8662b6` |
| 血统 A（排序臂的骨架、闸门、`Sort32/MrgSort` 调用形态） | `ops/radius/v1932-c6-sort32-fix` | `build/v1997_sort32_orig.txt`（该臂原文快照） |
| 血统 B（**真机在跑的**写回形态：`bid/bn` 64 B 全局等分 + `mkp` 压紧 + `Cast(int64)` + 32 B `DataCopyPad`） | `v1996` 的 `RadiusUbDirect` / `v1978` 系列 | 同父包 |

本包 `op_kernel/radius.cpp`：**`298035 B` / `ae70807fefe666b938e02bef768ef87f` / CRLF=0 / CR=0**。
其余三个提交文件与父包**逐字节相同**：

| 文件 | 大小 | md5 |
|---|---|---|
| `op_host/radius.cpp` | 13440 B | `c281f275527b9b83538cd82513bfc720` |
| `op_kernel/radius_tiling.h` | 1562 B | `1036a15004028cf2b3069319c56a7618` |
| `op_kernel/tiling_key_radius.h` | 1146 B | `c34c69a6ddb6e9922249c51e8a2a1e88` |

4 个文件全部 `< 390 KB`、全部 LF-only（`\r\n` = 0、裸 `\r` = 0）⇒ 满足 §3 提交面硬规则。

---

## 2. 唯一变量（具体到文件与行）

**只改 `op_kernel/radius.cpp`。** 三处：

| # | 位置 | 内容 |
|---|---|---|
| ① | **L2735–3558**（新增块，`#if RADIUS_V1997`） | 新函数 `RadiusGrid2DSort32`（签名在 **L2865**，函数体到 **L3557** `}`（`#endif  // RADIUS_V1997` 在 L3558））。臂内自我标记：`MARK_ENTER` L2926 / `MARK_QUERY` L3333 / `MARK_DONE` L3555 |
| ② | **L4085–4092** | `RadiusRunRange` 的 `if constexpr (!SMALL_US)` 里，把 `RadiusGrid2DSort32<DD, FP16>(...)` 放在 `RadiusUbDirect` **之前**；`return false` 时原样落到 `RadiusUbDirect`（L4092） |
| ③ | **L2759–2767** | 开关：`#define RADIUS_V1997 1`（默认 1）；`-DV1997_OFF=1` ⇒ 整块消失，与父包逐字节同路（本机 A/B 用） |

**为什么不能拆成多炮**（§5「一个变体只改一件事」的论证）：①的闸门坐标（`bid/bn` 全局等分）与②的写回坐标
**必须是同一套** —— 这正是 v1932 的死因（G8 闸用「段窗口 `sLo/sHi`」、写回用「每查询 `p0` 对齐」，
两者在 `Process()` 慢路下互相矛盾）。把「换坐标」和「换取 K 方式」分成两炮，第一炮必然不可测（旧坐标下进不来）。
③是纯开关、`1` 与父包同路，不构成第二个变量。

---

## 3. 为什么这不是已封方向（逐条对 AGENTS §0.5 / §0.7）

| 已封方向 | 本包为何不撞 |
|---|---|
| 造表向量化 / 倍长 / 换域（§0.5 ①） | 一个字节都没动造表（`Gather` 8j 表 `oIX8` 仍是父包同一形态） |
| blockDim / 核数（§0.5 ②） | host 侧一行未改，`blockDim` 仍由父包 `Process()` 决定 |
| 屏障 / 依赖深度（§0.5 ③） | 本臂**新增**了 `PipeBarrier<PIPE_V>`（32 道，都是「相邻 UB 读写」纪律 0 的最低必要集），不是「减屏障」路线 |
| 写端攒批单独立项（§0.5 ④「写端 = 局部关闭」） | 写端**不是**本包的独立变量：批宽 `qa` 由 `k` 决定（`qa = 8/gcd(k,8)`），写回与排序**同一批**、同一次 `DataCopyPad`，没有单独立项 |
| FMA / fp16 打包 | 无 |
| 块级 AABB / 一维 F2 桶 / 标量 qgrid（§0.2 闭的三种具体实现） | 候选窗仍由父包的格表 `csP/cell` 给出（`NearestCell` 同款 3×3 邻格），只换了「窗内怎么取 K」 |

**本包真正改的是「窗内取 K 的算法族」**：从「`CompareScalar` 掩码 → `GatherMask` 压实 → 前 `k` 个」换成
「`Sort32` + `MrgSort` 全序 → 取前 `k` 个」。这条路 v1932 试过但**在判题机上一次都没跑过**（见 §4），
所以它不是「已判负方向」，是「从未兑现的方向」。

---

## 4. v1932 为什么一次都没跑（本包的立项依据，2026-11-29 定位）

`ops/radius/v1932-c6-sort32-fix` 的排序臂有三道门，判题 c6 一处都过不去：

1. **G9 `if ((kk & 3) != 0) { return false; }`** —— 判题 c6 的 `k % 8 != 0`（`k` 落在 7/10/15 这一档）
   ⇒ 连门都进不去。**这就是「c6 从来没有跑过排序臂」的直接原因**；
   它的 c6 读数 `403.665 µs` 是**回退链**的读数，不是排序臂的读数。
2. **G8 写窗归属 `sLo < a0 || sHi > b0`** —— `Process()` 在 `off != 0 || k % 8 != 0` 时必走慢路，
   慢路把 `lo0` 向上吸附到绝对 64 B 缓存行 ⇒ `a0 = lo0 > qs0*kk` ⇒ `sLo < a0` 恒真 ⇒ 恒被拒。
3. **每查询写回**：`Cast(int64)` 后 `DataCopyPad(1, kk*8)` 要求 `a.o0 + qs0*kk` 32 B 对齐，
   而 `kk % 4 != 0` ⇒ `kk*8 % 32 != 0` ⇒ 恒不成立（真机 32 B 落盘粒度，AGENTS §4 第 1 条）。

**本包的替换**（全部照搬血统 B 的真机形态）：
- ①②整体换成「`a.bn/a.bid` 64 B **全局等分**」（与 `RadiusUbDirect` 同构）：`q0/q1` 由 `bid/bn` 直接算、
  向上取整到 `qa`，**闸门坐标 == 写回坐标**；
- ③换成「**按批 `qa` 条查询**压紧（`mkp` 掩码 + `GatherMask`）+ `Cast(int64)` + 一次 32 B 对齐 `DataCopyPad`」，
  批内 `gn*kk` 是 8 槽（64 B）整数倍 ⇒ 每批起点恒 64 B 对齐；尾部 ≤3 槽走标量 GM 存。

### 4b. ⚠️ 本项目最贵的一类 bug 的**第二次实例**（已修，留作证据）

第一版实现里我加了 `if (a.probe) { return false; }`（想「探针档不进新臂」）。`build/v1997_sort32/why1997.py`
的闸直方图显示 **40/40 核 `first=2860`（就是那行）**，即整臂一次都没进 —— 与 v1932 同一种死法。
根因：`Process()` L4271 `args_.probe = !(bx<=1 && by<=1 && m*k == 2400u) && !gate322`
⇒ **除 TP1 签名 `m·k == 2400`（判题里只有 c1/c7）之外 `probe` 恒为 true**，而 `probe` 在 `!seg` 下又是**死开关**
（L472 注释、L4102 `v313 = probe && (xbe > xb) && n > 0`，单批时 `xbe = xb = 0`）。
⇒ 该闸已删除，原位留了 8 行注释（L2876–2883）**警告后来者不要再加**。判据已写进 §10 的预登记。

---

## 5. 契约与安全（逐条对 §6 契约纪律）

1. **first-K 按扫描序**：排序键 `score = -payload - 1e30·(payload<0)`，降序 ⇒ `payload` 升序
   ⇒ 取前 `k` 个 == 「扫描序命中的前 `k` 个」✓（`payload` 是全局点号，互不相同 ⇒ 无 tie-break 歧义）。
2. **空槽 `(-1,-1)`**：批缓冲先 `Duplicate(pk32, -1)`，只有 `[0, h)` 被写；落盘前 `mkp` 压紧把每行
   `[r*kpad+kk, r*kpad+kpad)` 的 gap 位清零 ⇒ 写出去的永远是 `k` 个槽 ✓。
3. **`ignore_same_index`**：本臂闸 `if (a.ignSame) return false;`（域外，交回 `RadiusUbDirect`）——
   `ignSame == false` 是判题 c6 的已知事实，且**不许**为了覆盖面放松（放松就要重推 first-K）。
4. **不跨 batch**：`if (a.seg || a.bx != 1 || a.by != 1) return false;`，`ptr_x/ptr_y` 完全不读。
5. **`r == 0` / 毒尾**：`G6` 闸要求 `a.r > 0 && a.r2 < 1e29`；`r == 0` 的查询整段 `(-1,-1)` 由批缓冲的
   `-1` 预填天然满足 ✓（`h == 0` ⇒ 不写任何槽）。
6. **`out` 是 int64**：`pk32(int32)` → `Cast(pk64, pk32, CAST_NONE)` → `DataCopyPad`（见 §8）。

---

## 6. 本地实测证据（**语义 + 判题拓扑，全部 `bn=40`**）

> 门禁全跑 `bn=1`（AGENTS §9 ⑳），对「每核工作量 / 分区平衡」零覆盖 ⇒ 本包另建 `bn=40` 探针。
> 探针：`build/v1997_sort32/test_v1997.py`（编译 `shim1997.h` + `drv1997.cpp`，
> 4 个计数器埋在 `MARK_ENTER/MARK_QUERY/MARK_DONE`，`diff` 对 `ab2dt.REF.golden`）。

```
COMPILE OK  (_probe_v1997.exe)
  v1997-n8192-k7     mode=A k=7   r=  9.220 h[p50=13 max=28] diff=0   rc=0  PASS
     [V1997] SUM enter=40 cores_enter=40 cores_done=40 queries=3200 done=40 sort32=3240 mrgsort=3240 gmsk=72119
  v1997-n8192-k15    mode=A k=15  r= 10.689 h[p50=18 max=35] diff=0   rc=0  PASS
     [V1997] SUM enter=40 cores_enter=40 cores_done=40 queries=3200 done=40 sort32=3240 mrgsort=3240 gmsk=72159
  v1997-n512-k10     mode=A k=10  r= 25.066 h[p50=6 max=14] diff=0   rc=0  PASS
     [V1997] SUM enter=40 cores_enter=40 cores_done=40 queries=2048 done=40 sort32=2088 mrgsort=2088 gmsk=7032
  v1997-n2048-k20    mode=A k=20  r= 24.036 h[p50=23 max=39] diff=0   rc=0  PASS
     [V1997] SUM enter=40 cores_enter=40 cores_done=40 queries=2048 done=40 sort32=2088 mrgsort=2088 gmsk=16916
  v1997-n1024-k15B   mode=B k=15  r= 24.408 h[p50=11 max=23] diff=0   rc=0  PASS
     [V1997] SUM enter=80 cores_enter=40 cores_done=40 queries=2000 done=80 sort32=2080 mrgsort=2080 gmsk=15940
     STRUCT slots=30000 覆盖=30000 洞o0=0 洞o1=0 跨核重复=0 值冲突=0 calls=40
  v1997-g15-k15      mode=A k=15  r= 62.410 h[p50=600 max=692] diff=0   rc=0  PASS
     [V1997] SUM enter=40 cores_enter=40 cores_done=0 queries=0 done=0 sort32=0 mrgsort=0 gmsk=7664
覆盖: 截断(h>k)=YES  补尾(h<k)=YES
RESULT(v1997 bn=40): PASS (0 failed / 6)
```

读法（每条都必须在场，缺一条不算验过）：
- **`cores_enter == cores_done == 40` + `Σqueries == m`**（3200 = 每核 80 条 × 40）⇒ **40/40 核真的进了、真的跑完了排序臂**，
  不是「有核被 G10 摊销门拒掉、剩下核兜着」；
- **`sort32 = mrgsort = 3240 = 40×81`**（n=8192/k=7：每核 80 条查询 + 1 次 §9b 自检）⇒ 排序原语**真的被执行**；
- **`diff = 0`** 覆盖 4 种 `k ∈ {7,10,15,20}`（`k % 8 = 7/2/7/4`，`qa` 分别 8/4/8/2）、
  `n ∈ {512,1024,2048,8192}`，且两条退化分支都在：`h > k`（真截断）与 `h < k`（真补 `-1`）；
- **反证档 `v1997-g15-k15`**（`r` 调到 `h[p50]=600`，窗口车道数 > 4×128）⇒ **40/40 核进臂、0 核跑完、`sort32=0`**，
  `diff=0` 说明 fail-closed 真的把整核交回 `RadiusUbDirect` 且不留洞 —— 这是「灾难保护」的证据；
- **`STRUCT 洞o0=0 洞o1=0 跨核重复=0 值冲突=0`**（`drv1997` 模式 B 逐核写、按槽聚合）⇒
  30000 个槽全被写过、没有任何一槽被两个核写成不同值 ⇒ **分区无缝无叠**（`g1_i == g0_{i+1}` 的直接验证）。

### 6b. ⚠️ 本地 shim 抓到的一个**真机会炸**的 bug（已修）

`shim1997.h`（由 `build/v1997_sort32/mk_shim.py` 从冻结的 `build/v1932_sort32/shim_sort32.h` 派生）
按官方文档加了对齐闸后，第一次跑就报：

```
VIOL Sort32.dstAlign256 (188736,256)
```

`sdst` 的绝对 UB 偏移 `188736 % 256 == 64` —— **官方 `Sort32` 要求目的操作数 256 B 对齐**
（每次迭代 dst 跨 256 B、src0 跨 128 B(float)、src1 跨 128 B）。`182848 % 256 == 64`
（`oSCR` 本身就不在 256 B 边界），而 v1932 原值 `rSDST = 5888` 恰好又加了个 64 的偏移。
**后果不是「慢一点」**：`Sort32` 不写 ⇒ `mdst` 停在 §9b 自检的残留上 ⇒ **每条查询的 payload 都取回 `0,1,2,…`**
（`build/v1997_sort32/dbg1997.py` 逐级打印实测：`cidc = 1456 2983 3351 …` 但 `ob1 = 0 1 2 3 4 5 6`；
`diff` 从 22392/22400 掉到 0 就是这一处）。

修法：`oSCR` 内部整体重排（`build/v1997_sort32/part_scr.txt`，由 `mk.py` 步骤 1a-2 拼进），
`rSDST = 192`（⇒ 绝对 `183040`，256 对齐）、`rSF = 2752` / `rCIDC = 2240`（128 对齐）、`rMDST = 1216`（32 对齐），
并加 5 条 `static_assert`（L2849–2853）**在编译期**钉死这四条对齐，同时保证内层不越界：

```cpp  // 本文件 L2849–L2853
static_assert(((V1997_oSCR + V1997_rSDST) & 255u) == 0u, "v1997: Sort32 的 dst 必须 256 B 对齐");
static_assert(((V1997_oSCR + V1997_rSF)   & 127u) == 0u, "v1997: Sort32 的 src0 必须 128 B 对齐");
static_assert(((V1997_oSCR + V1997_rCIDC) & 127u) == 0u, "v1997: Sort32 的 src1 必须 128 B 对齐");
static_assert(((V1997_oSCR + V1997_rMDST) &  31u) == 0u, "v1997: MrgSort 的 dst 必须 32 B 对齐");
static_assert((V1997_rFL32 + 128u) <= 8576u,             "v1997: oSCR 内层越界");
```

> 这条对齐闸**是本包自己加的**（血统 A 的 shim 只查 32 B）。它属于 AGENTS §4 盲点清单里的同一族
> （「本地 shim 不实现真机对齐语义」）—— 区别是这次 shim 里有、所以当场抓到。**本机其余门禁仍然查不出对齐。**

---

## 7. 站内四道门（在 `RADIUS_V1997 0` 的 OFF 副本上跑，理由见下）

`build/_suite_*.py` / `v1032_pc.py` 只接受**包名**（拼 `ops/radius/<名>` 并据此拼 TU 文件名），
且它们的第二列 TU 用冻结的 `build/research/2dtile/shim2dt.h` —— **该 shim 没有 `Sort32`/`MrgSort`**
⇒ 本包（ON）的第二列必然 `error: 'MrgSort' was not declared in this scope`（实测如此）。
这不是本包的缺陷：判题机链的是真 CANN，而 **v1932 在平台上编过（它有逐格读数）**，
证明 `Sort32/MrgSort` 在判题机上可用、且 `MrgSortSrcList` 的成员名是 `src1..src4`（见 §9 的官方页）。

⇒ 做法：把包复制到 `ops/radius/v1997-off-gatetmp`（**临时目录，跑完立刻删**，从不 `git add`），
只把 `#define RADIUS_V1997 1` 改成 `0`（其余逐字节相同），然后跑四道门：

```
_suite_vec.py     RESULT: PASS   (0 个用例不一致 / 共 29)
_suite_cells.py   RESULT: PASS   (0 个用例不一致 / 共 8)
_suite_seg.py     RESULT: PASS   (0 个用例不一致 / 共 13)
v1032_pc.py 40    RESULT: PASS   (0 个用例不一致 / 共 8)
```

这四道门的语义是「**除本臂之外，本包与父包逐字节同路**」（`RADIUS_V1997 0` 时臂整块消失），
它们**不**证明本臂的语义 —— 本臂的证据是 §6 的 `bn=40` 探针（`diff=0` + `洞=0` + 40/40 核）。
⚠️ 别把这两件事混为一谈，也别把「四门全绿」当成本臂安全（AGENTS §9 ⑳ 的正确用法相反）。

`_prefire_check.py ops/radius/v1997-c6-sort32-anyk --parent=ops/radius/v1996-all8-d2gmask`：
新增/改动 **833 行**，ERROR 只有「缺 NOTES.md」（本文件），10 条 WARN 全是
「新增 `MTE2_V`/`V_MTE3`/`MTE3_V` 等 flag，确认编号不冲突」—— 这些都是 `HardEvent` 枚举名、
不是手写编号，**不存在编号冲突**。

---

## 8. 真机硬规则的落实（逐条）

| 规则 | 本包怎么写 |
|---|---|
| 32 B 写粒度（§4.1） | 落盘只走 `DataCopyPad(pk64[(int64)] , …, {1, nbytes, 0, 0, 0})`，`pk64` 绝对地址 32 B 对齐（`oRAW + 3072`，`oRAW` 32 B 对齐）；批起点 `qg*kk` 是 8 槽倍数 |
| 尾槽（`gn*kk` 不是 8 的倍数只在最后一组发生） | 标量 GM 存 ≤3 槽（`for (; gdma < gtot; ++gdma)`），只写 `[gdma, gtot)`，**绝不**写 `ceil(gtot/4)*4` 的溢出部分 |
| 相邻 UB 读写插 `PipeBarrier<PIPE_V>`（§4.2） | 臂内 **32 道**，全部落在「刚写完就向量读/刚向量写完就读标量」的边界上；`SyncAll` **0 道**（§4.3 要求只在最外层） |
| 禁 `unsigned ↔ 浮点` 强转（§4.7） | 全臂 `(float)(...)` 只有一处 `(float)(0.5f - (float)(int32_t)hh)`，有符号中转齐备；扫描器 `build/v1997_sort32/` 复扫 0 违例 |
| `MrgSortSrcList<float>` 成员名 | **逐字**用官方 `src1..src4`（v1932 原件里写的是 `src0..src3`，与官方文档不符 ⇒ 本包改正；`mk_shim.py` 的 shim 同步） |
| `MrgSort4Info` | `elementLengths = {8,8,8,8}`（单位 **8 B** = 一个 (score,index) 对）、`validBit = 15`、`repeatTimes = 1`、`ifExhaustedSuspension = false` |
| `Sort32` 迭代语义 | `Sort32(sdst, sf, cidcU, repeat=4)`，dst 256 B / src0 128 B / src1 128 B 对齐（§6b 的 `static_assert`） |
| 运行时自检（安全阀） | §9b：用 `-8,-7,…,+8` 的**构造数据**跑一遍 `Sort32`+`MrgSort`，逐元素核对「payload 序列 = 0..31」并**自动判定 `pbase`（下标在低 4 B 还是高 4 B）**；任何一项不符 ⇒ `return false` ⇒ 整核交回 `RadiusUbDirect`。这一段是 v1932 在真机上唯一跑过的部分，**逐字保留** |

**fail-closed 链**：闸门（任何一条）→ 本臂 `return false` → `RadiusUbDirect`（真机 `297.6 µs`，**保证不更慢**）
→ `RadiusGridScan` / `RadiusVecGateScan` → 标量 `RadiusScanQuery`。
**本臂的闸门域 ⊆ `RadiusUbDirect` 的域**，所以「回退」永远有路；且因为分区是 `bid/bn` 全局等分，
`RadiusUbDirect` 用的是**同一个 `[q0,q1)`** ⇒ 任何一核回退都不会留洞（v1932 那套 `sLo/sHi` 窗口就做不到这点）。

---

## 9. API 依据（自抓官方页，逐字）

- `Sort32`：<https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/sort_and_merge_ISASI/Sort32.html>
  —— Atlas A2 **支持**；`dst` 256 B、`src0` 128 B（float）/64 B（half）、`src1`（uint32 下标）**128 B** 对齐；
  每迭代 src0 跨 128 B、src1 跨 128 B、dst 跨 256 B；输出**低 4 B = score、高 4 B = index**。
- `MrgSort`：<https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/sort_and_merge_ISASI/MrgSort.html>
  —— Atlas A2 **支持**；`MrgSortSrcList` 成员 **`src1/src2/src3/src4`**；`elementLengths` 单位 8 B、范围 `[0,4095]`；
  `validBit ∈ {3,7,15}`；`repeatTimes ∈ [0,255]`（A2 上 `0` == NOP）；`dst` 32 B、`src` 8 B 对齐，
  **src/dst 不得重叠**；同分时**下标小者在前**。
- `Cast(int64 ← int32)` 可用、`Duplicate<int64_t>` 不可用：`FACTS.md` §63.1（`v809` 判题 8/8 Pass）。

---

## 10. 预期增益与**预登记判据**

**唯一变量**：`op_kernel/radius.cpp` 的 `RadiusGrid2DSort32` 臂 + 路由顺序（§2）。

**预期（`[UNVERIFIED]`，本机无 NPU）**：判题 **c6**（`n < 8192`、`k % 8 != 0`）从 v1996 的
`297.6 µs` 量级降到 **50–80 µs**（依据：排序臂把「每查询 `GatherMask` 压实 + 逐命中向量化取出」
换成「每查询 4 次 `Sort32` + 1 次 `MrgSort` + 1 次 `Gather`」，向量操作数从 `O(k·128)` 降到 `O(128)`；
c6 的 `tbest = 38.86 µs`、`µs` 四格 `tbest` 量级 `4.5–5.2 µs` ⇒ 50–80 µs 对应 `t/tbest ≈ 1.3–2.1×`）。
**这是估计，不是读数。** 反证条件写在下面第 2、3 条。

**预登记（先说死，事后照这个判）**：

1. **必须 8/8 Pass**；任何一格 `WA`/`RE` ⇒ 直接算负结果，回滚，不解释。
2. **c6 必须 < 297.6 µs**（严格优于父包同夜读数）。若 `c6 ∈ [297.6, 403]` ⇒ 「排序臂跑了但没赢」⇒ 也回滚
   （说明 `Sort32`/`MrgSort` 的价 ≥ 压实的价，这条路线在 A2 上不值）。
3. **若 c6 反而变慢 > 5%** ⇒ 说明新臂在真机上**没有兑现**（可能被 `return false` 全量回退，
   也可能排序原语价远超估计）⇒ 用 `_read_shot` 的逐格读数定位，不许用「窗口漂移」解释 c6
   （c6 不是窗口敏感格）。
4. **不许看别的格**：本臂只在 `!SMALL_US` 里、且 c1/c2/c7/c8 走 `SMALL_US` 实例（二进制一字不变），
   c3/c4/c5 由 G4/G5（`n ∈ [512,8192]`、`k ≤ 32`）拒掉 ⇒ **理论上八格只该动 c6**。
   若 c3/c4/c5 有任何变化 ⇒ 说明我的「闸门域」假设错了，那本身是负结果。
5. **不许为了读数放松任何闸门**（`k % 8 == 0`、`ignSame`、`n ≤ 8192`、`k ≤ 32`、G10 摊销门）——
   AGENTS §9 ⑳ 与 §5 第 10 条都写了「概率性分支任何一个核回退 ⇒ 那格收益归零」。

---

## 11. 残留风险（诚实清单）

1. **`[UNVERIFIED]` 性能**：50–80 µs 是估计。`Sort32`/`MrgSort` 在 A2 上的真实 cycle 价本机测不了。
2. **真机对齐**：本机只有 `shim1997.h` 的 256/128/32 B 三道闸（已全绿），真机若还有别的隐含对齐要求
   （例如 `DataCopyPad` 的 `blockLen` 与 UB 基址的联合约束），只能在平台上暴露。
3. **`a.probe` 类陷阱**（§4b）：本包已删掉那个闸并写了注释。**复审时若看到任何 `probe`/`ignSame`/`k%8` 之外的
   新闸，先问一句「它在判题 c6 上恒真吗」**。
4. **c6 每核工作集已贴 188 KB 顶**（AGENTS §4(b)）：本包**没有**抬 `V1997_uEnd`（仍是 `191424`，
   `oSCR` 内层重排后剩 224 B 余量）。谁要再加缓冲，先看这条。
5. **`k > 32` 不支持**：`Sort32` 一次只出 32 个元素、4 路合并也只到 32 ⇒ 闸 `G5 kk ≤ 32`。
   判题 c6 的 `k` 在 7–20 档（探针覆盖），但**如果 c6 的 `k` 其实 > 32**，本臂会整核回退、读数等于父包。

---

## 12. 复现命令

```bat
:: 重新生成包（唯一合法写入口；只允许重生成 v1997-c6-sort32-anyk 自己）
python -B build\v1997_sort32\mk.py
python -B build\v1997_sort32\mk_shim.py

:: 判题拓扑（bn=40）语义 + 覆盖探针  ← 本包唯一的机制证据
python -B build\v1997_sort32\test_v1997.py

:: 逐级定位（payload 链路 / 闸门直方图）
python -B build\v1997_sort32\dbg1997.py
python -B build\v1997_sort32\why1997.py 8192 3200 7 9.22

:: 站内四道门（只能跑在 OFF 副本上，见 §7）
python -B build\_suite_vec.py v1997-off-gatetmp
python -B build\_suite_cells.py v1997-off-gatetmp
python -B build\_suite_seg.py v1997-off-gatetmp
python -B build\v1032_pc.py v1997-off-gatetmp 40
python -B build\_prefire_check.py ops/radius/v1997-c6-sort32-anyk --parent=ops/radius/v1996-all8-d2gmask
```

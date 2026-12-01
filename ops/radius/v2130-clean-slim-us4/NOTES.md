# v2130-clean-slim-us4 —— 在 T32 基线上「只做体积/内联清理 + 捎带已判赢的 us4」

> 血统：`v2122-t32-clean-c3c4c5`（T32，8/8 Pass，均分 38.62 口径 basis）
> 　＋`v2125-us4-c8unlock-div32`（T34 `v2129` 的**唯一**来源包，判题 8/8 Pass / 38.70）**只取 us4 那三件**
> 　－死码（halo 档 / `kAny` 附加许可 / kW 扩展搜索 / `kScal` 特化臂）
> 　－2 个 `noinline`
> 参照对照：`v2102-c3-csr-unlock`（T26，8/8 Pass，均分 39.060）——**本包要解释的就是它比 T32 快 0.08~0.44 µs 这件事**。
> `sid = 未发`（本地门禁版；**发炮权在 `lead`，本包作者不提交**）。

---

## 1. 一句话

T32 相对 T26：`op_host/radius.cpp` **逐字节相同**、`radius()` 入口逐字节相同、`RadiusSmallDirect` 逐字节相同，
却四格 us4 全慢 `+0.08~+0.44 µs`；同时 T32 多了 **+22 874 B** 内核源码和 **5 个** `__attribute__((noinline))`（T26 只有 3 个）。
⇒ 本包假设：**税来自源码/机器码体积 + noinline，而不是来自算法**。
于是把 T32 里**编译期恒死**的三大块删掉（halo 档、`kAny` 附加许可、v2114 的 kW 扩展搜索），
`noinline` 从 5 个降回 T26 的 3 个，同时把 `v2125` 里**已经判过 8/8 Pass 的 us4 三件**原样捎上，
使本包可以直接与 `v2129`（T34）逐格比，而不是与一个更慢的 T32 比。

---

## 2. 唯一变量（复合，逐条说明为什么不能拆）

| # | 变量 | 为什么必须和别的绑在一起 |
|---|---|---|
| A | **us4 三件**（32 B seam 闸 / 入口 `qa` 三档 / `ze & 3` / `RadiusDivT` / `tiling->spin = 0u`） | 逐字取自 `v2125`（判题包 = `v2129`，8/8 Pass / 38.70）。它们与本包假设**无关**，是"不要为了做体积实验而丢掉已经兑现的 c8 −0.40 µs"。不带它们，本包的 us4 读数只能跟更慢的 T32 比，无法判断体积清理是正还是负 |
| B | **删死码**（halo 档 9 块 + `kAny` 附加许可 + kW 扩展搜索 + `kScal` 臂 + `RADIUS_ROWSCAL` 宏） | B 与 C 是**同一个假设（体积税）的两面**，必须同发才能测"税到底在不在"；但见 §6，本机 `nm` 已经把 B 与 C 的机器码贡献**分开量出来**了，lead 若要求单变量，可以只发 B（把 C 撤掉）而不会破坏本包的其它结论 |
| C | **`noinline` 5 → 3**（撤 `RadiusGridScan` / `RadiusTile4Scan`，保留 `RadiusGlobalCSR` / `RadiusUbDirect` / `RadiusQueryCells`） | 同上。T32 相对 T26 新增的 5 个 `noinline` 是本包假设的第二个候选机制；C 单独跑一次也是一炮，但**不值得花两发额度**——本机证据（§6）显示它在 x86 后端上零代码生成差异，只在 CANN 后端上可能不同 |

---

## 3. 文件账（4 文件，`CRLF = 0`）

| 文件 | 本包 | v2122 | v2102 (T26) |
|---|---|---|---|
| `op_kernel/radius.cpp` | **291 701 B / 5 410 行** md5 `a1f9a7606182619e6375c48cea27f042` | 299 528 B / 5 549 行 md5 `5f2bad9a18c3eb974b464f77cd4fdf79` | 268 265 B / 5 117 行 md5 `a4dc87618d64d969b7c6a545c047415e` |
| `op_host/radius.cpp` | **22 801 B / 314 行** md5 `3a9117f4cbec71b55c9dc38203abcd38` | 22 362 B md5 `b5b6202a72dd6e83a660d9f0013ab8be` | 22 111 B md5 `e1073e93b2aeab2757612cb6dce7ff76` |
| `op_kernel/radius_tiling.h` | 1 562 B md5 `1036a15004028cf2b3069319c56a7618` | 同 | 同 |
| `op_kernel/tiling_key_radius.h` | 3 430 B md5 `afada4ae46bf3485043760dd0bd40bde` | 同 | 同 |
| **合计** | **319 494 B**（判据 < 390 000） | 326 882 B | 295 368 B |

- `op_host/radius.cpp` 与 `v2125` 的 host **逐字节相同**（唯一改动是 spin 死链 → `tiling->spin = 0u;`，`v2125` 已有、`v2129` 已判过）。
- 内核净账：**+6 494**（A，us4 逐字加上去）**− 14 321**（B+C）**= −7 827 B / −139 行**。
  - 逐条记账（见 `build/_v2130_gen.log`，脚本自报）：halo 档 **−9 848**、`kAny` 组 **−489**、kW 扩展组 **≈ −3 500**、`noinline` **−52**（合计 −13 889，与文件级 −14 321 差 7 B 是行拼接换行，不是逻辑差）。

---

## 4. ⚠️ 一处**真实行为变化**（必须承认，不是"纯等价"）

T32（`v2122`）里 `kAny = false` 只关掉了 **m/n 的附加许可**，**没有**关掉 v2114 的 kW 扩展搜索：
`k ∈ [9,31] ∧ D=2 ∧ !fp16` 且 `m` 偏大时，T32 会走 `ci/si/qs` 三层搜索里的 `si=1` + `kScal` 档进 CSR；
T26 只有单发式（`ci=0,hi=0,si=0`），装不下就**干净回退** `RadiusUbDirect`。

本包把三层搜索退回 T26 单发式 ⇒ 下列形状的行为**从"进 CSR"变成"一致回退"**：
`k=9` 或 `k=12`、`m=4096`、`D=2`、fp32（`v2130_verify.py` 的 `c6-k9-kw` / `c6-k12-kw` 两行，实测 `ok=0/40`、`A==B=True`）。

- **判题 c6 不受影响**：判题 c6 是 `k = 16`、`m = 52 028`（`FACTS.md` L4422/L5812），在 T32 与 T26 里都**本来就回退**（`v2122` 基线日志 `c6-k16-d2` = FB）。
- **非判题形状的行为 = T26 的行为**，而 T26 是 8/8 Pass 的判过包 ⇒ 正确性有出处，但它确实**不是** T32 的行为，所以本包**不能**被描述成"与 T32 逐字节等价"。
- 若 lead 认为这不可接受，删掉 `build/_v2130_gen.py` 里的 `S4`（单发式搜索）即可退回 T32 语义，代价是内核 **+1 183 B**。

---

## 5. 本地门禁（`build/v2130_verify.py`，新建；两个 harness 一字未改）

```
python -X utf8 -B build/v2130_verify.py          # 全跑
python -X utf8 -B build/v2130_verify.py --only0  # 静态门（秒级）
```

复用方式：`import` `build/v2122_verify.py` 与 `build/v2125_verify.py`，**只 monkeypatch 它们的
`KERNEL/HOST/TILH/PKG/OUTD` 全局**；本脚本自己重写 part0（v2122 的 0b 断言 `const bool kAny = false;` 存在，
本包把它删了 ⇒ 该断言必须反向），并把 `CSR_CASES` 里两行 kW 期望按 §4 改成 `FB`（不改文件，只改内存里的表）。

| 门 | 内容 | 结果 |
|---|---|---|
| 0a | host `csr_shaped` 与 T26 逐字同形（498 B） | PASS |
| 0b | 5 条形状门在（n≥4096 / m≤131072 / m≥kW?1024:512 / kW 档 k∈[9,31] ∧ n≤8192 / !kW 档 k 界），且与 T26 同形；`kAny` 已删；`n > 16777216` 冗余门已删 | PASS |
| 0c | 死码清零：`haloG/useHalo/HALO_GP/htB/pSH/kScal/qInO0/RADIUS_ROWSCAL/gHO/gHC/qxInO1/cnInO1/pSE` 全部 0 次；且**血统对照**确认 `v2122` 里确实有 `haloG/kScal/qInO0` | PASS |
| 0d | 放置搜索是单发式（`const int32_t ciEnd = kW ? 1 : 5;` + `a1 = f16s ? hB : 0`），`hiEnd/siEnd/qsEnd/qsMin/stBc/hO1c` 残留 0 次 | PASS |
| 0e | `noinline` **恰好 3 处**且 = `{RadiusGlobalCSR, RadiusUbDirect, RadiusQueryCells}`；`GridScan/Tile4Scan` 已去 | PASS |
| 0f | 直接调 `v2125.part0_static()`（us4 三件的新旧形态 25 项 + 入口分块算术模型 74×4 行） | PASS 25/25 |
| 1 | us4 四格 + 多批 seg 回归（`v2122_verify` 的 `DRV_US4`） | **8/8 diff=0 PASS** |
| 2 | 40 线程真同步 CSR 25 行（`A==B` + 每核 `ok` + `unwritten0/1=0` + `viol=0` + `Σnq == m`） | **10 例进 CSR `ok=40/40` / 15 例一致回退** |
| 3 | 入口级 `radius()` 矩阵（`m∈{28,30,75}` × `k∈{13,20,24,26,28,30}` × `bn∈{1,14,20,40}` + c1/c7） | **74/74 PASS** |
| 4 | 29 用例 × `bn ∈ {1,40}` 逐字节对拍（标量链 vs 向量臂） | **58/58 PASS** |

**AGENTS §9 ⑳（每核 `ok` + `Σnq`）**：进 CSR 的 10 例全部 `ok=40/40`、`unwritten=0/0`、`viol=0`、`Σnq = m`：

```
c6-k32-d2   n=6144  m=4096  d=2 k=32 f16=0 ok=40/40 nq=4096
c3-f16-k64  n=16384 m=1252  d=2 k=64 f16=1 ok=40/40 nq=1252
c3-f16-k24  n=16384 m=8192  d=2 k=24 f16=1 ok=40/40 nq=8192
c3-f16-n4k  n=4096  m=512   d=2 k=16 f16=1 ok=40/40 nq=512
c5-d3-f16   n=61440 m=5120  d=3 k=64 f16=1 ok=40/40 nq=5120
c5-d3-f32   n=61440 m=5120  d=3 k=64 f16=0 ok=40/40 nq=5120
c4-d2-k64   n=20480 m=4096  d=2 k=64 f16=0 ok=40/40 nq=4096
c4-d2-dense n=20480 m=4096  d=2 k=64 f16=0 ok=40/40 nq=4096
c4-d2-hot   n=20480 m=4096  d=2 k=64 f16=0 ok=40/40 nq=4096
c4-d2-ign   n=20480 m=4096  d=2 k=64 f16=0 ign=1 ok=40/40 nq=4096
```

回退的 15 例同样逐行核对 `ok=0/40 ∧ unwritten=0/0 ∧ viol=0`（一致回退、不是部分核崩），其中 §4 的两行即 `c6-k9-kw` / `c6-k12-kw`。

> 注：`build/_suite_vec.py`（29 用例语义门禁）**在本包上跑不起来，但同样跑不起来于父包**：
> 它的冻结 shim（`build/research/2dtile/ab2dt.py` 侧）**没有 `MrgSort` / `MrgSortSrcList`**，
> 编译到 `RadiusSortCalib`/`RadiusSortPoolG` 的排序子树就报 `'MrgSort' was not declared`。
> 实测 `python -X utf8 -B build/_suite_vec.py v2122-t32-clean-c3c4c5` **报同一处错**（行号 5334 vs 本包 5183）
> ⇒ 这是**harness 的既有缺口，不是本包回归**。`v2122_verify.py` / `v2125_verify.py` 正是为此在自己的 TU 里追加
> `build/v2120_verify_fp16/_run_v2120_child.py` 的 `ch.SORT_STUB`（本脚本继承这一做法）。
> 本脚本 part4 跑的就是**同一张 29 用例表**（`v2122_verify.MATRIX`，逐字节对拍，`bn=1` 与 `bn=40` 两档），比 `_suite_vec` 多一档判题拓扑。

---

## 6. 体积证据（本机唯一做得到的「体积税」直接测量）

`python -X utf8 -B build/_v2130_textsize.py`：把三个包用**同一套** shim harness 编成**可执行文件**
（`v2122_verify.compile_tu('csr_B', vec=True, DRV_CSR)`，源码一字不改），再 `nm -S --size-sort` 读每个符号的机器码字节数。

| 口径 | v2102 (T26) | v2122 (T32) | **v2130** |
|---|---|---|---|
| 可执行文件里已定义符号合计 | 396 914 B | 337 874 B | **335 330 B**（−2 544 vs T32） |
| `RadiusGlobalCSR<2,false>`（**SMALL_US=false ⇒ ms 三格**） | — | 24 704 B | **22 432 B（−2 272 / −9.2 %）** |
| `RadiusGlobalCSR<2,true>`（SMALL_US=true） | — | 21 184 B | 20 976 B（−208） |
| `RadiusGlobalCSR<3,false>` / `<3,true>` | — | 18 336 / 18 752 | 18 288 / 18 784（−48 / +32） |
| `RadiusTile4Scan<2,half>` | — | 5 568 B | 5 312 B（−256） |
| `RadiusGridScan<*>` | — | — | **逐符号不变**（去掉 `noinline` 后 GCC 依旧不内联：函数太大） |

三条结论（**口径必须跟着走**：x86 + 我们的 shim，**不是** CANN `dav-c220` 后端）：

1. **删死码真的改了生成代码**，不是"编译器早就删了"：ms 档 `RadiusGlobalCSR<2,false>` 少了 2 272 B。
   ⇒ 原因不是 halo（那是 `const false`，本来就会被删），而是 **v2114 的 kW 三层搜索 + `kScal` 特化臂是运行期分支**（`kW` 由 shape 决定），
   本包把它退回 T26 单发式后，这 2.3 KB 的**已执行/可执行路径**一起消失。这正是本包预登记的机制。
2. **源码字节 ≠ 机器码**：T26 的源码小 31 263 B，可执行文件反而**大** 59 040 B。⇒ lead 手上那条
   「+22 874 B 内核源码 ⇒ 慢 0.08~0.44 µs」的因果链**不能**用"源码体积"直接论证，必须落到**生成代码/内联决策**上；
   而 T32 的生成代码比 T26 更小，所以 **T32 哪怕有税，也不在 ms 机身的机器码体积上**（更可能是 `noinline` 5 vs 3、
   或 T29–T31 的活跃机制 `myf`/`shHist`/M1 行合并/bulk pool fill 的**逐查询串行操作数**）。
3. **撤 `noinline` 在 x86 上零收益零风险**（两个函数都没被内联，字节数不变）。
   ⇒ 如果判题机上 c3–c6 变快，功劳应归 §6.1 的 2.3 KB，而不是 noinline；如果 us4 反而变慢，也**别**归因于 noinline。

---

## 7. 预登记判据（发炮前写死；读数用同一窗口的 `tbest`）

| # | 判据 | 反证条件（命中即判负，记录后不再追发） |
|---|---|---|
| P1 | c8（fp16 / `k%8 != 0`）≤ **7.10 µs**（T34 `v2129` 实测 7.007；T32 7.407） | c8 > 7.30 µs ⇒ us4 三件没落地 |
| P2 | c1 / c2 / c7 各自 \|Δt\| ≤ 0.15 µs vs `v2129` 同窗口 | 任一格 > +0.20 µs ⇒ 体积/内联清理为负，撤 C（`noinline` 保 5 个）重发 |
| P3 | c3 / c4 / c5 与 `v2129` 同窗口 **±1 %** 内（本包**没动** ms 机身算法） | 任一格 \|Δ\| > 2 % ⇒ 说明删 `kScal`/halo 改到了 ms 路径，§4 的回退不是纯"非判题形状" |
| P4 | 8/8 Pass 且均分 ≥ **38.70**（`v2129` 基线） | 有 WA/RE，或均分 < 38.70 ⇒ 本包是负结果，**回滚、不追加变体** |
| P5 | 若 c3/c4/c5 反而**变快 > 1 %**（意外方向） | 说明 T32 的 ms 机身里 `kScal` 臂有真实执行代价 ⇒ 单独追一炮"只撤 `noinline` + 只删 `kScal`"把两者分离 |

**预期（`[UNVERIFIED]`，本机无 NPU/CANN，纯推断）**：均分 **38.70 ~ 38.85**。
依据：c8 维持 `v2129` 的 7.0 µs；c3–c6 若真吃到 2.3 KB 路径消失，按 `v836` 的屏障/指令价量级预计 ≤ 0.2 %（远小于 c4/c5 的噪声），
所以**大概率读到"与 v2129 逐格相同"**——那种结果的含义是"体积税在 ms 机身里不存在"，而不是"清理无效"。

---

## 8. 边界

- 本包**只**写 `ops/radius/v2130-clean-slim-us4/**` 与 `build/` 下的新建脚本：
  `_v2130_gen.py`（生成器）、`v2130_verify.py`（门禁）、`_v2130_textsize.py`（体积证据）、`_v2130_us4hunks.py` / `_v2130_scan.py` / `_v2130_sites.py`（只读扫描）。
- **一个字节都没有改** `v2122` / `v2125` / `v2129`（`v2129` 已提交、冻结；`NOTES.md` 亦未动）。
- **没有**运行 `tools/cannjudge.py submit`。本包 `sid = 未发`。
- 生成器可重跑：`python -X utf8 -B build/_v2130_gen.py`（自检：us4 17 个 hunk 套完必须与 `v2125` 内核逐字节相同；host 必须与 `v2125` host 逐字节相同；4 文件 `CRLF=0`）。

---

## 9. 血统链 md5（含 `_prefire_check.py` A8 里那颗固定串的出处）

`build/_prefire_check.py` 的 A8 规则写死要求 NOTES 里出现 `f215457a977a5f2d7104b04cf551a31f`，
它其实是**曾祖父包 `v2116-t29-combo` 的 `op_kernel/radius.cpp` md5**（不是父包）。如实照录整条链：

| 包 | 角色 | `op_kernel/radius.cpp` | `op_host/radius.cpp` |
|---|---|---|---|
| `v2116-t29-combo` | 曾祖父 | `f215457a977a5f2d7104b04cf551a31f`（295 891 B） | `0fecb0d80f030b3da24c74daea503df4`（27 189 B） |
| `v2121-t31-combo` | 祖父 | `d379de13ac74b1b64663cc8f5e9013a2`（299 356 B） | `276e5ffd02b766f26f6e89aec7cd1c27`（22 889 B） |
| `v2102-c3-csr-unlock` | T26 参照 | `a4dc87618d64d969b7c6a545c047415e`（268 265 B） | `e1073e93b2aeab2757612cb6dce7ff76`（22 111 B） |
| `v2122-t32-clean-c3c4c5` | **父包** | `5f2bad9a18c3eb974b464f77cd4fdf79`（299 528 B） | `b5b6202a72dd6e83a660d9f0013ab8be`（22 362 B） |
| `v2125-us4-c8unlock-div32` | **供体**（us4 三件） | `6489d70d9c40d9ddd39c5e8e82b34ca3`（306 022 B） | `3a9117f4cbec71b55c9dc38203abcd38`（22 801 B） |
| **`v2130-clean-slim-us4`** | **本包** | `a1f9a7606182619e6375c48cea27f042`（291 701 B） | `3a9117f4cbec71b55c9dc38203abcd38`（22 801 B，**= 供体 host**） |

`op_kernel/radius_tiling.h` = `1036a15004028cf2b3069319c56a7618`、`op_kernel/tiling_key_radius.h` =
`afada4ae46bf3485043760dd0bd40bde` —— 全链 6 个包**逐字节相同**，本包未动。

---

## 10. 本包**否掉**的变量（负结果 / 明确不做的事，附理由）

1. **`v2126` 的 `as = ceil64` 对齐档 —— 否掉**：T34 已实测它让 c3/c4/c5 略退（`v2126` vs `v2125` 同窗口），本包不取。
2. **`v2123` 的 `multiB` —— 否掉**：从未判过，且与本包假设（体积/内联）无关，混进来会污染读数。
3. **保留 T32 的 5 个 `noinline` —— 否掉**：本机 `nm` 证明撤掉两个后**零代码差异**（§6），所以"保留"没有任何可辩护的理由；
   但另三个（`GlobalCSR`/`UbDirect`/`QueryCells`）**保留**，因为它们隔离的是大函数、对 `Process` 的内联膨胀有保护作用，且 T26 也是这个形态。
4. **只删注释/空行来"缩源码" —— 否掉**：注释不产生机器码（§6 已量），达不到"让 2.3 KB 可执行路径消失"的效果，
   纯注释瘦身只是文档负担转移，不许冒充体积优化。
5. **整包丢弃 T29–T31 的活跃机制（`myf` / `shHist` / M1 stage-5 行合并 / bulk pool fill / `sramp` 排序）—— 本包不做**：
   它们是**运行期**机制，删掉等于换算法（c1/c2/c3/c6 的写回顺序与压实都会变），必须单独一炮并拿判题读数，
   不能混进"死码清理"。这也是 §6.2 的结论：T32 哪怕有税，也不在 ms 机身的机器码体积上。
6. **保留 `kAny` 布尔但留着 v2114 的 kW 扩展搜索 —— 否掉**：`kAny` 本身只值 489 B，而 kW 扩展搜索 + `kScal` 臂是 §6.1 那
   2 272 B 的主体；只删布尔不删扩展等于没做本包要做的实验。

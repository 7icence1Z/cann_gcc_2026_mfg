# v2554-c5t2

**血统**：`ops/radius/v2523-c4dbl`（基线 kernel `4fa010aeff5dc90dec3d899bebf56e37`，6 215 行 / 349 317 B）
**本包 kernel**：`7ab775a468cb89fa21174bfd3e67ede2`，**6 267 行 / 352 365 B**
**四文件合计**：**380 158 B**（< 399 360 B；`workspace_bytes = 0` 未动）
**结论先行**：机制**已实现且语义正确**，但**在 c5 真实形状上触发 0 次**（实测，见 §4）。
按预登记判据 `|Δ| ≤ 3%` ⇒ **判 `Exact` 的池宽不是 c5 的欠账，本线关闭**；**本包不许发炮**。

---

## 1. 唯一变量（具体到文件与行）

`op_kernel/radius.cpp`：
- **新增** `RadiusCellExactOne<DD>()`（L1836–1874 左右，紧邻 `RadiusCellExact` 之前）：把原来
  `for qq` 循环的**尾巴**（`GatherMask` → tie 8 槽攒批 → 逐命中标量写回 → `counts` 回写 → 返回 `count<k`）
  原样提取成一个 `__aicore__ inline` 函数，语义逐字节等价。
- **改写** `RadiusCellExact<DD>()` 的内层循环（L1892–1950）：`for (int qq…)` → `int qq=0; while (qq<rem)`，
  在 `if constexpr (DD == 3)` 里加**两条相邻查询合并**分支；不满足门时**逐行回落到原链**（原环体一字未改）。
- 其余 `RadiusCellUB` / `static_assert` / host / tiling / `tiling_key` **零改动**（见 §2）。

`DD == 2`（c4 路径）走 `if constexpr` 的另一支 ⇒ **c4/aiv 编译产物与本机制无关**。

## 2. UB 布局：**没有任何改动**（与简报的 B 档方案不同，这里说明为什么）

简报建议「源副本 `2·used` = 13.7 KB，从 `i32`/`o0row`/`o1row` 偷 3.7 KB」。**不需要**：
合并链里两条查询的 `Adds` 标量不同（`−ys[d*512+q]` 与 `−ys[d*512+qb]`），但**源张量同一份**
`u.packed(d)`，所以直接写进 `u.dist` / `u.term` 的两半即可：

| 用途 | 落点 | 宽度 |
|---|---|---|
| A 的平方/累加 | `u.dist[0]` … `u.dist[al)` | `al` |
| B 的平方/累加 | `u.dist[al]` … `u.dist[2al)` | `al` |
| 掩码 | `u.mask` bit`[0,al)` = A，bit`[al,2al)` = B | `2·al` bit ≤ 512 B |
| 命中槽 | A：`u.hits[0]`；B：`u.hits[al]` | 各 `used` |

`al = (used+63)&~63` 是 64 的倍数 ⇒ `al*4 B` 是 256 B 对齐（满足 32 B 写粒度）、`al>>5` 是合法掩码字偏移。
**cap 4096 float ⇒ 硬门 `2·al ≤ 4096`（即 `al ≤ 2048`）**，两条查询加起来 4·al ≤ 8 192 float 正好落进
`dist`(4 096) + `term`(4 096)。

| 缓冲区 | 偏移 | 容量 | 本包 | 基线 |
|---|---|---|---|---|
| `dist` | 104K | 4 096 f | 不变 | 不变 |
| `term` | 120K | 4 096 f | 不变 | 不变 |
| `work`/`hits` | 136K | 4 096 | 不变 | 不变 |
| `mask` | 152K | 512 B | 不变 | 不变 |
| `rows`/`ys`/`counts`/`i32`/`o0row`/`o1row`/tie/`dmsk` | — | — | 不变 | 不变 |
| `static_assert`（含 `170*1024+6144+512*4 <= 192512`） | — | — | **一字未改** | 同 |

## 3. 三条门（本机，串行独占跑）

| 门 | 命令 | 结果 |
|---|---|---|
| 语义 34 | `python -X utf8 -B build\v2202_suite\run_suite.py v2554-c5t2` | **34/34 PASS**，`RESULT: PASS` |
| 薄路/分区 102 | `python -X utf8 -B build\uslean2\harness_uslean32.py v2554-c5t2 --bns=40` | **102/102 PASS**，逐核 `ok=B/B`、`Σnq==m`、`cov=OK` |
| fp16 | `python -X utf8 -B build\halfgate\run_suite_half.py v2554-c5t2` | **编译不过——但父包 `v2523-c4dbl` 同样编译不过** |

第三门的证据（这不是本包引入的回归）：

```
build/halfgate/_out/_tu_v2523-c4dbl.cpp:936:23: error: invalid initialization of reference of type
  'const AscendC::LocalTensor<float>&' from expression of type 'AscendC::LocalTensor<AscendC::half>'
  note: in passing argument 2 of 'void AscendC::CompareScalar(LocalTensor<unsigned char>,
        const LocalTensor<float>&, float, CMPMODE, uint32_t)'
```

⇒ `build/halfgate` 的 shim 与这条血统（`CompareScalar` 掩码类型）**不兼容**，对父包也恒红，
**对本次改动零判别力**。不把它记成 PASS，也不记成我们的回归。

## 4. 机制触发实测（`build/c5t2_probe.py`，c5 形状）

夹具：`n=61440, m=1515, D=3, k=64, f16, r=42, half=400, bn=40`（全量扫 golden 逐字节对拍）。

```
c5-n61440-m1515-r42          OK
   [Exact 入口] 次数=34  Σused=134768  isLast=1  used>2048=34  合并分支=0
   [门分解]     iter=2711 skip=1118 c1=4 c2=3 c3=0
   [used]       n=34 min=2720 p50=4008 max=4088
```

- **`RadiusCellExact` 的 34 次调用，`used` 全部 > 2 048**（min 2 720 ⇒ `2·al = 5 504`），
  门 `2·al ≤ 4096` **一次未过** ⇒ 合并分支 **0 次**。
- 仅 4 次非跳过迭代满足 `2·al ≤ 4096`，其中 3 次满足 `qq+1<rem`，但 `c3=0`：
  **相邻一条查询的 `count` 已经是 `k`（该查询已满）**，无处可并。

### 4.1 为什么这是结构性的（代码律，不是夹具偶然）

1. **中途 flush 的 `used` 恒 > 2 048**：`radius.cpp` L2178 `if (used > u.packet)`（`u.packet=2048`）
   才会去探 `count`，L2184 `count>0 && used+need>u.capacity`（4 096）才 flush
   ⇒ flush 时刻 `used ∈ (2 048, 4 096]` ⇒ `al ∈ [2 112, 4 096]` ⇒ **`2·al ≥ 4 224 > 4 096`**，
   合并门**按构造永不成立**。
2. **`used ≤ 2048` 的档位不走这条函数**：单趟干净（无 flush）时 L2221 `fastOk && cleanSinglePass`
   直接进 `RadiusCellExactFast`（那里是 T=4 攒批），根本不进 `RadiusCellExact`。
3. **flush 之后的收尾慢路**（`used ≤ 2048` 的那 3 次）里，绝大多数查询 `count==k` 被 `continue` 跳过
   （`skip=1118/2711`），剩下未满的查询是**孤立**的 ⇒ 相邻可并对概率≈0（实测 `c3=0`）。

⇒ **池宽冗余在"有冗余"的档位（稀疏、无 flush）已经被 `ExactFast` 吃掉；在 `Exact` 真正跑的档位
（有 flush、池宽 > 2048 lane）又被 UB 容量挡死。** T=2 合并拿不到那 3.4×。

## 5. 预登记判据与判定

- 预登记：`200.35 → ≤176 µs`（−12%）＝成功；176–190＝保留；`|Δ| ≤ 3%` ＝判
  「`Exact` 的池宽不是 c5 的欠账」并关线；任何一格变慢＝回滚。
- 实测：**机制执行 0 次** ⇒ 与基线的**已执行指令**逐条相同（差别只有 `while` 与 `if constexpr` 的
  编译期形态、+3 048 B 体积）。预期 `Δµs = 0.00`、`Δ均分 = 0.00`（`[UNVERIFIED]`：本机无 NPU，
  判题机读数只有发炮才有；但"0 次触发"是**代码+计数器**双证据，不是估计）。
- ⇒ 落在 `|Δ| ≤ 3%`，**判「池宽不是 c5 的欠账」，本线关闭**。本包**不发炮**。

## 6. 变异自证（简报要求）

把 B 的 `Adds` 落点由 `u.dist[al]` 改回 `u.dist`（=「只写前 `used` 条」），
`python -X utf8 -B build\c5t2_probe.py v2554-c5t2 --mut1 --cap=512`：

```
c5-n61440-m1515-r42          OK        ← 变异体仍然绿
[Exact 入口] 次数=68 … 合并分支=0
```

**门不变红**。按简报纪律，如实记：**「本机零覆盖，判题机赌」**。
但比"零覆盖"更强的一点是：这里是**机制零触发**（§4.1 是代码律），不是"夹具没覆盖到"——
即便判题机换密度，两条路也都堵死（要么 `used>2048`，要么根本不进 `Exact`）。
（`--cap=512` 的强逼近本想逼出低 `used` 的 flush，但该补丁对 `used` 分布没有可观测影响，
**不拿它当证据**；只用它说明变异体在低 `used` 档也未被判红。）

## 7. 最大的风险（如实）

1. **反证条件**：若判题机 c5 的 `u.capacity` 不是 4 096，或 `u.packet` 不是 2 048（即 §4.1 的两个常量
   在这条血统里被别处改过），上面的结构性结论就不成立。已核：`RadiusCellUB` 里 `packet=slab=2048`、
   `capacity=4096`，且 L2178/L2184 两处引用未改。
2. **夹具代表性**：`used` 分布来自合成夹具（`r=42`，稠密）。但结论 1 用的是**常量不等式**，
   与夹具无关；结论 3 的 `c3=0` 才是夹具相关的，只作辅助。
3. **体积税**：+3 048 B / +52 行（`RadiusCellExactOne` 内联后展开两份调用点）。虽然 `[REAL PLATFORM]`
   量到过"死码 0.005 µs/KB"≈可忽略，但机制既然 0 次触发，这 3 KB 就是**纯税** ⇒ 不发炮。
4. **不要顺手把 `capacity` 改成 2 048 去"救活"合并**：那会让 flush 次数翻倍，
   且每次 flush 的固定成本（Q=8 的 `Duplicate`/`Cast`/`DataCopyPad`）是另一笔账，本包没测。

## 8. 边界自检

- 只新建/改动：`ops/radius/v2554-c5t2/**`（4 文件 + 本 NOTES）、`build/c5t2_probe.py`、`build/c5t2/REPORT.md`。
- **未动**：任何已有 `ops/radius/` 包、`build/` 既有脚本、`data/`、`tools/`、`AGENTS.md`、`docs/`、`refs/`。
- **未做**：`build/fire_pkg.py`、`tools/cannjudge.py submit`、任何 `git add/commit/push/merge/rebase/reset`。
- 换行：kernel `LF=6267 / CRLF=0 / 裸CR=0 / U+FFFD=0`；四文件 380 158 B。
- 判题机侧一切数字均为 `[UNVERIFIED]`；本文件所有"实测"只指**本机 CPU shim/c++ 语义级**读数。

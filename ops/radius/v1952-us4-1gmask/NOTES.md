# v1952-us4-1gmask —— µs 独立小核 `RadiusSmallDirect` 的**每查询收尾**从「2 次满宽 `GatherMask` + 1 次满宽 `Adds`」砍到「**1 次满宽 `GatherMask` + 32/64-lane 浮点魔数链**」

**sid：未发。**

## 0. 一句话

父包 `v1930-us4-novs` 每条查询的收尾要付 **3 条满宽（最多 2048 lane）向量 op**
（`GatherMask(tmp1←ixi)` 取点号 j、`GatherMask(tmp0←qq)` 取查询号 qi、`Adds(qq,qq,1,nvu)` 把 `qq` 递推）。
本包把后两条**整条删掉**：查询号不再靠第二次压实取出来，而是用**命中已知**这个事实，
在 **`kk ≤ 64` lane** 上用 4 条浮点算术「算」出来（`Mins→Adds→Muls→Adds`），
并把 int32 恒等表换成 **float 恒等表 `ixf`**（同一个 8 KB 槽、零新增 UB、**零 int→float `Cast`**）。

⇒ 每查询满宽向量 op **3 → 1**（lane 总量 `3·nvu → 1·nvu + 5·64`）。
**判题耗时/分数一律 `[UNVERIFIED]`**（本机没有 NPU，见 §6/§8）。

---

## 1. 血统、唯一变量、md5

| 角色 | 包 | 文件 | 字节 | md5 |
|---|---|---|---|---|
| 血统父包 | `ops/radius/v1930-us4-novs`（均分 35.78，唯一变量 = 逐查询循环压实+定长写回） | `op_kernel/radius.cpp` | 155077 | `3CFA6FDA59B134D94F5640F612729DDC` |
| **本包** | `ops/radius/v1952-us4-1gmask` | `op_kernel/radius.cpp` | **159697** | **`2B44B1D08B17B5D49B6416B253BAA8A6`** |

**另外 4 个提交面文件与父包逐字节相同**（`_prefire_check.py` 已核）：

| 文件 | 字节 | md5 | 与父包 |
|---|---|---|---|
| `op_host/radius.cpp` | 13440 | `C281F275527B9B83538CD82513BFC720` | 相同 |
| `op_kernel/radius_tiling.h` | 1562 | `1036A15004028CF2B3069319C56A7618` | 相同 |
| `op_kernel/tiling_key_radius.h` | 1146 | `C34C69A6DDB6E9922249C51E8A2A1E88` | 相同 |
| `op_kernel/radius.cpp` | 159697 | `2B44B1D08B17B5D49B6416B253BAA8A6` | **唯一改动** |

换行：包内**所有**文件 `crlf = 0`（LF-only）、UTF-8 无 BOM。

**唯一变量（一个函数、一个循环体）**：`RadiusSmallDirect<DD, FP16>` 的**逐查询收尾**（`op_kernel/radius.cpp`
L1902 起的函数、L2067–L2104 的循环体）。**函数之外一个字节没动**：`RadiusRunRange` 的所有进臂判据、
`RadiusQueryCells` / `RadiusGridScan` / `RadiusVecGateScan*` / `RadiusScanQuery` / host 侧 / 模板 key 全部逐字节同父包
（`_prefire_check.py`：新增/改动 78 行，**全部落在 L1886–L2104**）。

---

## 2. 改了什么（逐行）

### 2.1 入口闸：加一条 `fail-closed`（L1908–L1913）

```cpp
if (!((!a.seg) || (a.bx == 1)) || n < 64 || n > 2048 || kk <= 0 || kk > 64 || ((kk & 7) != 0) ||
    nq <= 0 || nq > 16 || !(a.r > 0.0f) || !(a.r2 <= 3.402823466e38f) ||
    a.m >= 16777215) { return false; }        //  [v1952 新增] 拒绝式合取：太大就 decline
```

**为什么**：魔数链第 ③ 步是 `Muls(ft, ft, (float)(int32_t)(qi + 1), kki)`。`qi + 1 ≤ a.m`，
fp32 只对 **`< 2^24`** 的整数逐位精确；这条闸把「恰好 2^24」也排除（`>= 16777215`）。
判题仪器上 `a.m` 远小于此 ⇒ **零代价**。写错方向的后果是灾难性的（写反了就**恒 decline**、整包退化成标量链），
所以 §5 的 P2/P4 专门把这一条钉住。

### 2.2 恒等表：`ixi`(int32) → `ixf`(float)（L1934 槽名、L1955–1957 声明、L1982–L2000 建表）

```cpp
constexpr uint32_t oIXI  = oIX + 8192u;    // 8 KB，槽偏移**一个字节没动**
LocalTensor<float>    ixf  (TPosition::VECCALC, oIXI,  NB);   // 原 `ixi` 的同一个槽
...
for (int32_t j = 0; j < 8; ++j) { ixs.SetValue((uint32_t)j, j * st);  ixf.SetValue((uint32_t)j, (float)j); }
for (uint32_t sp = 8u; sp < nvu; sp <<= 1) {
    const uint32_t cnt = (nvu - sp < sp) ? (nvu - sp) : sp;
    const int32_t  c8  = (int32_t)((cnt + 7u) & ~7u);
    Adds(ixs[sp], ixs, (int32_t)sp * st,   c8);
    Adds(ixf[sp], ixf, (float)(int32_t)sp, c8);   // AICore 禁 `(float)<无符号>` ⇒ 必须 `(float)(int32_t)`
    PipeBarrier<PIPE_V>();
}
```

* 前 8 项标量 `SetValue((float)j)`，之后**纯 float 域倍增**（`Adds`，步长 `(float)sp`）。
  `n ≤ 2048 < 2^24` ⇒ `sp + i` 与 `0.0f..(n-1).0f` 在 fp32 中**逐位精确**。
* **建表过程一个 `Cast` 都没有** —— 这是本包与 `v371`（`int↔float` 向量 `Cast` 造表）的**本质区别**（见 §3）。
* `ixs`/`ixf` **共用** `oIX`/`oIXI` 两块 8 KB，容量等价（`NB` 个 float 与 `NB` 个 int32 字节数相同）⇒ **零新增 UB**。

### 2.3 循环体收尾（L2090–L2104，本包唯一的行为改动）

父包（L2048–L2058 对应位置）：

```cpp
GatherMask(tmp1, ixi, mask, ...);   // ① 满宽 nvu lane  取点号 j
GatherMask(tmp0, qq,  mask, ...);   // ② 满宽 nvu lane  取查询号 qi
Adds(qq, qq, 1, nvu);               // ③ 满宽 nvu lane  把 qq 推到下一轮
```

本包：

```cpp
Duplicate(tmpf, -1.0f, kki);                                  // (a) 只 kki ≤ 64 lane = 1 repeat
PipeBarrier<PIPE_V>();
uint64_t selv = 0;                                            // 只作 GatherMask 的引用左值，**永不读**
GatherMask(tmpf.ReinterpretCast<int32_t>(), ixf.ReinterpretCast<int32_t>(),
           mk8.ReinterpretCast<uint32_t>(), true, nvu, {1,1,0,0}, selv);   // (b) 全循环唯一一次满宽压实
PipeBarrier<PIPE_V>();
Cast(o1i[rowOff], tmpf, RoundMode::CAST_ROUND, kki);          // (c) o1 行：命中 -> j，空槽 -> -1
Mins(ft, tmpf, 0.0f, kki);                                    // (d) 魔数链①：命中 0   / 空槽 -1
PipeBarrier<PIPE_V>();
Adds(ft, ft, 1.0f, kki);                                      //     魔数链②：命中 1   / 空槽 0
PipeBarrier<PIPE_V>();
Muls(ft, ft, (float)(int32_t)(qi + 1), kki);                  //     魔数链③：命中 qi+1 / 空槽 0
PipeBarrier<PIPE_V>();
Adds(ft, ft, -1.0f, kki);                                     //     魔数链④：命中 qi  / 空槽 -1
PipeBarrier<PIPE_V>();
Cast(o0i[rowOff], ft, RoundMode::CAST_ROUND, kki);            // (e) o0 行：命中 -> qi，空槽 -> -1
PipeBarrier<PIPE_V>();
```

**魔数链为什么成立**：`tmpf` 里命中槽是 `j ≥ 0`、空槽是 `-1`。
`Mins(t, -1.0f)` 把 `j` 与 `-1` **同时**映成 `-1`（`j ≥ 0 ⇒ min(j,-1) = -1`），
⇒ 空槽得 `-1`、命中得 `0`，之后就与 `j` **完全无关**了：`+1`、`×(qi+1)`、`−1` ⇒ 命中 `qi`、空槽 `-1`。
**注意 `Mins` 不是 `Max`**：若写成 `Max(t, 0.0f)`，命中也变 `0`、空槽也变 `0` ⇒ 一切槽都写成 `qi`（整包错），
这正是 §5 的 P4 锚点里必须逐条按顺序检查的原因。

**UB 复用（两块都在本点已死，零新增 UB）**：
`oTT`（8 KB）在 `CompareScalar` 之后已死 ⇒ 作 `tmpf`（压实缓冲，容量 `NB ≥ nvu`）；
`oD2`（8 KB）同样已死 ⇒ 作 `ft`（魔数链累加器，只用前 `kki` lane）。
**`oIX`（8 KB）整块不再使用**（父包拿它当 `qq`），但**布局一个字节没动**（缩它会挪 `oO0/oO1`，等于顺手改布局）。
`uEnd = 127232 B = 124.25 KB ≤ 188 KB`。

**对齐**：`oO0I`/`oO1I` 是 256 B 的倍数；`rowOff = q·kk` 且 `kk % 8 == 0` ⇒ `rowOff·4` 严格 32 B 对齐；
`kki·4` 也是 32 B 的倍数 ⇒ 两条 `Cast` 落盘不产生"半个 32 B 块"。

**屏障**：`PipeBarrier<PIPE_V>()` 在**每一对**相邻 UB 向量读写之间都插了（含 `ignSame` 分支的两条 `PIPE_ALL`，
它们与父包逐字相同）。循环体里 `PIPE_V` 12 道、`PIPE_ALL` 3 道（其中 2 道在 `if (a.ignSame)` 内）。

---

## 3. 为什么不是已闭的方向（逐条对 `AGENTS.md` §0.5 第 1 条）

§0.5 第 1 条封的是**造表向量化**的四种具体形态：`v365` 的 `Muls<int32>`、`v371` 的 `int↔float` 向量 `Cast`、
`v370` 的 `ArithProgression<int32_t>`、`v640` 的 `CreateVecIndex` + int32 `Muls`。本包：

1. **建表不用 `Cast`**：`ixf` 的前 8 项是标量 `SetValue((float)j)`，之后是 float 域的 `Adds` 倍增。
   `v371` 之所以炸，是「int 表 → 向量 `Cast` → float 表」这条路；本包**表从一开始就在 float 域里长大**，
   比较级上等于 `v719-tabdouble`（`Adds` 倍增，判题 8/8 Pass、八格全有读数）的**换域版**。
2. **`Muls` 在 float 域**：魔数链的 `Muls(ft, ft, (float)(qi+1), kki)` 作用在 `LocalTensor<float>` 上，
   `kki ≤ 64`；`v365` 封的是 `Muls` 作用在 **int32 表**上（`ntab` 上千、满宽）。**同族不同坑**。
   实证：`ops/radius/v1942-cells-novs` 已在 Atlas A2 判题 **8/8 Pass（prec=1）**，
   里面 `RadiusCellExactFast` 用的就是**同一条** `Mins→Adds→Muls→Adds→Cast` 64-lane 浮点魔数链
   （见该包 L1724–L1780 与 L1483–L1485 的 `idtie/` 布局）。
3. **`Cast(int32_t ← float)` 是 §0.8 第 1 条那条"可用"族**（`Cast(int64←int32)` 已判题实证可用；
   `v1942` 更直接实证了 `Cast<int32_t,float>(..., CAST_ROUND, kk)`）。本包只做 float→int32，
   **不做** int32→float；值全是精确整数 ⇒ 舍入模式不影响结果（`CAST_ROUND` 与截断等价）。
4. **不是"造表换形态"**：父包的 `qq` 预填是**每核一次**的 8 KB 写，删掉它是**删代码**（净少一次满宽 `Duplicate`/`Adds`），
   不是"把造表改成向量化去赌"。

---

## 4. 入口闸（本包在哪些格上"真的会跑"）

```cpp
if (!((!a.seg) || (a.bx == 1)) || n < 64 || n > 2048 || kk <= 0 || kk > 64 || ((kk & 7) != 0) ||
    nq <= 0 || nq > 16 || !(a.r > 0.0f) || !(a.r2 <= 3.402823466e38f) || a.m >= 16777215)  // L1908-1913
{ return false; }
if (sLo < a0 || sHi > b0 || sLo < a1 || sHi > b1) { return false; }                        // 写窗
if ((((uint64_t)(uintptr_t)p0) & 31u) != 0u || (((uint64_t)(uintptr_t)p1) & 31u) != 0u) {  // 32 B 对齐
    return false;
}
```

⇒ `n ∈ [64, 2048]`、`k ∈ (0,64]` 且 `k % 8 == 0`、每核查询数 `nq ≤ 16`、`r > 0`、`a.m < 16777215`、`p0/p1` 32 B 对齐。
任何一条不满足就 `return false`，**回落到父包原有路径，输出必须逐字节不变**（§5 的 P1/P2/P8 钉这个）。

⚠️ **本包只覆盖 `SMALL_US == true`（µs 四格 c1/c2/c7/c8）**。ms 四格走 `SMALL_US = 0` ⇒ 本包**不碰**它们，
**也不解决它们**（这是本包的边界，不是"顺手修好了"）。

---

## 5. 门禁现实 + 本包补的第七道门

### 5.1 空白：**默认五道门对本包的改动零覆盖**

`_suite_vec.py` / `_suite_cells.py` / `_suite_seg.py` / `v1032_pc.py` / `_prefire_check.py` 的 TU 都按
`SMALL_US = false` 编译（`RadiusRunRange<DD, FP16>` 用默认第三参），**`RadiusSmallDirect` 一次都不会被调用**
⇒ 五道全绿只等于"别处没动"，对本包的机制**零信息量**（`AGENTS.md` §4(d)/§9⑳ 的同一类盲点）。

### 5.2 补齐：`build/v1952_1gmask/test_v1952.py`（**新建，非常设门禁**）

五列对拍：`REF`（标量链 `RadiusRunRange<...>`，不定义 `RADIUS_HAVE_VEC`）、
`B`（本包 `SMALL_US=false`）、`T`（本包 `SMALL_US=true`）、`PAR`（**父包** `SMALL_US=true`）、
`NEG`（`T` 但把尾部 `-1.0f` 改成 `-2.0f`，负向对照）。

七条判据（跑之前就写死）：

| # | 判据 | 实测 |
|---|---|---|
| P1 | `REF == B == T == PAR` **逐字节** | **75/75 组（25 用例 × bn=1/20/40）全等** |
| P2 | `hit`/`decl`（`RadiusSmallDirect` 进入次数）= 预登记值（含 `n=32`、`n=2049` 两个**必然 decline** 的反例） | 全等 |
| P3 | 32 B 对齐：14 个 UB 偏移 `% 32 == 0`、tensor 基址 `% 256`、`rowOff·4`、`kk·4`、`tot·8`、`nvu ≤ 2048`、`uEnd ≤ 188 KB` | PASS（常量结论） |
| P4 | 源码结构防回退：循环里**恰好 1 个** `GatherMask(`；**无** `qq`/`tmp0`/`tmp1`/`selv2`/`Adds(qq`；7 个有序锚点且每对之间都有 `PipeBarrier<PIPE_V>()`；**恰好 2 条** `PIPE_ALL` 且都在 `if (a.ignSame)` 内；循环里无 `o0i/o1i.SetValue`、恰好 1 处 `d2.SetValue`；`ixf` 用 float 域 `Adds` 建表、无 `ixi`、全文无 `(float)(<非 int32_t>)` | PASS |
| P5 | 覆盖率自证（numpy 独立算 `h`）：zero=3 / sparse=14 / dense=8；`k={8,16,32,64}`、`D={2,3}`、`dtype={f32,f16}`、`ignSame={0,1}`、`n={32..2049}` | PASS |
| P6 | **负向对照**：`hmax < k` ⇒ `NEG ≠ REF`（15 例）；`hmin >= k` ⇒ `NEG == REF`（8 例）；`decl-*` 2 例 skip | PASS |
| P7 | 每核负载自证：`Σnq == m`（18 个 `(m,bn)` 组合）+ 每核 `nq` 值域 | PASS |
| P8 | **运行期** `GatherMask` 计数 A/B：`T` 每查询 **1 次**、`PAR` 每查询 **2 次** | **`T=8 / PAR=16`（`m=8`）等 75 组全中**；`vec(T) = vec(PAR) − 命中查询数`（每查询正好少 1 条向量 op） |

> P8 是本包唯一"机制真的省了东西"的**运行期**证据（不是源码推断）：
> 同一份输入、同一个 `SMALL_US=true` 调用点，父包做 2 次 `GatherMask`、本包做 1 次。

### 5.3 这道门抓到的**真 bug**（诚实记录）

第一版内核把那条新闸写成了 `a.m < 16777215`（拒绝式合取里写成了**接受式**）⇒ **恒 decline**、
`RadiusSmallDirect` 一次都不跑、整包静默退化成标量链。**五道默认门全绿、`_prefire_check` 也 PASS**，
只有 `test_v1952.py` 的 P2/P8 一眼看穿（`hit=0`、`gmsk T=0`）。**这就是 §5.1 那条空白的价格。**

---

## 6. 每查询净增减 + 预期增益 `[UNVERIFIED]`

### 6.1 每查询（`ignSame == 0`，`kk ≤ 64`，`nvu = al ≤ 2048`）

| 项 | 父包 | 本包 |
|---|---|---|
| 满宽（`nvu` lane）`GatherMask` | 2 | **1** |
| 满宽（`nvu` lane）`Adds` | 1（`qq` 递推） | **0** |
| `kk ≤ 64` lane 的 op | 0 | 1×`Duplicate` + 4×魔数链 = 5（≈ 320 lane @ `nvu=2048,kk=64`） |
| `kk ≤ 64` lane 的 `Cast` | 1（`o1i`） | 2（`o1i` + `o0i`） |
| `PIPE_V` 屏障 | 约 6 | 约 12（魔数链每步一道） |

**lane 账**：满宽向量流量 `3·nvu → 1·nvu + 320`，`nvu=2048` 时 **−60.6%**；
但 `nvu=64` 时 `3·64 → 64+320` 反而**变多**（`k ≥ n` 的极小格）——这是**已知的代价方向**，
见 §7 的风险与 §6.2 的反证条件。

### 6.2 预期增益 `[UNVERIFIED]` —— 只报量级，不报分数

* 若满宽向量 op 与 `nvu` 成正比（`FACTS.md` §17.1/§23 的 0.156 cycle/lane 是**我们自己的有效价**，
  不是硬件峰值），则每查询省 `≈ 2·nvu − 320` lane。
  在判题 c1（`n = 512 档`）的 `nvu ≈ 512` 上 ≈ `704 lane ≈ 110 cycle`；
  `m = 75`、20 核 ⇒ 每核 4 条 ⇒ **每核 ≈ 440 cycle ≈ 0.29 µs**（按 A2 的 1.5 GHz 量级虚算）`[UNVERIFIED]`。
* **这个数字不可信也不要信**：① `GatherMask` 的单价不是 lane 线性的（它是带掩码的压缩搬移）；
  ② 0.156 cycle/lane 是 ms 档的**有效价**，套到 µs 档没有实证；③ 本机没有 NPU。
  ⇒ 真值只能由判题机给（`build\cannjudge.py submit`，**本包未发**）。
* 若只当"每查询少 1 条满宽 `GatherMask`（= 少一次 2048-lane 的压缩）"来读，
  在 `m=75` 的 c1 上就是**少了 75 次满宽压缩**；`c2/c8` 的 `m` 未知（`AGENTS.md` §0.3 ④），**不外推**。

### 6.3 发炮后的预登记判据（**发之前写死，发之后不许改口径**）

1. **主判据**：µs 四格（c1/c2/c7/c8）里**至少两格**的 µs 相对「**同夜重交的父包基线**」下降
   **≥ 2%**（`c1/c7/c8` 单发可见阈 `0.05 µs`、`c2` 需 `≥ 0.4 µs`，`AGENTS.md` §0.6）。
   参考换算（四格都动、比值按 1.55–1.60 估）：3% ⇒ 均分 **+0.84~0.90**；2% ⇒ **+0.55~0.59**；1% ⇒ **+0.27~0.29**。
   （`score = 100/(1 + ln(t/tbest)/ln1.5)`，四步：比值 → `÷ 0.405465` → `+1` → `100÷`。）
2. **必须 8/8 Pass**；**ms 四格（c3–c6）与基线逐格差值 ≤ 0.5%** —— 它们走 `SMALL_US = 0`，本包不碰；
   若 ms 动了，说明改动漏到了共享代码 ⇒ **直接判负**。
3. **反证（预登记）**：若四格**全部持平**（各格 ≤ 0.5%）⇒ 判「满宽 `GatherMask` 不是铸价项」，本包作废、回滚。
   若**小 `n` 的格（`kk·nvu` 比例大的档）变慢而大 `n` 变快** ⇒ 判「5 条 64-lane 魔数链 + 7 道屏障的固定开销
   ≥ 省下的满宽 op」，本包作废，改回「少屏障」的方向（把魔数链并成 2 条）。
4. **不许**把本包用于 ms 四格，也不许因为"只省 µs 四格"就降级——`AGENTS.md` §5 第 8 条：所有格一律平等。

---

## 7. 风险与失败模式（按可能性排）

1. **真机 `GatherMask` 的写粒度**：父包靠"大缓冲 + 定长回写"免疫 8 lane/32 B 粒度；
   本包**同样**免疫（`tmpf` 容量 `NB=2048 ≥ nvu`，回写长度是 `kki`）。
   **这条不是我新赌的**：父包 `v1930` 的 L2048–L2057 就是「`Duplicate(-1, kki)` → 满宽 `GatherMask`
   → `Adds(o1i[rowOff], tmp1, 0, kki)` 定长写回」，而它是**判题 8/8 Pass、均分 35.78** 的包
   ⇒ 「压实进 `-1` 预填缓冲后按 `kk` 定长写回」这条已在真机被证实**不会**在 `[w, kk)` 里留下垃圾。
   本包换的只是"第二份压实"和"回写用的向量 op 类型"（`Adds` → `Cast` + 魔数链），粒度前提**完全继承**。
   本地桩**模拟不了**这条粒度（只写 `w` 个元素）⇒ 这仍是 §7 里唯一一条 `[UNVERIFIED]` 的**继承**风险。
2. **`Mins(ft, tmpf, 0.0f)` 与 `tmpf` 的别名**：`ft`（`oD2`）与 `tmpf`（`oTT`）**不同槽**，无别名问题。
   L2095 的 `Cast(o1i,...)` 与 L2096 的 `Mins(ft, tmpf, ...)` 之间**没有**屏障 —— 两者互不写同一块
   （`oO1I` vs `oD2`）⇒ 可并行，故意不插（省一道 `PIPE_V`）。
3. **`selv` 只写不读**：`GatherMask` 的第 7 参是引用出参，本包声明 `uint64_t selv = 0` 后**永不读**，
   `-Wunused` 可能警告（`-w` 关掉；AscendC 编译器不吃这条）⇒ 若真机编译报 unused，
   把 `selv` 提到循环外（这不会改变语义，因为从未读它）。
4. **`Muls` 的操作数是标量立即数**：`(float)(int32_t)(qi + 1)`，`qi` 是 `int64_t` ⇒ 先窄化到 `int32_t`
   再转 float（**AICore 禁 `(float)<无符号>`**，`AGENTS.md` §4 第 7 条）。
   值域由 §2.1 的闸保证 `< 2^24`。
5. **精度**：`o0` 写的是 `qi`（整数）、`o1` 写的是 `j`（整数），两处 `CAST_ROUND` 对精确整数等价于恒等。
   未命中槽仍是 `-1`（`Duplicate` 预填 + `Mins` 映射），与父包**逐字节同**（P1/P6 实测）。

---

## 8. 发炮读数

**sid：未发。** 本包**没有**任何判题机读数；下面这些是**本地**状态（2026-11-28）：

| 门 | 命令（`python -X utf8 -B`） | 结果 |
|---|---|---|
| vec 语义 | `build/_suite_vec.py v1952-us4-1gmask` | **PASS（0 / 29）** |
| cells 语义 | `build/_suite_cells.py v1952-us4-1gmask` | **PASS（0 / 8）** |
| seg 语义 | `build/_suite_seg.py v1952-us4-1gmask` | **PASS（0 / 13）** |
| 判题拓扑计数 | `build/v1032_pc.py v1952-us4-1gmask 40` | **PASS（0 / 8）** |
| 提交面自检 | `build/_prefire_check.py ops/radius/v1952-us4-1gmask --parent=ops/radius/v1930-us4-novs` | `差分：新增/改动 78 行` / **0 err 0 warn / PASS（可发）** |
| **`SMALL_US=true` 五列对拍** | `build/v1952_1gmask/test_v1952.py` | **PASS（0 处）**；25 用例 × `bn∈{1,20,40}` = 75 组逐字节等；`gmsk` **T=1×/查询 vs PAR=2×/查询** |

⚠️ 前五道门对 `RadiusSmallDirect` **零覆盖**（§5.1）⇒ 它们全绿**不代表**本包能跑；第六道才是本包的证据。

---

## 9. 逐行自查（对 `_prefire_check.py` 的 78 行差分）

| 差分块（父行 → 子行） | 内容 | 风险 |
|---|---|---|
| 1886 → 1886–1887 | 函数头注释两行 | 无 |
| 1888 → 1889 | 注释：删掉 ①②③ 的说明 | 无 |
| 1893 → 1894–1900 | 新增 7 行注释（§4 的依据） | 无 |
| 1900 → 1908–1913 | **入口闸加 `a.m >= 16777215`** + 4 行注释 | §2.1 |
| 1921 → 1934 | `oIXI` 注释改成 float 恒等表 | 无（偏移不变） |
| 1942 → 1955–1957 | `ixi`(int32) → `ixf`(float) 声明 + 注释 | 无（同槽） |
| 1967 → 1982–1986 | 建表注释 5 行 | 无 |
| 1971 → 1990 | `ixf.SetValue((uint32_t)j, (float)j)` | 无 |
| 1978–1979 → 1997–1998 | `Adds(ixf[sp], ixf, (float)(int32_t)sp, c8)` | §2.2 |
| 2003–2004 → 2022–2025 | 循环头注释（`qq` 已删） | 无 |
| 2010–2011 → 2031–2032 | 循环头注释 | 无 |
| 2013 → 2034 | 循环头注释 | 无 |
| 2015–2018 → 2036–2061 | **26 行注释**：唯一变量的机制、硬件依据、UB 复用、对齐 | 无（纯注释） |
| 2020 → 2063 | 注释 | 无 |
| 2022–2026 → 2065–2066 | `tmpf`（`oTT`）/`ft`（`oD2`）声明 | §2.3 |
| 2048–2049 → 2088 | `Duplicate(tmpf, -1.0f, kki)` | §2.3 |
| 2051–2053 → 2090–2092 | `selv` + **唯一一次** `GatherMask` | §2.3 |
| 2056–2058 → 2095–2104 | `Cast(o1i)` + 魔数链 4 op + `Cast(o0i)` | §2.3 |

**函数之外零改动**；`op_host` / 两个头文件与父包逐字节相同（§1 表）。

---

## 10. 一句话结论

父包每条查询付 **2 次满宽 `GatherMask` + 1 次满宽 `Adds`**；本包把查询号从"第二次压实取"改成
"**命中已知 ⇒ 在 64 lane 上用 4 条浮点算术算**"，于是只剩 **1 次满宽 `GatherMask`**，
且表是 **float 恒等表**（零 int→float `Cast`、零新增 UB、零布局变动）。
**语义与写入序在 75 组（25 用例 × 3 拓扑）上逐字节等价，机制经运行期计数证实（1 次 vs 2 次/查询）；
耗时与分数一律 `[UNVERIFIED]`，等判题机。**

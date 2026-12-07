# v2549-c1ops

## 0. 血统 / 唯一变量 / 本包是谁的子集

- **血统**：`v2523-c4dbl` → `v2541-c1forge` → **本包**。内核 `op_kernel/radius.cpp` md5 `ae5ae0bcb8edf3de690615a25f067cb1`（352 610 B）。
- **唯一变量**：薄路径上 **净删 4 条已发的窄向量 op** —— `tmpf` 尾部空槽预填 `rem` 条 `Duplicate` → 1 条（站点②，c1 `rem=4`，4→1）、`qv` 装配 `nq` 条 `Duplicate` → `1+⌈log2 nq⌉` 条（站点③，c1 `nq=4`，4→3）。
- **本包是 `v2541-c1forge` 的子集**：`v2541` = 站点①②③，**本包 = 只留 ②③**，站点①（入口 tiling 取数的 12×4 B → 6×8 B，含 `(ptr & 7)` 运行时分支）**整段回滚成父包 `v2523-c4dbl` 的原文，一行不留**。
- **未发炮**（sid：未发）。零风险弹：本包**不含任何**改动落在那两道本地门禁编译不到的 `radius()` 里。

---

## 1. 与两个祖先的逐字节关系（脚本断言，不是肉眼）

生成脚本 `build/c1forge2541/mk_subsets.py`：整目录复制 `v2541-c1forge` → 用 `difflib` 断言改动块只落在指定区域。

| 对比 | 内核 md5 | 行级改动块 |
|---|---|---|
| **本包 vs `v2541-c1forge`** | `ae5ae0bc…` vs `2694f2d0…` | **1 块**：`A[6070:6136] → B[6070:6100]` = **只有站点①** |
| **本包 vs 父包 `v2523-c4dbl`** | `ae5ae0bc…` vs `4fa010ae…` | **3 块**，全在 ②③：`A[2686:2687]→B[2686:2705]`、`A[2692:2694]→B[2710:2714]`、`A[2816:2817]→B[2836:2852]` |

另外三个提交面文件 md5 与父包**逐字节相同**（同 `v2541`）：
`op_host/radius.cpp` `3a9117f4cbec71b55c9dc38203abcd38`、`radius_tiling.h` `1036a15004028cf2b3069319c56a7618`、
`tiling_key_radius.h` `afada4ae46bf3485043760dd0bd40bde`。

体检：`CRLF=0`、裸 `CR=0`、控制字符（除 `\n\t`）=0、`U+FFFD=0`；单文件 352 610 B < 390 KB。
**`tg8` 出现 3 次**——全部是父包原本就有的 L4705–L4707，与站点①无关（回滚后的站点①里 `tg8` 为 0 次）。

---

## 2. 保留的两个站点（原文 before → after）

### 站点② `op_kernel/radius.cpp:2686-2704`（`tmpf` 尾部空槽预填，每批一次）

改前（父包 L2686–L2698，逐字）：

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

改后（本包）：`CompareScalar` 循环与 `segA` 分支逐字不动，`!segA` 那支从 `rem` 条并成 1 条：

```cpp
if (!segA) {
    Duplicate(tmpf, -1.0f, (int32_t)(rem * asw));   // 1 条，覆盖 rem 段
}
```

逐位等价的理由：`tmpf[t*asw + i]`（`i < kk8`）是 `Adds(cS[rowOff], tmpf[t*asw], 0.0f, kk8i)` 的唯一读取窗口，
而 `[t*asw, t*asw+kk8) ⊂ [t*asw, (t+1)*asw)` ⊆ 新写入整段 ⇒ 被读的 `kk8` 格全是 `-1.0f` 同一个位型；
`kk8` 之后那些格随后被 `GatherMask` 覆写。
不越界：`rem ≤ Tb = min(4, NBB/as)` ⇒ `rem*asw ≤ NBB = 4096`（`tmpf` 容量），`asw = as = ceil256(al)` 是 256 的倍数。
不打架：`mk8` 在 `oMK=0`、`tmpf` 在 `oTT=41472`，两块不相交。

### 站点③ `op_kernel/radius.cpp:2836-2851`（`qv` 装配，每核一次）

改前（父包 L2816–L2818，逐字）：

```cpp
for (int64_t q = 0; q < nq; ++q) {
    Duplicate(qv[(uint32_t)(q * kk8)], (float)(int32_t)(qs0 + q + 1), (uint32_t)kk8i);
}
```

改后（本包）：

```cpp
Duplicate(qv, (float)(int32_t)(qs0 + 1), (uint32_t)kk8i);
for (int64_t sp = 1; sp < nq; sp <<= 1) {
    const int64_t cnt = ((nq - sp) < sp) ? (nq - sp) : sp;
    PipeBarrier<PIPE_V>();
    Adds(qv[(uint32_t)(sp * kk8)], qv, (float)(int32_t)sp, (int32_t)(cnt * kk8));
}
```

逐位等价的理由：`qv[q*kk8+i]` 恒为 `(float)(int32_t)(qs0+q+1)`，是**等差**的 ⇒ 第 `q` 段 = 第 0 段 + `q`；
`qs0+q+1 ≤ m ≤ 2^20 ≪ 2^24` ⇒ 浮点加**逐位精确**。倍长写法里源段恒在目的段之前、`cnt ≤ sp` ⇒ 目的区间与源区间不相交。
`1 + ⌈log2 nq⌉ ≤ nq`（`nq ≥ 1` 恒成立）⇒ **任何形状都不会变多**；`nq = 1` 逐字退化成父包那 1 条。

---

## 3. 被回滚的站点①（本包为什么零风险）

`op_kernel/radius.cpp:6069-6099` 现在是父包 `v2523-c4dbl` **L6034–L6066 的逐字原文**（含它自己的 v2522 注释头）：

```cpp
const __gm__ uint32_t *tg = reinterpret_cast<__gm__ uint32_t *>(tiling);
tvN = tg[0]; tvM = tg[1]; … tvSpin = tg[10]; tvQblk = tg[11];   // 12 次 4 B GM 标量读
```

即：`v2541` 里那段 `if ((((uint64_t)(uintptr_t)tiling) & 7u) != 0u) { … } else { tg8 … }` **完全不存在**
（`tg8` 在站点①范围内 0 次、`tiling) & 7u` 0 次、`6 次 8 B GM 标量读` 0 次 —— 生成脚本断言过）。
理由：那段代码在 `radius()` 里（本文件 **L6022 起**），而两道本地门禁只编译
`[CORE-BEGIN]`(L12) … `[CORE-END]`(**L5818**)，**没有任何本地护栏**；`radius()` 是八格共用入口，
一处编译错就是整发八格全丢。本包把这个风险**整块删掉**。

---

## 4. 成本核算（数条数，不数字节；1 cycle ≈ 0.5556 ns @1.8 GHz）

| 站点 | 条数 改前 → 改后 | 省 | 单价 | 省 cycle | 省 µs |
|---|---|---|---|---|---|
| ② `tmpf` 预填 | 4 → 1（c1 `rem=4`） | −3 | 73 cycle（向量 op 地板） | −219 | −0.122 |
| ③ `qv` 装配 | 4 → 3（c1 `nq=4`） | −1 | 73 cycle | −73 | −0.041 |
| **合计** | | **−4** | | **−292** | **−0.162** |

新增成本：③ 多 2 道 `PipeBarrier<PIPE_V>` = +2.1 cycle（1.04 cycle/道）；
② 在 `rem=1` 时宽度从 32 lane 变 `as` lane，`as ≤ 2048` ⇒ 4 096 B < 16 901 B ⇒ **仍是 73 地板，不增**。
净 ≈ **−290 cycle = −0.161 µs**。

---

## 5. 预期收益（两列）

`score = 100/(1+ln(t/tbest)/0.405465)`，均分 = 单格/8；c1 基准 `t=6.887`、`tbest=5.130`（单格 57.92）。

| 单价口径 | **Δµs(c1)** | 改后 µs | 单格 | **Δ均分** |
|---|---|---|---|---|
| 73 cycle/op（模型） | **−0.162** | 6.725 | 59.96 | **+0.26** |
| 48 cycle/op | **−0.107** | 6.780 | 59.25 | **+0.17** |
| 40 cycle/op（悲观：向量 op 只值 40） | **−0.089** | 6.798 | 59.02 | **+0.14** |

**报账中心值：Δµs ≈ −0.16，Δ均分 ≈ +0.26（区间 +0.14 … +0.26）。**
（若真实价是"发行 + lane/64"而不是纯地板：② −189、③ −73 ⇒ −262 cycle = −0.146 µs ⇒ 单格 59.78 ⇒ **+0.23**，仍在带内。）

**其它 7 格**：②③ 只在 `SMALL_US = true` 的薄路径里 ⇒ c1/c2/c7/c8 可能吃到（条数只减不增）；
c3–c6 是 `wide_axis ⇒ SMALL_US = 0`，`if constexpr` 把薄路径**编译期剔除** ⇒ **本包对 ms 四格零影响**（比 `v2541` 更干净）。

---

## 6. 门禁（两道，**单独跑**，原文）

> `run_suite.py` 把 TU/exe 全写进共享的 `build/v2202_suite/_out/` 并在结尾整目录清空，
> `_tu_unit.cpp`/`_unit.exe` 还是跨包固定名 ⇒ 并发跑必互相删文件。以下取自**串行单独复跑**，
> 并已对日志做脏标记扫描（`Traceback|PermissionError|FileNotFound|FAIL` 命中 0）。
> 日志：`build/c1forge2541/final_gateA_v2549-c1ops.txt`、`final_gateB_v2549-c1ops.txt`。

```
用例 34/34 PASS
排序链覆盖: Sort32>0 的用例 11 个；MrgSort>0 的用例 11 个；RadiusSortPoolG>0 的用例 11 个
RESULT: PASS
```

```
用例 102/102 PASS（golden 整表 == + 逐核 ok=B/B + 派生分区无缝 + 薄路 Σnq==m）  总运行 3.8 s
RESULT: PASS  （4.0 s）
```

薄路计数器（判题拓扑 `bn=40`）：**102 例里 88 例 `薄路 ok>0`**、14 例 `ok=0` 是设计内回退
（`r0-n128` 整段早退、`bound-*`/`big-*` 因 `n>2048` 被闸拒、`seg-*` 因 `segA`/多批被拒）；
`Σnq == m` 逐例成立。`rem=4`（c1 真实批宽）由 `ign-n200`（`m=200`、`nq=5`）真跑，`nq=5` 的倍长链也在它上面跑过。

---

## 7. 机制真被执行过：证据与**为什么可以直接继承**

`v2541-c1forge` 上做过的两个变异体，因为本包与它在 ②③ 区域**逐字节相同**（§1 的 diff 只有 1 块、且是站点①），结论逐位可继承：

| 变异体（在 `v2541` 上做的） | 门禁 B 结果 |
|---|---|
| ② 的 `-1.0f` → `-2.0f` | **16/102 FAIL**，`q0[s0] got(-2,-2) gold(-1,-1)` ⇒ 站点② 真执行且值到输出 |
| ③ 的 `(qs0+1)` → `(qs0+2)` | **49/102 FAIL**，`q0[s0] got(1,965) gold(0,965)` ⇒ 站点③ 真执行、逐位精确 |

⇒ 本包**不需要**再自证：它的 ②③ 就是那两份被证过的字节。
（作为对照：`v2541` 上的第三个变异体 —— 站点① 写未声明标识符 —— **两门照样全绿**，
这正是本包存在的理由。）

---

## 8. 最大风险

**收益量级**，不是正确性：若判题机上一条窄向量 op 的实价远低于 73 cycle（< 40），
本包只值 +0.14 上下，会淹在 c1 ±0.05 µs 的噪声边缘附近（−0.089 µs 仍约为噪声的 1.8 倍，勉强可读）。
**不存在**"编译不过"这一档风险 —— 本包没有一行代码落在那两道门禁编译不到的 `radius()` 里。

---

## 9. 文件清单

`NOTES.md`、`op_host/radius.cpp`（未改）、`op_kernel/radius.cpp`（**唯一被改**，改动 = 父包 L2686–2698 与 L2816–2818 两处）、
`op_kernel/radius_tiling.h`（未改）、`op_kernel/tiling_key_radius.h`（未改）。
包外只读复现：`build/c1forge2541/mk_subsets.py`、`final_gateA_v2549-c1ops.txt`、`final_gateB_v2549-c1ops.txt`。

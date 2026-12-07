# 04 Radius · `n ≤ 2048` 薄路径带语义门禁

> 交付物：**`build/uslean2/harness.py`**（本页是它的一页说明）。新建目录，未改 `build/` 既有脚本、`ops/radius/**` 一个字节未动。
> 本地是 CPU 仿真 ⇒ **本页不含任何性能读数**（AGENTS 红线：仿真只证语义，禁止声称实测）。
> `v2445-uslean8` / `v2451-usq8` 两个包**未启用、未发射**，仅为空壳，与本页无关。

## 1. 四条结论（都是本次跑出来的，不是读出来的）

| # | 结论 | 证据 |
|---|---|---|
| **①** | **`n ≤ 2048` 带的生产路径在既有本地门禁里根本不是"跑到了但没进去"，而是压根不在 TU 里** —— 薄路径是**模板参数 `SMALL_US`**，不是运行期 `if` | host `radius.cpp` L64-65：`wide_axis = (n >= 8192) \|\| (m*k >= 65536)`，`SMALL_US = wide_axis ? 0 : 1`；kernel L3492/3590 `SMALL_US = false` 是默认实参；L3496 `if constexpr (SMALL_US) { RadiusSmallDirect(...) }`。而 `ab2dt` 驱动、`_suite_vec.py`、`run_suite.py` 都调 `RadiusRunRange<DD,FP16>(a)` ⇒ **实例化 SMALL_US=0**。实测：351/351 用例 `sl = 0`（注入在唯一调用点） |
| **②** | **薄路径入口含 `nq ≤ 16` 门 ⇒ 门禁必须以判题拓扑 `bn=20/40` 跑，`bn=1` 会 100% 拒收** | kernel L2340-2341：`if (kk8 == kk) { if (nq > 16) return false; }`。实测同一用例同一个包：`bn=1 ⇒ sl=1 / slok=0`、`bn=20 ⇒ 20 / 20`、`bn=40 ⇒ 40 / 40`。这就是 AGENTS §9 ⑳ 的**第三例**（前两例：`cap`/`nOwn`、`nh >= a.k`） |
| **③** | **强制 `SMALL_US=1` 后，这条带的语义是干净的**：金标（numpy 朴素全量扫）== 标量链 == 向量臂，**348/348 可判用例逐元素全等，0 不一致** | 覆盖 first-K **扫描序截断**（`r=2.0` 全命中 ⇒ 命中数 ≫ k）、**0 命中**、**恰好 k 个命中**（`n = k = 64`）、**`r = 0`** 整段 `(-1,-1)`、`ignore_same_index` **全局 `j`**（同点集 `m = n`，`on/off` 对照）、fp16、`m ∈ {20,42,75}`、`D ∈ {2,3}`、`k ∈ {8,32,64}` |
| **④** | **多批（`bx>1`/`by>1`）在本驱动下不可判** ⇒ 题面的「空 batch（`ptr` 相邻相等）」与「禁跨批配对」两条**仍是空白** | 驱动走 `RadiusRunRange(a)` 单参入口，**`Process()` 与 `RadiusRunSegs` 从不执行**。实测 `emptyb`（`ptr_x=[0,0,n]`）：`A == B1` 一致，但金标按批判 `(-1,-1)`、内核扫全量 ⇒ 三条 `emptyb` 一律标 **`N/A(sg)`**，不计入 PASS/FAIL |

## 2. 覆盖矩阵（`SMALL_US=1`、`bn=20`，全 351 用例）

`接管 = slok/20`，即 **20 个核里有几个真的被 `RadiusSmallDirect` 接管**（这是"机制零执行"的唯一防线）。

| `n` | 64 | 128 | 200 | 512 | 1024 | 2048 | 合计 |
|---|---|---|---|---|---|---|---|
| 用例数 | 63 | 56 | 56 | 59 | 56 | 61 | **351** |
| **全核接管 20/20** | 44 | 38 | 38 | 38 | 36 | 40 | **234（67 %）** |
| 零接管 | 19 | 18 | 18 | 21 | 20 | 21 | 117 |

按语义档类（每档跨 `n × m × D × k`）：

| 档 | 含义 | 用例 | 全核接管 | 说明 |
|---|---|---|---|---|
| `dense` | `r=2.0` 全命中 ⇒ **first-K 截断** | 108 | **108/108** | 6 n × 3 m × 2 D × 3 k = 108 形状全绿 |
| `zero` | y 挪到 `[8,9]` ⇒ **0 命中** | 108 | **108/108** | 全空槽 `(-1,-1)` |
| `r0` | `r = 0` | 108 | 0/108 | **正确 fail-closed**：`!(a.r > 0)` ⇒ 退回厚路径，语义仍 PASS |
| `exact` | `n = k = 64` ⇒ **恰好 k 命中** | 6 | 6/6 | 不溢出、不截断 |
| `ign-on/off` | 同点集 `m = n`，剔除/不剔除 `j == i` | 12 | 6/12 | `m ≥ 1024 ⇒ nq = m/20 ≥ 51 > 16` ⇒ 被 `nq ≤ 16` 门拒收（结论 ②） |
| `f16-dense/zero` | fp16 | 6 | 6/6 | 带内 fp16 也走薄臂 |
| `emptyb` | `bx=2` 且第 0 批 0 点 | 3 | 0/3 | **`N/A(sg)`**，见结论 ④ |

## 3. 用法

```bash
python -B build/uslean2/harness.py                # 默认包 v2335-us4-fma，bn=20，351 用例（≈2–3 min，含 3 次编译 ≈22 s）
python -B build/uslean2/harness.py v24xx-yyy      # 换任何包（唯一入参）
python -B build/uslean2/harness.py --quick        # 只跑 dense 档（108 用例，冒烟用）
python -B build/uslean2/harness.py --bn=40        # 判题 ms 拓扑
```

三列可执行、三种角色（缺一路就不算证据）：

| 列 | 组成 | 角色 |
|---|---|---|
| `A` | 同包 core，**不给** `RADIUS_HAVE_VEC`（不编译向量 TU） | 逐查询 `RadiusScanQuery` = 语义 oracle |
| `B0` | 同包 core + `shim2dt.h` + `shim_sort.h`，`SMALL_US=0` | **现有所有本地门禁的真实口径**（结论 ① 的反证列） |
| `B1` | 同上，core 文本里 `SMALL_US` 默认实参改 `true`（3 处） | **判题真实口径**，`sl`/`slok` 计数器在这一列 |

`sl` 的注入点 = kernel 唯一 7 参调用点（`if constexpr (SMALL_US)` 内那行），只改内存里的 TU 文本；
`vec`/`gath` 取自 shim 自带的 `STAT`/`ST2` 计数，是「向量指令有没有真执行」的第二指纹。

## 4. 边界（别把本页读成"带内全覆盖"）

1. **多批 / 空 batch / 禁跨批 ⇒ 未覆盖**（结论 ④）。要补，只能另做 `Process()` 级驱动（`tools/radius_hostsim.py` 的 `run_kernel` 那条路），本脚本刻意不假装覆盖。
2. **`m ≥ 320`（`bn=20`）⇒ 薄臂拒收**（`nq ≤ 16`）。判题 c1 的 `m = 75`（`nq = 4`）在界内，但**任何"给小 m 做特化"的设计要先过这条门**。
3. **`r = 0` / fp16 之外的 dtype、`n > 2048`** 不在本脚本矩阵内（`n > 2048` 本来就被薄路径闸挡死）。
4. **语义 PASS ≠ 判题安全**：本机 shim 不实现 AICore 的 `unsigned ↔ 浮点` 强转禁令、不实现 32 B 写粒度、`tiling_key_*.h` 零校验（AGENTS §4 (d)/⑦）。
5. 若新臂挂在 **`SMALL_US == 1`** 分支里：`_suite_vec.py` / `run_suite.py` / `ab2dt` **全都不会跑到它**（结论 ①）⇒ 发包前必须用本脚本，并在 `NOTES.md` 里贴 `接管` 列。

## 5. 复现命令与读数（自证）

```
python -B build/uslean2/harness.py            → 统计：351（可判 348 / N/A 3）/ 0 不一致 / 全核接管 234（67 %）/ 形状 115/115 → RESULT: PASS
python -B build/uslean2/harness.py --quick    → 108/108 PASS
```
原始日志：`build/uslean2/_out/full20.log`（`bn=20`，本页全部数字的出处）、`_out/full.log`（`bn=1` 对照：`sl>0` 100 % 但 `slok = 0` 100 %）。

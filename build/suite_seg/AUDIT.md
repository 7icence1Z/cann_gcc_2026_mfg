# seg 回归审计：8 包 × 13 用例（2026-11-25 12:1x）

> ## 本门禁应升格为第 5 道强制门禁
>
> 理由（一句话）：`build/_suite_vec.py` **L79 自认**「用例矩阵：全部 `bx=by=1`（非多批）」⇒
> 现有四道门禁（`_golden_cmp` / `_suite_cells` / `_suite_vec` / `_prefire_check`）**没有一条 `bx>1` 的用例**，
> 而 `RadiusRunRange` 的 seg 分支（v870 `L1836–1893`）与 `RadiusScanQuery`（`L170–296`）是**唯一**处理
> 「多批 / 旋转起点 `px[b]` / `bx>1` 钳末批」的代码。今晚动臂路由的 `v877-c6cell`（`armWorth`）与
> 动块档位的 `v881-nb4k`（`NB`）恰好是离这条分支最近的两发 ⇒ **不设这道门，seg 破了只能等判题 WA 才发现**。
>
> 门禁本体：`build/_suite_seg.py`（13 用例 × A/B 两列，逐字节对拍）。
> 强制口径：`check_scope.py` → `_suite_vec.py` → **`_suite_seg.py`** → 才谈发炮。

---

## 1. 结论

- **8 包 × 13 用例 = 104 格，全 PASS，0 DIFF** ⇒ 这批包里**没有潜伏的 seg bug**，`v875/v876/v877/v879/v881` 五发可以放心发。
- 全 PASS 有**机械解释**，不是"恰好一样"：其中唯一改动了 `RadiusRunRange` 的 `v877-c6cell`，
  它的改动（`armSmall`，+8 行）落在 `a.bx == 1 && a.by == 1` 这个条件之内 ⇒ **对 seg 不可达**；
  其余包与 `RadiusScanQuery` 逐字节相同（§3）。
- 两个非内核事实：`v884-blk8` 的**内核与 v870 逐字节相同**（唯一变量在 host，NOTES 自己写明了）；
  `v885-fillq` 在 12:1x 跑套件时存在（131 316 B，与 v870 同大小）、12:2x 已不在盘上（表内标 †）。

## 2. 结果矩阵（PASS = 该用例 A 列与 B 列落盘逐字节相同）

| 用例 | v870(基准) | v875-lay3072 | v876-cap2kpair | v877-c6cell | v879-vecpartial | v881-nb4k | v884-blk8 | v885-fillq† |
|---|---|---|---|---|---|---|---|---|
| `c4like-b2-n20480-k64` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| `c4like-b2-n20480-k64-bn3` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| `c6like-b2-n8192-k56` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| `dense-b2-n1025-k8` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| `dense-b3-n4097-k16` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| `dense-f16-b2-n1025-k16` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| `ign-same-b2-n2048-k16` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| `ign-same-dense-b3-n1025-k8` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| `clamp-by4-bx2-n4097-k32` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| `bx3-by2-n4097-k8` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| `empty-batch-b3-n4097-k8` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| `r0-b2-n4097-k8` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| `fullk-b2-n1025-k8` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| **合计** | **13/13** | **13/13** | **13/13** | **13/13** | **13/13** | **13/13** | **13/13** | **13/13** |

原始日志：`build/suite_seg/logs/<包名>.log`（PowerShell 重定向，**UTF-16LE + BOM**，
用 `open(...,'rb').read().decode('utf-16-le')` 读；直接按 utf-8 读会全是 NUL）。
种子 = `crc32(用例名) & 0xFFFF + 7`（逐字节可复现，同 `_suite_vec` 口径）。

## 3. 代码同一性（证明 PASS 是构造出来的）

`build/suite_seg/_segdiff.py` 按函数边界切源码算 md5（`column-0 的 }` 切，内核里函数都是顶层）：

| 包 | 内核字节 | 内核 md5 | `RadiusScanQuery` 体 | `RadiusRunRange` 体 |
|---|---|---|---|---|
| `v870-slim-mech` | 131 316 | `04D9720C…75D74BB` | `f9f5ba9d1c`（基准，L170–296） | `0a58af3702`（基准，L1755–1894） |
| `v875-lay3072` | 133 229 | `1BE95597…F929A555` | **SAME** | **SAME** |
| `v876-cap2kpair` | 133 441 | `FA07A7A8…D0B6AA99` | **SAME** | **SAME** |
| `v877-c6cell` | 132 056 | `0DBBBCA7…7652A7D8` | **SAME** | **DIFF** `d606fdc681` |
| `v879-vecpartial` | 133 750 | `0641FB65…F98AF8B89` | **SAME** | **SAME** |
| `v881-nb4k` | 131 588 | `96956876…D25C842ED` | **SAME** | **SAME** |
| `v884-blk8` | 131 316 | `04D9720C…75D74BB`（= v870） | **SAME** | **SAME** |
| `v885-fillq`† | （已不在盘上） | — | — | — |

`v877-c6cell` 的唯一差异（`difflib` 逐字，`RadiusRunRange` 内 +8 行）：

```cpp
+    bool armSmall = ((a.n < 8192) && (a.n >= 1024) && (a.m >= 512));
+    armWorth = armWorth || armSmall;
     if (a.bx == 1 && a.by == 1 && armWorth && ...
```

⇒ 它只改**进 cells 臂的资格**，而 cells 臂外层门是 `a.bx == 1 && a.by == 1`：`bx>1` 的 seg 查询
连这个 `if` 都进不去，仍然落到 `RadiusScanQuery`。**这就是 seg 输出逐字节不变的原因**，13/13 PASS 是复核而非巧合。

## 4. 门禁本身的有效性（变异检验，`--mutant=`）

PASS 只有在自己"抓得住错"时才算证据。只改 **B 列**那份源码文本（内存 replace，不落盘）：

| 变异 | 改什么 | 抓到 | 抓不到 |
|---|---|---|---|
| `m1` | 标量链 `p1end = bhead ? n : xb` → `0`（删掉环绕回扫 `[0,xb)`） | **6/13**（含 `c4like`、`c6like`、`clamp-by4`、`bx3-by2`、`ign-same-b2`） | 稠密 k 小的 3 例、`r0`、`empty-batch`、`fullk` |
| `m2` | `xb = a.px[b]` → `0`（丢掉旋转起点，退化成升序全量扫） | **10/13** | `clamp-by4`、`empty-batch`、`r0` |

结论：这套用例**确实能抓住 seg 语义写错**（不是摆设）；也说明**单靠稀疏用例不够**——
`m2` 之下 `clamp-by4` 仍绿 ⇒ 稠密用例（`half=4`）是判别力的主力，未来加用例别只加稀疏的。

## 5. 局限（升格为强制门禁时一并写进去）

1. **只证语义**：`shim2dt.h` 无排序 / 无 32 B 对齐 / 无性能模型 ⇒ `A==B` 不代表真机不炸、更不代表变快。
2. **只覆盖内核**：shim 驱动自带分核与 `bn` ⇒ **host 侧 tiling 改动（如 `v884` 的 `blockDim`、`v862` 的 QMc 窗口）本门禁看不见**。
3. **判题 c4/c6 的真实 `bx`/`by`/`m`/`k` 仍未测**（FACTS §10 待测项）⇒ 用例是**按语义覆盖**选的，不是按判题形状拟合的。
4. `px`/`py` 端点仍守题面 L267/L268（`ptr[0]=0`、`ptr[-1]=N`）；`px[0]>0` 与尾部缺失两个假设已被题面禁止，故不测。

## 6. 复现

```powershell
python -X utf8 -B build\_suite_seg.py v870-slim-mech          # 基准，期望 RESULT: PASS
python -X utf8 -B build\_suite_seg.py v881-nb4k               # 任一变体，同上
python -X utf8 -B build\_suite_seg.py v881-nb4k --mutant=m2   # 牙齿检验，期望 FAIL 10/13
python -X utf8 -B build\suite_seg\_segdiff.py                 # 代码同一性表
```

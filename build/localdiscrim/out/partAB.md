# A / B 部分（本文件由 build/localdiscrim/discrim.py 生成）

- 生成时刻：`2026-11-18 15:59:24`
- `tools/radius_ref.py` md5 `7451A646E7C85C8993F1444273626FF2`（只读调用，未修改）
- 四格 = `closed-attrlocal-global-scan`, `suffix-attrlocal-global-scan`, `wrap-attrlocal-global-scan`, `full-attrlocal-global-scan`

## A. 判别输入与四格输出

### 为什么 `A-min` 是最小的（三行证明）

1. **`bx >= 3`**：末批查询 `px[b+1] = N` ⇒ `suffix` 与 `closed` 恒同；首批查询 `px[0] = 0` ⇒ `suffix`/`wrap`/`full` 的起点与池全同。⇒ **只有中间批 `0 < b < bx-1` 能把四者分开** ⇒ `bx >= 3` ⇒ `N >= 3`。
2. **`by >= 2`**：`by = 1` 时所有查询都在 `y` 批 0 ⇒ `xb = px[0] = 0` ⇒ `suffix == wrap == full`、`closed == suffix` ⇒ 至多 2 类。⇒ `by >= 2` ⇒ `M >= 2`。
3. **`k >= 2`**：`k = 1` 时 `suffix` 的池是 `wrap` 扫描序的前缀，只要 `suffix` 池里有命中，两者第一名相同 ⇒ `suffix == wrap`（见 `C-empty-suffix` 的反面：池全空时才能不同，而那时 `closed == suffix == ∅`）。⇒ 四路必不同至少 `k >= 2`。

⇒ 下界 `N >= 3`、`M >= 2`、`k >= 2` ⇒ `N+M >= 5`、`E = M*k >= 4`。`A-min`（`N=3 M=2 k=2`）**同时取到两个下界** ⇒ 在"元素个数"口径下最小的四路判别输入。

### A-min(bx=3,by=2,k=2)

输入：`N=3 M=2 D=2 k=2 r=2 ignore_same_index=0`；`ptr_x=[0, 1, 2, 3]`；`ptr_y=[0, 1, 2]`

`x = (0,0), (50,0), (1,0)`

`y = (500,0), (0,0)`

输出形状 `(2, 4)`（E=M*k=4，判分分母 D=2E=8）：

- `closed` q0=空 q1=空
- `suffix` q0=空 q1=(1,2)
- `wrap  ` q0=空 q1=(1,2)(1,0)
- `full  ` q0=空 q1=(1,0)(1,2)

两两差异**元素**数（判分就是逐元素比）：

| 对 | 差异元素数 |
|---|---|
| closed vs suffix | 2 |
| closed vs wrap | 4 |
| closed vs full | 4 |
| suffix vs wrap | 2 |
| suffix vs full | 3 |
| wrap vs full | 2 |

⇒ 互异类数 = **4/4**（四种语义两两不同 ✅）

### A-single(bx=1,by=1,k=2)

输入：`N=3 M=2 D=2 k=2 r=2 ignore_same_index=0`；`ptr_x=[0, 3]`；`ptr_y=[0, 2]`

`x = (0,0), (50,0), (1,0)`

`y = (500,0), (0,0)`

输出形状 `(2, 4)`（E=M*k=4，判分分母 D=2E=8）：

- `closed` q0=空 q1=(1,0)(1,2)
- `suffix` q0=空 q1=(1,0)(1,2)
- `wrap  ` q0=空 q1=(1,0)(1,2)
- `full  ` q0=空 q1=(1,0)(1,2)

两两差异**元素**数（判分就是逐元素比）：

| 对 | 差异元素数 |
|---|---|
| closed vs suffix | 0 |
| closed vs wrap | 0 |
| closed vs full | 0 |
| suffix vs wrap | 0 |
| suffix vs full | 0 |
| wrap vs full | 0 |

⇒ 互异类数 = **1/4**

### A2-mid(bx=4,by=4,k=8)

输入：`N=8 M=4 D=2 k=8 r=2 ignore_same_index=0`；`ptr_x=[0, 2, 4, 6, 8]`；`ptr_y=[0, 1, 2, 3, 4]`

`x = (10,0), (11,0), (40,0), (41,0), (60,0), (61,0), (12,0), (90,0)`

`y = (500,0), (11,0), (11.5,0), (500,0)`

输出形状 `(2, 32)`（E=M*k=32，判分分母 D=2E=64）：

- `closed` q0=空 q1=空 q2=空 q3=空
- `suffix` q0=空 q1=(1,6) q2=(2,6) q3=空
- `wrap  ` q0=空 q1=(1,6)(1,0)(1,1) q2=(2,6)(2,0)(2,1) q3=空
- `full  ` q0=空 q1=(1,0)(1,1)(1,6) q2=(2,0)(2,1)(2,6) q3=空

两两差异**元素**数（判分就是逐元素比）：

| 对 | 差异元素数 |
|---|---|
| closed vs suffix | 4 |
| closed vs wrap | 12 |
| closed vs full | 12 |
| suffix vs wrap | 8 |
| suffix vs full | 10 |
| wrap vs full | 6 |

⇒ 互异类数 = **4/4**（四种语义两两不同 ✅）

### B-closed-nonempty(bx=3,by=3,k=8)

输入：`N=6 M=3 D=2 k=8 r=2.5 ignore_same_index=0`；`ptr_x=[0, 2, 4, 6]`；`ptr_y=[0, 1, 2, 3]`

`x = (0,0), (1,0), (2,0), (3,0), (4,0), (50,0)`

`y = (-100,0), (2,0), (-100,0)`

输出形状 `(2, 24)`（E=M*k=24，判分分母 D=2E=48）：

- `closed` q0=空 q1=(1,2)(1,3) q2=空
- `suffix` q0=空 q1=(1,2)(1,3)(1,4) q2=空
- `wrap  ` q0=空 q1=(1,2)(1,3)(1,4)(1,0)(1,1) q2=空
- `full  ` q0=空 q1=(1,0)(1,1)(1,2)(1,3)(1,4) q2=空

两两差异**元素**数（判分就是逐元素比）：

| 对 | 差异元素数 |
|---|---|
| closed vs suffix | 2 |
| closed vs wrap | 6 |
| closed vs full | 8 |
| suffix vs wrap | 4 |
| suffix vs full | 7 |
| wrap vs full | 5 |

⇒ 互异类数 = **4/4**（四种语义两两不同 ✅）

### B-ign1(k=8)

输入：`N=6 M=3 D=2 k=8 r=2.5 ignore_same_index=1`；`ptr_x=[0, 2, 4, 6]`；`ptr_y=[0, 1, 2, 3]`

`x = (0,0), (1,0), (2,0), (3,0), (4,0), (50,0)`

`y = (-100,0), (2,0), (-100,0)`

输出形状 `(2, 24)`（E=M*k=24，判分分母 D=2E=48）：

- `closed` q0=空 q1=(1,3) q2=空
- `suffix` q0=空 q1=(1,3)(1,4) q2=空
- `wrap  ` q0=空 q1=(1,3)(1,4)(1,0)(1,1) q2=空
- `full  ` q0=空 q1=(1,0)(1,1)(1,3)(1,4) q2=空

两两差异**元素**数（判分就是逐元素比）：

| 对 | 差异元素数 |
|---|---|
| closed vs suffix | 2 |
| closed vs wrap | 6 |
| closed vs full | 7 |
| suffix vs wrap | 4 |
| suffix vs full | 6 |
| wrap vs full | 4 |

⇒ 互异类数 = **4/4**（四种语义两两不同 ✅）

### C-empty-suffix(bx=3,by=3,k=1)

输入：`N=6 M=3 D=2 k=1 r=2.5 ignore_same_index=0`；`ptr_x=[0, 2, 4, 6]`；`ptr_y=[0, 1, 2, 3]`

`x = (0,0), (1,0), (50,0), (51,0), (52,0), (53,0)`

`y = (-100,0), (0.5,0), (-100,0)`

输出形状 `(2, 3)`（E=M*k=3，判分分母 D=2E=6）：

- `closed` q0=空 q1=空 q2=空
- `suffix` q0=空 q1=空 q2=空
- `wrap  ` q0=空 q1=(1,0) q2=空
- `full  ` q0=空 q1=(1,0) q2=空

两两差异**元素**数（判分就是逐元素比）：

| 对 | 差异元素数 |
|---|---|
| closed vs suffix | 0 |
| closed vs wrap | 2 |
| closed vs full | 2 |
| suffix vs wrap | 2 |
| suffix vs full | 2 |
| wrap vs full | 0 |

⇒ 互异类数 = **2/4**

## B. k 敏感性（在 A-min 与 B-closed-nonempty 的输入上扫 k）

| 输入 | k | 四格互异类数 | closed vs wrap 能否区分 | 各类成员（`∣` 分隔不同类） |
|---|---|---|---|---|
| A-min(bx=3,by=2) | 1 | 3 | 可区分 | `{closed} ∣ {suffix,wrap} ∣ {full}` |
| A-min(bx=3,by=2) | 2 | 4 | 可区分 | `{closed} ∣ {suffix} ∣ {wrap} ∣ {full}` |
| A-min(bx=3,by=2) | 3 | 4 | 可区分 | `{closed} ∣ {suffix} ∣ {wrap} ∣ {full}` |
| A-min(bx=3,by=2) | 4 | 4 | 可区分 | `{closed} ∣ {suffix} ∣ {wrap} ∣ {full}` |
| A-min(bx=3,by=2) | 8 | 4 | 可区分 | `{closed} ∣ {suffix} ∣ {wrap} ∣ {full}` |
| A-min(bx=3,by=2) | 32 | 4 | 可区分 | `{closed} ∣ {suffix} ∣ {wrap} ∣ {full}` |
| A2-mid(bx=4,by=4) | 1 | 3 | 可区分 | `{closed} ∣ {suffix,wrap} ∣ {full}` |
| A2-mid(bx=4,by=4) | 2 | 4 | 可区分 | `{closed} ∣ {suffix} ∣ {wrap} ∣ {full}` |
| A2-mid(bx=4,by=4) | 3 | 4 | 可区分 | `{closed} ∣ {suffix} ∣ {wrap} ∣ {full}` |
| A2-mid(bx=4,by=4) | 4 | 4 | 可区分 | `{closed} ∣ {suffix} ∣ {wrap} ∣ {full}` |
| A2-mid(bx=4,by=4) | 8 | 4 | 可区分 | `{closed} ∣ {suffix} ∣ {wrap} ∣ {full}` |
| A2-mid(bx=4,by=4) | 32 | 4 | 可区分 | `{closed} ∣ {suffix} ∣ {wrap} ∣ {full}` |
| B-closed-nonempty(bx=3,by=3) | 1 | 2 | **不可区分** | `{closed,suffix,wrap} ∣ {full}` |
| B-closed-nonempty(bx=3,by=3) | 2 | 2 | **不可区分** | `{closed,suffix,wrap} ∣ {full}` |
| B-closed-nonempty(bx=3,by=3) | 3 | 3 | 可区分 | `{closed} ∣ {suffix,wrap} ∣ {full}` |
| B-closed-nonempty(bx=3,by=3) | 4 | 4 | 可区分 | `{closed} ∣ {suffix} ∣ {wrap} ∣ {full}` |
| B-closed-nonempty(bx=3,by=3) | 8 | 4 | 可区分 | `{closed} ∣ {suffix} ∣ {wrap} ∣ {full}` |
| B-closed-nonempty(bx=3,by=3) | 32 | 4 | 可区分 | `{closed} ∣ {suffix} ∣ {wrap} ∣ {full}` |

**边界的精确位置（实测）**：`B-closed-nonempty` 在 `k=64` 下闭窗共填 **2** 个槽（`c=2`）、`wrap` 共填 5 个槽 ⇒ 由表可见 `closed != wrap` 恰好从 `k = c+1 = 3` 开始。
⇒ 判据：**`closed` 与 `wrap` 可分 ⟺ `k > c` 且窗外仍有命中**（`c` = 闭窗命中数）。`k <= c` 时 `wrap` 的前 `k` 名与 `closed` 完全相同（`wrap` 的扫描序把闭窗放在最前面）。

## 控制：轴是真的（分支跑到了）

- 同一组 x/y，`bx=3,by=2` ⇒ 四格分 4 类；`bx=1,by=1` ⇒ 分 1 类（suffix/wrap/full 合并）。
  这一对逐元素差异 4 个 ⇒ 「池/顺序」这一轴的差别确实由 bx 驱动，不是死代码。
- `ignore_same_index` 0→1（CASE-B，k=8）逐元素差异 3 个 ⇒ excl 这一轴也活着。

## 落盘（hostsim 的 IO 用例）

- `build/localdiscrim/cases/A-min.txt` md5 `73E0D8B8C60CE1ED90549BAAACAFBF1E` 回读一致=YES
- `build/localdiscrim/cases/A-single.txt` md5 `9994718CCFB24CECD13E0A69170B58F4` 回读一致=YES
- `build/localdiscrim/cases/A2-mid.txt` md5 `7ED50EE7F95F3162FA3ED67D3A5C5D4A` 回读一致=YES
- `build/localdiscrim/cases/B-closed-nonempty.txt` md5 `D4896934000BFDA23DC4CFC228335902` 回读一致=YES
- `build/localdiscrim/cases/B-ign1.txt` md5 `2524C3978504FA762945209E5F85E73E` 回读一致=YES
- `build/localdiscrim/cases/C-empty-suffix.txt` md5 `6D7E65896A7D1F69763E56C40567C5D3` 回读一致=YES

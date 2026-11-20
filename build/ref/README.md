# 04 Radius —— 独立 numpy 参考实现 + 语义矩阵引擎

> 文件：[`tools/radius_ref.py`](../../tools/radius_ref.py)
> 状态：**研究用真值/对拍工具**。不提交、不联网、不 commit、不调用 `tools/cannjudge.py`，不读写 `ops/**` 与 `data/**`（只读过题面与契约卡）。
> 用途：判分只认 `precision == 1.0`，而用例 2 的 golden 每次提交都重新随机、单炮读数又只能排除假设。
> 本工具把"候选 golden 语义"穷举成一个可数的矩阵，任何一份实测输出（`(2, M*K)` int64）都能在本地
> 立刻排出"每格差几个槽"，从而把炮数花在排除上、不花在猜上。

---

## 1. 接口

```python
import numpy as np
from collections import namedtuple

CASE = namedtuple('CASE', 'x y r k ptr_x ptr_y ignore_same dtype')
#   x:(N,D) y:(M,D) float32 存放（f16 用例也先加宽成 f32 再存）
#   r: python float；k: max_num_neighbors；ptr_x/ptr_y: int64
#   ignore_same: bool（对应 IGN）；dtype: 'f32' | 'f16'

MATRIX = [...]   # list[dict]，每格 name/window/excl/jframe/order/beyond/fill

def golden(case, cell) -> np.ndarray:
    """(2, M*K) int64；row0 = 命中的全局查询号 i（空槽 -1），
    row1 = 命中点（global j 或 j-ptr_x[b]，看 cell 的 jframe；空槽 -1）。
    cell 可以是 MATRIX 里的 dict、格名 str，或任何缺键的等价 dict。"""

def gen_case(seed, n, m, d=2, bx=1, by=None, k=32, r=1.0,
             ignore_same=False, dtype='f32', **kw) -> CASE
    # kw: empty_x / empty_y（强制若干空 batch，确定性展开）
    #     counts_x / counts_y（显式每批点数）
    #     x_lo/x_hi/y_lo/y_hi（或 lo/hi）
    #     same_points（y=x、ptr_y=ptr_x，要求 m==n 且 by==bx）

def dump_case(case, path);  def load_case(path) -> CASE
def dump_out(arr, path);    def load_out(path) -> np.ndarray
```

`golden()` 缺键时的默认格是 `closed / none / global / scan / empty / fill=-1`。

### CLI

```
python tools/radius_ref.py --selftest
python tools/radius_ref.py --gen-case <out.txt> --seed S --n N --m M --d D --bx BX --by BY --k K --r R
                          [--ign] [--f16] [--empty-x E] [--empty-y E] [--same-points]
python tools/radius_ref.py --golden <case.txt> --cell <name> --out <out.txt>
python tools/radius_ref.py --matrix <case.txt> --dir <dir>     # 41 格各写一份 <cell>.out.txt
python tools/radius_ref.py --diff <case.txt> --got <out.txt>   # 机器可读
```

`--diff` 每行 `<cell_name> <mismatch_slots> <mismatch_elements>`，按 **mismatch_elements 升序**
（稳定排序，平局保持 MATRIX 顺序，不打印表头）：

* `mismatch_slots` = 有一个元素不同的 `(row0,row1)` 槽位数
* `mismatch_elements` = 不同的 int64 元素个数（`≤ 2×slots`）

读法：`elements == 2*slots` ⇒ 两行都错（窗口/剔除错位或槽位错位）；
`elements == slots` ⇒ 每槽只错一行，典型是 **jframe（row1 换算）** 或 row0 填法错。

### 用例文件格式（逐字实现，C++ 读取器按此解析）

```
line1: <N> <M> <D> <K> <IGN> <DTYPE>      IGN ∈ {0,1}，DTYPE ∈ {f32,f16}
line2: <R_HEX>                            python float.hex()（C++ std::hexfloat 可读）
line3: <BX> <BY>
line4: <ptr_x[0]> ... <ptr_x[BX]>         BX+1 个 int64
line5: <ptr_y[0]> ... <ptr_y[BY]>         BY+1 个 int64
line6: <X_HEX>                            x 的原始小端字节 hex，N*D*itemsize*2 字符
line7: <Y_HEX>                            y 同上
```

* 全程 **LF** 行尾（`newline='\n'`），保证 Windows 上写出来也不带 `\r`。
* X_HEX/Y_HEX 用 `np.ascontiguousarray(arr).tobytes().hex()`，C++ 端 memcpy 后逐位一致。
* DTYPE=`f16` 时按 2 字节 itemsize 落盘。`dump_case` 会**拒绝**写出"值不能在 float16 里精确表示"的
  f16 用例（否则 C++ 读到的是量化后的点、而 golden 用的是全精度点，静默不一致）。
* `load_case` 读回后 x/y 一律是 float32（f16 位型 → f32 加宽，无损）；`R` 用 `float.fromhex` 往返。
* 输出文件：`line1: <E>`（E=M*K）、`line2: row0`、`line3: row1`。

---

## 2. 语义矩阵

每一格 = 一种候选 golden。4 个正交开关**各自独立可配**：

| 开关 | 取值 | 含义 |
|---|---|---|
| `window` | `full` | 窗口 `[0, N)`，**完全不用 ptr_x** |
| | `suffix` | `[ptr_x[b], N)` |
| | `closed` | `[ptr_x[b], ptr_x[b+1])` |
| `excl` | `none` | 不剔除 |
| | `global` | 剔除 `j == i`（全局号） |
| | `local` | 剔除 `(j - ptr_x[b]) == (i - ptr_y[b])`（批内号） |
| | `attr` | **扩展格**：`case.ignore_same=True` 时按 `global`，否则 `none`（题面字面口径） |
| `jframe` | `global` | row1 写全局 `j` |
| | `local` | row1 写 `j - ptr_x[b]` |
| `order` | `scan` | 命中按 j 升序收集，取前 K（题面 first-K） |
| | `dist` | 命中按 `(d2 升序, j 升序)` 排序，取前 K |

两个**不参与正交的独立项**：

* `fill` 恒为 `(-1, -1)`（题面硬约束，矩阵里所有格都是 -1；传别的值会 `ValueError`）。
* `ptr_y_beyond_bx`：`by > bx` 时 `ptr_x[b]` 越界（b ≥ Bx），题面没有定义。两种实现各自成格：
  * `beyond-empty` —— 该查询整段 `(-1,-1)`
  * `beyond-clamp-last` —— 沿用最后一个 x batch（`ptr_x[Bx-1]`）

**41 格 = 36 正交（3 窗 × 3 剔（none/global/local）× 2 帧 × 2 序）+ 2 越界 + 3 attr**。
所有格都是**全函数**：任何 case（含 `by > bx`、空 batch、`M*K=0`）都能出输出，不会抛断言。
正交格默认 `beyond='empty'`，所以 `closed-none-global-scan` 与 `beyond-empty` 在数据上等同——
这是有意的（前者是题面口径的锚点，后者是越界策略的独立项）。

格名清单：

```
scan 序（18）：{full,suffix,closed}-{none,global,local}-{global,local}-scan
dist 序（18）：{full,suffix,closed}-{none,global,local}-{global,local}-dist
越界（2）    ：beyond-empty, beyond-clamp-last
attr（3）    ：{full,suffix,closed}-attr-global-scan
```

---

## 3. 数值口径（全部按题面字面，不做"更准"的偷改）

1. **d2 在 float32 里逐维顺序累加**：`acc = 0; for dd: acc = fp32(acc + t*t)`。
   这与朴素 C 循环 `acc += d*d` 的舍入顺序一致；numpy 的成对求和（`np.sum`）在 D=3 时可能差 1 ulp，
   所以实现里**没有**用 `np.sum`，而是显式按维循环。
2. **`r²` 在 float32 里算**：`r2 = fp32(fp32(r) * fp32(r))`（题面"平方距离、r² 与阈值比较统一按 float32"）。
   `d2 <= r2` 是唯一命中判据。
3. **`r <= 0` 硬早退**：该 case 整段 `(-1,-1)`。这条与 `d2 <= 0` 的字面结果冲突（重合点在 r=0 时
   d2=0 会命中），以题面"r = 0 时该查询槽位全为 (-1,-1)"为准。`r=NaN` 同样全 -1（非法输入，不崩）。
4. **f16 先加宽到 f32** 再算距离（`gen_case(dtype='f16')` 就是把值量化成 f16 再存成 f32）。
   真值差异可以精确构造：`float16(1.0007) = 1.0009765625`，d2 = 2⁻²⁰ ≈ 9.5367e-7，
   `r=0.001` 命中、`r=0.0009` 不命中；而**未量化**的 1.0007 在 `r=0.0009` 下会命中 ⇒ 能区分口径。
5. **索引一律 int64**：ptr 数组、`searchsorted` 结果、`flatnonzero`、`jj + j0`、槽位基址 `i*K`（Python int）。
   没有 int32 路径；`M*K` 可达 4e6 也不溢出。`M*K == 0`（K=0 或 M=0）返回形状 `(2,0)`。
6. **空 batch 归属**：`b = searchsorted(ptr_y, i, 'right') - 1`，即空 y batch **不拥有任何查询**。
   `ptr_y=[0,2,2,5]` ⇒ `i=2` 属于 batch 2（用 `ptr_x[2]`），不是 batch 1。
7. **填充判据用 row0**（`row0 >= 0`），不要用 row1：`jframe='local'` + `window='full'` 时 row1 可以是负数。
8. `excl='local'` 用**同一个 b**：`ptr_x[b_eff]` 与 `ptr_y[b]`；越界 clamp 时 `b_eff != b`，
   此时"批内帧"混了两个批（这是该格的定义，不是 bug）。

---

## 4. 自检

`python tools/radius_ref.py --selftest` —— **20 项全绿**（`ALL SELFTESTS PASSED`）：

```
radius_ref selftest: 20 checks, MATRIX has 41 cells
   statement example: row0=[0, 0] row1=[0, 1]
[ ok ] check_statement_example      [ ok ] check_excl_forms
[ ok ] check_matrix_structure       [ ok ] check_jframe
[ ok ] check_contract_every_cell    [ ok ] check_empty_batches
[ ok ] check_bruteforce_agreement   [ ok ] check_by_gt_bx
[ ok ] check_gen_case_determinism   [ ok ] check_k_gt_n
[ ok ] check_case_roundtrip         [ ok ] check_f16_quantization
[ ok ] check_f16_dump_guard         [ ok ] check_int64_and_big_slots
[ ok ] check_r_edges                [ ok ] check_out_roundtrip
[ ok ] check_zero_slots             [ ok ] check_cli
[ ok ] check_first_k_is_scan_order  [ ok ] check_windows
--- 20/20 checks passed ---
```

### 4.1 题面功能样例（硬断言，已通过）

`x=[[0,0],[1,0],[5,5]]`、`y=[[0,0]]`、`r=1.5`、`K=2`、`ptr_x=[0,3]`、`ptr_y=[0,1]`
在 **闭合窗 + 无剔除 + 全局 j + 扫描序**（`closed-none-global-scan`）下：

```
row0 = [0, 0]      row1 = [0, 1]      展平 = [[0,0],[0,1]]
```

与 `data/statements.md` L295–302 一致。

> ⚠️ **这个样例是个弱门（实测结论，别当窗口证据）**：因为 `ptr_x[0]=0`、只有 1 个 y batch，
> `full` / `suffix` / `closed` 三种窗口在该样例上输出**逐位相同**；`jframe=local` 也相同（减 0）；
> `order=dist` 也相同（d2=0 在 j=0、d2=1 在 j=1，两种序一致）。
> 它唯一能钉住的是：空槽 `(-1,-1)`、`row0 = 全局 i`、first-K 截断（第 3 点被 K=2 截掉）、`row1` 是全局 j。
> 反过来，`excl=global/local` 会把 j=0 剔掉变成 `row1=[1,-1]`，**与样例不符** ⇒ 该样例的 IGN 必须是 0，
> 且 golden 在 IGN=0 时**不做**无条件全局剔除。这条与 CONTRACT §7.2「闭合窗+全局剔除=0.16875」并列时，
> 值得注意"官方族 golden 无条件全局剔除"与题面样例本身冲突。

### 4.2 交叉验证

`check_bruteforce_agreement`：另写了一份**纯 Python 双重循环**的暴力实现（每个 pair 都走一遍
`np.float32` 标量运算，与向量化路径不共享代码），在 4 个随机 case（含 `by>bx`、`same_points+IGN`、
两个空 batch）上对**全部 41 格**与 `golden()` 逐位比对，全等。

`check_contract_every_cell`：在 23 查询 × 6 槽的随机 case 上逐格检查——
每段 filled 是前缀、filled 的 row0 全等于该查询全局 i、空槽严格 `(-1,-1)`、`jframe=global` 时 row1 ∈ [0,N)。

`check_case_roundtrip`：f32/f16 两种 case 写盘再读回，x/y 的**字节**、R 的 hex、ptr、K、IGN、dtype 全一致。

`check_cli`：`--gen-case` → `--golden` → `--matrix`（41 个文件、内容逐格复核）→ `--diff`
（41 行、三列、第三列升序、产出该 out 的格一定 `0 0`），全部跑通。

---

## 5. 跑过的 sanity（全部落在 `%TEMP%`，仓库里不留文件）

| 场景 | 生成参数 | E / filled | 对 `--diff` 的观察 |
|---|---|---|---|
| base | `--seed 1 --n 200 --m 50 --d 3 --bx 2 --by 2 --k 8 --r 0.3` | 400 / 368 | `suffix-local-global-scan 0 0`；`suffix-global-global-scan 4 4`；`suffix-none-global-scan 19 19`；`closed-local-global-scan 23 46` |
| n<K | `--seed 2 --n 3 --m 4 --d 2 --bx 1 --by 1 --k 8 --r 10` | 32 / 9 | 多格并列 `0 0`（单 batch、N=3 时三种窗口与两种剔除全重合 ⇒ **该 shape 无法区分语义**，别用它做判别用例） |
| 空 batch | `--seed 3 --n 60 --m 20 --d 2 --bx 4 --by 5 --k 6 --r 0.5 --empty-x 2 --empty-y 3` | 120 / 85 | `ptr_x=[0,0,45,45,60]`、`ptr_y=[0,0,0,16,16,20]`；`suffix-local-global-scan 0 0`；`suffix-none-global-scan 12 15`；`suffix-local-global-dist 77 77` |
| by>bx | `--seed 4 --n 40 --m 30 --d 2 --bx 1 --by 3 --k 4 --r 0.4` | empty:120/**40**，clamp:120/**120** | 两策略 definitely 不同：`beyond-clamp-last` 对 `beyond-empty` 差 80 槽；clamp 输出 diff 首行 `beyond-clamp-last 0 0`、`full-none-global-scan 80 160` |
| r=0 | `--seed 5 --n 100 --m 10 --d 2 --bx 2 --by 2 --k 5 --r 0` | 50 / **0** | 全 `-1`，多格并列 `0 0`（全空输出本身不区分语义） |
| f16 D=3 | `--seed 6 --n 120 --m 40 --d 3 --bx 3 --by 2 --k 6 --r 0.25 --f16` | 240 / 169 | `suffix-local-global-scan 0 0`；`suffix-global-global-scan 6 7`；`suffix-none-global-scan 9 10`；`suffix-local-local-scan 69 69` |
| IGN=1 同点集 | `--seed 7 --n 50 --m 50 --d 2 --bx 2 --by 2 --k 8 --r 0.4 --ign --same-points` | 400 / 341 | `closed-global-*` / `closed-local-*` / `closed-attr-*` 均 `0 0`（ptr_x==ptr_y 时 local≡global，符合预期）；`suffix-*` 差 33 槽 66 元素 |

另核过：

* **确定性**：同 seed 同参数两次 `--gen-case` 的 MD5 相同（实测 `AF1B6145FD03E08B5E8612A59F18ECB0` ×2）。
* `--matrix` 写出 41 个文件，每个与该格 `golden()` 逐位相等。
* 大槽位：`M=3, K=100000` ⇒ E=300000，槽基址 0 / 100000 / 200000 写入正确，尾部 `(-1,-1)`。

---

## 6. 题面/契约里的歧义（实现时被迫做的选择，全部可切换或已隔离）

| # | 歧义 | 我的选择 | 影响面 |
|---|---|---|---|
| A1 | **功能样例是弱门**：三种窗口 / 两种 jframe / 两种 order 在该样例上输出相同 | 只把它当 fill/row0/first-K 的断言 | 谁"用样例过了"都不说明窗口对 |
| A2 | **空 batch 归属**未定义：空 y batch 是否"拥有"查询 | `searchsorted(ptr_y, i, 'right') - 1` ⇒ 空壳不拥有查询 | 改变 `b` ⇒ 改变窗口；用例 2 已知有 `bx>1,by>1` |
| A3 | **`by > bx`** 未定义（只写了"禁止跨 batch 配对"） | 两种策略各成一格（`beyond-empty` / `beyond-clamp-last`） | 若判题数据 `by>bx`，窗口语义少一条定义 |
| A4 | `excl=local` 的"批内号"用哪个 b | `ptr_x[b_eff]` 与 `ptr_y[b]` 同一个 b（clamp 时两者不同批） | 只影响越界格 |
| A5 | `r=0` 与 `d2<=r²` 字面冲突（重合点会命中） | 题面优先：`r<=0` 硬早退全 `-1` | r=0 用例 |
| A6 | `r²` 用 float32 还是 float64 算 | float32（题面"统一按 float32"） | 差 ≤1 ulp，判据边缘会翻 |
| A7 | d2 累加顺序 | 逐维顺序 fp32（匹配朴素 C 循环） | D=3 边缘 ±1 ulp |
| A8 | IGN 是否参与 golden | 题面口径做成 `excl='attr'`；无条件版本是 `excl='global'` | 决定"unconditional global"这条假设怎么测 |
| A9 | `K > N`（或 K 大于窗口内点数） | 无特殊语义，只是填不满，K 不裁剪 | K>N 用例 |
| A10 | 空 × 空：`M=0` / `K=0` / `N=0` | 返回 `(2,0)`（N=0 时 `(2,M*K)` 全 -1） | 边界稳定性 |

> 这些不是"待办"，是**必须由一次 `precision=1.0` 裁决**的分叉。本工具的作用是把它们变成
> 可数的 41 格，而不是让它们在 kernel 里隐式设定。

---

## 7. 已知限制

* `golden()` 是 **O(M·N)** 的逐查询 numpy 实现（每次 `M` 次 Python 循环 + 一次窗内向量化），
  适合 `M ≲ 1e4` 的对拍；不追求性能，也不是 tiling/UB 的性能模型。
* `--matrix` / `--diff` 会对**每一格**重算一次，41 格 ⇒ 41 倍开销；大 shape 上建议只对少量可疑格
  用 `--golden` 单格跑。
* 不解析 `ops/radius/*` 的 hostsim 输出格式。如果实测输出是 `.npy` 或别的文本格式，先转成
  `dump_out` 的三行格式再 `--diff`：
  ```python
  import sys, numpy as np; sys.path.insert(0, 'tools')
  import radius_ref as R
  R.dump_out(np.asarray(arr, dtype=np.int64).reshape(2, -1), 'got.txt')
  ```
* 没有把 `ptr_x`/`ptr_y` 的"非零起点"当合法输入特化：内部要求单调不减且末位等于长度，
  起点非 0 时会按字面切片（窗左端就已跳过前几个点）。

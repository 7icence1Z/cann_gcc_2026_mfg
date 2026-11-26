# v879-vecpartial —— 部分命中向量落盘（拆 capacity=2048 的第二个代价）

## 血统

- 父包：`v875-lay3072`（`op_kernel/radius.cpp` 133 229 B，md5 `1BE95597AA323D4A9B4D25BDF929A555`；
  `slab=1024, packet=1024, capacity=2048`，**已在真机 8/8 Pass、prec 全 1**，sid `6b06504885ad43bbe0874aad`）
- 本包：**133 750 B**，md5 `0641FB655BBB7A8EB63D0B0F98AF8B89`，CRLF **0 处**
- 相对 v848 基线（134 104 B）：**净 −354 B** ⇒ 满足「ms 机制必须净减字节」的税律

## 唯一变量

`op_kernel/radius.cpp` 精确复核里的写回闸（父包 L1557 起）：

```cpp
- if (count == 0 && (int)nh >= (int)a.k && a.k <= 256) { const int kk = (int)a.k;
+ int kk = 0;
+ if (count == 0 && a.k <= 256) {
+     if ((int)nh >= (int)a.k)               { kk = (int)a.k; }   // 满行：父包原路
+     else if ((int)nh > 0 && (int)nh <= 256) { kk = (int)nh; }   // 部分行：本包新增
+ }
+ if (kk) { ...原向量写法原样复用（Duplicate + 3×Cast + 2×DataCopyPad）... }
```

外加 `if (kk < (int)a.k) { ++pending; }`：部分行仍缺槽，与标量慢路径的 `pending` 语义一致。

## 为什么这是「量缺口」，不是「赌提速」

cells 臂成本分解（千域云 40 reps，`v742-probe-build` / `v743-probe-nostore`）里
**标量写回占 56%**（≈128 次标量 GM 存/查询，≈24 cycle/次）。父包只有「`nh ≥ k` 的满行」走向量落盘，
**`nh < k` 就整段掉进逐命中标量慢路径**。

v875 把 `packet` 2048→1024 后，一包候选变少 ⇒ `nh` 变小 ⇒ 更多查询落进这个缺口，判题机实测：

| `packet` | 2048（v870） | **1024（v875）** | 512（v871） |
|---|---|---|---|
| c5 µs | 260.158 | **367.694** | 412.665 |

**单调三段 ⇒ c5 有大批查询卡在「首包命中不够 k」这个缺口上。** 本包就是把那个缺口用向量写法填掉。

## 三条 fail-closed 守卫（已在代码里逐条核）

1. **`nh ≤ 256`**：`u.hits` 有 `capacity`=2048 项，但 `u.i32` / `u.o0row` / `u.o1row` 只有 **256 元素**；
   父包用 `a.k <= 256` 保证 `kk ≤ 256`，本包的 `kk = nh` 可能 > 256 ⇒ **必须显式加 `nh <= 256`**，否则越界写。
2. **32 B 对齐**：复用父包原有的 `ok` 判据（不新写一套）。
3. **`ignore_same_index`**：同样复用 `ok` 判据的 fail-closed 逻辑；本地 `cells-ign-k16` 用例
   （`ignore_same_index` 开启）**逐字节相同** ⇒ 剔除语义未被破坏。

## 本地已证（四套，全部本轮实跑）

| 仪器 | 读数 |
|---|---|
| `build/_golden_cmp.py v870-slim-mech v879-vecpartial` | **PASS 8/8 逐字节相同**（约 18 MB 输出） |
| `build/_suite_cells.py v879-vecpartial` | **PASS 8/8** |
| `build/_suite_vec.py v879-vecpartial` | **PASS 29/29** |
| `build/_prefire_check.py` | PASS（加 `NOTES.md` 后） |

**注**：四套用例的 `k ∈ {8,16,32,64,128}` 全是 32 B 的整数倍 ⇒ `&o0[i*k]` 恒 32 B 对齐；
判题形状的 `k` 也落在这一族里（`NB` 按 `k<64 ∧ D=2 ∧ !fp16` 等档派发），故对齐分支未被反向覆盖。

## 预登记判据（**先写死，再看读数**）

- 本包**不是提速炮，是缺口测量炮**：`capacity=2048` 本身不带来收益，它只是把 v875 的 41.3% 缺口堵上。
- **c5 从 367.7 回到 ≤ 270** ⇒ 缺口就是这个标量慢路径，且 `capacity=2048` 从此**免费** ⇒
  `v876-cap2kpair`（capacity=2048 + 双查询链交叠，本地四套全绿、净 −663 B）**立刻值得发**。
- **c5 仍 ≥ 350** ⇒ 缺口不在标量写入，而在别处（`packet` 减半本身让精确复核调用次数翻倍）⇒
  `capacity=2048` 这条路线整体关闭，`v876` 不必再发。
- 其它格一律预期**持平**（c4 612.5 附近、c6 382.4 附近）；若 c4/c6 反而明显变慢，说明部分行向量写的开销大于它省下的标量存。
- 已发：**未发**。

# v1617-eeoracle —— 唯一变量：早退门从「全部收满才停」改成「任一条收满就停」

> **这是判决器（oracle），不是候选优化。它故意不安全。**
> 血统：`ops/radius/v940-c2vec`（kernel md5 `3FDCDA816CE866E4E122719D2524F237`，134 063 B；
> host md5 `0EF3BB2B99F536484B11AAAA63611DA5`，12 394 B；`radius_tiling.h` md5 `1036A150…`）。
> 本包 `op_host/radius.cpp` / `op_kernel/radius_tiling.h` / `op_kernel/tiling_key_radius.h` **逐字节不动**（生成器已断言），
> 只改 `op_kernel/radius.cpp`：**134 063 B → 134 288 B（+225 B）**，新 md5 `04AD895369A035100233089DF44F444E`，CRLF 0。

## §1 唯一变量（具体到文件与行，两处，同一机制）

`op_kernel/radius.cpp`：

1. **L1678（cells 臂，覆盖 c4/c5）**
   ```cpp
   - if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used)) { break; }        // pending==0 才停
   + if (RadiusCellExact<DD>(a,u,epoch,first,nq,used) < nq) { break; }    // 任一条收满就停
   ```
   `RadiusCellExact` 返回 `pending` = 组内还没收满的查询数（L1611 `pending += count < a.k;`，L1614 `return pending;`）。

2. **L424（grid 臂，覆盖其余路径）**
   ```cpp
   - if (nfull >= nq) { break; }
   + if (nfull >= 1) { break; }
   ```

**为什么这两处不能拆**：它们是同一个机制在两个臂上的两份实现；只打一个臂，另一个臂的格子就得不到判决。这是判决器，不是优化包，`AGENTS §0 规则 5`（一包一变量）在此指「一个语义变量 = 早退门的松紧度」。

## §2 为什么不是已闭方向

`AGENTS §0.5` 没有闭过早退；但仓里**已有**三处早退，所以这不是"新增机制"，是**把已有门的松紧度拧到底，用它当测量**：
- L1614/L1678 cells 臂（组粒度，最省）
- L424/L394/L633/L635/L815/L817 grid 臂（逐查询 + 逐块粒度）
- L221/L277 标量臂

它们不触发的原因被认为是判题上 `h < k`。**而这个 `h(c4)=36.86` 是 `poolcount` 本地 fixture（人工 `r=2.0`）的读数，`FACTS.md` L8807 标成「实测」，判题机上从未量过**（`build/eeexit/REPORT.md` §4 实证）。它是「早退是 no-op」这条判断的**唯一输入**。

⇒ 本包就是去把这条**唯一输入**变成实测。

## §3 判决逻辑（本包的全部价值）

输出只可能**少命中**，不可能多 ⇒ 干净的二元判决：

| 判题读数 | 结论 |
|---|---|
| **8/8 Pass** | 判题上**没有任何查询收满过 K** ⇒ `h < k` 证实 ⇒ 早退路永久关闭；`h(c4)=36.86` 升格为实测；所有基于它给 c4/c5 下的判决得到独立支撑 |
| **任一格 WA** | **那一格有查询收满过 K** ⇒ `h ≥ k` ⇒ 早退是活的，cells/grid 两臂都要按"收满即停"重算；tbest 的差值可能有这一块的份 |
| **Runtime Error** | 说明越界/UB 布局与早退耦合，本身也是信息（`AGENTS §6`） |

**预期均分增益：0。** 按 `AGENTS §6` 的发炮判据（>+0.5）它不合格；**但它的产出是"解锁一个族"还是"永久关闭一个族"，这是目前全仓最贵的一条未测量。** 用户已授权按判决器口径单独立项。

## §4 本地预验证（已做，`[VERIFIED-LOCAL]` 仅证语义方向，不证判题）

- `_suite_vec` 29 用例：**29/29 PASS** ⇒ 这些形态下判决器是 no-op（无查询收满）。
- `v1032_pc 40`（判题拓扑 `bn=40`）：**7/8 PASS**，`cells-c5like-f16-d2` **FAIL @ offset 257**。
  该格确有查询收满 K 且组内**部分**收满 ⇒ 截断真的发生。
- `cells-c4like-dense64` 反而 **PASS**：`h ≫ k` 时全部查询在第一个 pool 就收满，停掉后续 pool 零丢失。
- ⇒ **判决器的行为符合理论：只在「组内部分查询收满」时翻转。本机能造出 `h ≥ k` 与 `h < k` 两种形态，判题上是哪一种只能由这一发回答。**

## §5 预登记反证

1. 8/8 Pass 且逐格 µs 与 `v940` 同窗口差异 < 1% ⇒ `h < k` 判题实证成立，**早退路关闭，不许再发任何"收满即停"类变体**。
2. 任一格 WA ⇒ `h ≥ k` 成立，**`FACTS.md` L8807 的 `h=36.86` 与 `build/eeexit/REPORT.md` 的 `[L only]` 标注一并作废**，c4/c5 的可行性表必须重算。
3. 若逐格 µs 与 `v940` 出现 >2% 的**加速**却 8/8 Pass ⇒ 矛盾（Pass 意味着没截断，不该有加速）⇒ 先怀疑窗口，按 `AGENTS §2` 用 c2 判窗。

## §6 门禁读数

| 门 | 结果 |
|---|---|
| `check_scope.py --strict` | 见发炮前复核 |
| `_suite_vec.py` | **29/29 PASS** |
| `v1032_pc.py … 40` | **7/8 PASS**（`cells-c5like-f16-d2` 故意翻转，见 §4） |
| `_prefire_check.py` | 见发炮前复核 |
| CRLF | 0 |
| `tiling_key_radius.h` 未被改动 | 已断言（md5 `617ECDA0…` = 基准） |

## §7 禁止

- **不许把它当性能候选推广**；它的 WA 不是缺陷，是读数。
- 不许在它上面叠加任何其它改动（会污染判决）。
- 不许据它的分数做任何排序。

## §8 台账

**sid：未发**

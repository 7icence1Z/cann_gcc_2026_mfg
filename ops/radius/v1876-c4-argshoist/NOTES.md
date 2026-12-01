# v1876-c4-argshoist —— P2 探针：`RadiusCellExact` / `RadiusCellGroup` 的别名重载消除

> **sid = 未发**（只做了本地门禁，未提交平台；包内不借用任何别人的 sid）
> **性质 = 纯探针**：只回答一个问题 —— `C45BUDGET §4.3` 里那 **455.6 cycle/查询** 的无主残差，
> 是否来自「写穿 GM 后编译器不得不重载 `a.*`」。**判据在 §7 预登记，读数回来之前不许改判据。**
> 性能预期一律 `[UNVERIFIED]`：本地只有 hostsim / g++ stub，没有判题机。

## 0 快照（2026-11-28）

| 项 | 值 |
|---|---|
| 血统 | `ops/radius/v1791-small-direct-gm`；其 `op_kernel/radius.cpp` md5 = `849c2e251f4bf0b7f8f81b89c2a31285`（147 817 B） |
| 本包 | `ops/radius/v1876-c4-argshoist`；`op_kernel/radius.cpp` md5 = `ec8174101c6143616a2543b2cd68effc`（148 939 B，+1 122 B） |
| 唯一改动的上传文件 | `op_kernel/radius.cpp`（其余 3 个上传文件与 v1791 **逐字节相同**，见 §6.1） |
| 生成方式 | `python -X utf8 -B build/v1876_argshoist/apply_argshoist.py`：整目录复制 + 17 处定点替换；`--check` 可复核 md5 / CRLF / 作用域 |
| 编码 | UTF-8 + LF；`\r` = 0，`\r\n` = 0 |
| 影响面 | 只有 cells 臂；`SMALL_US == true` 的 µs 四格**不实例化**这两个函数（§4） |

## 1 唯一变量（具体到文件与行）

文件：`op_kernel/radius.cpp`。只改两个函数体：

### 1.1 `RadiusCellExact<DD>`（L1561–）

| 行 | 改动 |
|---|---|
| L1563–1573 | **入口提升**（新增 11 行：6 行注释 + 5 个局部 const）`const int64_t ak = a.k;` / `const float ar2 = a.r2;` / `const bool aign = a.ignSame;` / `__gm__ int64_t * const ao0 = a.o0;` / `__gm__ int64_t * const ao1 = a.o1;` |
| L1581 | `const int kk = (int)a.k;` → `(int)ak` |
| L1596 | `if (count == a.k)` → `count == ak` |
| L1606 | `CompareScalar(..., a.r2, ...)` → `ar2` |
| L1616–1617 | `&a.o0[i*a.k]` / `&a.o1[i*a.k]` → `&ao0[i*ak]` / `&ao1[i*ak]` |
| L1622 | `ok && a.ignSame` → `ok && aign` |
| L1651 | `count<a.k` → `count<ak` |
| L1653 | `(a.ignSame && id==i)` → `(aign && id==i)` |
| L1654–1655 | `a.o0[i*a.k+count]` / `a.o1[i*a.k+count]` → `ao0[i*ak+count]` / `ao1[i*ak+count]` |
| L1659 | `pending += count < a.k;` → `count < ak` |
| L1676–1677 | `&a.o0[hi * a.k]` / `&a.o1[hi * a.k]` → `&ao0[hi * ak]` / `&ao1[hi * ak]` |

`a.n` **没有**在 `RadiusCellExact` 里提升：该函数从不读它（提升会引入 unused 变量，属无谓体积/告警）。

### 1.2 `RadiusCellGroup<DD, FP16>`（L1689–）

| 行 | 改动 |
|---|---|
| L1691–1696 | **入口提升**：`ak` / `an` / `ar2` / `ao0` / `ao1`（5 个局部 const，1 行注释） |
| L1711–1712 | `st<a.n`、`a.n-st < u.slab`（两处 `a.n`）→ `an` |
| L1732、L1757 | 两处 `CompareScalar(..., a.r2, ...)` → `ar2` |
| L1780 | `st+len==a.n` → `==an` |
| L1786–1787 | `slot=...*a.k`、`j<a.k`、`a.o0[slot+j]`、`a.o1[slot+j]` → `*ak` / `j<ak` / `ao0` / `ao1` |

`a.ignSame` **没有**在 `RadiusCellGroup` 里提升：该函数自身不读它（只经由 `RadiusCellExact` 读，那里已提升）。

> 两函数体内的 `a.{k,n,r2,ignSame,o0,o1}` 残留 = **0**（`apply_argshoist.py --check` 用正则逐行验收，注释行除外）。

## 2 机理（为什么这能碰到那 455.6）

`const RadiusCoreArgs &a` 是普通引用，不是 `__gm__`；但热循环里有 `a.o0[...] = i` / `a.o1[...] = id`
这类**写穿 GM 指针**的语句。编译器的别名分析无法排除该 GM 写会改写 `a` 自身（`RadiusCoreArgs`
的字段在 scalar memory 上），于是每次内层迭代后都必须**重新加载** `a.k / a.r2 / a.ignSame / a.o0 / a.o1`。
按 `build/cb01/root/OPLAW.md §2`：**GM 标量读 ≈ 73 cycle/次**（旧文 280 已作废）。
nit × 2~3 次 ≈ 146~219 cycle/查询，正好是 455.6 的量级（`build/v1900_paradigm/BLUEPRINT.md` §5.5）。

把 6 个值一次性提升为**函数局部 const** 后，循环体不再出现 `a.*` ⇒ 编译器无重载需求；
局部 const 不会被 GM 写别名（它们的存储在寄存器/标量栈），因此这不是"让编译器猜"，而是把别名面直接切掉。

## 3 零语义论证（逐条）

1. 这 6 个字段在**整个 kernel 生命周期内不被写**：`RadiusCoreArgs` 由 host 填好后只读；
   kernel 只写 `a.o0` / `a.o1` 指向的 GM 区，不写 `a` 本身（全仓没有 `a.k = ...` 之类的赋值）。
   ⇒ 提升后读到的值与每次重读相同。
2. `ao0` / `ao1` 是 `a.o0` / `a.o1` 的**值拷贝**，所有 `a.oX[idx]` 改写为 `aoX[idx]` ⇒ 目标地址逐位相同。
3. 算术/比较/顺序/写域一处未动：没有新增分支、没有改 `al`/`kk`/`canTile`/`wr`/`nh` 的计算式。
4. 局部名 `ak/an/ar2/aign/ao0/ao1` 在改动前全文件出现次数 = 0（grep 实测）⇒ 无遮蔽/重定义。

## 4 不增 UB、不碰 `SMALL_US`（µs 四格零影响）

- 只新增**标量局部变量**，没有新增 `LocalTensor`、没有改 `RadiusCellUB` 布局、没有动 188 KB 预算。
- `RadiusCellExact` / `RadiusCellGroup` 只经由 `RadiusQueryCells` 调用；而后者在
  `if constexpr (!SMALL_US)`（本包 L2107，调用点 L2111）里 ⇒ `SMALL_US == true` 的 tiling key **编译期丢弃**、
  **不实例化**这两个函数。⇒ µs 四格的 kernel 二进制与 v1791 同源，本包对 c1/c2/c7/c8 是 0 字节影响。

## 5 `__restrict__` 决策（按纪律不冒编译错误风险）

指令要求先查先例：`grep -r "__restrict__" ops/radius refs/` ⇒ **0 命中**；
`grep -r "\brestrict\b" ops/radius/` ⇒ **0 命中**。
⇒ 本仓没有真机编译过的 `__restrict__` 先例，**不引入**它；只用普通局部 const 指针
（`__gm__ int64_t * const ao0 = a.o0;`）。别名面已由"循环体不再出现 `a.*`"切掉，`restrict` 不是必须项。

## 6 本地门禁（2026-11-28，全部本地 stub；只证语义，不证性能）

### 6.1 逐字节一致（3 个未改的上传文件）

| 文件 | v1791 md5 | v1876 md5 |
|---|---|---|
| `op_kernel/radius_tiling.h` | `1036a15004028cf2b3069319c56a7618` | 同左 |
| `op_kernel/tiling_key_radius.h` | `c34c69a6ddb6e9922249c51e8a2a1e88` | 同左 |
| `op_host/radius.cpp` | `c281f275527b9b83538cd82513bfc720` | 同左 |

### 6.2 门禁读数

| 门禁 | 命令 | 结果 |
|---|---|---|
| 向量臂 29 用例 | `python -X utf8 -B build/_suite_vec.py v1876-c4-argshoist` | **PASS 0/29 不一致** |
| cells 臂 8 用例 | `python -X utf8 -B build/_suite_cells.py v1876-c4-argshoist` | **PASS 0/8** |
| seg 臂 13 用例 | `python -X utf8 -B build/_suite_seg.py v1876-c4-argshoist` | **PASS 0/13** |
| 判题拓扑 `bn=40` | `python -X utf8 -B build/v1032_pc.py v1876-c4-argshoist 40` | **PASS 0/8** |
| 稀疏密度门 + 基线逐字节 | `python -X utf8 -B build/v1720_sparse_gate.py v1876-c4-argshoist --ref v1791-small-direct-gm` | **PASS 5/5**，五行 `A==B:True` 且 `B==Ref:True`（h=37/k=64 真稀疏档） |
| 静态体检（差分模式） | `python -X utf8 -B build/_prefire_check.py ops/radius/v1876-c4-argshoist --parent=ops/radius/v1791-small-direct-gm` | **0 err / 0 warn** |

### 6.2b 旧 vs 新：四套门禁落盘输出逐字节比较（额外证据）

四个套件脚本本身不内建 `--ref`，所以另跑一遍基线包的门禁，再用
`python -X utf8 -B build/v1876_argshoist/compare_vs_base.py` 把两包**落盘输出**逐文件对拍：

| 目录 | 比较文件数 | 结果 |
|---|---|---|
| `_suite`（29 用例 × A/B） | 58 | 全同 |
| `_suite_cells`（8 × A/B） | 16 | 全同 |
| `_suite_seg`（13 × A/B） | 26 | 全同 |
| `_suite_pc`（8 × A/B，bn=40） | 16 | 全同 |
| **合计** | **116** | **116/116 逐字节相同** |

⇒ 在本地能覆盖的全部 58 个用例上，`v1876` 的落盘（A 标量链 / B 向量臂两列都与 `v1791` 一致）。

### 6.3 机制真的跑到了（防「五门全绿但新分支 0 触发」）

`v1720_sparse_gate.py --probe`（内存插桩，不改 `ops/` 磁盘文件）在 `bn=40` 下逐用例读数：

| 用例 | cells_cores | Σnq / m | grp | exact | q_eval |
|---|---|---|---|---|---|
| c4-sparse-h37-k64 | 40/40 | 6000/6000 | 80 | 80 | 6000 |
| c4-sparse-ign-k64 | 40/40 | 6000/6000 | 80 | 80 | 6000 |
| c4-sparse-zero-mix | 40/40 | 4096/4096 | 80 | 80 | 4096 |
| c5-sparse-f16-k64 | 40/40 | 5100/5100 | 40 | 40 | 5100 |
| c4-dense-k64 | 40/40 | 4096/4096 | 80 | 80 | 4096 |

⇒ 两个被改函数在全部 5 个判题同类用例里都真的执行了（`exact` 调用 = `grp` 调用，`q_eval == m`，全 40 核进臂）。

### 6.4 静态红线自检

- `\r\n` = **0**、裸 `\r` = **0**（`apply_argshoist.py --check` 每次强制）。
- **无**新增 `(float)(unsigned)` 类强转：本次只增 `const int64_t` / `const float` / `const bool` / `const __gm__ 指针`，
  改动行里没有任何 `(float)(...)`，不存在 §4.7 的 AICore 违禁形态。
- 无新增 `SetFlag`/`WaitFlag`、无新增 DMA（`_prefire_check` 差分 0 warn 交叉证实）。

## 7 预登记判据（**双向**，读数回来照此判决，不许事后改）

比较口径：**同一窗口**的判题机逐格 µs，基线 = 同一夜重交的 `v1791-small-direct-gm`
（禁止拿旧台账比；c2 是窗口计，若 c2 漂 >10% 先怀疑窗口）。

| 判决 | 条件 | 结论 |
|---|---|---|
| **证实** | `c4 ≤ 520 µs` **∧** `c5 ≤ 210 µs` | 别名重载是 455.6 残差的**主因**（或至少是主要组成）⇒ §5.5 成立，QBT（P3）之前先把该机制叠进所有 cells 路径；并复算残差剩余项 |
| **否决** | `c4 > 540 µs` **∧** `c5 > 220 µs` | 残差与别名无关 ⇒ **§5.5 作废**，转入下一杠杆（P3 QBT 直接上，不再为"提升标量"花额度） |
| **灰区（未证实）** | 其余（如 c4 进 520~540 或 c5 进 210~220，或两格方向矛盾） | 按**未证实**处理：不追加同机制第二炮；若 c4/c5 有单格明确越过 540/220 而另一格在灰区，按**否决**处理 |

依据：基线 BLUEPRINT §5.3 的 c4 `551.7 µs` / c5 `222.5 µs`；§5.5 预测本机制值 `−20~28%`
（即 c4 ≈ 397~441、c5 ≈ 160~178），所以 520/210 只是"至少吃掉一小半"的保守门。
⚠️ 单发读数噪声（§0.6）：c4/c5 是 ms 格，单格 ±1% 内属噪声；判据门距基线 ≥5% ⇒ 不会被噪声误触发。

## 8 风险 / 回滚

- 唯一残余风险：真机编译器对"局部 const 指针 + `__gm__`"的写法**无先例**（本仓没这么写过 `__gm__ int64_t * const`）。
  但它只是普通的 `T * const` 声明，不涉及任何平台扩展；最坏情况是编译告警而非报错。
- 若平台编译失败：回滚 = 把 `op_kernel/radius.cpp` 换回 v1791 的那份（md5 `849c2e25…`），
  其余 3 个文件本来就没动；或用 `apply_argshoist.py` 从基线重建。
- 若判题 8/8 出现 WA/RE：先查是否踩了 `a` 之外的东西（本包不动写域/值域，理论上不可能），
  再按 §7 直接判"否决"（探针的价值就是负结果也能结案）。

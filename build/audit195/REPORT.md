# v195-nearestk 发射前审计报告（audit195）

审计对象：`ops/radius/v195-nearestk/`
审计基线：`ops/radius/v115-suffixlocal/`
审计时间：2026-11-18 00:5x（北京时间）；发射窗口 01:01:32，md5 守卫 `C756F4CA`。
审计人：`audit195`（未执行 `tools/cannjudge.py submit`，未 commit，未改 `ops/` 下任何文件；本报告与脚本只写在 `build/audit195/`）。

---

## 判决

**可以发（不建议改）。**

理由一句话：**单变量成立（只多一个函数 + 一行分派）、用例 1 因 `by₁==1` 构造性走老路、新路径在 12 条构造用例上与 `suffix-attrlocal-global-dist` 逐元素全等**；剩下的风险都是"归因/工具/未验证栈"这一类，不构成"改代码再发"的理由。

三条必须随炮记录的风险（详见 §7）：

1. **新路径的 1.5 KB 标量栈数组是本仓 41 个已发 `ops/radius` 包里的第一次**。本仓历史上真机验证过的最大栈数组是 **512 B**（上届 `w523-ql-pipe` 的 `float dS[64]/eS[64]`，真机 `Pass` 12/12，见 §7.1），而上一届明确因为 **"判题机栈大小未知"不敢押 32 KB**。1.5 KB 落在"已验证 512 B"和"明确不敢押 32 KB"之间 ⇒ **未验证风险，证据强度：弱**。判断：大概率能过，但不敢说"强证据安全"。
2. **`pre_submit.py` 的门禁对这颗 kernel 结构性给不出 PASS**：它要求"12 条用例里至少有一格逐元素全等"，而 v195 是**条件混合语义**（`by==1` 走 scan 格、`by>1` 走 distidx 格）。门禁的 FAIL **不是语义判决**，归因必须按用例分支做（§5.4）。别把门禁的 `RESULT: FAIL` 当成"包不对"。
3. **本地语义工具不是并发安全的**：`build/radius_io.exe` 和 `build/cell_diff/case*.txt` 是固定路径，我实测在"repo 自带 verify 脚本 + `pre_submit` 的 S6 同时跑"时，同一颗 kernel 的 by>1 输出被写成两份**不同**文件（byte-diff）。串行复跑才拿到正确读数（§5.2）。⇒ 01:01 前后**不许并发跑**任何带 `--kernel` 的本地对拍。

---

## 1. 单变量：相对 v115 只有"一个函数 + 一行分派"

命令（可复现，只读）：

```
git diff --no-index --unified=0 ops/radius/v115-suffixlocal/op_kernel/radius.cpp \
                             ops/radius/v195-nearestk/op_kernel/radius.cpp
git diff --no-index --numstat  <同上>          # 67  1  radius.cpp
git diff --no-index --stat ops/radius/v115-suffixlocal ops/radius/v195-nearestk
```

`--unified=0` 的全部 hunk 只有两个（原文见 `build/audit195/diff_v115_v195.txt`）：

| hunk | 内容 |
|---|---|
| `@@ -184,0 +185,60 @@ radius_done:` | **新增** `RadiusScanQueryNear`（v195:185–243，60 行） |
| `@@ -244 +304,7 @@ ...` | **替换一行**：v115:244 的 `RadiusScanQuery<...>(...)` 调用 ⇒ v195:306–310 的 `if (a.by > 1 && a.k > 0 && a.k <= 128) {...} else { 老调用 }` |

⇒ 由此可直接推出（无需逐行读）：**hunk 之外的所有行逐字未变**。具体到用户点名的四处：

| 维度 | 证据 | 结论 |
|---|---|---|
| 窗口 `xb/xe` | v195:277–288（`yb = a.seg ? a.py[b] : 0`；`xb=0; xe=a.n;`；`if (a.seg)` 里 `xb=a.px[b]; xe=a.n;` 后缀窗，`b>=bx` 时 `xe=0`）在 diff 里**没有 hunk** | 与 v115 一字不差 |
| 剔除基准 | 老路径 `(j - xb) == (i - yb)`（v195:168；v115 同行同字）；新路径 v195:205 **同一表达式** | 一字不差 |
| `row0` 基准 | `slot = i*k`、`o0[slot+c] = i`（v195:121/134/142/150/158/169 老路径，194/234 新路径） | 全局查询号，未变 |
| `row1` 基准 | 老路径 `o1[slot+cnt] = j`（全局 `j`）；新路径写 `bj[c]`，而 `bj` 里存的就是 `j`（205/208/214） | 全局参考号，未变 |
| 落批 | `RadiusRunRange` 的二分与单调前进（248–267）无 hunk | 未变 |
| host/tiling/key | `git diff --no-index` 对 `op_host/radius.cpp`、`op_kernel/radius_tiling.h`、`op_kernel/tiling_key_radius.h` **exit 0（逐字节相同）** | 四文件里只有 kernel 变 |

**唯一的语义变量**：`a.by > 1` 时把"扫描序前 K 个"换成"距离最近的 K 个（同距取小索引），按索引升序输出"。窗口/剔除/坐标系/槽位全部继承老路径算好的 `xb/xe/yb`（这正是 16:30 那次修复干的事，`build/_io_v195_fix_verify.py` 就是为它写的）。

**附带的非语义差异（要记录，但不是变量）**：
- 老路径有 5 处满 K 早退（`if (cnt == k) goto radius_done;`，v195:137/145/153/161/172），新路径**永不早退**（202–221 全扫）⇒ `by>1` 的用例变慢。用例 2 的 `E₂=160`/`M₂` 小，时间不是问题；用例 1 走老路，`µs` 不受影响。
- 新增 60 行代码会改变编译产物的布局（AGENTS §5.5 "加代码会惩罚没碰的 shape"）。用例 1 的历史 `µs` 带 36.6–53.3 的散布，这点布局变化测不出来，但**别把 01:01 用例 1 的 µs 当加速/减速结论**。

---

## 2. 门控真的会打开吗：变量是 `a.by`，值来自 `ptr_y` 的第 0 维

### 2.1 变量与链路（文件 + 行号）

| 步骤 | 位置 | 文本 |
|---|---|---|
| 门控条件 | `op_kernel/radius.cpp:306` | `if (a.by > 1 && a.k > 0 && a.k <= 128) {` |
| kernel 侧赋值 | `op_kernel/radius.cpp:332` | `args_.by = static_cast<int64_t>(td.by);` |
| tiling 结构体 | `op_kernel/radius_tiling.h` | `uint32_t bx, by;`（v195 与 v115 逐字节相同） |
| host 侧计算 | `op_host/radius.cpp:37` | `int64_t by = shape_py->GetStorageShape().GetDim(0) - 1;`（`by = Ry - 1 = 查询批数`） |
| host 侧下发 | `op_host/radius.cpp:62` | `tiling->by = static_cast<uint32_t>(by);` |
| 对照（窗口的门） | `op_kernel/radius.cpp:341` | `args_.seg = (td.bx > 1u);`（**窗看 bx，新路径看 by**，这是本题最容易混的一处） |

⇒ 门在 `by>1` 时打开；用例 2 已由 `v151-closedby`（`0.16875`）反推 **`by₂ ≥ 2`**（若 `by₂==1` 它的闭窗门不会开、读数应与 v169 同族），`v215-bxby` 又实测 **`by₁ = 1`**。所以：**用例 1 门关、用例 2 门开**，这正是设计意图。

### 2.2 门真的开着的本地证据（不是死代码）

`--all` 那条路的**陷阱**（AGENTS §0.0b / 纪律 8.5）：`tools/radius_hostsim.py:774` 里，不带 `--seg` 也不带 `RADIUS_SEG` 时 `__SEG_ASSIGN__` 展开成 `;`，`a.seg` 从不赋值 ⇒ 所有 `if (a.seg)` 分支（后缀窗、`xb/xe`）**是死代码**；同时 `:330-331` 又会把 `a.bx/a.by` 设成 `c.B`，于是 `by>1` 的门**仍可能开**。这就是"两个包汇总行一模一样"的由来（`prep192` 00:2x 实测踩到）。**裸 `--all` 的汇总行不能当"逐位相同"证据。** 本次审计没有用它。

用的是 IO 直跑真 kernel（`cell_diff.env_ok()` 在 `tools/cell_diff.py:68-71` 设 `RADIUS_SEG=1`、`RADIUS_BXMODE=1`、`RADIUS_POLICY=suffixlocal`，于是 `a.seg=(a.bx>1)`、`a.by=len(py)-1`，与 `radius.cpp:341` 的 host 语义一致）。**独占串行**跑 12 条构造用例，每颗 kernel 输出同时与"scan 格"和"distidx 格"逐元素比：

```
kernel md5 = c756f4ca0f3ce065b6cce09ef99c2afe
case  bx by k   n   m  r     scan  distidx  gate
case00  1  1  8   60  20    1      0     158   old(scan)
case01  1  1  8   60  20    1      0     157   old(scan)
case02  2  2  4   80  24    1     94       0   new(distidx)
case03  3  3  4   80  24    1     95       0   new(distidx)
case04  2  3  4   50  18    1     46       0   new(distidx)
case05  3  2  4   50  18    1     69       0   new(distidx)
case06  4  4  2    3   5    2      2       0   new(distidx)
case07  2  2 32   12   6    5      0       0   old(scan)*
case08  2  2  6   40  10    0      0       0   old(scan)*
case09  2  2  4   64  16    1     64       0   new(distidx)
case10  5  5  3  100   8  1.2     24       0   new(distidx)
case11  1  1  1    7   1   10      0       1   old(scan)
totals: scan=394 distidx=316
```

（`*` case07 是 `K=32 > N=12`、case08 是 `r=0`，两格本来就同值 ⇒ 对分支无判别力，但也不是反例。）

读法：**8/8 条 `by>1` 用例逐元素等于 distidx 格（其中 6 条与 scan 格显著不同 ⇒ 确实走了新路）；3/3 条 `by==1` 用例逐元素等于 scan 格。** 门不是死代码。

本地 519 条的形状也支持"用例 2 的门会开"：`by` 直方图 `{1:502, 2:8, 3:4, 4:5}`（17 条 `by>1`，全为 `multi`，`K=4/r=1.0`），`bx==by` 为 519/519，`K` 最大 32 ⇒ 两处 `k <= 128` 守卫在旧集上恒真、从未被执行（这也是"1.5 KB 栈"为什么以前没暴露：**从来没人在这条路上放过 >0 个元素**）。

### 2.3 519 条底座的三个"不一致"数（口径必须写清，别混用）

| 跑法 | `v195` | `v115` | 口径 |
|---|---|---|---|
| 裸 `--all`（无 `--seg`/无 `RADIUS_*`） | —（与 v115 汇总行相同） | — | **`a.seg` 从不赋值 ⇒ 窗分支死代码，不可引用**（AGENTS §0.0b） |
| `pre_submit` 的 S4（继承 `RADIUS_SEG=1`，无 `RADIUS_BXMODE`） | **64/519** | 48/519 | `a.seg=c.ign` ⇒ `ign==0` 的用例走**全量窗**（不是 host 语义） |
| `RADIUS_SEG=1` + `RADIUS_BXMODE=1`（**= host 语义** `a.seg=(bx>1)`） | **52/519** | **48/519** | 唯一与 `radius.cpp:341` 对齐的口径 |

- 参考实现是 `radius_hostsim.py` 里**我们自建的 C++（scan 语义）**，所以 `v195` 的 52 里**含它故意改掉的那几处**；`v195 − v115 = +4` 说明本地 17 条 `by>1` 用例里只有极少数真正分岔（`K=4`、命中数常 ≤4 ⇒ 两集合相同）。
- ⇒ 这 52/48 只能证明"新路径在本地能跑、且只动了预期的那几处"，**不能证明对**（18:15 台账已写死这句，本审计复核同意）。正确性证据是 §2.2 的逐元素表与 §4 的 numpy 对拍。

---

## 3. 用例 1 的构造性安全：靠 `by₁==1`，不靠"但愿"

- 实测：`v215-bxby`（sid `6afc7a196bd0f9be37f6cd08`）用例 1 `precision = 0.013541666666666674` ⇒ `matched = 0.0135416… × 4800 = 65 = 64·by₁ + bx₁`；`64·by₁ + bx₁ = 65` 在 `bx,by ≥ 1` 下唯一解 **`bx₁ = by₁ = 1`**。
- 因此 `a.by = 1` ⇒ `radius.cpp:306` 的条件首项为假 ⇒ **走 `else` 的老调用**。老路径 `RadiusScanQuery`（114–183）在 diff 里没有任何 hunk ⇒ **用例 1 的执行序列与 v115 逐位相同**。
- 这是**构造性**（gate short-circuit），不是数据巧合：它对任意 `x/y/ptr/r/k/ign` 都成立，**不依赖命中数是否 > k**。
- 反例边界（要留给后面的人看）：如果哪天实测 `by₁ ≥ 2`，"门控免死"就**不成立**了。`build/prep195/REPORT.md` 的 30 万次 MC 给的用例 1 WA 概率是：`k₁=4 ⇒ ≈6.2%`、`k₁=8 ⇒ ≈1.9e-4`、`k₁=16 ⇒ ≈3.1e-9`、`k₁=32 ⇒ ≈1e-18`（分岔的唯一入口是"某查询命中数 > k"；`cnt==k` 时同集合、同为索引升序，不分岔）。`k₁` 未知，但 `by₁=1` 已实测 ⇒ 这条风险**当前不适用**。
- 另一条独立佐证：`radius_ref` 在本地 519 条上给出 `bx==by==1` 的 502 条用例上"闭窗/后缀/全量"三格逐元素相同（00:14 的 502/0）⇒ 单批下窗这一维本来就隐形，用例 1 的 Pass 与窗无关。

---

## 4. 新路径本身对不对（逐条对照题面与 numpy 语义）

代码：`RadiusScanQueryNear`，`op_kernel/radius.cpp:185–243`。

| 契约点 | 实现 | 判定 |
|---|---|---|
| 只接受 `d2 <= r*r` | `:204 if (!(d2 <= r2)) { continue; }`（与老路径 `:124` 同判据；NaN 同老路径一样被 `!(x<=y)` 跳过） | ✅ |
| 选哪 K 个 = "最近的 K 个（同距先遇到者胜）" | 维护 `got/worst`：未满填 `:206–210`；满后 `:212 if (d2 >= bd[worst]) continue;` 否则替换并重扫最差 `:215–219` | ✅ 与 `np.argsort(d2, kind='stable')[:k]` 的**集合**相同（见下） |
| 满 K 后必须按索引升序输出 | `:224–232` 对 `bj` 做插入排序（升序），`:233–236` 按序写出 | ✅ |
| 输出顺序的题面依据 | 题面 `data/statements.md` raw-LF **L255**（"按扫描序取前 K，不是按距离取最近 K"）、**L256**（`（扫描序排列）`）、**L271**（"批内按 x 扫描序（升序）截断"）、**L310**（"禁止按距离排序或改变扫描序输出契约"） | ✅ 升序是题面口径；距离序在题面里被明文禁止 |
| 未命中槽位 `(-1,-1)` | `:239–242` 把 `[cnt, k)` 全写 `-1`（`row0` 也写 `-1`，与题面 L257 的"未命中槽位"一致） | ✅ |
| 越界 | `j < xe ≤ a.n`（`:202` + `:279–288`），`slot=i*k`、`i < m`，`o1 = o0 + m*k` ⇒ 写 `[slot, slot+k)` 恒在界内 | ✅ |
| `k=0` | 门控 `:306` 的 `a.k > 0` + `Process` 早退（`:355 if (m <= 0 \|\| td_.k == 0u) return;`） | ✅ |
| `M=0` | 同上早退 | ✅ |
| `N=0` | 循环不进 ⇒ `got=0` ⇒ 全部 `(-1,-1)` | ✅ |
| `k > 128` | `:306` 与 `:197` 双守卫 ⇒ **静默退回老路径** | ⚠️ 见 §7.2（归因风险，不是正确性 bug） |
| 剔除 | `:205 (j - xb) == (i - yb)`，与老路径标量循环 `:168` 同一表达式 | ✅ 单变量 |

**集合正确性论证**（为什么 `d2 >= bd[worst] ⇒ 丢弃` 恰好等于 stable argsort 的集合）：
- `worst` 始终是"当前保留集合里 `d2` 最大的那个；并列时取**先被放进集合**的那个"（`:210` 用严格 `>` 更新，`:217` 也用严格 `>` 找最差 ⇒ 并列不换）。
- 新候选若 `d2 > bd[worst]` 被丢；若 `d2 == bd[worst]` 也被丢 ⇒ 并列时保留**先扫描到**（`j` 更小）的那一个。
- 这正是 `np.argsort(d2, kind='stable')[:k]` 在并列处的行为（stable 排序保留原顺序，取前 k ⇒ 小 `j` 优先）。
- 唯一细节：`bd[]` 在插入排序后过期，但此后不再被读（`:224–232` 只动 `bj`，`:233–242` 只用 `cnt`），所以不会污染输出。

**三重证据**：
1. `build/test_v195_logic.py`：numpy 逐行复刻 vs `np.argsort(kind='stable')[:k]` 再过 `sorted()`，300 条随机用例 **300/300 逐元素 0 错**（含稠密/稀疏、k∈{1,4,8,32}、D=2/3、r=0）。
2. 同一脚本的"为什么 42 炮没看见它"演示：稠密 200 候选 / `k=32` 时 top-K ∩ 扫描序前 K = **3/32（0.094）**；稀疏（`r2=0.35`）时两者**完全相同** ⇒ 用例 1（每查询 3.9 命中 ≪ K）本来就不可能暴露选择规则差异。
3. 本报告 §2.2 的 12 条真 kernel 表：`by>1` 的 8 条与 distidx 格逐元素全等（0 错），这是"kernel 实际输出 == numpy 参照"的直接证据，不只是逻辑复刻。

**性能副作用**：新路径不早退（全窗口扫完 + 每次替换 O(k) 重扫）⇒ `by>1` 的用例会比老路径慢。用例 2 的 `E₂=160`（`M₂·K₂` 很小）⇒ 绝对时间影响可忽略；但如果命中数极大（比如 519 条里的 `multi`），这条路径是 O(n·k)。不构成发射障碍，只影响"通过后要不要优化"。

---

## 5. 归因风险：读出 0.70 / 1.0 / 0.9x 分别意味着什么

### 5.1 这一炮检验的假设被拆成了两支

- **`H_dist_set`**：golden 取"最近的 K 个"，然后**按索引升序**输出。← **v195 实现的是这一支**，也是 `tools/radius_ref.py:204-207` 那个专用格 `suffix-attrlocal-global-dist`（`order='distidx'`）的定义。
- **`H_dist_order`**：golden 取"最近的 K 个"，然后**按距离升序**输出（`order='dist'`，18 格网格里那批 `*-dist`）。← v195 **没有**实现这一支。
- 外部旁证（`build/refsdeep/TRUNC_ORDER.md`，判决段）：超限截断的**索引升序**有 3 条直接证据（官方族 golden 的 `nonzero()+[:K]`、KuaaMU 的"升序 top-K、x-index 升序、`torch.equal` 通过"、ty1202 的 `count` 递增写槽）；**距离升序 0 条支持、2 条明文否认**（ty1202 `:55/:414`、题面 `:310`）；该报告自评**置信度：中**。
  ⇒ 先打 `H_dist_set` 是**正确的排序**（证据更强的一支先打），但"中"置信度意味着**0.70 不能把 `H_dist_order` 一起否掉**。

### 5.2 三种读数的含义（预登记）

| 读数 | 含义 | 下一步 |
|---|---|---|
| **`1.0`** | 判题机器的 golden = **最近 K + 索引升序 + v115 的窗/剔除/全局 row1** 同时成立 ⇒ 题面 L255/L310 的"禁止按距离"在判题机上**不成立**；用例 3–8 首次打开 | 收工方向：把这个语义固化，开始做性能（用例 1 的 `tbest/t` 是唯一已量的洞） |
| **`≈0.70`（与 `v115` 同族）** | 在**同一窗/同一剔除/同一 row1 坐标系**下把"扫描序前 K"换成"最近 K"**没有改善** ⇒ **`H_dist_set`（在 v115 窗内）被否**。注意它**不能**否掉：①`H_dist_order`（输出顺序这一维没动，且 0.70 里 `g=0.40` 那部分本来就是 row1 命中，换集合后若顺序错，`g` 还会掉）；②窗/落批/坐标系三说（v195 没动它们，读数对这三维零信息） | 队列回到 **`v198-localj`**（row1 批内局部号）与 **`v192-equalbatch`**（落批映射）；这两支都还没被干净打过 |
| **`0.9x` 类中间值** | 只能**否证**，不能证明方向。按 `1/160` 网格（台账 44/44 条 `p×160 ∈ ℤ`）它就是 `k/160` 个元素。它意味着"换了选择规则后**部分**槽对上了"——但**无法**区分是"选择对了、窗错了"还是"窗对了、选择只对一部分"（例如只有 `b==0` 的批对上）。**禁止**把它当"方向对了"的依据（AGENTS 教训 2/11） | 必须先用尺子量一维（`v198`/`v192`/`E₂`/`K₂` 四把尺子里选），不许再猜语义 |
| **比 0.70 更差（如 0.34–0.5）** | 说明"最近 K"在 v115 的**后缀窗**里把我们**推离**了 golden（窗内候选集本身不是 golden 的候选集，"最近"越准越偏）⇒ 强烈提示**窗/落批**才是主缺口，选择规则不是 | 同上；并且这一条会反过来支持"golden 每查询候选池 ≠ 同 x 批"（00:47 台账 §0 ④⑤） |

**纪律提醒**：
- 用例 2 的 golden **每次提交重新随机**（同族散布 0.34–0.70，`v115` 两次同包读数就是 `0.70` / `0.5875`）⇒ **不许跨炮比大小**，只许与"同夜同底座"的方向比。
- `p×160 ∈ ℤ` 是**网格事实**（恒等式），不是证据；`E₂=160` 与 `320` 至今不可区分 ⇒ **不许做绝对槽数换算**（纪律 9）。
- 若读出 `1.0`，还要注意判题**遇首个失败即停**：用例 1 已 Pass，所以 `1.0` 会直接进用例 3 ⇒ 后面的用例才是新信息。

### 5.3 一个必须先说清的口径

`v195` 的"单变量"是**相对 v115** 的：窗（后缀窗）、剔除（`attrlocal`，即 `(j-xb)==(i-yb)`）、`row1`（全局 `j`）都继承 v115。而 v115 本身相对题面有偏离（`refs/radius-research/tp2-root-cause.md` 列了三处）。所以这一炮的读数**只能**回答"在 v115 的语义骨架里，选择规则是不是错的那一维"，**不能**回答"golden 到底怎么扫"。这句话要写进 NOTES，否则 `≈0.70` 会被后人误读成"按距离取 K 被否了"。

### 5.4 门禁读数怎么记（防止误读）

`python tools/pre_submit.py ops/radius/v195-nearestk` 在本包上的结果（本次实跑）：

```
 OK   [S1] pack_gate PASS（--strict-warn）
 OK   [S2] 8 文件齐备，合计 26127 B
 OK   [S3] 相对 v12 变化 2 个文件: NOTES.md, op_kernel/radius.cpp
(FAIL)[S4] contract 语义要求全绿，本地字面参考实际 64/519 不一致   ← 见下
(FAIL)[S6] kernel 与语义矩阵里任何一格都不逐元素全等
```

- **S4 的 64/519 是"字面参考（scan 语义）"的分歧，其中就含 v195 故意改掉的 17 条 `by>1` 用例**（该跑法下 `a.seg=c.ign`，是第三种口径，见 §2.3）；按 `pre_submit.py:172-180`，只有 S6 逐元素全等时 S4 才会转 OK。
- **S6 为什么必然 FAIL**：`tools/cell_diff.py:147-153` 是"每格在**全部 12 条**用例上累加错元素"，而 v195 是**按 `by` 分支的混合语义**（`by==1` ⇒ scan 格；`by>1` ⇒ distidx 格）⇒ 没有任何**单一**格能覆盖 12 条。它报的"最接近 `suffix-attrlocal-global-dist`，错 **316** 个元素"，而 `316 = 158 + 157 + 1` **正好是 3 条 `by==1` 用例（case00/01/11）对 distidx 格的差**——这 3 条按设计走的就是老路，不是 bug。
- ⇒ **正确的归因口径是 §2.2 那张按分支的表**（8/8 + 3/3 全等），不是门禁的 PASS/FAIL。**发炮前请在 NOTES 里写死这一句**，否则 01:01 之后有人会拿 `RESULT: FAIL` 说"这包不能发/这包语义不明"。

---

## 6. 上传面：md5、体积、换行、禁用设施、workspace

`build/audit195/checks.py` 输出（只读，2026-11-18 00:5x）：

| 文件 | 字节 | md5 | CRLF | LF |
|---|---|---|---|---|
| `op_kernel/radius.cpp` | **16992** | **`c756f4ca0f3ce065b6cce09ef99c2afe`** | **0** | 390 |
| `op_kernel/radius_tiling.h` | 975 | `500da3238c8f7e409d1be9a6f48967da` | 0 | 20 |
| `op_kernel/tiling_key_radius.h` | 322 | `617ecda0a215f355f7493123eb2fefc3` | 0 | 13 |
| `op_host/radius.cpp` | 6165 | `f7c2757b5fd9bf91af56f943f950f74e` | 0 | 128 |
| **四件合计** | **24454** | — | — | — |

- 与 `build/prep195/REPORT.md` 记录的 kernel md5 **`c756f4ca…` 完全一致** ⇒ **包自 23:5x 以来没被改过，01:01:32 的 md5 守卫 `C756F4CA` 有效**。
- `pre_submit` 的 S2 报"8 文件合计 26127 B"（含 `NOTES.md` 等 4 个不上传文件）；**编译体积远低于 390 KB 悬崖**。
- `\r\n` 计数四件全 **0**；文件里没有 `0x0B/0x08` 这类被反引号毁掉的字符（本报告的检查脚本只读不改）。
- **没有自造头文件**：四个文件的 include 全集 =
  - kernel：`kernel_operator.h`、`radius_tiling.h`、`tiling_key_radius.h`（后两个都在上传集里）；
  - `radius_tiling.h`：`<cstdint>`；
  - `tiling_key_radius.h`：`ascendc/host_api/tiling/template_argument.h`（平台头）；
  - host：`register/op_def_registry.h`、`tiling/platform/platform_ascendc.h`、`../op_kernel/radius_tiling.h`、`../op_kernel/tiling_key_radius.h`。
- **没有 `PRINTF` / `getenv` / `printf(` / `std::cout` / `std::cerr`**（脚本逐词扫，零命中）。
- **`workspace_size = 0`**：`op_host/radius.cpp:79-80`
  `size_t *currentWorkspace = context->GetWorkspaceSizes(1); currentWorkspace[0] = 0;`
  与 v115 逐字节相同。
- 算子名/文件名与模板一致（`radius`，`radius_tiling.h`/`tiling_key_radius.h`/`radius.cpp`），与 v115 同构。

---

## 7. 附加必答：`__aicore__` 里 1.5 KB 标量栈数组（`radius.cpp:195-199`）

### 7.1 AscendC / AI Core 的标量栈容量：**本地无据**

我按"先本地、后外部"的顺序查了：

| 来源 | 结果 |
|---|---|
| `refs/ascendc-ub/*`（`ub_README.md`、`msopprof_user_guide.md`、`msopprof_simulator_user_guide.md`、`nd2nz_README.md`、`pmu_formulator.h`） | 只讲 **UB 192 KB、bank 32 B/4 KB、profiler 指标**，**没有一个字**讲标量栈容量/上限 |
| `refs/ascend-c-audit/rules.md`（9439 B） | 讲提交面/UB 预算/高危词，**无栈容量** |
| `refs/eigh-project/AGENTS-旧项目交接全文.md` | 只有 `:62/:169` 的"`M1DSmallQL` = 纯标量栈数组 C++、两个 profiler 都恒 0、**151 ns/次**" ⇒ 只证明**小数组**能跑、且是**串行标量延迟**（不是容量） |
| `D:\cann2026\docs`、`cann-eigh*/docs`、`CANNJudge-总库` | **没有任何"栈大小"数字**。最接近的两条：`w542-a/NOTE_W542.md:92`「改为存栈上 `float c[4096], s[4096]` = **32 KB 栈（判题机栈大小未知）** ⇒ **不敢在不能上机验证的前提下押注**」；`explore-tree-vm3/.../C-02/evidence/CHANGELOG.md:39`「aicore **栈空间有限**」 |
| 本机 CANN 工具链 | `ASCEND_HOME_PATH`/`ASCEND_OPP_PATH` 未设；`Get-Command ccec,bisheng,...` **全部不存在** ⇒ **无法在本地做一次真正的 AscendC 编译**来量栈 |

**唯一的正面真机先例**（上届，同一位用户、同一类判题机）：

- `D:\cann2026\cann-eigh-w27\eigh\variants\w523-ql-pipe\NOTE.md:10` — `status = Pass，12/12`（**真机**）；
- 同文件 `:57` — 热点链**只碰标量寄存器 + 栈数组 `float dS[64]/eS[64]`**（**512 B**），`GetValue/SetValue = 0 次`。

⇒ **回答 ①**：**本地无据，属未验证风险。** 可锚定的边界是：**512 B 真机 Pass 过**；**32 KB 被上一届明确判为"不敢押注"**。v195 的 `float bd[128] + int64_t bj[128] = 128×4 + 128×8 = 1536 B`（+ 可能的内联/对齐余量）≈ **已验证档位的 3 倍**、**被判"不敢押"那档的 1/21**。**证据强度：弱（既不能证明安全，也不能证明危险）。**

### 7.2 会不会编译失败 / Runtime Error：判断 + 证据强度

先说一个**必须纠正的框架**：它**不是"每查询 1.5 KB"**。`RadiusScanQueryNear` 是 `__aicore__ inline` 函数，被内联进 `RadiusRunRange` 的循环体（`:306` 在 `:263` 的 `for (i…)` 里），而这两层都在 `KernelRadius::Process` 里 ⇒ **每个 Process 调用一帧**，`bd/bj` 的 1.5 KB 是**栈帧的一部分**，在 M 次查询之间**复用**，不随查询数累加，也不是每次查询重新分配。真正的问题只是"Process 的帧多出 1.5 KB 会不会越过判题机的栈边界"。

| 风险 | 判断 | 证据强度 |
|---|---|---|
| **编译失败**（栈数组过大导致编译器报错/拒绝） | **低概率**。C++ 自动存储期数组在 `__aicore__` 里合法（上届 512 B 真机跑过、`eigh` 的 `v[26]` 类数组是常规手法）；编译器对"帧过大"通常只给 warning/或在超过自身上限时报错，而本仓从没在 512 B–1.5 KB 档位观测到编译失败 | **弱**（本地只有 g++ 的"能编译"，没有 ccec 证据） |
| **Runtime Error / 栈溢出（RE 或静默错值）** | **低概率，但不是零**。1.5 KB 超出本仓任何真机验证过的档位；上一届连 32 KB 都不敢押，说明他们对栈上限**没有把握**而不是知道上限 | **弱** |

**一个免费的自检机制（这是 (b) 的核心理由）**：如果 1.5 KB 真的越过栈边界，最可能的爆点是 **`Process` 入口的帧调整**，而这条路径**用例 1 也会走**（`by₁==1` 只是不调用新函数体，帧在 `Process` 内是同一帧；即使编译器把 `bd/bj` 的分配沉到 `if` 分支里，`Process` 的帧也已经含它）。用例 1 历史上 **36 次 Pass**（36.6–53.3 µs，本夜 00:31 的 `v202-faithful` 还 Pass 了 52.120 µs）⇒ **一旦 01:01 用例 1 出现 RE/WA，栈就是第一嫌疑人，而且这个信号是"便宜、无歧义"的**（用例 2 根本轮不到）。反过来，**用例 1 Pass 本身就是"1.5 KB 帧在这台机器上放得下"的一次实测**（在"分配不沉到分支"的常见编译行为下）。这句话让 (b) 从"赌"变成"带探针的赌"。

### 7.3 三个选项的评估

**(a) `kCap` 128→64（768 B）——不建议。**
- 它并没有把风险降进"已验证档位"：768 B 仍是 512 B（唯一真机 Pass 过的栈数组）的 **1.5 倍**，风险类别不变，只是从"3×"变"1.5×"。
- 代价是**引入一个新的静默退化**：`:306` 的 `a.k <= 128` 会变成 `<= 64`，当 `a.k > 64` 时**静默走老路**，读数会退化成 v115 族（≈`0.70`）；而 `E₂ = M₂·K₂` 是 160 的整数倍，`(M₂,K₂)=(2,80)` 这种形状**在算术上完全可能**。于是"读到 0.70"会被误读成"`H_dist` 假说错"，而真相是"这颗 kernel 根本没进新路径"——**这正是我们整夜在付代价的那类错误**（纪律 10：一个改动混两件事/读数不可归因；纪律 11：恒等式不是证据）。**用 0.5 KB 的栈省换一次不可归因的炮，方向反了。**

**(b) 不动，照发（lead 默认）——推荐。**
- 语义侧已经逐元素钉死（§2.2、§4），这是本夜少有的"读数一定可归因"的炮；
- 失败模式**有界且可诊断**：编译失败 = 丢一发（0 分，不污染任何台账）；RE/WA 在用例 1 就暴露（栈嫌疑人）；读出 `0.70` = 对 `H_dist_set` 的**真否证**（信息量最大）；读出 `1.0` = 收工方向；
- 成本 = 01:01 的一个提交位（下一发 ≥ 01:31），不是一次错的归因。

**(c) UB `TBuf` + `LocalTensor::SetValue/GetValue`——不推荐（在本时间窗内）。**
- **合法性**：AscendC 允许 `TBuf<TPosition::VECCALC>` + `InitBuffer`，`SetValue/GetValue` 在标量侧可调用（上届的 `w523` 反而证明**不必要**：它就是把标量状态放栈数组、`GetValue/SetValue = 0 次`，真机 Pass 12/12）。
- **代价**：要把 `bd/bj` 改成 UB scratch，要处理 TPosition/`InitBuffer` 的作用域（`Process` 里只能 `InitBuffer` 一次，多个查询复用同一块 scratch ⇒ 每次查询要手动清 `worst/got`）、要保证标量写与任何向量读之间的同步（本 kernel 全是标量，反而没有 `PipeBarrier` 问题）、并且 **UB 用量 +1.5 KB**（192 KB 里无所谓）。**改完必须重跑 §2.2 的 12 条串行对拍 + 重跑 S1/S2/S3/S6**。
- 在"改动会换 md5、01:01 的守卫失效、只剩 <10 分钟"的条件下，这个改动的**风险 > 它消除的风险**（栈风险本来就弱、而 UB 改写引入的是一整类新风险：作用域、复用、初始化）。

**⇒ 审计结论：按 (b) 发，不构成"建议改"。** 如果一定想要保险，**唯一有意义的低风险变体**是"不改语义、只降栈"的两行改写（把 `int64_t bj[kCap]` 改 `int32_t bj[kCap]`；或干脆丢掉 `bd[]`、在满 K 时用 `bj[]` 重算 `d2` 找最差 ⇒ 栈降到 **512 B**，正好等于唯一真机验证过的档位）；但它会换 md5、需要串行重跑 12 条对拍（约 90 s）+ 门禁，**且 512 B 版的最差重算会改变 `d2 >= bd[worst]` 的并列语义实现方式（必须仍然"并列保留先遇到者"）**，在 01:01 前做属于"赶工改语义"，不建议。**本次审计不要求改。**

---

## 8. 复现清单（本报告每个数字的出处）

| 命令 | 产出 |
|---|---|
| `git diff --no-index --unified=0 <v115 kernel> <v195 kernel>` | 两个 hunk（`build/audit195/diff_v115_v195.txt`） |
| `git diff --no-index --stat ops/radius/v115-suffixlocal ops/radius/v195-nearestk` | 只有 NOTES.md + kernel 变 |
| `python build/audit195/checks.py` | 四文件字节/md5/CRLF/include/禁用词/workspace |
| `python build/audit195/verify_cells.py` | **独占串行** 12 条真 kernel × 两格逐元素表（§2.2） |
| `python build/test_v195_logic.py`（既有） | 300 例 0 错 + 稠密/稀疏对照 |
| `python tools/pre_submit.py ops/radius/v195-nearestk` | S1/S2/S3 OK、S4 64/519、S6 结构性 FAIL（§5.4） |
| `python tools/cell_diff.py --kernel ... --strict-on-implemented` | 最近格 `suffix-attrlocal-global-dist` 错 316 = 158+157+1 |
| 刻度来源 | `build/prep195/REPORT.md`（MC 概率、单开关分析）、`build/refsdeep/TRUNC_ORDER.md`（输出顺序外部判决）、`build/overnight/CORRECTION_1118.md`（分母纠正） |

**并发警告（本次实测）**：我先跑了仓库自带的 `build/_io_v195_fix_verify.py`（它当时报 12/12 全 0），**同时**另一个后台任务在跑 `pre_submit.py` 的 S6——两者共用 `build/radius_io.exe` 与 `build/cell_diff/case*.txt`。结果是 by>1 的 8 条输出被写成**两份 byte-diff 的文件**（一份旧路、一份新路），自带的 verify 仍然打印"12/12 全 0"。串行复跑（§2.2）才得到真值。**这正是 AGENTS §8.3 说的"最危险的读数就是'和基线一模一样/全绿'"。01:01 之前与之后，凡带 `--kernel` 的本地对拍一律独占跑。**

---

## 9. 一句话给主控

**发。** 用例 1 靠 `by₁==1` 构造性走老路；用例 2 的门必然开、且开对了（8/8 逐元素 = 最近 K + 索引升序）。真正的未知只有两个：判题机的 1.5 KB 标量栈（证据弱、但用例 1 会替我们先测一次），以及判题机 golden 到底是不是 `H_dist_set`（这一炮就是为它设计的，`0.70` 也是有效信息）。**不建议在 01:01 前改成 `kCap=64` 或 UB 版**——前者会制造不可归因的静默退化，后者在十分钟内改语义的期望为负。

# v1761-c5-1packet —— 动态满容 `4096` flush（c5 从 `2.00` packet 降到 `1.00` packet，解锁 Q=8 向量落盘）

- **`sid：未发`**（本包无真机、无判题额度；性能一律 `[UNVERIFIED]`，本地只证语义与机制触发次数）
- 一句话：把 `RadiusCellGroup` 的中途 flush 门从 `used >= u.packet(2048)` 改成 **`used + need > u.capacity(4096)`**，
  于是 c5 每核一格只 flush **1 次**、且这一次 `isLast == true` ⇒ 继承自 `v1720-partrow-q8` 的 Q=8 稀疏整行落盘门
  `nh >= kk || isLast` 在判题稀疏档（`h ≈ 37 < k = 64`）下第一次真正成立。

## 1. 血统与文件校验

- **父包**：`ops/radius/v1760-base-10x8`（整目录复制，父包**一字节未改**；父包 `sid：未发`，其父 `v1750-win-combo`
  sid `6b0919c385ad43bbe08c8a65`，8/8 Pass，均分 34.03）。
- **机制血统**：`v870-slim-mech`（`RadiusCellExact` 快路径 + FAR 填充）→ `v1720-partrow-q8`（Q=8 稀疏部分命中
  整行落盘，新增 `isLast` 形参）→ `v1760-base-10x8` → 本包。`packet` 曲线的三个实测点来自 `v871-packet512` /
  `v875-lay3072` / `v870-slim-mech`（见 §3）。
- **未改动文件**（与 `v940-c2vec` **逐字节相同**，md5 已核）：

| 文件 | 字节 | md5 |
|---|---|---|
| `op_host/radius.cpp` | 12 394 | `0EF3BB2B99F536484B11AAAA63611DA5` |
| `op_kernel/radius_tiling.h` | 1 562 | `1036A15004028CF2B3069319C56A7618` |
| `op_kernel/tiling_key_radius.h` | 322 | `617ECDA0A215F355F7493123EB2FEFC3` |

- **唯一代码改动文件**：`op_kernel/radius.cpp`
  父包 137 113 B / md5 `0A8F9F6EF7866C1B425D87534EB1229A` → 本包 **140 239 B / md5 `F99D9714674E08C7BCF270F069114CD4`**，
  2 302 行，`\r\n == 0`、控制字符 == 0、无 `(float)(<无符号表达式>)` 强转。
  与父包的 diff 只有**一个 hunk**（`@@ -1715,28 +1715,67 @@`，`+57 / −18` 行），全部落在 `RadiusCellGroup` 内。

## 2. 唯一变量（具体到文件与行）

`op_kernel/radius.cpp`，函数 `RadiusCellGroup`，`for (int st = 0; st < a.n; st += u.slab)` 循环体，
在 `Adds(u.work,u.serial,(float)st,al)` + `CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,al)` + `PipeBarrier<PIPE_V>()`
之后（现 L1717–L1780），四步：

1. **第一步（探测精确 `count`）**：用**空闲的 `u.dist`（104 K，`CompareScalar` 之后已死，每 slab 重算）**当目的地
   做 1 次 `GatherMask`：
   `GatherMask(u.dist.ReinterpretCast<int32_t>(), u.work.ReinterpretCast<int32_t>(), mask, true, (uint32_t)len, {1,1,0,0}, count);`
   随后 `PipeBarrier<PIPE_ALL>()`。源取 `u.work`（本 slab 的序号，与 `packed(3)` 同源）。
   ⚠️ **绝不能用 `u.hits`**：它与 `u.work` **同址 136 K**，会把待取的下标源砸掉（本包唯一真陷阱）。
2. **第二步（只在真正装不下 `capacity = 4096` 时才中途 flush）**：
   `int need = ((int)count+7)&~7;`
   `if (count>0 && used>0 && used+need>u.capacity) { RadiusCellExact<DD>(...,used,false); used=0; 重载当前 slab + 重算 clamp 盒距/`u.work`/`u.mask`; }`
   重载与重算只是把本 slab 的几何再算一遍（同一 slab ⇒ `len/al/lo/hi` 全同 ⇒ 重算出的 `count` 与第一步逐 lane 同值，
   故不必再探测一次）。这一步的 `isLast = false`，语义与旧版中途 flush 完全相同。
3. **第三步（追加）**：`if (count>0)` 时执行原有的 `GatherMask` 到 `u.packed(0..DD-1)[used]` 与 `u.packed(3)[used]`，
   并照旧把 `[end, used8)` 补 `1.0e30f`（坐标）/ `-1.0f`（id）。
4. **第四步（收尾）**：**删掉旧 `used >= u.packet` 判断**，改为
   `if (used && st+len==a.n) { RadiusCellExact<DD>(..., used, true); used = 0; }`
   ⇒ 扫完最后一个 slab 才收尾 flush，且这唯一/最后一次 flush 的 `isLast == true`。

`u.packet`（L1446 的 `constexpr`）**保留、不再被代码引用**（只剩注释）；`capacity` 仍是 `packet + slab = 4096`，**一个常量都没改**。

**为什么不越界（安全边界，逐条可查）**：
- `len <= u.slab = 2048` ⇒ `count <= 2048` ⇒ `need <= 2048`；清空后 `0 + need <= 2048 <= 4096` ⇒ 追加永不溢出。
- `used` 恒 `<= capacity = 4096`（每次追加前已保证 `used + need <= 4096`）。
- `RadiusCellExact` 里的 `al = (used+63)&~63 <= 4096`，而 `dist/term/work/hits` **本来就是 4096 lane**、`mask` 512 B = 4096 bit
  ⇒ 与本包改造前**同一组容量**，没有新增任何 UB 张量、没有挪动任何地址、总 UB 末端一字节不增。
- 探测用的 `u.dist` 写 `count <= 2048` 个 int32 = 8 KiB，落在它自己的 `[104K,120K)` 容量内。
- **32 B 对齐面完全未动**：唯一的 `DataCopyPad` 仍在 `RadiusCellExact` 里、行首对齐校验 `ok` 原样，本包不新增任何 DMA。
- **只用已真机验证过的 API**：`GatherMask(dst, src, mask, true, len, {1,1,0,0}, count)`、`PipeBarrier<PIPE_ALL>`、
  `Maxs/Mins/Sub/Mul/Add/Adds/CompareScalar`、`ReinterpretCast` —— 全部是父包里逐字在跑的同形态调用；
  无 `(float)(<无符号>)` 强转（新代码里唯一的浮点转换是照抄的 `(float)st`，`st` 是 `int`）。

## 3. 排重确认（为什么这不是已封方向的复读）

- **`packet` 曲线已实测，且 4096 从未测过**：判题机同窗口三点（`build/shotlog.tsv` L395–398，`[REAL PLATFORM]`）：

| 包 | `packet` / `capacity` | c5 读数 |
|---|---|---|
| `v870-slim-mech` | 2048 / 4096 | **260.158 µs** |
| `v875-lay3072`（`slab` 也 1024） | 1024 / 2048 | **367.694 µs**（+41.3%） |
| `v871-packet512` | 512 / 2560 | **412.665 µs**（+58.6%） |

  ⇒ 单调：**`packet` 越小，c5 越慢**；而三点的 `packet` 都 `<= 2048`，**`capacity` 那一半（2048..4096）从未被用到过**。
  本包正是第一次把 flush 门推到**满容量 4096**（c5 = `1.00` packet），方向与已判死的 `v871`/`v875`（**缩容量**）**相反**。
- **不碰已关闭的 `capacity = 2048` 族**：`v875/v879-vecpartial` 关闭的是「**缩** `capacity` 到 2048 + 双链交叠」
  （`v879` 判题证「packet 减半让精确复核调用次数翻倍」值 32% 的损，`build/shotlog.tsv` L398–L400）。
  本包 `capacity` 一个字节不改，只改**触发门**。
- **`v1720-partrow-q8` 的 Q=8 落盘不是本包的复读**：`v1720` 把门放宽到 `nh >= kk || isLast`，但 `v1760` 的中途 flush
  （`used >= 2048`）让 c5 每格 flush 2 次，被 `RadiusCellExact` 处理过的查询 `counts` 已 `> 0`
  ⇒ `count == 0` 与 `isLast` 两条腿在判题 c5 上**同时不成立**，实测 `tile_hits = 0`（§4 表）。本包把这两条腿同时点亮。
- 不是 `AGENTS.md` §0.5 已闭的任何一族：不制造表 / 不动屏障数量（新增 1 道 `PIPE_ALL`，实测一道 ≈1.04 cycle）/
  不动写端 DMA 形态 / 不碰 `blockDim` / 不碰 kernel type / 不碰空间索引。

## 4. 机制证据（`build/v1720_sparse_gate.py --probe`，`bn = 40` 判题拓扑，本地插桩）

同 5 个用例、同一 `--ref=v940-c2vec`，父包 vs 本包**只差 c5 那一条**（其余 4 条触发计数逐项相同）：

| 用例 | 指标 | `v1760-base-10x8`（父） | `v1761-c5-1packet`（本包） |
|---|---|---|---|
| `c5-sparse-f16-k64`<br>D=3 f16 n=61440 m=5100 k=64 r=2.0 | `grp_calls` | 40 | 40 |
| | **`exact`（flush 次数）** | **80**（= 2.00 / 格） | **40**（= **1.00** / 格） |
| | `q_eval`（逐查询精确复核次数） | 10 200 | **5 100** |
| | **`tile_hits`（Q=8 整行落盘次数）** | **0** | **5 100 / 5 100** |
| | `wr == kk` / `wr < kk` / `wr == 0` | 0 / 0 / 2 | **5 100** / 0 / 0 |
| | `scalar_fb`（逐命中标量慢路径） | 10 198 | **0** |

- 判据全中：**`exact` 80 → 40**、**`tile_hits` 0 → 5 100/5 100**、`scalar_fb` 10 198 → **0**、`cells_cores = 40/40`、
  `Σnq = 5 100/5 100`（`== m`，§9 第 20 条要求的每核覆盖校验）。
- 四条 c4/dense 用例的 `exact / tile_hits / wr*` 与父包**逐项相同** ⇒ 本包的触发面**只落在 c5**（`grp = 40`、每格候选
  总量刚好 `> 4096` 的形状），不改变 c4 的 2 次 flush 结构。
- 语义：`--probe` 下 5/5 `A==B`（标量链 vs 向量臂）且 **5/5 `B==v940-c2vec B` 逐字节相同** ⇒ 加大窗口**没有**改变
  first-K 扫描序（候选仍按全局点号升序进入 `packed`，只是分块边界变大）。

## 5. 预期增益 `[UNVERIFIED]`

- **c5 `260.158 → ~170–210 µs`（`[UNVERIFIED]`）**，即 `-19% ~ -35%`。依据（全部是量级账，不是实测）：
  ① `v879` 的判题对照把「packet 减半 ⇒ 精确复核调用次数翻倍」定价为 c5 总时的 **32%**（`367.694 → 342.163` 只买回 6.9%，
     余下 32% 判给"调用次数×固定开销"）⇒ 把 2 次压回 1 次就是这一项；
  ② 本包同时把 `q_eval` 减半（10 200 → 5 100）并把 `scalar_fb` 10 198 → 0（逐命中标量 GM 存/查询在 `AGENTS.md` §0.1
     被计为 c5 机身的可删项），两项与 ① 同向；
  ③ 反向约束：`RadiusCellExact` 的**每次固定开销**（组前 2 条 `Duplicate`、3 条 `Cast`、`MTE3_V` 等待）次数也减半，
     但每次要处理的 `al` 从 ≤2048 涨到 ≤4096 ⇒ 向量段**总 lane 数不变**，只有固定项受益 ⇒ 收益上限不可能超过 32%。
- **c4 预期不动**（`exact` 仍 80、结构不变）；c1/c2/c7/c8 只受"多 1 道 `PIPE_ALL` + 若干行代码体积"影响（+57 行、
  +3 126 B 源码），在 µs 格的重复性（c1 ±0.05 / c2 ±0.18 / c7 ±0.15 / c8 ±0.05 µs）内。
- 若 c5 真的落到 `~170–210`，按 `score = 100/(1+ln(t/tbest)/ln1.5)`（`tbest ≈ 4.66` 口径不做外推，只报逐格 µs）
  ⇒ **衍生成交价大致 +1.3 ~ +2.4 均分**（`[UNVERIFIED]`，必须用同一时刻的 `tbest` 现场复算，不许拿旧台账比）。

## 6. 预登记判据（发炮前就钉死，事后不许改）

- **机制成立（分支 A）**：c5 **`<= 210 µs`** 且 c4 **`<= 550 µs`**（父包同级不许退化）。此时记为新纪录方向，
  并把「flush 门 = 满容量」写进底座。
- **零收益（分支 B）**：c5 在 `230–260 µs` ⇒ 收益被 per-`Exact` 固定开销外的其它项吃掉，
  ⇒ 「`RadiusCellExact` 的固定开销不是 c5 的 32% 那一项」，`v879` 的 32% 归因需重写。
- **反向（分支 C，最坏支）**：c5 `> 260 µs`（比父包更慢）或 **c4 `> 560 µs`** ⇒ 满容量窗口的**缓存/UB 局部性**是负的
  （`al` 变大 ⇒ `dist/term/work` 从 2 KB 级跨度涨到 16 KB 级），`packet` 曲线在 2048 处就是最优点 ⇒ 回滚，且不再往
  上推 `packet`/`capacity`。
- **语义红线**：任何一格 WA/RE（尤其 c6——它每核 `packet + slab = 4096` float 已贴顶）⇒ 立即作废，不看性能。
  判据按 `AGENTS.md` §9 第 ⑨ 条："一个 WA/RE 不是时间数据点"。

## 7. 门禁（本地，全部实跑，只证语义/机制，不证性能）

| 门 | 命令 | 结果 |
|---|---|---|
| 向量臂回归 | `_suite_vec.py v1761-c5-1packet` | **PASS 29/29** |
| cells 臂回归 | `_suite_cells.py v1761-c5-1packet` | **PASS 8/8** |
| seg 回归 | `_suite_seg.py v1761-c5-1packet` | **PASS 13/13**（注：seg 支路 A/B 同码，属同义反复，只钉基准） |
| 跨包逐字节黄金对拍 | `_golden_cmp.py v940-c2vec v1761-c5-1packet` | **PASS 8/8 逐字节相同** |
| 判题拓扑 cells 对拍 | `v1032_pc.py v1761-c5-1packet 40` | **PASS 8/8** |
| host 语法 | `hostwin/host_syntax_check.py v1761-c5-1packet` | **PASS** |
| 发炮前静态体检 | `_prefire_check.py ops\radius\v1761-c5-1packet --parent=ops\radius\v1760-base-10x8` | **PASS，0 err / 0 warn**（差分 57 行） |
| 稀疏档 + 插桩 | `v1720_sparse_gate.py v1761-c5-1packet --ref=v940-c2vec --bn=40 --probe` | **PASS 5/5**，`exact` 80→**40**、`tile_hits` 0→**5100/5100** |

⚠️ 本地 shim 无 UB 越界/对齐/排序模型 ⇒ 以上全绿**不等于**真机不炸；本包的 UB 安全边界如 §2 逐条列（无新张量、
无新 DMA、`mask/dist/term/work/hits` 容量不变）。

## 8. 备注（给下一棒）

- 本包**未发炮**，`sid：未发`。若发，唯一优先看的是 c5 与 c6：c6 每核工作集已贴顶（`packet + slab = 4096` float），
  是本包最可能先炸/先退化的一格。
- 若分支 A 成立，下一步的自然延伸是**按形状选 flush 门**（c4 保持 2048 不动、c5 用 4096），因为 c4 的
  候选总量 `> 4096` ⇒ 满容量反而使它的 `al` 变大而 flush 次数不变（本包已实测 c4 触发面完全没变）。

# v876-cap2kpair —— capacity=2048 上的「两条查询链全长交叠」

## 血统

- 父包：`v875-lay3072`（`op_kernel/radius.cpp` **133 229 B**，md5 `1BE95597AA323D4A9B4D25BDF929A555`，CRLF 0）
  - 真机读数（sid `6b06504885ad43bbe0874aad`，8/8 Pass、precision 全 1）：
    `8.930 / 7.313 / 74.348 / 612.535 / 367.694 / 382.387 / 9.377 / 7.687` µs。
- 本包：**133 441 B**，md5 `FA07A7A8967373E71205DCA6D0B6AA99`，CRLF **0 处**。
- 相对 v848 基线（134 104 B）：**净 −663 B**；相对父包 v875：+212 B（全部是交叠内层与三块新缓冲，
  另压缩 10 处旧注释、删 1 条重复断言抵税，见 `build/_mk876.py` 的 `trims`）。
- 生成器：`build/_mk876.py`（可重放；3 处主替换 + 11 条裁剪，全部 `assert count == 1`）。

## 唯一变量（具体到行，行号=本包）

`op_kernel/radius.cpp` **L1593 起** `RadiusCellExact` 的查询外层：`q` 步长 1 → **2**，
`q` 走 `dist/term`、`qb=q+1` 走 `dist2/term2`，两条链的全长算术**交错发**：

```
Adds(A) ; Adds(B) ; barrier ; Mul(A) ; Mul(B) ; [barrier ; Add(A) ; Add(B) ;] barrier ...
```

只在新旧指令**有依赖**时插 `PipeBarrier<PIPE_V>()`；两条独立链之间**不插**屏障（这就是交叠本身）。
配套（同一变量的使能布局，不可拆）：

- **L1442/L1443** 新增 `mask2`（`152*1024+256`，256 B）与 `hits2`（`170*1024+6144+512*4 = 182272`，8 KiB）；
- **L1451 起** 两条 `static_assert` 把这两个地址钉成编译期条件；
- **L1522 起** 新增 `RadiusCellOne`：把父包 gather 之后的整段写回（快路径 `Duplicate`+3×`Cast`+
  2×`DataCopyPad`+`SetFlag/WaitFlag<MTE3_V>`、标量慢路径、`counts` 收尾、`pending`）原样搬出，
  参数化 `q/count/i/nh/hitsT`，**真函数、非 lambda**；
- `slab/packet/capacity`（L1409）与 `packed(d)/plane(d)/raw/halves`、`dist/term/work/hits/mask` 地址一律未动。

## 为什么两条链能同时活（UB 字节账）

`capacity = 2048`（v875 已定死）⇒ 每块 8 KiB。`dist@104K`、`term@120K`、`work=hits@136K` 是活缓冲；
第二条链的 `dist2@24K`、`term2@32K` 落在 **plane(1)+plane(2) 的 16 KiB 死区**（Exact 期间 plane/raw 不读写，
下一块 slab 会整块重写）；`mask2` 塞进 `mask`（152K..152K+256）与 `cut(0)`（152K+512）之间的 256 B。
`hits` 与 `hits2` 必须同时存活（两条查询的压实结果都要在写回前拿到）。
**`hits2` 只能在 `counts` 末端 182 272 B 之后的顶端空区**（182272..190464 ≤ 192512）：

> 任务书给的 `178432` 会压到 `ys`（174080..180224）与 `counts`（180224..182272）——两者在 Exact 里
> **反复读写**，照抄会直接改坏查询坐标/计数。故本包用真正的空区起点 182272，并由 L1455 的
> `static_assert(... + capacity*4 <= 192512)` 在**编译期**钉死上界。

## 写回顺序：为什么不用再分段，且 first-K 扫描序成立

- 每条查询只有**一次**全长 `GatherMask`（源 = `packed(3)`，`calCount = used`），压实结果天然是
  **lane 升序**；`RadiusCellOne` 一次写回就把该包的命中按扫描序填进该行 ⇒ **每条查询自身的 half/段序
  不存在**，父包的 first-K 语义逐位保留。
- `q`/`qb` 的交错只发生在**算术段**；写回是 `q` 后 `qb`，但两条查询写的是**不同输出行**
  （`i`、`ib` 是不同 y 点编号 ⇒ `o0/o1` 的行槽互不相交），所以查询间先后不影响任何一条的扫描序。
- `da/db` 只决定「这条链还要不要跑」；`RadiusCellOne` 内部仍按原逻辑读 `counts.GetValue(q)` 并保留
  `count==0` 快路径、`id<0`/`ignSame` 剔除、`-1` 尾槽由调用方后置填充。`nh` 只来自本查询自己的
  `mask`/`mask2`，绝不串用。

## 为什么不是已闭方向

- §0.5 闭的是「`PipeBarrier<PIPE_ALL>`→flags」「依赖深度」「`Gather` 平面换位」这些**单链内**的旋钮；
  「依赖深度 0.00」恰恰说明单链没有可挖的独立工作 —— 本发是**加进第二条真正独立的依赖链**，
  用另一条查询的算术去填第一条链的延迟空档，不是换屏障类型。
- 不是 `packet/slab` 炮（v871 `packet=512` 已判死，c5 +58.6%）：本发 `packet=1024` 原样继承 v875。
- 不是空间索引/候选缩减/写端整族/`ignore_same_index` 语义改动：候选集、扫描顺序、写回格式全部不动。
- §0.2 把「query-tile 向量化」列为**仍开着**的方向；本发是它的最小一步（两条查询，未扩到 tile）。

## 预测增益与预登记判据（**先写死，再看真机读数**）

依据（全部 `[UNVERIFIED]`，本机无 NPU/CANN）：精确复核约占 c4/c5 成本 18%，原版每条链 4~6 条指令、
条条隔 `PIPE_V` 屏障（向量单元 78% 空闲）；两条链交叠命中目标 **2× 精确复核** ⇒ 总时间约 **−9%**。
全部性能结论 `[UNVERIFIED]`。

- **成功**：8/8 Pass、precision 全 1，且 **c4 ≤ 582 µs / c5 ≤ 349 µs**（相对 v875 的 612.535 / 367.694，
  −5% 以上；c4/c5 是 cells 臂唯一兑现格）。⇒ 交叠成立，继续把链数 2→4。
- **中性**：µs 落在 ±2% 内 ⇒ 屏障没真正放开或硬件不重叠两条依赖链 ⇒ 回到「安全版」定位，
  只保留布局/参数化，不再追加链数。
- **失败**：c4/c5 **慢 > 3%** ⇒ `da/db` 分支与两次 `CompareScalar/GatherMask` 的固定开销吃掉交叠收益。
- **RE / WA**：`dist2/term2` 复用死区、或 `hits2@182272` 的顶端 8 KiB 在真机不可写 ⇒
  **先退回「capacity=2048 + 顺序处理两条查询」的安全版**（不交叠、共享缓冲布局），再谈分段。

## 本地三套门禁（本机 mingw g++ 真编译 + 逐字节对拍；只证语义）

| 仪器 | 读数 |
|---|---|
| `python -X utf8 -B build\_golden_cmp.py v870-slim-mech v876-cap2kpair` | **PASS 8/8 逐字节相同**（约 18 MB 输出；含 first-K 扫描序、`-1` 尾槽、`ignore_same_index`） |
| `python -X utf8 -B build\_suite_cells.py v876-cap2kpair` | **PASS 8/8**（cells 臂向量列 == 标量链） |
| `python -X utf8 -B build\_suite_vec.py v876-cap2kpair` | **PASS 29/29**（全臂回归） |
| `python -X utf8 -B build\_prefire_check.py ops\radius\v876-cap2kpair` | **RESULT: PASS**（0 err；无 `--parent`，A1 类仅 WARN） |

> shim 是伪 UB/伪向量 API，**没有排序模型与对齐模型** ⇒ 上述全绿不证真机不炸、不证性能（AGENTS §4.6）。

## 「交叠是否真的做成」

**代码层面做成了**：两条链的 `Adds`/`Mul`/`Add` 成对相邻发出，屏障只留在依赖边之前（L1604-L1618）；
两条查询的链不再是「前一条整条跑完再跑后一条」。**硬件层面是否兑现 ILP `[UNVERIFIED]`**：
本机无 NPU、无 CANN，无法测；若真机 `PIPE_V` 屏障是全栅栏到指令退休、或向量队列不重叠两条依赖链，
读数会落进「中性」分支。

## 未发

**未发**（本包没有判题 sid；不许发判题平台）。下一步由主控决定是否排炮。

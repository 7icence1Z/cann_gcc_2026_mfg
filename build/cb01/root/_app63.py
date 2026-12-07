# -*- coding: utf-8 -*-
"""Append §63 to FACTS.md."""
import io, hashlib, re

P = 'FACTS.md'
txt = io.open(P, encoding='utf-8', newline='').read()
n0 = len(txt.encode('utf-8'))
assert n0 > 440000, n0                     # 空读守卫（LEADER_BUDGET 事故的教训）
assert '\r' not in txt, 'CRLF/CR found'
assert '## §63' not in txt, 'already appended'

NEW = '''
---

## §63 A2 的 `DataCopyPad` 只有 `Normal` ⇒ 整族「strided 解交错」死亡；而 c6 的 y 预填浮上来成为最大单件

> 2026-11-26 08:3x–08:5x 闭门。这一节**否掉了我自己当天的头号项**（把 AoS→SoA 解交错搬进 DMA），
> 否它的不是推理，是**官方原文**。同时它顺手结了一个悬了一年多的账（`v380-notab`），
> 并把 c6 的一个 **105 µs** 项顶到台面上。
> 两个 agent（`usprep` / `usfour`）**互不知情**地收敛到同一条原文，我第三人逐字复核。

### §63.1 官方原文逐字（`atlasascendc_api_07_0265.html`，我亲自 `web_fetch` 核对）

> 表1 产品支持度：`Atlas A2 训练系列产品/Atlas A2 推理系列产品 … 是否支持设置数据搬运模式 mode：**否**`
>
> `PaddingMode`：`Normal = 0,  // 默认模式，与原有数据搬运格式保持一致，**每次数据搬运都会补齐至32字节对齐**`
> `Compact,     // 紧凑模式，允许单次搬运不对齐，**统一在整块数据末尾补齐**`
>
> GM→VECIN/VECOUT 参数解释：`当 blockLen+leftPadding+rightPadding **不满足** 32 字节对齐时，框架会填充一些假数据 dummy…
> **若 leftPadding、rightPadding 都为 0：dummy 会默认填充待搬运数据块的第一个元素值**`
>
> 表4 `dstStride`：`如果目的操作数的逻辑位置为 **VECIN/VECOUT，则单位为 dataBlock(32 字节)**`；
> `如果目的操作数的逻辑位置为GM，则单位为字节`
>
> 表3 `dst`/`src`：`LocalTensor 的起始地址需要保证 32 字节对齐。**GlobalTensor 的起始地址无地址对齐约束。**`

### §63.2 推论：`blockLen < 32 ∧ blockCount > 1` 的 GM→UB `DataCopyPad` **一律语义错**

A2 恒 `Normal`（表1）⇒ 每块各自补到 32 B ⇒ `dstStride = 0` 只表示「块间**无额外**间隔」，
**每块自身仍占满 32 B**。于是：

- 目的 UB 的真实布局是 **`32·q`** 字节，不是 `q·blockLen`；
- 未被数据覆盖的 `32 − blockLen` 字节 = dummy，且 **dummy = 该块首元素**（`leftPadding = rightPadding = 0` 时）；
- ⇒ 若下游按 `q · 元素宽` 去取，**`q ≥ 1` 全部读到第 0 块的 dummy**。

**⚠️ 本地产线对这条零判别力**：`shim2dt.h` / `hostwin/stub` 一律按 `blockLen` **紧密拷贝**
（`v628-padmerge/NOTES.md` L41–46 自述）。⇒ **`_suite_vec` 29/29、`_suite_cells` 8/8、
`_suite_seg` 13/13、`_golden_cmp` 8/8 全绿，对这类语义错误等于零证据。**

### §63.3 隔离（已扫全仓 529 个 `ops/radius/*/op_kernel/radius.cpp`）

| 形态标记 | 包 | 判决 |
|---|---|---|
| `ycp.blockCount` / `ycp.dstStride`（`qyplane`） | **`v1400-qyplane`、`v1480-stack1`、`v1482-stack1-idrow-hoist`、`v1520-us4qg`、`v1521-us4bq`** | **全部不许发** |
| `#define NRC_GM_PLANE 1` | `v336-norecheck`、`v380-notab`、`v440-soadma`、**`v1502-plane1`（我今天建的）** | 早死 / 判死 |

**清净**（逐条扫过、可作为基点）：`v940-c2vec`（基线）、`v1540-c6frame`、`v1440-lchain`、`v1460-gmask`、
`v1450-rowseg`、`v1445-hoist`、`v1580-c4share`、`v1582-mutshare`、`v1231-idrow`。
⇒ **损失面可控：死的全是"把 holder 叠起来"的包，没有一个单变量机制包被连坐。**

**⇒ 由此得到的部署结论**：`v1480-stack1` 从「最佳可发包」降级为**不可发**。
它 = `lchain` + `gmask` + `qyplane` + `stack2`；前两者单独仍然是活的 ⇒ **需要重新打包成新包（去掉 `qyplane`）才能发。**

### §63.4 `v380-notab` 的「莫名慢 2.5~3.5×」结案 `[VERIFIED-推断]`

`TABLE_CLOSED.md` §1 记着：`v380-notab` 编译/安装/运行全成功、OUTBIN 逐字节同，但 `30.36 → 105.94 µs`，
**当时没写为什么**。现在拼上：

1. `v380-notab` 就是 `NRC_GM_PLANE = 1`；
2. `v940` L1029–1053 的**探针 2** 会搬 8 个点后逐元素与 GM 真值比，不等就 `return false`；
3. 按 §63.2，`c0.GetValue(1)` 拿到的是块 0 的 dummy ⇒ **必然不等** ⇒ `ok = false`；
4. 而 plane 路把 `oRAW` / `oIXB` 压成 0 ⇒ **回退也走不了原 `Gather`** ⇒ 落到慢得多的标量链。

⇒ **这个机制一年前就在真机上跑过、并且当场失败了，只是判据写在源码注释里（L905「未经真机验证」），没人把它当结论读。**

### §63.5 唯一还活着的 DMA 形态：`blockCount = 1`

`blockCount = 1` 时「逐块补齐」退化为「整块末尾补齐」⇒ UB 里 `[0, blockLen)` **逐字节紧密**，
尾部 dummy 我们不读。**任何 padding 解读下都成立**。形态 = 一次连续 `DataCopyPad` 把整段搬密，
再在 UB 内做细分（`Gather` 1.19/元素、或标量转置均可）。价值见 §63.7。

### §63.6 c6 的 `m` 旧账作废：`4 336` → **`52 028`**

`usprep` 从 `v1540-c6frame/NOTES.md` L31 读出 `m = 52 028, k = 16, D = 2, fp32, 单批, n ∈ [4097, 8192]`。
我复核三路自洽：`1301 查询/核 × 40 = 52 040 ≈ 52 028`；`build_points_per_query = nc·n/m = 9.4`、`nc = 80`
⇒ `n ≈ 6 113` ✓ 落在 `v534-nruler` 的 c6 分箱内。
⇒ **凡引用 c6 `m` 的旧账（含「`ceil(m/8) = 542 > 40` ⇒ `B*` 不能动 c6」的结论）一律重算。**

### §63.7 `PREP = 1.300` **不可外推到 ms 格** —— 主导项是 y 预填，不是造表

关键结构事实（有行号）：

- **造表**在 `L1101` 的 tile 循环**之外**（`ntab = min(n, NB)` L1068、配对写 L1078–1087、barrier L1089）
  ⇒ **每次 `RadiusGridScan` 一次**；调用点 L1840 每核一次 ⇒ **每核 1 次**。
- **y 预填（L1136–1154）在 `L1101` 之内** ⇒ **每 tile 一次 = 每查询一次 × `nq`**。**这就是它在 ms 格爆炸的原因。**

| | **c3** | **c6** | 四格（c1/c7/c2/c8） |
|---|---|---|---|
| 形状 | `m≈1500, n≈16384` | `m=52 028, k=16, D=2, fp32, 单批` | `m=75/20, n=448` |
| `NB` | 2048 | **512** | 2048（`ntab = 448`） |
| 每核查询 / tile | 38 / **1** | 1301 / **3** | 4 / 1 |
| 造表 | **3.64 µs** | **0.91 µs** | 0.798 µs |
| **y 预填** | 3.08 µs | **105.4 µs**（流水读则 22~29） | **0.373 µs** |
| 点 DMA（可上移） | ≈0.52 | ≈0.48 | 0.210 |
| 合计 | ≈7.2 µs = **10.5%** | ≈107 µs = **25%** | 1.381 µs |

⇒ **「`PREP` 是每核常数」只在 `ntab ≈ 448 ∧ nq ≈ 4` 这一支成立**；c3 是 5.6×、c6 是 **82×**。
⇒ **c6 的 y 预填 = 105 µs 是目前全项目最大的单一已识别项**（`c6` 全域 `423.5 µs`）。

### §63.8 `redund`：跨核重排 + `out` 暂存 —— 否决，理由是**失败形态**不是算术

- **`SyncAll` 要求「所有核无条件到达」⇔ cells 臂整套 fail-closed 提前返回（`!spread`、容量闸、`m/n/k` 闸、空格）**。
  二者**逻辑互斥**；共存只能把「判定」与「计算」拆成两段并整体上抬到最外层 = **重写该臂**。
  ⇒ 这不是 additive 机制。配合 `AGENTS §4.3`（`SyncAll` 只在最外层，否则 `returncode = -9` / `cpu_timeout`），**判不建**。
- **点侧不是同一个机制**：`RadiusCellGroup` 的盒是**每 packet（≤512 查询）自己的包围盒**（L1663–1672），不是格盒。
- **我的 `+2.36` 被改成 `+1.93`（c4 +0.22、c5 +1.71），且是零扣项上界 ⇒ 入账 0。**
  我的 c4 段报高了 4.5 倍：`(348.2 − 30.3)/1638 = 19.4%` ⇒ `471.9 µs` ⇒ `+0.22`，不是「−30% ⇒ +0.40」。

### §63.9 `cliff`：断层的正确定位不是「点装得太多」，是「**解交错被重复付费**」

对手输入天然平面分开，我们每片付 `DD` 次 `Gather`（**1.19 cycle/元素**，现已有**四条**独立证据）。
⇒ 正确的杠杆是**把 `Gather` 变便宜**，不是少读点。

- **桶索引（S2）关闭**：first-K 要求**按点号升序**，桶化后最便宜的修复（rank-by-compare）在判题密度就 ≥900/查询
  ⇒ 反比保序 SoA 副本（S1）差 10~28%，c4 比现状还慢 32%。**两种 `GatherMask` 价假设下都翻。**
  ⇒ 纪律：**先问输出去序能不能任意重排，再谈把点重排。**
- **S1（保序 SoA 副本）两个前提未证**：① `out` 是否存在可用的「尾部」（按契约 `out = int64[m·k·2]`，
  若分配长度恰等于 `m·k·2·8` 则**没有空闲尾部**，写进去就是覆盖答案；`workspace_bytes` 严格 = 0 ⇒ 全仓正向 GM 只有 `out`）；
  ② 两道 `SyncAll` 触到 §63.8 同一条红线。⇒ **前提未清前不入账。**

### §63.10 新纪律（第 8 条盲点，且是一个**新类别**）

> **一个门开着的、五门全绿的、`NOTES` 里明写「未经真机验证」的机制，语义可以是错的，而本地永远查不出来。**

判别手段只有一条：**遇到 `blockLen` / `srcStride` / `dstStride` / `padding` / `blockCount` 这类参数，
必须回到官方原文逐字读「单位是什么、对齐卡在哪一侧、补齐发生在块还是整块」。**
本地 shim 按 `blockLen` 紧密拷贝 ⇒ 对这类语义**零判别力**。

（与本条并列的第 7 次「机制建好、门不打开」讽刺地是同一件事的两面：
`NRC_GM_PLANE` 既是**门**（默认 0），又是**错语义**。⇒ **「门不开」和「门开了但是错的」要用不同的手段查。**）

### §63.11 本轮我自己报错的数（留档，防止被引用）

| 我说过的 | 真值 | 错在哪 |
|---|---|---|
| 「plane 模式腾出 `NB·DD·4` ⇒ 正好够 `NB → 4096`」 | **不够**：`NB=2048, DD=3` 只腾 **24 576 B**，而 `NB → 4096` 需 **+114 688 B**（7 个 NB 槽 × 4096 B）；且 `W0/W1` 已占 65 536 B，`ubEnd` 余量只有 ~57 KB | 只算了腾出量，没算需求量和 W 槽 |
| 「`v1503-planeload` = 头号项」 | **死**（§63.2） | 建包前没核 `PaddingMode` 语义；脚本落盘未跑即废 |
| 「`redund` 那条 c4 +0.40」 | **+0.22** | 拿百分比当线性 |

### §63.12 下一步顺序（全部只建不发）

1. **`v1505-sqydma`**（`usprep` 建）= §63.5 的 `blockCount=1` 形态，门 `nq ≥ 8`。
   **c6 打头**（预登记 `c6 ≤ 340 µs` 兑现 / `340 < c6 ≤ 395` 部分 / `> 400` 记负），c3 次之，四格再次。
   **一发同时给机制与价格标定** ⇒ 不需要额外的「平台判定实验」。
2. **`v1522-segrow`**（`usfour` 建）= 给 **c2/c8** 向量行写回。`rowOK` 门里带 `!a.seg` ⇒ **c2/c8 恒 0**，
   而 per-hit 链 **768 cycle/查询 ≈ c2 机身 50%**，且 c2/c8 是边际最贵的两格（0.069 均分/1%）。
3. **`v1504`**（重打包）= `v1480` 去掉 `qyplane`（`lchain` + `gmask` + `stack2`），**发之前必须重跑五门 + `bn=40`**。
4. `v1580-c4share`（+0.13，禁单发）；`v1540-c6frame`（+0.60）。
5. **`cliff` 的 S1 前提核清之后**再谈 `v1590-soacopy`。
6. `v1506-c3nb`（c3 专属 `NB` 门）**排在 `v1505` 之后**，否则同格两机制说不清谁干的。
'''

out = txt + NEW
b = out.encode('utf-8')
assert b.count(b'\r\n') == 0
io.open(P, 'w', encoding='utf-8', newline='\n').write(out)

chk = io.open(P, encoding='utf-8', newline='').read()
n1 = len(chk.encode('utf-8'))
print('FACTS %d -> %d B (%+d)  lines %d -> %d' % (n0, n1, n1 - n0, txt.count('\n'), chk.count('\n')))
print('md5', hashlib.md5(chk.encode('utf-8')).hexdigest().upper())
print('CRLF', chk.encode('utf-8').count(b'\r\n'), 'ctrl',
      len([c for c in chk if ord(c) < 0x20 and c not in '\n\t']))
print('sections:', len(re.findall(r'^#{2,3} §', chk, re.M)))

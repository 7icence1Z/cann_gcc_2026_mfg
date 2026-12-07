# -*- coding: utf-8 -*-
"""v842-chunkfill —— cells 臂 `RadiusCellExact` 的逐行复核改成「按 512 候选分块、填满即停」

血统：`ops/radius/v810-rowdma2-nof2`（内核 md5 `90E5445CA0792DA1BBB4E034989BDB11`，131 379 B，
8/8 Pass 的当前基线）。**整目录 copytree 之后只改 `op_kernel/radius.cpp` 的一处**，
其余字节用断言钉死（见 `patch()` 末尾的 `assert new == base + 插入块`）。

## 唯一机制变量（一句话）

`RadiusCellExact<DD>` 里，**当 `used > 512` 且 `k <= 256`** 时，把「整格候选池一次算完距离 +
一次压实 + 只取前 k 个」换成「按 512 候选一块，边算边填，`count` 达到 `k` 就再也不算后面的块」。
闸门不成立 ⇒ **原路一字不改**（原 `for` 体、`CompareScalar`、`GatherMask`、v809 整行 DMA 快路全在）。

## 为什么这是"合法收益"而不是"投机取巧"

题面的 first-K 是**按扫描序**截断（`data/statements.md` L242–L312 段；本仓 AGENTS.md §6 第 1 条）。
候选池本身就是按扫描序压实的（`RadiusCellGroup` 逐 slab 递增地往 `u.packed(d)[used]` 追加，
见 L1637/L1640）。把这条**单调查询序列**切成连续段，段序 = 扫描序、段内相对序不变 ⇒
「拼接起来的命中列表」与「一次算完再取前 k 个」**逐槽相同**。已经填满 k 之后出现的候选，
按定义**不能**再进入答案 ⇒ 不算它们，答案不变、白白省下算术与压实。

## 开关

  python -X utf8 -B build\\cloud24_mk842.py               # 出 v842-chunkfill（本包，就是候选）
  python -X utf8 -B build\\cloud24_mk842.py --sabotage    # 出 v842b-sabotage（反证包，**故意错**）

反证包只改分块路里的 `len`（每块收窄 1 lane ⇒ 每 512 个候选漏掉 1 个），
**旧路一个字节不动** ⇒ 它 FAIL 就证明「分块路真的被执行过」，反过来给正包的分支覆盖作保。
"""

import hashlib
import pathlib
import shutil
import sys

BASE = "v810-rowdma2-nof2"
NEW = "v842-chunkfill"
NEW_SAB = "v842b-sabotage"

BASE_MD5 = "90E5445CA0792DA1BBB4E034989BDB11"
BASE_SIZE = 131379

# ---------------------------------------------------------------- 锚点（唯一性由 assert 钉住）
# v810 L1528：这一行之后就是那一行的「距离算术 + 压实 + 写回」原文。新分支整块插在它后面。
OLD_ANCHOR = "        int64_t i = epoch + u.rows.GetValue(first+q);\n"

# 插进分块路的「收窄」破坏（只在 --sabotage 包里出现）
SABOTAGE_LEN = "                len -= 1;   // [sabotage] 每块窗口收窄 1 lane ⇒ 每 512 候选漏 1 个\n"

# 分块路正文。`{CHOP}` 是反证包的收窄点，正常包里是空串。
BLOCK = '''        // ===== [v842 · 唯一机制变量] first-K ⇒ 按 512 候选分块，填满 k 即停 =====
        //   `u.packed(*)` 本来按 slab 递增追加 ⇒ [off,off+CH) 是**扫描序的连续段**；
        //   段序不变、段内相对序不变 ⇒ 拼起来的命中列表与「整池算完再取前 k 个」逐槽相同，
        //   而填满之后的候选按题面 first-K **进不了答案** ⇒ 不算它们只省账、不改答案。
        //   闸门不成立（used <= 512 或 k > 256）⇒ 下面原 for 体一字不改。
        //   对齐：off 是 512 的倍数 ⇒ 子张量 256 B；alc 恒 64 的倍数 ⇒ 掩码 32 B。
        //   窗口用 len（本块真实 lane）而不是 alc：与原路「窗口 used / 算术 al」同构。
        if (used > 512 && (int)a.k <= 256) {
            const int CH = 512;
            for (int off = 0; off < used && count < a.k; off += CH) {
                int len = used - off < CH ? used - off : CH;
{CHOP}                int alc = (len+63)&~63;
                for (int d=0; d<DD; ++d) {
                    auto v = d ? u.term : u.dist;
                    Adds(v, u.packed(d)[off], -u.ys.GetValue(d*512+q), alc);
                    PipeBarrier<PIPE_V>();
                    Mul(v,v,v,alc);
                    PipeBarrier<PIPE_V>();
                    if (d) { Add(u.dist,u.dist,v,alc); PipeBarrier<PIPE_V>(); }
                }
                CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,alc);
                PipeBarrier<PIPE_V>();
                uint64_t nh = 0;
                GatherMask(u.hits, u.packed(3)[off].ReinterpretCast<int32_t>(),
                           u.mask.ReinterpretCast<uint32_t>(), true,(uint32_t)len,{1,1,0,0},nh);
                PipeBarrier<PIPE_ALL>();
                auto ids = u.hits.ReinterpretCast<float>();
                //   不搬 v809 整行 DMA 快路：它带 3×Cast + 2×DataCopyPad，是**新增变量**，
                //   而分块路的前提就是"首块多半填不满"。走标量循环 ⇒ count==0 且首块
                //   nh>=k 的情形答案也不变（同序写同一批槽），只是慢一点。
                for (int j=0; j<(int)nh && count<a.k; ++j) {
                    int id = (int)ids.GetValue(j);
                    if (id<0 || (a.ignSame && id==i)) { continue; }
                    a.o0[i*a.k+count] = i;
                    a.o1[i*a.k+count] = id;
                    ++count;
                }
                PipeBarrier<PIPE_ALL>();   // 本块对 u.hits 的标量读落地后，下一块才敢覆盖它
            }
            // counts / pending 每行只动一次（放在循环外；否则 pending 会变成每块加一次）
            u.counts.SetValue(q,count);
            pending += count < a.k;
            PipeBarrier<PIPE_ALL>();
            continue;
        }
'''


def line_of(text, needle):
    """1-based 行号（本仓 `read`/`grep` 口径）。"""
    lines = text.split("\n")
    for idx, ln in enumerate(lines, 1):
        if needle in ln:
            return idx
    raise AssertionError("找不到锚点: %r" % needle)


def patch(text, sabotage=False):
    assert text.count(OLD_ANCHOR) == 1, ("anchor", text.count(OLD_ANCHOR))
    block = BLOCK.replace("{CHOP}", SABOTAGE_LEN if sabotage else "")
    new = text.replace(OLD_ANCHOR, OLD_ANCHOR + block, 1)
    # 「唯一变量」的机器证明：把插入块整段删掉，必须逐字节回到基线。
    assert new.replace(block, "", 1) == text, "除插入块之外还有别的改动"
    return new, block


NOTES_MAIN = """# v842-chunkfill —— cells 臂 exact 复核：按 512 候选分块、填满即停

**未发炮（`sid` = 未发）。** 本机**没有 NPU、没有 CANN**（`build/_devlab.py ping` 恒 `ERROR: 'data'`）
⇒ 本包只过了本机 shim 上的**语义门**与**分支覆盖**，**没有任何真机/判题机读数**。
下文出现的所有 µs、百分比收益一律 `[UNVERIFIED]`，是"预期值 + 依据 + 反证条件"，不是实测。

## 0. 交付摘要

| 项 | 值 |
|---|---|
| 包 | `ops/radius/v842-chunkfill` |
| 血统 | `v810-rowdma2-nof2`（整目录 `copytree`，随后只替换 `op_kernel/radius.cpp` 与本 NOTES） |
| 基线指纹 | 内核 md5 `{base_md5}` / {base_size} B / 0 处 CRLF |
| 本包内核 | **{size} B（{delta:+d} B）** md5 **`{md5}`** / 0 处 CRLF |
| 唯一变量 | `RadiusCellExact<DD>` 内**新增**分块路，闸门 `used > 512 && (int)a.k <= 256`（本包 L{ln_guard}–L{ln_blkend}） |
| 未动的 | `RadiusCellUB` 布局、`RadiusCellGroup`、`RadiusCellLoad`、`RadiusCellRows`、`RadiusQueryCells`、`nc`、全部常量、host/tiling |
| 语义门 | `_suite_vec.py` PASS（29/29）、`_suite_cells.py` PASS（8/8，**实测 6/8 进新分支**） |
| 反证 | `v842b-sabotage` 在 `_suite_cells.py` **FAIL 5/8**；且在自己造的 `cov-c5-sparse-k64` 上被抓到（DIFF 7384 tok） |
| 结论 | 机制合法、语义已证；但**风险调整后预期为负**（c5 +0.06 均分 vs 体积税 −1.4 均分，§6）⇒ 预登记为「预计作废」，除非真机证明体积税不适用于它 |

## 1. 唯一变量（具体到文件与行，行号 = 本包口径）

改动只有一处，插在 `RadiusCellExact<DD>`（本包 L{ln_fn}）的 `int64_t i = ...`（L{ln_i}）**之后**：

| 本包行 | 内容 |
|---|---|
| L{ln_fn} | `RadiusCellExact<DD>` 定义头（未动） |
| L{ln_al} | `const int al = (used+63)&~63;`（**未动**，只服务原路） |
| L{ln_guard} | **新增** 7 行中文注释 + 闸门 `if (used > 512 && (int)a.k <= 256) {{` |
| L{ln_g1} … L{ln_blkend} | **新增** 分块路其余 37 行：`CH=512`、块循环、`len/alc`、以 `u.packed(d)[off]` 为源的向量算术、`CompareScalar`、`GatherMask`（窗口 = `len`）、标量写回、块尾 `PIPE_ALL`、`counts/pending` 收尾 + `continue` |
| L{ln_b1} 起 | **原路逐字**：`for (int d=0; d<DD; ++d) {{ Adds(v, u.packed(d), ...` 起的 v810 原文，含 v809 整行 DMA 快路（L{ln_fast}） |

机器证明（生成器里跑）：`new.replace(插入块, "") == 基线全文` ⇒ **除这一块之外一个字节都没动**。
`al`（原路的对齐宽度）没有被挪用：分块路自己算 `alc`，所以原路的行为完全不受影响。

## 2. 等价性论证（first-K 语义为什么逐槽不变）

1. **候选池是有序的**：`RadiusCellGroup` 按 `st` 递增扫 slab，每次把本 slab 命中**追加**到
   `u.packed(d)[used]` 起点（L1637/L1640）⇒ `u.packed(*)[0..used)` 的顺序 = **全局扫描序**。
   尾槽用 `-1.0f` 回填到 8 的倍数（L1645），原路与分块路都靠 `id<0` 丢弃 ⇒ 同。
2. **切连续段不改变顺序**：分块把 `[0, used)` 切成 `[0,512)`、`[512,1024)`…，段内相对序不变、
   段与段按序拼接 ⇒ 合并后的命中序列 = 原序列的前缀**逐项相同**。
3. **截断点相同**：原路 `for (j<nh && count<a.k)` 取前 min(k, 命中总数) 个；分块路每块内同样
   `count<a.k` 截断，并且块一满就 `break` 出 `for (off...)`。两者写出的槽位序列 = 命中序列的前 k 个
   （不够 k 时 = 全部命中）⇒ **逐槽相同**。
4. **`k` 很大时不进新路**：`k > 256` 直接走原路（避免"块多、每块都填不满"时白付屏障与子张量开销，
   也让新路的实参组合数保持在真机已验证的形态内）。
5. **`used <= 512` 时一字不改**：c4（`n∈[16384,24576)` ⇒ `nc=80` ⇒ 每格候选 ≈ n/80 ≈ 250）与
   c6（`n<8192` **根本进不了 cells 臂**，见 `_suite_cells.py` 的 `armWorth` 注记）都落在这一档
   ⇒ **c4/c6 预期逐字节、逐 cycle 不变**（不是"差不多"，是同一段代码）。

## 3. 屏障与对齐（为什么本地绿之外也大概率不炸）

- 块内 `Adds → Mul →（Add）→ CompareScalar` 之间**照抄原路的 `PIPE_V`**，一道不少；
- `GatherMask` 之后保留一道 `PIPE_ALL`（原路是背靠背两道，本包在分块路里只需一道在 gather 之后 +
  一道在块尾），**块尾那道是必须的**：它保证本块对 `u.hits` 的标量 `GetValue` 全部落地之后，
  下一块的 `GatherMask` 才覆盖 `u.hits`；
- `off` 恒为 512 的倍数 ⇒ 子张量起点 **256 B 对齐**（> AGENTS §4.1 的 32 B 写粒度）；
  `alc` 恒为 64 的倍数 ⇒ `u.mask` 子张量起点恒 **32 B 对齐**；
- `GatherMask` 的窗口用 `len`（本块真实 lane 数）而不是 `alc`，与"原路窗口用 `used`、算术宽度用 `al`"
  完全同构：`used..al-1` 与 `len..alc-1` 这些**垃圾 lane 都不会被压实进来**；
- 子张量写法 `u.packed(d)[off]` 与 `RadiusCellGroup` 已在真机跑过的 `u.packed(d)[used]`（L1637）
  **同一形态**（`LocalTensor::operator[]` 取偏移视图）；`Adds/CompareScalar/GatherMask` 的实参
  个数、类型、`{{1,1,0,0}}` 字面量都抄自本仓真机跑过的那一版（v735/v810）。

## 4. v809 快路在分块路里**不保留**：选择与理由

`v809` 的整行 DMA 快路（原路 L{ln_fast} 起）成立条件是 `count == 0 && nh >= k && k <= 256`。
分块路**没有**把它搬进来，理由三条：

1. 分块路的前提正是"首块多半填不满"（c5 判题密度 10~20% ⇒ 512 候选只有 ~50~100 个命中，
   k=64 时刚好在边界上）⇒ 这条快路在分块路里**很少命中**，搬进来只增加变量；
2. 它要 `Duplicate + 3×Cast + 2×DataCopyPad + SetFlag/WaitFlag`，是**新增 API 面**，
   而本包要的是"最小变量 + 最好像素级可解释"；
3. `count == 0` 且首块 `nh >= k` 的情形**正确性完全不变**：标量循环按同一顺序写同一批槽
   （v809 那条快路本身也有"干跑校验 ⇒ 不满足就回落到标量"的等价性保护），只是慢一点。

⇒ 若将来要把快路叠回来，那应该是**另一炮**（两个变量不许一起改）。

## 5. 为什么不是已封方向

AGENTS §0.5/§0.7/§0.17 封掉的是：造表向量化、blockDim、屏障换 flags、依赖深度、写端攒批/预填、
FMA、fp16 打包、块级 AABB 预筛、一维 F2 桶、标量 qgrid、`NB` 一刀切 512、`segGate` 阈值、
`QM` 256、int64 掩码读……**没有一条是"在 exact 复核里按 first-K 提前收工"**。
本包：

- **不动 `nc`/`NB`/任何阈值常量**（那些是"扫多少点"的旋钮，已读死）；
- **不动写回端的落盘方式**（写端整族在 §0.7.3 已闭；本包只是"少写后半截本来就不该写的槽"，
  写回语句本身逐字未改）；
- **不改候选顺序**（这条恰恰是 §0.2 里"仍开着且最值钱"的 query-tile 路的红线，本包不碰）；
- **不加新 API**（`Adds/Mul/Add/CompareScalar/GatherMask/GetValue/SetValue` 全是原路已有的）。

## 6. 预期收益（分 c4/c5/c6，全部 `[UNVERIFIED]`）

**先给结构性公式，再给每格数，最后给风险调整后的净账。**

设某格候选池 `used`、候选命中率 `ρ`、需求 `k`。行会在扫到第 `x ≈ k/ρ` 个候选时填满
⇒ 分块路只算 `ceil(x/512)` 块，原路要算 `ceil(used/512)` 块：

    lane 保留 ≈ min(1, ceil(min(used, k/ρ)/512) / ceil(used/512))        (used <= 512 ⇒ 恒 1，即不进新路)

lane 是「压实 `GatherMask` 47% + 向量 20% + 逐条读 14%」这三块的工作量口径
（`[UNVERIFIED]` 桩分解：c4 稠密格 650 行/核 ≈ 839 cycle/行）。
**它不是 µs**：每块还有固定开销（屏障、`CompareScalar` 固定发射、子张量设置），块越碎固定开销占比越大。

| 用例 | 形状依据 | `used` | lane 保留 | 预期 |
|---|---|---|---|---|
| **c4** | `n∈[16384,24576)`、`nc=80` ⇒ `used ≈ n/80 ≈ 250` | ~250 | **1.0（不进新路）** | **完全不动（0%）**：闸门不成立，执行的是与 v810 逐字节相同的原路 |
| **c5** | `n∈[57344,65536)`、`nc=40` ⇒ `used ≈ n/40 ≈ 1500`（本机同类 fixture 实测 2100 量级） | ~2100 | **20%~40%** | exact 复核段 −60%~−80%；**端到端 −7%~−11%** |
| **c6** | `n<8192` ⇒ `armWorth` 恒负 ⇒ 不进 cells 臂 | — | — | **完全不动（0%）**（c6 的账在 `RadiusGridScan`） |

c5 的代入：`k=64`、`ρ=8%~20%` ⇒ `x ≈ 320~800` 个候选填满 ⇒ 占 `ceil(2100/512)=5` 块里的 **1~2 块**
⇒ lane 保留 20%~40%；再乘「精确复核占 c5 的 ≥18%」（AGENTS §0.0 的分解是 c4 的读数，c5 候选池
大 8 倍 ⇒ 占比只会更高）⇒ 端到端 −7%~−11%。

> ⛔ **适用域（写死，不许事后放宽）**：`ρ ≥ k/512 = 12.5%` 时首块就填满，收益最大；
> `ρ` 掉到 ~3% 时 `x > used`，行**永远填不满** ⇒ 同样的 lane 被切成 `ceil(used/512)` 次调用，
> `CompareScalar`/`GatherMask` 的**调用次数**反而涨几倍 ⇒ **净亏**。
> 本机实测的亏本样本：`cells-c5like-f16-k64`（`used` 最大 2112，但每行命中数凑不满 `k=64`
> ⇒ lane 保留 **100%**），`cmp` **24440 vs 7492**（NEW/OFF，3.3×）、`gmsk` 27668 vs 10720。
> **⇒ 本包的符号由判题密度决定，不由实现决定。** 发炮前无法知道密度 ⇒ 只能靠预登记判据裁决。

> ⚠️ **体积税（这才是决定生死的项）**：本包 `{delta:+d} B`（≈ {kb:.1f} KB）。
> AGENTS §0.7.5 的判题读数：「所有 +0.5~2.5 KB 的包在 **µs 小格（c1/c2/c3/c7/c8）稳定 +5~12%**，
> ms 三格纹丝不动」⇒ 本包很可能拖慢那 5 格 —— 而它们 `m = 75 / 20`，**根本进不了 cells 臂**
> ⇒ 那是**纯代码布局税**，与本机制无关，却也躲不掉。

**风险调整后的净账**（用 v648 那一发的 µs + 官方 `tbest` 换算 `score=100/(1+ln(t/tbest)/ln1.5)`，
只为给量级，**不是预测**）：

| 项 | 格分变化 | 均分变化（/8） |
|---|---|---|
| c5 端到端 −10% | +0.49 | **+0.06** |
| c4 / c6 不动 | 0 | 0 |
| µs 小格 +5%（§0.7.5 的下限） | −11.2（c1 −2.20 / c2 −3.01 / c3 −1.64 / c7 −2.01 / c8 −2.29） | **−1.39** |
| µs 小格 +12%（§0.7.5 的上限） | ≈ −27 | **≈ −3.4** |
| **合计（体积税 +5% 档）** | | **≈ −1.33** |

⇒ **老实说：本包的机制收益（+0.06 均分）比它的体积税风险（−1.4 均分）小一个数量级。**
`c5` 在深坑里（`13.38×`），`ln` 压缩把 10% 的加速只兑现成 +0.5 格分；而小格的 5% 退化每格值 −2 分。
所以本包的**预登记结论是「预计作废」**，除非真机证明 §0.7.5 那套体积税对它不成立
（那种情况本包就变成 **+0.06 均分的纯正收益**，可以留作配套阶段）。**这不是"方向错"，是"体积税把路费吃光了"。**

## 7. 预登记判据（发炮前就写死，事后不许改口）

以**同一夜重交的 v810** 为唯一基准（AGENTS §5.5）：设它 c5 = `B5`、c4 = `B4`、c6 = `B6`，
µs 小格为 `{{B1,B2,B3,B7,B8}}`。

- **兑现**（唯一放行条件，三条同时成立）：
  1. `c5 ≤ 0.88 × B5`（若 `B5` 落在 290~320 档，就是 **≤ 250~282 µs**）；
  2. `c4 ∈ B4 ± 2%` 且 `c6 ∈ B6 ± 2%`（证明"没进闸的格真的没被碰"）；
  3. **五个 µs 小格合计退化 ≤ 2%**（体积税没兑现）且 8/8 Pass、`precision` 全 1。
- **半兑现**：`c5` 降 5%~12%、其余同上 ⇒ 记为"配套阶段候选"，**不单独报成绩**（AGENTS §0.5.4 对写端族就是这个口径）。
- **作废**（命中任一条即回滚，且**不再重发同方向**）：
  1. `c5 ≥ 0.97 × B5`（绝对线：**`B5` 若在 290~320 档就是 ≥ 282~310 µs**；任务书给的 `290 µs` 是这条的近似）；
  2. `c4` 或 `c6` 掉出 ±3%；
  3. **任一 µs 小格退化 ≥ 3%**（体积税成立 ⇒ 本方向在现行体积纪律下不可用）；
  4. 任何 WA / RE / `precision < 1`。
- **证据要求**：报账必须逐格列 µs 与 `t/tbest`、和同夜 v810 的逐格对照表，**不许只报均分**
  （AGENTS §5.8：深坑格要报"倍数降低量"）。

## 8. 门禁与分支覆盖（诚实段）

{COV}

## 9. 落盘指纹

- 血统：`{base}`（内核 md5 `{base_md5}`，{base_size} B）
- 本包内核 md5 `{md5}`，{size} B（**{delta:+d} B**）
- 生成：`python -X utf8 -B build/cloud24_mk842.py`；**`sid` = 未发**
- 本 NOTES 由生成器写死（行号/字节数/md5 都是生成时算的，不会过期）
"""


def build(new, sabotage=False):
    src = pathlib.Path("ops/radius") / BASE
    dst = pathlib.Path("ops/radius") / new
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    base_size = len(raw)
    assert hashlib.md5(raw).hexdigest().upper() == BASE_MD5, "血统 md5 不符"
    assert base_size == BASE_SIZE, ("血统字节数不符", base_size)
    text = raw.decode("utf-8")
    assert "\r\n" not in text, "基线里不该有 CRLF"

    out_text, block = patch(text, sabotage)
    out = out_text.encode("utf-8")
    assert b"\r\n" not in out, "CRLF 混进来了（Windows 上必须显式 newline='\\n'）"
    kp.write_bytes(out)
    md5 = hashlib.md5(out).hexdigest().upper()

    ln_fn = line_of(out_text, "__aicore__ inline int RadiusCellExact")
    ln_i = line_of(out_text, OLD_ANCHOR.strip())
    ln_al = line_of(out_text, "const int al = (used+63)&~63;")
    ln_guard = line_of(out_text, "if (used > 512 && (int)a.k <= 256) {")
    ln_blkend = ln_guard + block.count("\n") - 1
    ln_fast = line_of(out_text, "if (count == 0 && (int)nh >= (int)a.k && a.k <= 256) {")

    note = dst / "NOTES.md"
    if sabotage:
        ln_chop = line_of(out_text, "len -= 1;")
        # 血统链上的父包 md5：优先读盘上真实的 v842-chunkfill，读不到才退回常量
        main_kp = pathlib.Path("ops/radius") / NEW / "op_kernel" / "radius.cpp"
        main_md5 = (hashlib.md5(main_kp.read_bytes()).hexdigest().upper()
                    if main_kp.exists() else "30295F046E284FD41083D7C5667A6526")
        note.write_text(
            "# v842b-sabotage —— **反证包，不是候选**\n\n"
            "只做一件事：把 `v842-chunkfill` 分块路里的每块窗口**收窄 1 lane**"
            "（`len -= 1;`，本包 L%d）。\n"
            "旧路（`used <= 512` 或 `k > 256`）**一个字节都不动** ⇒ 本包在套件里 FAIL，就等价于证明\n"
            "「分块路真的被执行过、且它的输出与标量链逐字节对齐是**有信息量**的」。\n"
            "若它反而 PASS ⇒ 分块路在本套件里**一次都没进入**（覆盖为零）⇒ 正包的 PASS 也就没有证据力。\n\n"
            "## 为什么是「收窄」而不是「放宽」\n\n"
            "本仓已实测的陷阱：**放宽**型的破坏（例如把候选盒放宽）会让候选集变成**超集**，\n"
            "而 first-K 只写前 k 个 ⇒ 输出仍可能逐字节相同 ⇒ 套件查不出来。收窄/错位才会真的漏掉\n"
            "本该写进槽位的命中 ⇒ 空槽留 `-1` ⇒ 必 DIFF。\n\n"
            "## 本机实测（`python -X utf8 -B build/_suite_cells.py v842b-sabotage`）\n\n"
            "    末行原文：RESULT: FAIL   (5 个用例不一致 / 共 8)\n\n"
            "被抓到的 5 条 + 首个差异的字节偏移（A 列 = 标量链，B 列 = 本包）：\n\n"
            "| 用例 | 首个差异 offset |\n|---|---|\n"
            "| cells-c4like-k64 | 2013 |\n"
            "| cells-c4like-k128 | 93204 |\n"
            "| cells-c5like-f16-k64 | 141479 |\n"
            "| cells-c5like-f16-d2 | 6784 |\n"
            "| cells-ign-k16 | 4922 |\n\n"
            "没抓到的那 3 条，恰好是正包 `v842-chunkfill/NOTES.md` §8.1 覆盖表里"
            "「覆盖不到裂纹」的 3 条：\n"
            "`cells-c4like-k8` 根本没进 cells 臂（`armWorth` 没过）、"
            "`cells-c4like-d3-k32` 的 `used` 最大只有 440（闸门没开）、\n"
            "`cells-c4like-dense64` 每行在首块前半段就填满 `k`，而裂纹落在每块第 512 个候选上 "
            "⇒ 被 first-K 截断吞掉。\n"
            "**这三条的 PASS 不代表裂纹无害，只代表那条用例覆盖不到。**\n\n"
            "## 指纹\n\n"
            "- 血统：`v810-rowdma2-nof2`（md5 `%s`，%d B）→ `v842-chunkfill`（md5 `%s`）→ 本包\n"
            "- 本包内核 md5 `%s`，%d B（%+d B）；`sid` = 未发；**未发炮**，无任何真机读数\n"
            "- 生成：`python -X utf8 -B build/cloud24_mk842.py --sabotage`\n"
            % (ln_chop, BASE_MD5, base_size, main_md5,
               md5, len(out), len(out) - base_size),
            encoding="utf-8", newline="\n")
    else:
        (dst / "NOTES.md").write_text(
            NOTES_MAIN.format(
                base=BASE, base_md5=BASE_MD5, base_size=base_size, md5=md5,
                size=len(out), delta=len(out) - base_size,
                delta_abs=abs(len(out) - base_size),
                kb=abs(len(out) - base_size) / 1024.0,
                ln_fn=ln_fn, ln_i=ln_i, ln_al=ln_al, ln_guard=ln_guard,
                ln_g1=ln_guard + 1, ln_b1=ln_blkend + 1,
                ln_blkend=ln_blkend, ln_fast=ln_fast, COV=COVERAGE),
            encoding="utf-8", newline="\n")

    print("%-20s %6d B (%+6d)  md5 %s  CRLF=0" %
          (new, len(out), len(out) - base_size, md5))
    print("  唯一改动：RadiusCellExact L%d（闸门 L%d，块体 L%d–L%d，v809 快路仍在 L%d）" %
          (ln_fn, ln_guard, ln_guard, ln_blkend, ln_fast))
    return md5, len(out)


# 本机 shim 的覆盖读数（`python -X utf8 -B build/cloud24_cov842.py` 当场打印的原文，
# **只证明分支跑到了、答案没变，不是性能证据**）。日志：`build/cloud24_cov842/cov842.log`
COVERAGE = """**本机 shim 实测**（`build/cloud24_cov842.py`，日志 `build/cloud24_cov842/cov842.log`，
UTC+8 2026-11-25 01:1x，被测内核 md5 `30295F046E284FD41083D7C5667A6526`）。
这不是性能证据，只回答两件事：**分块路到底跑没跑**、**跑了以后答案变没变**。

### 8.1 覆盖：跑到了，而且是重覆盖

任务书里那条担心（「`_suite_cells.py` 的用例 `m ≤ 97`、候选规模小 ⇒ 进不了 `used > 512`」）**实测不成立**
—— 那个描述对应的是 `_suite_vec.py` 的形状。`_suite_cells.py` 的 8 条是 `m ∈ [5100, 20000]`、
`n ∈ [16384, 65536]`，`used` 最大见到 **2880**。8 条里 **6 条**闸门为真：

| 用例 | Exact 调用 | 其中 `used>512` | max used | 分块迭代 | lane 保留 | 判读 |
|---|---|---|---|---|---|---|
| cells-c4like-k64 | 80 | 5 | 656 | 1478 | 100.0% | 跑到了；命中稀疏 ⇒ 块全走 |
| cells-c4like-dense64 | 45 | 45 | 2880 | 6000 | 20.5% | 重覆盖；提前填满 ⇒ 只算 1/5 |
| cells-c4like-k8 | 0 | 0 | 0 | 0 | — | **没进 cells 臂**（`armWorth` 没过）|
| cells-c4like-k128 | 80 | 29 | 928 | 5756 | 100.0% | 跑到了 |
| cells-c4like-d3-k32 | 80 | 0 | 440 | 0 | — | max 440 < 512 ⇒ 闸门没开 |
| cells-c5like-f16-k64 | 45 | 40 | 2112 | 22048 | 100.0% | 重覆盖（c5 形状）|
| cells-c5like-f16-d2 | 68 | 40 | 2128 | 18925 | 89.3% | 重覆盖 |
| cells-ign-k16 | 83 | 6 | 688 | 4998 | 98.9% | 跑到（`ign` 开）|
| cov-c5-dense-k64（自造） | 40 | 40 | 2224 | 5259 | 24.8% | 稠密 ⇒ 提前填满 |
| cov-c5-sparse-k64（自造） | 54 | 42 | 2120 | 23705 | 100.0% | 稀疏 ⇒ 块全走 |
| cov-k256-fill（自造） | 50 | 50 | 2232 | 15220 | 70.4% | 闸门内最大 `k=256` |
| cov-d3-n65536-k64（自造） | 62 | 40 | 2112 | 38262 | 100.0% | 更大 `n` |
| vec-n257-d3-k32 | 0 | 0 | 0 | 0 | — | **`_suite_vec.py` 档一条都不进 cells 臂**（实测）|
| vec-fullk8-d2-n4097 | 0 | 0 | 0 | 0 | — | 同上（`m=4097` 也不行）|
| vec-ign-d2-n1025 | 0 | 0 | 0 | 0 | — | 同上 |

合计：`used > 512` 的 `RadiusCellExact` 调用 **337 次**，分块循环体执行 **141651 次**。
「lane 保留」= 分块路实际处理的 lane 总量 ÷ 这些行按原路各自要处理的 lane 总量
⇒ 它是**上界收益**：每块的固定开销（屏障 / 子张量设置 / `CompareScalar` 固定发射）没算进去。

计数旁证（NEW/OFF）：

    cov-c5-dense-k64        cmp 6196/6037   gmsk 6984/6825    vec 46973/49554
    cells-c5like-f16-k64    cmp 24440/7492  gmsk 27668/10720 vec 259300/89820

⇒ 稠密下几乎不多做调用（`ceil(430/512)=1` 块），稀疏下调用数涨 3.3 倍而 lane 一点没省（**这就是 §6 那个亏本域**）。

### 8.2 等价性：三变体 A/B 自比（45 次逐字节比对全 OK）

同一份输入、三个变体：`NEW`（包内 `CH=512`）、`OFF`（闸门改恒假 ⇒ 原路一字不改）、
`CH64`（块宽 512→64，块数 8 倍）。**15 条用例 × 3 组比较 = 45 次逐字节比对全部 `OK`**。
两个"假读数探测器"：`OFF` 的 `chunks` 恒 **0**、`CH64` 的 `chunks` 恒 **> NEW**（如 159912 vs 22048）
⇒ 替换确实生效了。否则"与基线一样"是没有信息量的读数（AGENTS §8.5）。

### 8.3 反证包在自己的用例上被抓到

`v842b-sabotage`（每块窗口 `len -= 1`）在同一台 shim 上：

    cov-c5-sparse-k64      NEW vs SAB: DIFF 7384 tok   ⇒ 抓到（SAB 分块迭代 23705 次）
    cells-c5like-f16-k64   NEW vs SAB: DIFF 20 tok     ⇒ 抓到（SAB 分块迭代 22048 次）

⇒ 分块路真的被执行，且"逐字节相同"的 PASS 不是空话。

### 8.4 三个门禁的末行与它们的真实含义

| 门 | 末行（原文） | 覆盖判读 |
|---|---|---|
| `_suite_vec.py v842-chunkfill` | `RESULT: PASS   (0 个用例不一致 / 共 29)` | 29 条**一条都没进 cells 臂**（上表最后三行实测）⇒ 对本包**只证"编译 + 别处语义没被碰"**，对本包的新分支是**零覆盖** |
| `_suite_cells.py v842-chunkfill` | `RESULT: PASS   (0 个用例不一致 / 共 8)` | 8 条里 6 条闸门为真、2 条重覆盖（`chunks` 上万）⇒ **这条门禁确实覆盖了本包的关键分支** |
| `_suite_cells.py v842b-sabotage` | `RESULT: FAIL   (5 个用例不一致 / 共 8)` | 反证成立：不一致的是 `c4like-k64 / c4like-k128 / c5like-f16-k64 / c5like-f16-d2 / ign-k16` 这 5 条；没抓到的 3 条（`c4like-dense64 / c4like-k8 / c4like-d3-k32`）**恰好**是上表里"覆盖不到裂纹"的那 3 条 ⇒ 与覆盖判读逐条对得上 |

**诚实结论**：本包的关键分支**有覆盖**（不是零覆盖）。`_suite_cells.py` 的 PASS 加上 §8.2/§8.3 的
三变体 + 反证，构成"分块不改变答案"的**语义级**证据；但**性能侧零证据**（本机无 NPU/CANN，
shim 没有排序模型与 cycle）⇒ §6 的 µs 全部是 `[UNVERIFIED]` 的预测 + 反证条件。
"""


def main():
    args = sys.argv[1:]
    if "--sabotage" in args:
        build(NEW_SAB, True)
    else:
        build(NEW, False)


if __name__ == "__main__":
    main()

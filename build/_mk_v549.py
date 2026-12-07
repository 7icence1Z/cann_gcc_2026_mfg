# -*- coding: utf-8 -*-
"""v549-ubdeep：把 `RadiusGridScan` 的字节偏移表**搬到 `oIX`** 并改成**向量造表**。

血统 = ops/radius/v545-segvec2（kernel md5 D3572838E065E3C99C24FD2BDCF05798，8/8 Pass）。
本包**两处**变动（缺一不可，NOTES §2 明写）：
  ① 位置：表 `ix` 的槽 `oIXB` → `oIX`（`oIX` 以前是恒等表 `ixs` 删掉后留下的空槽）；
  ② 形态：`ntab/2` 次 int64 标量 `SetValue` → `ReinterpretCast<int32_t>` + `CreateVecIndex` + int32 `Muls`
     （= v326-vecgate L563-567 真机 8/8 Pass 过的**逐字**形态）。
唯一变量按"一处 hunk"处理：`oIX` 与 `oIXB` 都是 `NB*4 B`、都 64 B 对齐 ⇒ UB 布局/`ubEnd` 逐字节不变。

不动：Gather / GatherMask / 两条门控臂 / F2 的造表 / 写端攒批 / 路由 / 其余所有表。
"""
import hashlib
import io
import os
import re
import shutil
import sys

SRC = os.path.join("ops", "radius", "v545-segvec2")
DST = os.path.join("ops", "radius", "v549-ubdeep")
SRC_MD5 = "D3572838E065E3C99C24FD2BDCF05798"


def once(s, a, b, tag):
    n = s.count(a)
    assert n == 1, ("锚点不唯一: %s count=%d" % (tag, n), a.split("\n")[0][:100])
    return s.replace(a, b)


def lines(s):
    return s.split("\n")


# ---------------------------------------------------------------- 0. 血统自检
_src = io.open(os.path.join(SRC, "op_kernel", "radius.cpp"), "rb").read()
assert hashlib.md5(_src).hexdigest().upper() == SRC_MD5, "血统包 md5 不符（v545 被改过？）"

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

K = os.path.join(DST, "op_kernel", "radius.cpp")
t = io.open(K, encoding="utf-8", newline="").read()

# ---------------------------------------------------------------- 1. 槽注释 + (void) 标记互换
A_OIX = (
    "    const uint32_t oIX  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);"
    "   // [v427] 保留的空槽（原恒等表 ixs；不删以保布局不变）\n"
    "    (void)oIX;                                                                //"
    "   已无消费者 ⇒ 显式标记，避免 -Wunused\n"
)
B_OIX = (
    "    const uint32_t oIX  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);"
    "   // [v549] 字节偏移表 ix 的槽（v545 及以前是空槽：v427 删掉恒等表 ixs 后留了占位）\n"
)
t = once(t, A_OIX, B_OIX, "oIX 声明 + (void)oIX（v545 L1207-1208）")

A_OIXB = (
    "    const uint32_t oIXB = cur; cur = ((cur + (uint32_t)(NRC_GM_PLANE ? 0 : (NB * 4)) + 63u) & ~63u);"
    "  // 字节偏移表 ix（仅 B 路）\n"
)
B_OIXB = (
    "    const uint32_t oIXB = cur; cur = ((cur + (uint32_t)(NRC_GM_PLANE ? 0 : (NB * 4)) + 63u) & ~63u);"
    "  // [v549] 保留的空槽（v545 及以前是 ix 槽；不删以保布局不变）\n"
    "    (void)oIXB;                                                               //"
    "   已无消费者 ⇒ 显式标记，避免 -Wunused\n"
)
t = once(t, A_OIXB, B_OIXB, "oIXB 声明（v545 L1209）")

# ---------------------------------------------------------------- 2. 张量视图：换槽 + 删 int64 视图
A_VIEW = (
    "#if !NRC_GM_PLANE\n"
    "    LocalTensor<uint32_t> ix  (TPosition::VECCALC, oIXB, (uint32_t)NB);"
    "   // 字节偏移 e*(DD*4)（Gather 用；uint32 是第 140/144 炮证过的形态）\n"
    "    LocalTensor<int64_t>  ix64(TPosition::VECCALC, oIXB, (uint32_t)(NB / 2));"
    "  // [v429] 同址 64 位视图：一次写两个相邻表项\n"
)
B_VIEW = (
    "#if !NRC_GM_PLANE\n"
    "    // [v549 · 变量①（位置）] 表从 `oIXB` 搬到 `oIX`：两槽同为 `NB*4 B`、都 64 B 对齐 ⇒\n"
    "    //   `oRAW`/`oQY*`/`ubEnd` 一个字节都不动（本包不引入布局副作用，读数可只归因于造表本身）。\n"
    "    //   int64 视图 `ix64` 随变量②一起删掉（向量造表只需 int32 视图）。\n"
    "    LocalTensor<uint32_t> ix  (TPosition::VECCALC, oIX, (uint32_t)NB);"
    "    // 字节偏移 e*(DD*4)（Gather / GatherMask 共用；uint32 是第 140/144 炮证过的形态）\n"
)
t = once(t, A_VIEW, B_VIEW, "ix / ix64 声明（v545 L1243-1245）")

# ---------------------------------------------------------------- 3. ntab 收窄 → 满槽
A_NTAB = (
    "    //   n < NB 的格子上少造 (NB-n) x 2 次。c8 是固定开销格，若其 n < 2048 收益显著。\n"
    "    const uint32_t ntab = (uint32_t)((n < NB) ? n : NB);\n"
)
B_NTAB = (
    "    // [v549] `ntab = min(n, NB)` 的收窄（第 161 炮 v373）在向量造表下**失去意义**：\n"
    "    //   一次 `CreateVecIndex` 写满槽与写窄是同一个常数代价 ⇒ 本包按**满槽 NB 项**写。\n"
    "    //   为什么写满而不写 ntab：`NB ∈ {512, 2048}` 都是 64 的整数倍 ⇒ `calCount` 与 32 B 写粒度\n"
    "    //   永远对齐（不把任意长度喂给真机 API）；多写的项**无消费者**（读点只有 `Gather(...,nvu)` 与\n"
    "    //   `GatherMask(...,nvu)`，`nvu <= min(n-nbase, NB)` ⇒ 读到的下标恒 < min(n, NB)，v373 已立证），\n"
    "    //   且多写的值也全对（块内下标 t 与 n 无关）⇒ 语义超集而非替换。\n"
)
t = once(t, A_NTAB, B_NTAB, "ntab 声明（v545 L1308，注意 F2 的 L1788 逐字相同，必须靠上下文唯一定位）".split("，")[0])

# ---------------------------------------------------------------- 4. 造表循环 → CreateVecIndex + Muls
A_TAB = """#if !NRC_GM_PLANE
    // 字节偏移表（只给 Gather / GatherMask 共用；**保持 uint32 语义**，这是第 140/144 炮真机证过的形态）
    // ===== [v429 · 本包唯一变量] 在 v427「一张表顶两张」之上，再把这张表做成**两项一次 64 位标量写** ==
    //   v427 实测（第 192 炮，08:49:11，8/8 Pass）：c3 92.935 → 85.331（−8.2%），c2 仍 +3.55 µs ⇒ 均分 24.11。
    //   v419 实测（第 191 炮，08:34:38，8/8 Pass）：两张表都做 64 位并写 ⇒ c3 → **81.158（−12.7%）**，均分 24.10。
    //   两条机制作用在**同一处**且都是"少写 SetValue"，量级同源 ⇒ 叠加后每核建表从 **2 x ntab 次** 降到 **ntab/2 次**。
    //   字节等价：oIXB 恒 64 B 对齐；ix64.SetValue(k) 落字节 [8k,8k+8)；UB 小端 ⇒ 低 32 位 = 项 2k、高 32 = 项 2k+1。
    //   ntab 为奇数时最后一项单写（与 v419 同一处理）。
    {
        const uint32_t st = (uint32_t)(DD * 4);
        uint32_t e = 0;
        for (; e + 1u < ntab; e += 2u) {
            const uint64_t lo = (uint64_t)(e * st);
            const uint64_t hi = (uint64_t)((e + 1u) * st);
            ix64.SetValue(e >> 1, (int64_t)((hi << 32) | lo));
        }
        if (e < ntab) { ix.SetValue(e, e * st); }
    }
"""
B_TAB = """#if !NRC_GM_PLANE
    // 字节偏移表（只给 Gather / GatherMask 共用；**保持 uint32 语义**，这是第 140/144 炮真机证过的形态）
    // ===== [v549 · 变量②（形态）] `ntab/2` 次 int64 标量 `SetValue` ⇒ `CreateVecIndex` + int32 `Muls` =====
    //   形态**逐字**抄 `ops/radius/v326-vecgate/op_kernel/radius.cpp` L563-567（第 138 炮，真机 8/8 Pass）：
    //   同一个 `LocalTensor<uint32_t>` 表换 int32 视图、同一个 `DD*4` 步长、同样两道 `PipeBarrier<PIPE_V>`。
    //   逐元素 = `t*(DD*4)`：`t < NB <= 2048`、`DD <= 3` ⇒ 24564 < 2^31 ⇒ int32 精确、无舍入。
    //   历史（v419/v429 的 int64 两项一次写）随本包一并退役，见该包 NOTES 与 v429 的实测读数。
    {
        LocalTensor<int32_t> off32 = ix.ReinterpretCast<int32_t>();
        CreateVecIndex(off32, int32_t(0), (int32_t)NB);
        PipeBarrier<PIPE_V>();
        Muls(off32, off32, (int32_t)(DD * 4), (int32_t)NB);
        PipeBarrier<PIPE_V>();
    }
"""
t = once(t, A_TAB, B_TAB, "GridScan 造表块（v545 L1310-1327）")

# ---------------------------------------------------------------- 5. 断言：只改了该改的
assert t.count("LocalTensor<uint32_t> ix  (TPosition::VECCALC, oIX, (uint32_t)NB)") == 1, "ix 没换到 oIX"
assert t.count("CreateVecIndex(off32, int32_t(0), (int32_t)NB)") == 1, "CreateVecIndex 不是 1 处"
assert t.count("Muls(off32, off32, (int32_t)(DD * 4), (int32_t)NB)") == 1, "Muls 不是 1 处"
assert t.count("ntab") == 16, "剩余 ntab 数量变了（seg 4 + 历史/新注释 9 + F2 3 = 16）：%d" % t.count("ntab")
assert t.count("const uint32_t ntab = (uint32_t)((n < NB) ? n : NB);") == 1, "GridScan 的 ntab 没删掉 / F2 的被误删"
assert t.count("for (; e + 1u < ntab; e += 2u) {                  // 两项一次 64 位标量写") == 1, "F2 的造表被动了"
assert t.count("LocalTensor<int64_t>  ix64(TPosition::VECCALC, oIXB, (uint32_t)(NB / 2));") == 1, \
    "GridScan 的 ix64 视图没删掉 / F2 的被误删：%d" % t.count("LocalTensor<int64_t>  ix64(")
assert t.count("vix64.SetValue") == 1, "seg 臂（v546 的靶子）被动了"
assert t.count("idx.SetValue(e, e * (uint32_t)(DD * 4));") == 2, "两条门控臂的标量表被动了"
assert t.count("(void)oIX;") == 0 and t.count("(void)oIXB;") == 1, "oIX/oIXB 的 -Wunused 标记不对"
assert "NRC_GM_PLANE 0" in t, "NRC_GM_PLANE 默认值变了"

# ---------------------------------------------------------------- 5. 落盘（断言全部通过后才写）
io.open(K, "w", encoding="utf-8", newline="").write(t)

lines_out = lines(t)
k_lines = len(lines_out) - 1


def find(sub, tag):
    hits = [i + 1 for i, ln in enumerate(lines_out) if sub in ln]
    assert len(hits) == 1, (tag, hits)
    return hits[0]


L_OIX = find("字节偏移表 ix 的槽", "oIX 注释")
L_VIEW = find("(TPosition::VECCALC, oIX, (uint32_t)NB)", "ix 声明")
L_CVI = find("CreateVecIndex(off32, int32_t(0), (int32_t)NB)", "CreateVecIndex")
L_MULS = find("Muls(off32, off32, (int32_t)(DD * 4), (int32_t)NB)", "Muls")
L_NTAB = find("`ntab = min(n, NB)` 的收窄", "ntab 注释")

# ---------------------------------------------------------------- 6. NOTES
MD5 = hashlib.md5(t.encode("utf-8")).hexdigest().upper()
NBYTES = len(t.encode("utf-8"))

NOTE = u"""# v549-ubdeep —— 造表：**搬到 `oIX`** + **向量化**（两处一起换）

> **血统** = `ops/radius/v545-segvec2`（kernel md5 `%(SRCM)s`，8/8 Pass，本仓当前最好的一发，均分 21.86）。
> **本包 kernel md5 = `%(MD5)s`**（%(NBYTES)d B / %(NL)d 行）。
> **状态：未发。** 本机无判题额度、无真机、devlab 通道断（见 `build/devlab/notes/PORTAL_STATE.md`）。

---

## §1 一句话

`RadiusGridScan`（c1/c3/c4/c5/c7/c8 的必经之路）在函数序言里造那张 `ix[t] = t*DD*4` 的字节偏移表，
本包把它**从空槽 `oIXB` 搬到空槽 `oIX`**，并**把 `ntab/2` 次 int64 标量 `SetValue` 换成
`CreateVecIndex` + int32 `Muls`**（v326 逐字形态）。两处一起换，**UB 布局与 `ubEnd` 逐字节不变**。

## §2 唯一变量（**两处，缺一不可**）

| # | 变的东西 | v545 | v549 | 行 |
|---|---|---|---|---|
| ① | 表的**位置** | `LocalTensor<uint32_t> ix(..., oIXB, NB)` | 同表 `..., oIX, NB` | L%(LVIEW)d |
| ② | 表的**造法** | `ntab/2` 次 `ix64.SetValue`（int64 两项一次写） | `CreateVecIndex` + int32 `Muls` + 两道 `PIPE_V` | L%(LCVI)d / L%(LMULS)d |

为什么必须写成"两处一起换"而不是只换一处：

* 只换 ①（位置不动形态）：标量表在哪个槽都一样，**判题读数不可能动**（纯 no-op）；
* 只换 ②（形态不动位置）：那就是第 163 炮 `v374-vecidx` 的形态（`oIX` 上向量造表），
  但 v374 造的是**恒等表 `ixs`**，而 `ixs` 在 v427 已被删除、读它的 `GatherMask` 已改吃 `ix`
  ⇒ 今天的"只换 ②"根本不存在（`oIXB` 上的向量造表在本仓从未发过）。
* 两处一起换 = **把 `oIX`（历史 4 发 RE 的那个槽）与向量造表（历史 4 发 RE 的那个形态）同时置入
  一颗今天的内核**。这正是本包要裁决的事：若 8 格有读数 ⇒ 「位置 × 形态」这条账可以重开；
  若 case 1 即 RE ⇒ 这条线**正式封死**（见 §7）。

## §3 为什么不是已封方向（逐条回应 `build/devlab/notes/TABLE_CLOSED.md`）

`TABLE_CLOSED.md` §2 把"向量化造表"标为**永久关闭**（5 发 0 胜，全在 case 1 RE）。本包不是"忘了这件事"，
而是因为那份文件的两条前提现在都变了：

1. **"那个位置本身有毒"的最小内核反证已经做完。**
   `build/devlab/notes/RE_TABLE_PROLOGUE.md` 用 devlab 910B3（CANN 9.2.1、`dav-c220-vec`、
   与判题机同款工具链）造了一个单算子最小内核，结构逐字同 v374 序言：`int32` 表、`TPosition::VECCALC`、
   `NB*4 = 8192 B`、**64 B 对齐**、UB 前置占用 0–160 KB、`blockDim` 1/20/40、`ntab` 8…2048、槽内偏移 0…57344。
   **标量 / `CreateVecIndex` / `ArithProgression` / `Duplicate` 四个原语、两条管道，全部 rc=0、逐元素 verify=PASS。**
   ⇒ 那 5 发的 RE **不是**"某个槽位偏移 + 某个原语"的确定性组合，剩下的差异只可能在那颗 1600 行内核的其余部分。
   ⇒ 该文件 §5 列了三个待验假设，其中两个（`GatherMask` 消费者侧的 S→V 定序、代码体积/布局）**只有在整颗内核里才能判**。
2. **槽的坐标变了。** 5 发里最后那发（v374）的槽是 `oIX`（当时的恒等表 `ixs`），
   而 v427 之后 `ixs` 已删除、`oIX` 成了**纯空槽**；今天这张表在 `oIXB`。
   本包把表搬回 `oIX` ⇒ 同时覆盖"槽坐标"与"原语形态"两个变量，且**布局零位移**（§4）。

**逐字先例（API 层）**：`ops/radius/v326-vecgate/op_kernel/radius.cpp` **L563-567**，
同一颗 910B3 判题机 **8/8 Pass**（2026-11-20 00:37，第 138 炮；sid 记在 `v326-vecgate/NOTES.md`，
本包未发 ⇒ 按台账纪律不引用他人 sid）：

```
{
    LocalTensor<int32_t> off32 = idx.ReinterpretCast<int32_t>();
    CreateVecIndex(off32, int32_t(0), (int32_t)VEC_CH);
    PipeBarrier<PIPE_V>();
    Muls(off32, off32, (int32_t)(DD * 4), (int32_t)VEC_CH);
    PipeBarrier<PIPE_V>();
}
```

本包的 L%(LCVI)d/%(LMULS)d 与它**逐字同形**（只把 `VEC_CH` 换成 `NB`；`NB ∈ {512,2048}`，
都是 64 的整数倍，与 `VEC_CH = 1024` 同一类常量，不把任意长度喂给真机 API）。
`Cast` 半分不用（本仓 `Cast` 只有 half↔float，v544 是编译错误实证）。

## §4 安全性（四条可证，缺一不敢发）

1. **UB 布局零位移（实测，不是手算）**：`build/_v549_ubend.py` 在两颗内核的 `ubEnd` 之后插一条 `fprintf`
   打出 `(ubEnd, oIX, oIXB)`，同一组形状各跑一遍：

   | 形状（判题反解） | v545 | v549 |
   |---|---|---|
   | `d=3 fp32 n=1025 k=32`（c1） | `(92 480, 41 280, 49 472)` | 同 |
   | `d=3 fp16 n=1025 k=32`（c7） | `(104 768, 41 280, 49 472)` | 同 |
   | `d=3 fp16 n=2048 k=64`（c3 档） | `(104 768, 41 280, 49 472)` | 同 |
   | `d=2 fp16 n=1025 k=8`（c8） | `(82 368, 33 152, 41 344)` | 同 |
   | `d=2 fp32 n=1025 k=8`（NB=512，c6 档） | `(24 832, 8 384, 10 432)` | 同 |

   ⇒ 互换占用方**没有移动任何一个后续偏移**（`oRAW`/`oRAWH`/`oQY*`/`ubEnd`/`oW0`/`wEnd`）⇒ 本包读数可只归因于造表本身。
   `ubEnd` 最大 104 768 B ≪ 188 KB 闸（这条同时说明 GridScan 恒返回 true，是 A 包被否的结构性原因，见 v548 复核）。
2. **不越出槽**：向量写按 32 B 上取整，`calCount = NB` 且 `NB` 是 64 的整数倍 ⇒ 恰好写 `NB*4`（8192 / 2048 B），
   起点 `oIX` 实测 **41 280**（d=3）/ **33 152**（d=2 NB=2048）/ **8 384**（NB=512），全部 `%% 64 == 0`
   ⇒ 写区恒等于槽，**一个字节都不越界**。
3. **表尾垃圾项恒不被读**：读点只有 `Gather(c0/c1/c2, raw, ix, ...)` 与 `GatherMask(sel, ix, ...)`，
   长度 `nvu <= min(n-nbase, NB)` ⇒ 读到的下标恒 `< min(n, NB) <= NB`（v373 已立此证）。
4. **定序**：造表块后紧跟原有的 `PipeBarrier<PIPE_ALL>()`（v545 L1329，本包未动），
   再进 `qbase` 分块循环读它 ⇒ V→S/MTE 定序与原标量版同强度。

## §5 预期与判据

| 项 | 内容 |
|---|---|
| 机制 | 每核建表从 **`ntab/2` 次标量 `SetValue`**（n≥NB 时 1024 次，`ntab=1024` 时 512 次）降到 **2 条向量指令** |
| 参照价 | 标量 `SetValue` ≈ 4~10 ns/项（`TABLE_CLOSED.md` §0）⇒ n=2048 档 **4~10 µs**、n=1024 档 **2~5 µs**（每核） |
| 目标格 | **c3**（最高一档 `t/tbest` 反而只有 2.03×，且 `n` 量级最大 ⇒ 造表占比最大）；c1/c7 次之 |
| 判据 | 首格有读数（不 RE）**且** c3 至少掉 **2 µs** ⇒ 赢；c1/c7 各掉 ≥2 µs ⇒ 均分可期 +1 以上 |
| 反向判据 | **case 1 即 RE ⇒ 这条路（位置 × 形态）正式封死**，按任务卡把结论**追加**进 `build/devlab/notes/PORTAL_STATE.md`（只追加，不覆盖） |

## §6 本地门禁读数（本机跑，未上机；`_suite_vec` 只证语义，不是性能证据）

| 闸 | 命令 | 结果 |
|---|---|---|
| ① 语义双列对拍 | `_suite_vec.py v549-ubdeep` | **PASS 29/29**（A 列不定义 `RADIUS_HAVE_VEC` = 逐查询标量链；B 列定义 = 向量臂；逐字节相同） |
| ② seg 多批对拍 | `_suite_seg.py v549-ubdeep` | **PASS 8/8**（7 格 B 列真执行 `GatherMask`：gmsk 44/45/94/41/40/43/2330；`seg-n1024-f16-k16` 的 gmsk=0 ⇒ 该格 A==B 无信息量，脚本自己打了警告） |
| ③ 上传面/闭包 | `_segchk_pkg.py ops/radius/v549-ubdeep` | **PKG OK**（4 个上传文件；12 个 tiling 成员在 kernel/host/结构体三处一致） |
| ④ 布局零位移实测 | `_v549_ubend.py` | **IDENTICAL ×5 形状**（`(ubEnd, oIX, oIXB)` 三元组与 v545 逐值相同，见 §4） |

**负控制（证明新路真被执行，不是被死代码吞掉）**：把 `Muls` 步长 `(int32_t)(DD * 4)` 改成 `(int32_t)(DD * 4 + 4)`
⇒ `_suite_vec` **FAIL 20/29**，红格与首个差异偏移：
`n256-d2-k8`(4) / `n1025-d2-k8`(6) / `n1025-d3-f16-k32`(4229) / `n2048-d2-k8`(28) / `n2049-d2-k16`(54) /
`n4097-d2-k8`(6) / `n4097-d2-f16-k8`(6) / `n4097-d3-k64`(965) / `n16385-d2-k32`(25) / `dense-d2-n4097`(721) /
`dense-d3-n1025`(2253) / `dense-f16-d2-n4097`(719) / `fullk8-d2-n4097`(155011) / `fullk64-d3-n1025`(256973) /
`ign-d2-n1025`(8) / `ign-d3-n1025-f16`(149) / `f16-d3-n4097-k32`(293) / `f16-d2-n2049-k4`(17) /
`packmix-d2-n4097`(16) / `packofl-d2-n4097`(1429)。
绿的那 9 格是 GridScan 在该形状上没接管（F2 桶臂接走 / 或该格本来就落到压缩或回绕支）。
⇒ 20 个格子对这张表的**每个字节**都敏感 ⇒ 新路一定被执行、且是输出差异的唯一来源。
**还原后 md5 复算 = `%(MD5)s`，与负控制之前逐字节相同。**

**体积账**：内核 155 962 B → **156 485 B（+523 B，几乎全是注释）**；可执行体是"−6 行 `SetValue` 循环 + 2 条向量指令"。
按第 164 炮的实测税率（0.005 µs/KB）这笔体积应罚 ≈ 0 µs ⇒ 不触碰"净体积必须 ≈0"那条发炮门禁。

## §7 已知残余风险（诚实清单）

1. **位置风险未被消除**：`RE_TABLE_PROLOGUE.md` 只证明了"最小内核不崩"，**没有**证明"这颗内核不崩"。
   5 发 0 胜是硬事实，本包的先验胜率并不高——它的价值在于**一次性把两个变量同时钉死**，
   无论正负都能结案（这正是 `TABLE_CLOSED.md` 缺的那一步：那里只有"位置有罪"的归纳，没有整核裁决）。
2. **前提订正（重要）**：任务卡里「`SEGV_OIX=41248` 上 `CreateVecIndex`+int32 `Muls` 已经真机过了」**不成立**。
   v545 在 `SEGV_OIX` 上用的是**标量** `vix64.SetValue`（v545 L398-408）；v545 全文 `CreateVecIndex` **0 处活调用**
   （只在 L761/L1298 注释里），所有 `Muls` 都是 `float` 版（L834/L1022）。矢量版在 `v546-segvec-idx`（**未发、在队列里**）。
   ⇒ 本包的 API 逐字先例只有 v326（门控臂内），**"`oIX` + 向量造表"在本仓从未上过任何一次真机。**
3. **`ntab` 收窄被撤销**：v373 的 `min(n,NB)` 收益在向量化下为 0（常数代价），本包按满槽 `NB` 写。
   若将来回到标量造表，必须把收窄一起还原，否则 n<NB 的格子会多写 `NB-n` 项。
4. **F2 与 seg 两张表未动**：`RadiusBucketScan`（F2）与 `RadiusScanQuery`（seg）各自的造表仍是标量
   ⇒ 若本包在 c3 上赢，下一发才是把同一形态推给它们（一发一件，不合并）。

## §8 复核命令

```
python -X utf8 -B build\\_suite_vec.py v549-ubdeep      # 语义：向量臂 ≡ 标量链（29 格逐字节）
python -X utf8 -B build\\_suite_seg.py v549-ubdeep      # seg 多批（8 格逐字节）
python -X utf8 -B build\\_segchk_pkg.py ops/radius/v549-ubdeep   # 上传面 4 文件 / tiling 成员 / 头闭包
python -X utf8 -B build\\_v549_ubend.py                  # 布局零位移：(ubEnd,oIX,oIXB) 对 v545
python -X utf8 -B build\\_mk_v549.py                    # 重建（幂等）+ 打印 KERNEL_MD5
```

## §9 读数

**未发。sid = 未发。** 真机与判题平台在本轮都不可达（无 NPU、无额度、devlab 通道 401），
本包任何时间/收益预期一律是**预期值 + 依据 + 反证条件**，不是实测。

- 唯一变量行号（v549-ubdeep/op_kernel/radius.cpp）：
  ① **位置** L%(LOIX)d（`oIX` 承接表槽，`(void)oIX` 摘掉）+ L%(LVIEW)d（`ix` 由 `oIXB` 改指 `oIX`，`ix64` 视图删除）；
  ② **形态** L%(LCVI)d（`CreateVecIndex`）/ L%(LMULS)d（int32 `Muls`）+ 两道 `PIPE_V`；`ntab` 收窄在 L%(LNTAB)d 处撤销（满槽写）。
- 负控制红格：见 §6（20/29，含 d2/d3、fp32/fp16、dense/fullk/packmix）。
- 三闸：见 §6（29/29、8/8、PKG OK）。
- 「能不能只凭本机证据发」：**不能**。本机三闸只证"语义不错、新路真跑"，
  **不证工具链合法性**（`shim2dt.h` 是自写 shim，`CreateVecIndex` 的真机签名只有 v326 那处旁证），
  也不证性能。要发必须先有一次真机 `rc=0` + OUTBIN 对拍（`AGENTS.md` 第 171/172 炮之后的新纪律：
  双门全绿仍判负出现过一次，此类改动上机前必须真机对拍）。
"""

NOTE = NOTE % {
    "SRCM": SRC_MD5,
    "MD5": MD5,
    "NBYTES": NBYTES,
    "NL": k_lines,
    "LVIEW": L_VIEW,
    "LCVI": L_CVI,
    "LMULS": L_MULS,
    "LOIX": L_OIX,
    "LNTAB": L_NTAB,
}
assert not re.search(r"\b[0-9a-f]{24}\b", NOTE), "NOTES 里出现 24 位 hex"
assert not re.search(r"\b[0-9A-F]{24}\b", NOTE), "NOTES 里出现 24 位 hex（大写）"
io.open(os.path.join(DST, "NOTES.md"), "w", encoding="utf-8", newline="").write(NOTE)

raw = io.open(K, "rb").read()
print()
print("KERNEL_MD5=%s" % hashlib.md5(raw).hexdigest().upper())
print("KERNEL  %d B / %d lines" % (len(raw), k_lines))
print("NOTES   %d B" % len(NOTE.encode("utf-8")))
print("行号  oIX注释=%d  ix声明=%d  CreateVecIndex=%d  Muls=%d  ntab注释=%d"
      % (L_OIX, L_VIEW, L_CVI, L_MULS, L_NTAB))
print("DST =", DST)

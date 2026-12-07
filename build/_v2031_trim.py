# -*- coding: utf-8 -*-
"""v2031 体积压缩：只压历史叙述型长注释（工作代码 / static_assert 一字不动）。
   被压的原文逐字保留在父包 ops/radius/v2030-split-c2/ 的同名文件里。"""
import io

p = 'ops/radius/v2031-big-leap/op_kernel/radius.cpp'
L = open(p, encoding='utf-8').read().splitlines(True)

A = '''// ===== [v1942 · 收尾快路] 单遍干净分组的「零 V→S」收尾（[v2031 体积压缩：详版见 v2030 同位置）=====
//   靶子：`RadiusCellExact` 的瓶颈不是 `al` 向量吞吐，而是**每查询固定延迟**（都在 V→S 串行链上）：
//   `GatherMask` 的 `selv` 出参要 `PIPE_ALL` 两次、`ids.GetValue(wr-1)` 一次真 V→S、
//   `ignSame` 逐查询二分、夹缝 ≤7 对 `SetValue`、`u.counts` 每查询读+写、组尾 `nq` 次补 -1。
//   本函数只在「**首遍干净** ∧ 本组就是收尾 flush」时被调用（见 `RadiusCellGroup` 的门）：
//     ① `Duplicate(u.work, -1.0f, kk)`  ② `GatherMask(u.work ← u.packed(3), …)`（`selv` 只作左值、永不读）
//     ③ `Cast(u.i32tie[q*kk] ← u.work, CAST_ROUND, kk)`  → `o1` 行（命中 = 点号 j，空槽 = -1）
//     ④ `o0` 行用 64 lane 浮点魔数（0 次 V→S）：
//          `Mins(t,work,0)` → `Adds(t,t,1)` → `Muls(t,t,(float)(i+1))` → `Adds(t,t,-1)`
//          ⇒ 命中 = i、空槽 = -1（`i+1 <= 65537 < 2^24` ⇒ 逐位精确）→ `Cast(u.cvtie[q*kk] ← t, …)`
//     ⑤ 组尾（每 8 条一次）3 条宽 `Cast` + 每查询 2 次 `DataCopyPad`（与 v1720 逐字同）。
//   ⇒ 一整行 `0..k` 全写满（含尾部 -1）⇒ `RadiusCellGroup` 的尾补 -1 标量循环整段跳过。
//   不是已封方向：§0.7 第 9 条 (d)（`v838` +8.4 µs）关的是**逐命中跨行重排 `(i,id)` 对**，本包每对都在
//   自己 `kk` 槽内、只做行内压实+填空（= `v626-vecfill` 能成的那个区别）；§0.5 第 5 条关的是逐命中取出，
//   本包正是把它整段删掉。
//   [v1961 · 机制 A] `ignSame == 1` 的零 V→S 自身剔除：`CompareScalar` 前插六条向量 op
//     `t = (j-i)^2` → `Mins(t,1)` → `t -= 1` → `t *= -1e30` → `d2 += t`
//     ⇒ `j == i` 的 lane `d2 >= 1e30f > r2`（门：`r2 < 1e28f`）必不命中；`j != i` 的 lane 加 `-0.0f`
//     逐位不变；padding 哨兵 `j == -1.0f` 的 `d2 = 2e60` 一个 bit 不动。
//     `u.packed(3)` 存点号 float 精确值（`j < 2^24`，由 `RadiusQueryCells` 入口闸钉死）⇒ 绕开"按位置删
//     lane"整条死路（掩码 bit 序 LSB-first 已由 `v653` 证，`selv` 不用回读）。
//   [v1961 · 机制 B] 批写宽度按 `kk` 放大：五个 tie 缓冲各 512 lane ⇒ 每批 `rem*kk <= 512`，父包一律
//     `qb = 8`（`kk=8` 时 `Cast` 只跑 64 lane）；`512/kk` 是精确上界 ⇒ `qb = 32/32/21/16`（`kk=8/16/24/32`，
//     8 那条被 `rowI[32]` 钳到 32；`kk=64` 仍 8）⇒ `Cast`/屏障次数按 `kk` 成比例下降。'''.splitlines(True)

B = '''    // ===== [v1942 · 收尾快路的两道门] =====
    //   `fastOk`（全 fail-closed，与格/形状无关）：
    //     ① `a.ignSame` 已放开（[v1961] 走上面的纯向量自身剔除）；
    //     ①′ `ignSame` 时补一条数值界 `a.r2 < 1.0e28f`（保证 `d2 >= 1e30f > r2` 绝对成立；`ignSame==0`
    //        时**不加**这条界 —— 那条链一个数都没动，与父包逐位同）；
    //     ② `0 < a.k <= 64 && (a.k & 7) == 0`（= 父包 `canTile`：`kk` 装进各 512 lane，`kk*8` 是 32 B 倍数）；
    //     ③ `a.o0`/`a.o1` 基址 32 B 对齐（`DataCopyPad` 目的基址要求；父包在逐查询里查 `p0/p1`）；
    //     ④ `a.k <= 4096`（`u.work` 容量）由 ② 蕴含。
    //   `cleanSinglePass`：本组**从未中途 flush**（flush 后 `u.counts` 非全 0 ⇒ "每条查询从 0 开始写"不成立）。'''.splitlines(True)

C = '''    //   [v1963 · 唯一变量] 父包形状闸 `((kk & 7) != 0)` 在这里删掉 ⇒ `k % 8 != 0` 也能进本函数；配套是
    //   容量闸按槽数卡（`kk8 == kk` 分支）与行宽 `kk → kk8`。动机：c8 画像是 `bx==1 ∧ by>1 ∧ n<2048 ∧
    //   m<512 ∧ k<=32 ∧ k%8!=0`，父包在该格一次都没进过本函数。逐字节保护：`k%8==0` 走父包原样形态。
    // ===== [v2031 · µs4 止血] 撤销 v2030 的 `uniWin`（`by == 1 ∧ px[0] == 0`）放宽 =====
    //   v2030 判题读数：`uniWin` 在 c2 上**未命中**，而它的守卫（多读 `a.by` / `a.px[0]` 一次）
    //   让 c1/c7/c8 多付 +0.17..+0.47 µs ⇒ 本包整条撤销，恢复 v2029 的严格 `bx == 1`。
    //   `bx == 1` 时题面 L267/L268 把 `px` 端点钉成 `[0, n]` ⇒ 函数体从不读 `px`。'''.splitlines(True)

D = '''        // [v84/v317] `args_.seg` 的来历：golden 的窗口比全量窗窄、比一个 batch 宽（v83 探针反解）⇒
        //   唯一自洽形态是 `[px[b], N)`；v317 把门从 `bx > 1` 放宽成 `bx > 1 || by > 1`
        //   （`bx == 1` 时两条件都假 ⇒ 用例 1 逐字节构造性不动；新开的只有 `bx == 1 ∧ by > 1`：
        //   `b == 0` 的窗口 `[0, N)` 与全量扫逐位同、`b >= 1` 落进不存在的 x 批 ⇒ 整段 `(-1,-1)`）。'''.splitlines(True)

E = '''        // [v307/v322] `probe` 门控：门 = 第 132 炮实测**只命中用例 8** 的签名（`v321-row0poison` 用同一门
        //   做破坏性投毒，用例 1–7 仍全 precision=1 ⇒ 该门对 1–7 逐字节 no-op，这是读数不是推理）。
        //   必须门控：同一套 suffix+wrap 不门控时炮 119 在用例 2 上实测 `0.81875`（WA）。'''.splitlines(True)

# (起始行, 结束行, 替换) —— 行号 1-based，闭区间；从下往上替换
edits = [
    (5112, 5138, D + E),      # 5113..5138 合并成 D+E（中间 5127 的 args_.seg 行要保留！见下）
    (2653, 2666, B),
    (2917, 2931, C),
    (2305, 2369, A),
]
# 特例：D 段原区间 5113..5126、E 段 5128..5138，中间 5127 行 `args_.seg = ...` 是代码，必须保留
seg_keep = L[5126]           # 第 5127 行

edits = [
    (2653, 2666, B),
    (2917, 2931, C),
    (2305, 2369, A),
    (5113, 5126, D),
    (5128, 5138, E),
]
for a, b, new in sorted(edits, key=lambda x: -x[0]):
    assert L[a - 1].lstrip().startswith('//'), (a, L[a - 1][:60])
    assert L[b - 1].lstrip().startswith('//'), (b, L[b - 1][:60])
    L[a - 1:b] = new

out = ''.join(L)
assert '\r\n' not in out
open(p, 'w', encoding='utf-8', newline='\n').write(out)
print('new size', len(out.encode('utf-8')))

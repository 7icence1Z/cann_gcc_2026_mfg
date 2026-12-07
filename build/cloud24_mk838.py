# -*- coding: utf-8 -*-
"""生成 v838-nodry（删掉 v817 的「干跑校验」标量循环）与其反向验证包 v838b-sabotage。

## 血统与做法
**整目录复制 `ops/radius/v817-f2i`**（md5 `F74359088B773D3D0606A139C0D34505`，165080 B，8/8 Pass、
判题 precision 1 无 RE）⇒ `ops/radius/v838-nodry`，只改 `op_kernel/radius.cpp` 三处客户端代码：
  ① 删 `RadiusCellExact` 里「① 探前缀 / ② 非纯前缀标量压缩」两个循环（每行 ~37 次 `GetValue` 的 V→S 阻塞读）；
  ② 把 `if (pure) { … }` 的分支壳去掉（现在恒真）；
  ③ 守卫加 `!a.ignSame`（fail-closed：开了自剔除就退回原标量路径）。
每个锚点 `assert count == 1`，产出 assert 无 `\r\n`，最后打印 md5 + 字节数。

## 为什么删了还对（写进 NOTES，可复核）
`ids[0..nh)` 里的 `-1` 只可能是**候选表尾部哨兵**（`packed(3)[end,used)`）被掩码挑中，
而它在 gather 输出里**必然排在所有真 id 之后**（`GatherMask` 按源 lane 升序压实）。
调用方 `RadiusCellGroup` 末尾按 `counts[q]` 把 `[counts,k)` 填 `-1`
⇒ 「真 id + 尾部 -1」与「真 id + 调用方 -1」**逐字节相同** ⇒ 哨兵是自愈的，不需要逐条判。

## --sabotage
`ops/radius/v838b-sabotage`：把 `Duplicate(u.i32,(int32_t)i,nacc)` 换成 `i+1000000`
⇒ 写出的 row0 全错 ⇒ `build/_suite_cells.py` 必须 FAIL（证明新路径真被执行）。

用法:
    python -X utf8 -B build/cloud24_mk838.py
    python -X utf8 -B build/cloud24_mk838.py --sabotage
"""
import hashlib
import io
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
SRC_PKG = 'v817-f2i'
SRC_MD5 = 'f74359088b773d3d0606a139c0d34505'
SRC_BYTES = 165080
KERNEL_REL = os.path.join('op_kernel', 'radius.cpp')

# ---------------------------------------------------------------- 锚点 1：删「探前缀 + 非纯前缀压缩」
PROBE_OLD = '''                // ① 探前缀：有效 id 必须全在失效 id 之前（候选表尾部的 -1 与 slab 尾部填充 lane
                //   都在末尾）且 `ignSame` 下不能有自命中，否则要做压缩。
                int nacc = 0;
                bool pure = true;
                bool seenBad = false;
                for (int j=0; j<(int)nh && nacc<kk; ++j) {
                    float v = ids.GetValue(j);
                    if (v >= 0.0f) {
                        if (seenBad || (a.ignSame && (int)v == i)) { pure = false; break; }
                        ++nacc;
                    } else {
                        seenBad = true;
                    }
                }
                // ② 非纯前缀 ⇒ 标量压缩，但只把命中攒进 UB（不写 GM）。
                if (!pure) {
                    nacc = 0;
                    for (int j=0; j<(int)nh && nacc<kk; ++j) {
                        float v = ids.GetValue(j);
                        if (!(v >= 0.0f)) { continue; }
                        int id = (int)v;
                        if (a.ignSame && id==i) { continue; }
                        u.o1row.SetValue((uint32_t)nacc, (int64_t)id);
                        ++nacc;
                    }
                }
'''

PROBE_NEW = '''                // ===== [v838 · 本包唯一机制变量] 干跑校验整段删除 =====
                //   旧写法：每行最多 `kk`(≤256) 次 `ids.GetValue(j)` 的 V→S 阻塞读，逐条判 `v>=0`
                //   与 `ignSame`，只为了把「纯前缀」认出来。删掉后直接 `nacc = min(nh, kk)`。
                //   为什么等价（哨兵自愈）：`ids[0..nh)` 里的 `-1` 只可能来自候选表尾部哨兵
                //   `packed(3)[end,used)`；`GatherMask` 按源 lane 升序压实 ⇒ 这些 `-1` 必然排在
                //   所有真 id **之后**；调用方 `RadiusCellGroup` 末尾按 `counts[q]` 把 `[counts,k)`
                //   填 `-1` ⇒ 「真 id + 尾部 -1」与「真 id + 调用方 -1」逐字节相同。
                //   `nh` 由 `GatherMask` 直接给出（一次 V→S），不需要任何逐条读。
                //   `ignSame` 不在本路径（守卫已 `!a.ignSame`，fail-closed）。
                const int nacc = ((int)nh < kk) ? (int)nh : kk;
'''

# ---------------------------------------------------------------- 锚点 2：去掉 `if (pure)` 壳
PURE_OLD = '''                    if (pure) {
                        PipeBarrier<PIPE_V>();
                        Cast(u.i32b, ids, RoundMode::CAST_ROUND, nacc);
                        PipeBarrier<PIPE_V>();
                        Cast(u.o1row, u.i32b, RoundMode::CAST_NONE, nacc);
                    }
'''
PURE_NEW = '''                    PipeBarrier<PIPE_V>();
                    Cast(u.i32b, ids, RoundMode::CAST_ROUND, nacc);
                    PipeBarrier<PIPE_V>();
                    Cast(u.o1row, u.i32b, RoundMode::CAST_NONE, nacc);
'''

# ---------------------------------------------------------------- 锚点 3：守卫加 !a.ignSame
GUARD_OLD = '        if (last && count == 0 && (int)a.k <= 256) {\n'
GUARD_NEW = '        if (last && count == 0 && !a.ignSame && (int)a.k <= 256) {\n'

# ---------------------------------------------------------------- 锚点 4：哨兵 lane 毒化（删干跑循环的**前提**）
SENT_OLD = '        for (int j=end; j<used; ++j) { u.packed(3).SetValue(j,-1.0f); }\n'
SENT_NEW = (
    '        for (int j=end; j<used; ++j) { u.packed(3).SetValue(j,-1.0f); }\n'
    '        // [v838 · 配套前提] 哨兵 lane 必须过不了掩码：`packed(0)` 尾巴毒成 3.4e38\n'
    '        //   ⇒ `(3.4e38-ys)` 平方溢出成 `+inf` ⇒ `dist <= r2` 恒假 ⇒ 哨兵进不了 `ids`。\n'
    '        //   否则 fast path 会给哨兵槽写 `(o0=i, o1=-1)`，而调用方填 `(-1,-1)` ⇒ 稀疏行尾部不一致\n'
    '        //   （v838 第一版就是这么 5/8 FAIL 的）。与 `u.packed(3)` 那行同形态（`SetValue`，零新 API）。\n'
    '        for (int j=end; j<used; ++j) { u.packed(0).SetValue(j, 3.402823466e38f); }\n')

# ---------------------------------------------------------------- 反向验证
SAB_OLD = '                    Duplicate(u.i32, (int32_t)i, nacc);\n'
SAB_NEW = ('                    Duplicate(u.i32, (int32_t)(i+1000000), nacc);   '
           '// ← 故意写坏：row0 全错\n')

NOTES = '''# @PKG@ —— 删掉 v817 的「干跑校验」标量循环

**血统**：整目录复制自 `ops/radius/@SRCPKG@`（md5 `@SRCMD5@`、@SRCBYTES@ B，8/8 本地 Pass、
判题机 precision 1 无 RE，`Cast<float→int32>` 真机可用已证）。
本包内核 md5 **`@MD5@`**、**@BYTES@ B**（@DIFF@ B）。
**状态：未发炮**，无 sid；所有 µs 都是 `[UNVERIFIED]` 推算。

## 唯一变量（具体到行）
`op_kernel/radius.cpp` **L@L0@–L@L1@**（`RadiusCellExact` 的 fast path 开头）+ **L@L2@–L@L3@**（`if (pure)` 壳）
+ **L@L4@**（守卫加 `!a.ignSame`）+ **L@L6@**（`RadiusCellGroup` 哨兵 lane 毒化，见论证 6）：

| | 旧（v817） | 新（本包） |
|---|---|---|
| 每行代价 | `min(nh,k)` 次 `ids.GetValue(j)` = **V→S 阻塞读**（判题密度 ≈37 次/行） | **0 次**（`nh` 已由 `GatherMask` 一次给出） |
| 前缀判定 | 两段标量循环（探前缀 + 非纯前缀压缩） | `const int nacc = min((int)nh, kk)` |
| `ignSame` | 循环内逐条 `(int)v == i` 判 | 守卫 `!a.ignSame` ⇒ 开了就整段退回原标量路径（fail-closed） |
| 哨兵 lane | 靠逐条 `v>=0` 判掉 | 每格 ≤7 次 `SetValue` 把 `packed(0)` 尾巴毒成 `3.4e38`（⇒ `dist=+inf` 过不了掩码） |

## 为什么删了仍然逐字节等价（6 条论证）
1. **`-1` 只可能出现在 gather 输出末尾**：`ids` 是 `packed(3)[0..used)` 被掩码压实的产物；
   真 id 全在 `[0,end)`，`-1` 哨兵只写在 `[end,used)`（≤7 个 lane，`used=(end+7)&~7`）。
   `GatherMask` 按**源 lane 升序**压实 ⇒ 哨兵必然排在所有真 id 之后。
2. **调用方本来就填 `-1`**：`RadiusCellGroup` 末尾 `for j in [counts[q], k): o0=o1=-1`。
   而 `counts[q] = nacc = min(nh,kk)`，真 id 在 `[0, min(m,kk))`（m = 真实命中数 ≤ nh）
   ⇒ 哨兵落进的槽位**正好就是**本该填 `-1` 的槽位 ⇒ 逐字节相同。
3. **`nh ≥ m`**：`m` 个真命中一定通过掩码（它们的 `dist ≤ r2` 本来就成立）⇒ 不会漏命中。
4. **`count == 0`（前缀条件）在判题形状下恒成立**：cells 臂每格候选 ≈ `n/nc`（c4 ≈ 250、c5 ≈ 760）
   远小于 `packet = 2048` ⇒ 每格只 flush 一次 ⇒ 该行的命中只可能写在这一次 flush 里。
   这一条只是"fast path 能触发"的前提，不满足就退回标量路径（守卫里写着）。
5. **`last`（最后一 slab）** 保证候选已齐；`pending += (nacc<kk)` 与标量路径的
   `pending += count<a.k` 在最后一 slab 上同效（此后 slab 循环本来就结束）。
6. **哨兵 lane 必须过不了掩码（本包第二处改动，是删除的前提）**：只把哨兵写成 `-1` 不够 ——
   fast path 对**每一个** gather 出来的 id（含哨兵）都写 `o0=i`，于是哨兵槽会变成 `(i,-1)`，
   而标量链 A 在那里写 `(-1,-1)`。**实测证据**：不做毒化的第一版在 `_suite_cells.py` 上
   5/8 FAIL（`c4like-k64`/`k128`/`d3-k32`/`c5like-f16-k64`/`f16-d2`），而
   `dense64`（行满）/`k8`/`ign-k16`（不走本路径）三个 PASS —— 与"只有稀疏行的尾槽会踩到"完全吻合。
   毒化后 `(3.4e38-ys)²` 溢出成 `+inf` ⇒ 哨兵不进 `ids` ⇒ `nh` 恰等于真命中数。

## fail-closed 守卫清单（任何一条不满足 ⇒ 走原标量路径，语义逐字节不变）
`last && count == 0 && !a.ignSame && (int)a.k <= 256` ＋ 两个目标基址 32 B 对齐（`p0/p1 & 31 == 0`）
＋ `nacc > 0` 才发 DMA（`nacc == 0` ⇒ 不写 GM、`counts[q]=0`，由调用方填满 `-1`）。

## 为什么不是已封方向
- 不是「造表向量化」（§0.5 第 1 条 4/4 RE）：没新增任何 int32 向量算术，`Cast` 顺序**逐字照抄 v817**。
- 不是「写端攒批/窗口化」（§0.5 第 4、§0.7 第 3 条）：落盘路径与 v817 一字不差（仍是 2×`DataCopyPad` + `MTE3_V`）。
- 不是「屏障/flush」（§0.5 第 3 条）：`PipeBarrier` 条数与位置不变。
- 纯删除：净 **@NET@ 行代码**，体积 @DIFF@ B ⇒ 不触发「加代码税」。

## 预期增益（`[UNVERIFIED]`，写法 = 依据 + 反证条件）
依据：`v835-probe-nostore`（只删两行标量 GM 存）判题 c4 `659.090 → 641.510`（−2.7%）、c1/c2/c3 同向 −2~3%
⇒ **写回段实测只值 ≈2%**，`DECOMP` 的 56% 口径作废。既然写回只有 2%，cells 臂剩下的钱在
「精确复核 18% + 建候选 26%」里，而 **v817 的干跑循环**是精确复核段里唯一每行 37 次的
`GetValue` V→S 阻塞读链（≈24 cycle/次 ⇒ ~900 cycle/行）。判题 c4 每核每格 ~150 行
⇒ 数十万 cycle 级。
- **c4 `659 → ~530 µs（−19%）`**、**c5 `312.7 → ~255 µs（−18%）`**、c6 不进 cells 臂 ⇒ **不动**。
  c1/c2/c3/c7/c8 走 grid/标量臂 ⇒ 不动（`RadiusQueryCells` 前置门也不变）。
- 反证条件：若 c4 只掉 <3%，说明 `GetValue` 链不是瓶颈（V→S 已被 `GatherMask` 的 `nh` 摊掉）⇒ 本机制作废。

## 预登记判据（先写死，按它回滚）
1. `build/_suite_vec.py` ⇒ **`RESULT: PASS (0 / 29)`**；`build/_suite_cells.py` ⇒ **`RESULT: PASS (0 / 8)`**。
   ⚠️ 两个套件只证**语义**，不证并发/对齐/性能；**不许**把 PASS 说成"真机可用"。
2. 反向验证：`ops/radius/v838b-sabotage`（同生成器 `--sabotage`，只把 `Duplicate` 的 `i` 换成 `i+1000000`）
   必须让 `_suite_cells.py` **FAIL**。FAIL 不了 ⇒ 新路径没被执行 ⇒ 本包 PASS 是假读数，整包作废。
3. 发炮读数：**c4 ≤ 560 µs 才算兑现**；`> 620 µs` ⇒ 回滚，不叠加第二发。
4. 若 **Runtime Error** ⇒ 立刻回滚（最可疑点：`nacc` 非 8 倍数时 `DataCopyPad(nacc*8)` 与
   `Cast(...,nacc)` 的尾部 32 B 粒度；这两处在 v817 里本就是按 `nacc` 变量写的，只是如今 `nacc` 不再恒等于命中数）。
'''

NOTES_SAB = '''# @PKG@ —— **反向验证包，绝不许发炮**

**血统**：同 `ops/radius/v838-nodry`（同一生成器 `--sabotage`），内核 md5 `@MD5@`、@BYTES@ B。
**唯一差别**：`op_kernel/radius.cpp` L@L5@ 的 `Duplicate(u.i32,(int32_t)i,nacc)` ⇒ `(int32_t)(i+1000000)`
⇒ fast path 写出的 row0 全错。

**用途**：证明 `build/_suite_cells.py` 真能抓到 v838 新增/保留的这条 fast path。
- 本包 FAIL 且 `v838-nodry` PASS ⇒ 新路径确实被执行。
- 本包也 PASS ⇒ 该路径没进本地门禁 ⇒ `v838-nodry` 整包作废。

**状态：未发炮**（也不许发）。期望判读：`_suite_cells.py` = FAIL。
'''


def md5(b):
    return hashlib.md5(b).hexdigest()


def write_text(path, text):
    out = text.encode('utf-8')
    assert b'\r\n' not in out and b'\r' not in out, '%s 产出里有 CR' % path
    with open(path, 'wb') as f:
        f.write(out)


def block_lines(text, needle):
    i = text.index(needle)
    return text.count('\n', 0, i) + 1, text.count('\n', 0, i + needle.count('\n')) + 1


def build(dst_pkg, sabotage):
    src = os.path.join(ROOT, 'ops', 'radius', SRC_PKG)
    dst = os.path.join(ROOT, 'ops', 'radius', dst_pkg)
    assert dst_pkg in ('v838-nodry', 'v838b-sabotage'), dst_pkg

    with open(os.path.join(src, KERNEL_REL), 'rb') as f:
        raw = f.read()
    assert len(raw) == SRC_BYTES, len(raw)
    assert md5(raw) == SRC_MD5, md5(raw)
    text = raw.decode('utf-8')
    assert '\r' not in text

    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst)

    for old, new, tag in ((PROBE_OLD, PROBE_NEW, 'probe'), (PURE_OLD, PURE_NEW, 'pure'),
                          (GUARD_OLD, GUARD_NEW, 'guard'), (SENT_OLD, SENT_NEW, 'sent')):
        assert text.count(old) == 1, (tag, text.count(old))
        text = text.replace(old, new, 1)
    if sabotage:
        assert text.count(SAB_OLD) == 1, text.count(SAB_OLD)
        text = text.replace(SAB_OLD, SAB_NEW, 1)

    out = text.encode('utf-8')
    assert b'\r\n' not in out and b'\r' not in out
    write_text(os.path.join(dst, KERNEL_REL), text)

    l0, l1 = block_lines(text, '                // ===== [v838 · 本包唯一机制变量]')
    l2, l3 = block_lines(text, '                    PipeBarrier<PIPE_V>();\n'
                               '                    Cast(u.i32b, ids, RoundMode::CAST_ROUND, nacc);')
    l4 = block_lines(text, GUARD_NEW)[0]
    l6 = block_lines(text, '        for (int j=end; j<used; ++j) { u.packed(0).SetValue(j, 3.402823466e38f); }')[0]
    l5 = block_lines(text, SAB_NEW if sabotage else SAB_OLD)[0]
    txt = NOTES_SAB if sabotage else NOTES
    txt = (txt.replace('@PKG@', dst_pkg).replace('@MD5@', md5(out).upper())
              .replace('@BYTES@', str(len(out))).replace('@SRCPKG@', SRC_PKG)
              .replace('@SRCMD5@', SRC_MD5.upper()).replace('@SRCBYTES@', str(SRC_BYTES))
              .replace('@DIFF@', '%+d' % (len(out) - SRC_BYTES))
              .replace('@NET@', '%+d' % (text.count('\n') - raw.decode('utf-8').count('\n')))
              .replace('@L0@', str(l0)).replace('@L1@', str(l1))
              .replace('@L2@', str(l2)).replace('@L3@', str(l3))
              .replace('@L4@', str(l4)).replace('@L5@', str(l5)).replace('@L6@', str(l6)))
    assert '@' not in txt, [t for t in txt.split() if '@' in t][:5]
    write_text(os.path.join(dst, 'NOTES.md'), txt)

    print('== %s ==' % dst_pkg)
    print('  血统  %s  %d B  md5 %s' % (SRC_PKG, SRC_BYTES, SRC_MD5.upper()))
    print('  产出  %s  %d B  md5 %s   差 %+d B' % (dst_pkg, len(out), md5(out).upper(),
                                                    len(out) - SRC_BYTES))
    print('  改动  ① L%d–L%d  ② L%d–L%d  ③ L%d' % (l0, l1, l2, l3, l4))
    return dst


def main():
    build('v838b-sabotage' if '--sabotage' in sys.argv[1:] else 'v838-nodry',
          '--sabotage' in sys.argv[1:])
    return 0


sys.exit(main())

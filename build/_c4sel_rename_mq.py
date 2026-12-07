# -*- coding: utf-8 -*-
"""一次性：① 四个包改名 v2396-pA..v2399-pD -> v2405-pA..v2408-pD
        ② 清掉一切用 m=7585 算出来的旧"每查询"数
        ③ 给每包插入 §5.5「与 m(c4) ∈ [512,1600] 的相容性」
"""
import io

P = 'build/c4sel_mkpgate.py'
s = io.open(P, encoding='utf-8', newline='').read()

# ---- ① 改名 ---------------------------------------------------------------
ren = [('v2396-pA', 'v2405-pA'), ('v2397-pB', 'v2406-pB'),
       ('v2398-pC', 'v2407-pC'), ('v2399-pD', 'v2408-pD')]
for a, b in ren:
    assert s.count("pkg='%s'" % a) == 1, a
    s = s.replace("pkg='%s'" % a, "pkg='%s'" % b)

# ---- ② 旧 m 口径清理 ------------------------------------------------------
pairs = [
    ("               note='c4 上 190 查询/核 ⇒ ≈ 190 次 UB 读改写/核',",
     "               note='c4 上每核查询数 = `m/40 ∈ [12.8, 40]` ⇒ 每核仅 **13~40 次** UB 读改写'\n"
     "                    '（旧的「190 查询/核」是用已作废的 `m=7585` 算的）',"),
    ("          '（c4 的 `m=7585` 远小于 `n=24025`，这与「查询数少」的先验一致）。\\n'",
     "          '（新口径 `m(c4) ≤ 1600`，每核只有 13~40 条查询 ⇒ 本段的总量本来就极小）。\\n'"),
    ("## §8 本机证据（`build/laneprobe.py`，判题 c4/c6 精确形状，bn=40）\n{ev_txt}",
     "## §8 本机证据（`build/laneprobe.py`，判题 c4/c6 精确形状，bn=40）\n"
     "> ⚠️ 下表用例名里的 `m7585` 是**本机 fixture 自己造的形状**（`build/laneprobe.py` L113），"
     "**不是判题机 `m`**；判题机 `m(c4) ≤ 1600`（见 §5.5）。\n{ev_txt}"),
    # ③ 插入 §5.5 占位
    ("## §6 语义后果（诚实版）",
     "{mqtxt}\n## §6 语义后果（诚实版）"),
    ("    ev_txt = ev.get(tag, '（本次生成本文件时还没跑：见 §8 表）') + NOTE_EV_TAIL",
     "    ev_txt = ev.get(tag, '（本次生成本文件时还没跑：见 §8 表）') + NOTE_EV_TAIL\n"
     "    mqtxt = mq_block(tag)"),
]

for a, b in pairs:
    assert s.count(a) == 1, a[:70]
    s = s.replace(a, b)

# ---- ③ §5.5 生成器 --------------------------------------------------------
BLOCK = '''

CT4 = 763875.0          # c4 判题机 wall ≈ 422.002 µs 折算的每核 cycle（lead 2026-12-04 口径）
QPC = (12.8, 40.0)      # 每核查询数 = m/40，m(c4) ∈ [512, 1600]

MQ = {
    'pA': dict(fix=(8895.0, 8895.0),
               basis='601 点/核 × 每点 2 次 UB 标量访问 × 7.4 cycle/次（`AGENTS.md` §0.7 第 5 条的真值）',
               tail='本段**与 `m` 无关**（按点计，`n=24025` ⇒ 601 点/核）⇒ 每查询成本随 `m` 变小而**变大**：'
                    '`m` 越小，这段的相对分量越重，但绝对量恒定。'),
    'pB': dict(lin=14.8,
               basis='每查询 2 次 UB 标量访问 × 7.4 cycle/次 ⇒ 每查询 14.8 cycle；乘每核查询数 `m/40`',
               tail='本段**正比于 `m`** ⇒ 旧的「190 查询/核」把总量高估了 4.75~14.8 倍，'
                    '真实每核只有 13~40 次读改写。'),
    'pC': dict(fix=(2664.0, 5680.0),
               basis='40 行 × (Adds+Add) × 128 lane × 0.156 cycle/lane ≈ 1 597 + 80 道屏障 × 1.04 ≈ 83 '
                     '+ 40 次回写 DMA（单价未知，按 24~100 cycle/次括起来）⇒ 2 664~5 680 cycle/核。'
                     '**只切查询侧**；两侧对称 ⇒ 整段 ×2',
               tail='本段按**格数**（`C ≈ 1047`，与 `poolg=1047` 同源）计，与 `m` 无关；'
                    '⚠️ 但它会连带把池装填打塌（本机 `poolg` 1047→13）⇒ 判题若掉很多，'
                    '**大头是塌陷不是合并**。'),
    'pD': dict(fix=(3200.0, 3560.0),
               basis='8 段 × 16 点 × 2 次 `GetValue`(7.4) = 1 894 + 512 次标量比较 '
                     '+ 40 行归约 80 次 `GetValue` = 592 ⇒ 3 200~3 560 cycle/核',
               tail='本段是**一次性序言**（与 `m`、`n` 都无关的 40 核并行段）⇒ 每查询占比随 `m` 变小而变大，'
                    '绝对量恒定。'),
}


def _n(x):
    return ('%.0f' % x)


def mq_block(tag):
    d = MQ[tag]
    if 'fix' in d:
        lo = d['fix'][0]
        hi = d['fix'][1]
        def core(q):
            return lo if hi == lo else (lo, hi)
    else:
        pass
    rows = []
    for q in QPC:
        if 'lin' in d:
            pc = d['lin'] * q
            pcs = _n(pc)
            fp = pc / CT4 * 100.0
            rows.append('| %.1f | %s | **%s** | %.3f %% |' % (q, pcs, _n(pc / q), fp))
        else:
            cl, ch = d['fix']
            if cl == ch:
                pcs = _n(cl)
                fp = cl / CT4 * 100.0
                rows.append('| %.1f | %s | **%s** | %.3f %% |' % (q, pcs, _n(cl / q), fp))
            else:
                pcs = '%s – %s' % (_n(cl), _n(ch))
                fp = (cl / CT4 * 100.0, ch / CT4 * 100.0)
                rows.append('| %.1f | %s | **%s – %s** | %.2f – %.2f %% |'
                            % (q, pcs, _n(cl / q), _n(ch / q), fp[0], fp[1]))
    head = ('## §5.5 与 `m(c4) ∈ [512, 1600]` 的相容性'
            '（**2026-12-04 新口径，替换一切用 `m=7585` 算出的旧数**）\n\n'
            '**新事实（两发独立证据）**：`v2398-poolzero` 的闸 `(a.n >= 16384) && (a.m > 1600)` '
            '判题 **8/8 Pass、c4 423.395**（基线 422.002）⇒ **闸没开 ⇒ `m(c4) ≤ 1600`**；'
            '`v2390-msfloor`（要 `m ≥ 4096`）同样 Pass。配合 `build/ARM_TRUTH_1204.md` 的进臂门槛 '
            '`m ≥ 512` ⇒ **`m(c4) ∈ [512, 1600]`，中枢 ≈1280**。\n\n'
            '⇒ **每核查询数 = `m/40 ∈ [12.8, 40]`**（旧的「190 查询/核」出自 `m=7585`，**作废**）；\n'
            '⇒ c4 wall ≈ **763 875 cycle/核** ⇒ **每查询 ≈ 19 100–59 700 cycle**（不是 4 024）。\n\n'
            '**本段的价（模型账，`%s`）**：\n\n'
            '| `m/40`（查询/核） | 本段每核 cycle | 本段每查询 cycle | 占 c4 总 763 875 |\n'
            '|---|---|---|---|\n' % d['basis'])
    return head + '\n'.join(rows) + '\n\n' + d['tail'] + '\n\n' + \
        ('> ⚠️ **本机 `lane` 差 ≠ cycle 差**：`laneprobe` 报的 `lane` 是 shim 的向量 lane 计数，'
         '与本表「每 op 单价 × 次数」的模型账**不是同一套账**（pA 的 `lane` 掉 17.1 %，'
         '模型账只有 1.16 %，差 15 倍）。**判读只看判题机 Δµs，本表只用来判断"量级够不够"。**\n')

'''

anchor = "\nif __name__ == '__main__':"
assert s.count(anchor) == 1
s = s.replace(anchor, BLOCK + anchor)

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('patched ok')

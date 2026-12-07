# -*- coding: utf-8 -*-
"""一次性：修 c4sel_mkpgate.py 里 §5.5 生成块（上一版把 \\n 写成了真换行）。"""
import io

P = 'build/c4sel_mkpgate.py'
s = io.open(P, encoding='utf-8', newline='').read()

i = s.index('CT4 = 763875.0')
j = s.index("if __name__ == '__main__':")
assert i < j

NEW = r'''CT4 = 763875.0          # c4 判题机 wall ≈ 422.002 µs 折算的每核 cycle（lead 2026-12-04 口径）
QPC = (12.8, 40.0)      # 每核查询数 = m/40，m(c4) ∈ [512, 1600]

MQ = {
    'pA': dict(fix=(8895.0, 8895.0),
               basis='601 点/核 × 每点 2 次 UB 标量访问 × 7.4 cycle/次（`AGENTS.md` §0.7 第 5 条的真值）',
               tail='本段**与 `m` 无关**（按点计：`n=24025` ⇒ 601 点/核）⇒ 绝对量恒定，'
                    '但**每查询占比随 `m` 变小而变大**（`m=512` 时这段相对最重）。'),
    'pB': dict(lin=14.8,
               basis='每查询 2 次 UB 标量访问 × 7.4 cycle/次 ⇒ **每查询 14.8 cycle**，再乘每核查询数 `m/40`',
               tail='本段**正比于 `m`** ⇒ 旧的「190 查询/核」出自已作废的 `m=7585`，'
                    '把总量高估了 **4.75~14.8 倍**；真实每核只有 13~40 次读改写。'),
    'pC': dict(fix=(2664.0, 5680.0),
               basis='40 行 ×(Adds+Add)× 128 lane × 0.156 cycle/lane ≈ 1 597，'
                     '+ 80 道屏障 ×1.04 ≈ 83，+ 40 次回写 DMA（单价未知，按 24~100 cycle/次括起来）；'
                     '**只切查询侧**，两侧对称 ⇒ 整段 ×2',
               tail='本段按**格数**计（`C ≈ 1047`，与 `poolg=1047` 同源），与 `m` 无关；'
                    '⚠️ 但它会连带把池装填打塌（本机 `poolg` 1047→13）⇒ 判题若掉很多，'
                    '**大头是塌陷，不是合并**。'),
    'pD': dict(fix=(3200.0, 3560.0),
               basis='8 段 × 16 点 × 2 次 `GetValue`(7.4) = 1 894，+ 512 次标量比较，'
                     '+ 40 行归约 80 次 `GetValue` = 592',
               tail='本段是**一次性序言**（40 核并行的一段固定开销，与 `m`、`n` 都无关）⇒ '
                    '绝对量恒定，每查询占比随 `m` 变小而变大。'),
}


def _n(x):
    return '%.0f' % x


def mq_block(tag):
    d = MQ[tag]
    rows = []
    for q in QPC:
        if 'lin' in d:
            pc = d['lin'] * q
            rows.append('| %.1f | %s | **%s** | %.3f %% |'
                        % (q, _n(pc), _n(pc / q), pc / CT4 * 100.0))
        else:
            cl, ch = d['fix']
            if cl == ch:
                rows.append('| %.1f | %s | **%s** | %.3f %% |'
                            % (q, _n(cl), _n(cl / q), cl / CT4 * 100.0))
            else:
                rows.append('| %.1f | %s – %s | **%s – %s** | %.2f – %.2f %% |'
                            % (q, _n(cl), _n(ch), _n(cl / q), _n(ch / q),
                               cl / CT4 * 100.0, ch / CT4 * 100.0))
    head = ('## §5.5 与 `m(c4) ∈ [512, 1600]` 的相容性'
            '（**2026-12-04 新口径，替换一切用 `m=7585` 算出的旧数**）\n\n'
            '**新事实（两发独立证据）**：`v2398-poolzero` 的闸 `(a.n >= 16384) && (a.m > 1600)` '
            '判题 **8/8 Pass、c4 423.395**（基线 422.002）⇒ **闸没开 ⇒ `m(c4) ≤ 1600`**；'
            '`v2390-msfloor`（要 `m ≥ 4096`）同样 **8/8 Pass**。配合 `build/ARM_TRUTH_1204.md` 的'
            '进臂门槛 `m ≥ 512` ⇒ **`m(c4) ∈ [512, 1600]`，中枢 ≈1280**。\n\n'
            '⇒ **每核查询数 = `m/40 ∈ [12.8, 40]`**（旧的「190 查询/核」出自 `m=7585`，**作废**）；\n'
            '⇒ c4 wall ≈ **763 875 cycle/核** ⇒ **每查询 ≈ 19 100–59 700 cycle**（不是 4 024）。\n\n'
            '**本段的价（模型账：' + d['basis'] + '）**：\n\n'
            '| `m/40`（查询/核） | 本段每核 cycle | 本段每查询 cycle | 占 c4 总 763 875 |\n'
            '|---|---|---|---|\n')
    tail = ('\n\n' + d['tail'] + '\n\n'
            '> ⚠️ **本机 `lane` 差 ≠ cycle 差**：`laneprobe` 的 `lane` 是 shim 的向量 lane 计数，'
            '与本表「每 op 单价 × 次数」的模型账**不是同一套账**（pA 的 `lane` 掉 17.1 %，'
            '模型账只有 1.16 %，差 15 倍）。**判读只看判题机 Δµs**，本表只回答"量级够不够"。\n\n')
    return head + '\n'.join(rows) + tail


'''

s = s[:i] + NEW + s[j:]
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('fixed')

# -*- coding: utf-8 -*-
"""_nbfp16.py -- [2026-11-26 第三轮] fp16 的 NB 不等式求解。

用法:  python -B build\\cb01\\perhit\\_nbfp16.py [包名]
输出:  build\\cb01\\perhit\\_nbfp16.txt

做法（不抄任何人的账）:
  1. 从 kernel 里**正则抽出**每一个 UB 槽的 `cur = ((cur + EXPR + 63u) & ~63u)` 行（带行号）；
  2. 把 EXPR 里的 (uint32_t) 去掉，用 NB/DD/FP16/QM/NRC_GM_PLANE 求值；
  3. 累加出 ubEnd -> oW0/oW1 -> wEnd = wOK 的唯一自变量；
  4. 对 (DD,FP16) 组合解 wEnd <= 188 KiB 的**最大 NB**；
  5. 打印 wOK / 每条闸的余量，供逐项核 bs 六项。
只读 kernel，不写 kernel。
"""
import io
import os
import re
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v1594-hitpad'
KER = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUT = os.path.join(ROOT, 'build', 'cb01', 'perhit', '_nbfp16.txt')

UB_BUDGET = 188 * 1024          # radius.cpp L1018/L1020/L1022 的静态闸
WSLOT = 4096                    # L1011
QM = 512                        # L1005 起 oQY0 的长度

# const uint32_t oXX = cur; cur = ((cur + (uint32_t)(EXPR) + 63u) & ~63u);
RE_SLOT = re.compile(
    r'^\s*(?:const\s+)?uint32_t\s+(o\w+)\s*=\s*cur;\s*cur\s*=\s*'
    r'\(\(cur\s*\+\s*(.+?)\s*\+\s*63u\)\s*&\s*~63u\);')
RE_ZERO = re.compile(
    r'^\s*(?:const\s+)?uint32_t\s+(o\w+)\s*=\s*cur;\s*$')


def load_slots():
    txt = io.open(KER, encoding='utf-8', newline='').read().split('\n')
    slots = []
    for i, line in enumerate(txt):
        m = RE_SLOT.match(line)
        if m:
            expr = m.group(2)
            raw = expr
            expr = expr.replace('(uint32_t)', '')
            if not expr.startswith('('):
                expr = '(' + expr + ')'
            slots.append((i + 1, m.group(1), raw, expr))
            continue
        m = RE_ZERO.match(line)
        if m:
            slots.append((i + 1, m.group(1), '0', '0'))
    return slots, txt


def _split_ternary(e, qpos):
    """e[qpos] == '?'; 返回 (cond, a, b, lo, hi) —— 以 e[qpos] 所在的 '(' ... ')' 为界。"""
    d = 0
    start = -1
    for j in range(qpos - 1, -1, -1):
        if e[j] == ')':
            d += 1
        elif e[j] == '(':
            if d == 0:
                start = j
                break
            d -= 1
    if start < 0:
        return None
    d = 0
    end = -1
    for j in range(start, len(e)):
        if e[j] == '(':
            d += 1
        elif e[j] == ')':
            d -= 1
            if d == 0:
                end = j
                break
    if end < 0:
        return None
    inner = e[start + 1:end]
    rel_q = qpos - start - 1
    d = 0
    colon = -1
    for j, c in enumerate(inner):
        if c == '(':
            d += 1
        elif c == ')':
            d -= 1
        elif c == ':' and d == 0 and j > rel_q:
            colon = j
            break
    if colon < 0:
        return None
    cond = inner[:rel_q]
    a = inner[rel_q + 1:colon]
    b = inner[colon + 1:]
    return cond, a, b, start, end


def _c2py(e):
    """把 C 的 a ? b : c 换成 Python 的 (b if a else c)。条件与两支都是纯算术。"""
    for _ in range(8):
        if '?' not in e:
            return e
        q = e.index('?')
        got = _split_ternary(e, q)
        if got is None:
            return e
        cond, a, b, lo, hi = got
        e = e[:lo] + '((%s) if (%s) else (%s))' % (a.strip(), cond.strip(), b.strip()) + e[hi + 1:]
    return e


def ev(expr, env):
    e = ' '.join(expr.split())
    e = _c2py(e)
    for k, v in sorted(env.items(), key=lambda kv: -len(kv[0])):
        e = re.sub(r'\b%s\b' % k, str(v), e)
    e = e.replace('&&', ' and ').replace('||', ' or ')
    e = re.sub(r'!(?!=)', ' not ', e)
    e = e.replace('/', '//')
    return int(eval(e, {'__builtins__': {}}, {}))


def layout(slots, nb, dd, fp16, nrc):
    lv_mk = (((nb // 8) + 32) + 31) // 32 * 32     # L996 的定义，逐字照抄公式
    env = dict(NB=nb, DD=dd, FP16=1 if fp16 else 0,
               NRC_GM_PLANE=1 if nrc else 0, LV_MK=lv_mk,
               QM=QM, WSLOT=WSLOT)
    cur = 0
    rows = []
    for ln, name, raw, expr in slots:
        sz = ev(expr, env)
        rows.append((ln, name, raw, sz, cur))
        cur = (cur + sz + 63) & ~63
    ub_end = cur
    o_w0 = (ub_end + 63) & ~63
    o_w1 = o_w0 + WSLOT * 8
    w_end = o_w1 + WSLOT * 8
    return rows, ub_end, o_w0, w_end


def main():
    slots, _txt = load_slots()
    o = []
    w = o.append
    w('kernel = %s' % KER)
    w('抽出 UB 槽行数 = %d（正则只认 `oXX = cur; cur = ((cur + EXPR + 63u) & ~63u)`）' % len(slots))
    w('预算 UB_BUDGET = %d B（= 188 KiB；radius.cpp **L1031** `if (ubEnd > 188u*1024u) return false;`、'
      '**L1033** `wOK = wEnd <= 188u*1024u`）；WSLOT = %d（L1022）；QM = %d' % (UB_BUDGET, WSLOT, QM))
    w('')
    w('== 每个槽的 EXPR（带行号，供逐条核对）==')
    for ln, name, raw, _e in slots:
        w('  L%-5d %-6s %s' % (ln, name, raw))
    w('')

    cases = [('fp32 DD=3 NB=2048 (c1 现役)', 2048, 3, False),
             ('fp32 DD=2 NB=2048', 2048, 2, False),
             ('fp16 DD=3 NB=2048 (c7 现役)', 2048, 3, True),
             ('fp16 DD=2 NB=2048 (c8 现役)', 2048, 2, True),
             ('fp16 DD=2 NB=512  (c8 若走 c6 档)', 512, 2, True)]

    for lbl, nb, dd, fp in cases:
        rows, ub, ow0, wend = layout(slots, nb, dd, fp, False)
        w('== %s ==' % lbl)
        for ln, name, _raw, sz, off in rows:
            if sz:
                w('  L%-5d %-6s size=%-7d off=%-7d' % (ln, name, sz, off))
        w('  ubEnd = %d | align -> oW0 = %d | oW1 = %d | wEnd = %d' % (ub, ow0, ow0 + WSLOT * 8, wend))
        w('  wOK  = (wEnd <= %d) = %s   （余量 %+d B）'
          % (UB_BUDGET, wend <= UB_BUDGET, UB_BUDGET - wend))
        w('')

    w('== 解不等式：fp16 下 wEnd <= 188 KiB 的最大 NB ==')
    for dd in (3, 2):
        best = None
        for nb in range(64, 4097, 64):
            _r, _u, _o, we = layout(slots, nb, dd, True, False)
            if we <= UB_BUDGET:
                best = nb
        w('  DD=%d fp16: NB_max = %s   (NB=2048 时超预算 %d B)'
          % (dd, best, layout(slots, 2048, dd, True, False)[3] - UB_BUDGET))
        if best:
            _r, ub, _o, we = layout(slots, best, dd, True, False)
            w('      在 NB=%d: ubEnd=%d, wEnd=%d, 余量=%+d' % (best, ub, we, UB_BUDGET - we))
    # 对照：fp32 的余量
    for dd in (3, 2):
        _r, _u, _o, we = layout(slots, 2048, dd, False, False)
        w('  对照 DD=%d fp32 NB=2048: wEnd=%d 余量=%+d' % (dd, we, UB_BUDGET - we))

    w('')
    w('== 用 kernel 自己的注释（L1028–1029）反验本模型：wEnd 应等于 164608 / 164352 / 173248 / 177024 ==')
    for nb, dd, nrc, want in ((4864, 2, 0, 164608), (3840, 3, 0, 164352),
                              (8192, 2, 1, 173248), (6912, 3, 1, 177024)):
        _r, ub, _o, we = layout(slots, nb, dd, False, nrc)
        w('  DD=%d NB=%d NRC_GM_PLANE=%d: ubEnd=%d wEnd=%d  （注释 %d，差 %+d）%s'
          % (dd, nb, nrc, ub, we, want, we - want, 'OK' if we == want else '<-- 模型与注释不符'))

    for dd in (3, 2):
        for nrc in (0, 1):
            _r, ub, _o, we = layout(slots, 2048, dd, True, nrc)
            w('  DD=%d fp16 NRC_GM_PLANE=%d: ubEnd=%d wEnd=%d' % (dd, nrc, ub, we))

    txt = '\n'.join(o) + '\n'
    io.open(OUT, 'w', encoding='utf-8', newline='\n').write(txt)
    print('wrote %s (%d lines)' % (OUT, txt.count('\n')))


main()

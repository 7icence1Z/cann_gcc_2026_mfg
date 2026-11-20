# -*- coding: utf-8 -*-
"""[v233] radius_ref.py 改动审计：**只增不改**的可机器验证证明。

做法与 v232 同款：把当前 tools/radius_ref.py 上我做的 6 处改动**逐字反向替换**，得到
build/_v233_ref_old.py；若它的 md5 == D8E418F472521FCEC1188D17EC576213（= v232 交付时的值）
且字节数 == 89439，则"前向补丁 == 这些改动的逆" ⇒ 没有夹带任何其它改动。
再用两个模块对同一批用例跑**全部 67 个旧格**逐元素比 0 差；断言新 MATRIX = 旧 MATRIX + 1 格。
最后给出新格 `wrap-attrlocal-global-scan-lastk` 与 v218 格在 12 条 PLAN 用例上的可分辨性。
"""
import hashlib
import importlib.util
import io
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = os.path.join(ROOT, 'tools', 'radius_ref.py')
OLD = os.path.join(ROOT, 'build', '_v233_ref_old.py')
LOG = os.path.join(ROOT, 'build', '_v233_02_refcheck.log')

OLD_MD5 = 'D8E418F472521FCEC1188D17EC576213'     # = v232 交付时的 md5
OLD_SIZE = 89439
OLD_CELLS = 67
NEW_NAME = 'wrap-attrlocal-global-scan-lastk'

# ---- 6 处改动（NEW -> OLD），逐字
R1_NEW_HEAD = "# [v233] truncation direction: WHICH K of the hits survive the fixed-size slot."
R1_NEW_TAIL = "TRUNCS = ('first', 'last')\n"
R1_OLD = ''
R2_NEW = """                    fill=FILL, band='le', trunc='first')"""
R2_OLD = """                    fill=FILL, band='le')"""
R3_NEW = """                         ('start', STARTS), ('band', BANDS),
                         ('trunc', TRUNCS)):"""
R3_OLD = """                         ('start', STARTS), ('band', BANDS)):"""
R4_NEW = """        if abs_j.size > k:
            # [v233] trunc: 'first' (default, every pre-existing cell) keeps the
            # first K hits in scan order; 'last' keeps the tail (numpy hits[-k:]).
            # <= k hits are unaffected, so the two agree on every sparse query.
            if c.get('trunc', 'first') == 'last':
                abs_j = abs_j[-k:]
            else:
                abs_j = abs_j[:k]"""
R4_OLD = """        if abs_j.size > k:
            abs_j = abs_j[:k]"""
R5_NEW = """        # [v233] same trunc rule as golden(): 'first' = hits[:k] (default),
        # 'last' = hits[-k:]; a query with <= k hits is identical either way.
        if c.get('trunc', 'first') == 'last':
            hits = hits[-k:] if k > 0 else []
        else:
            hits = hits[:k]"""
R5_OLD = """        hits = hits[:k]"""
R6_NEW_HEAD = "    # [v233] truncation direction: keep the LAST K hits in scan order instead of"
R6_NEW_TAIL = "                      note='wrap pool + first-K flipped to LAST-K in scan order'))\n"
R6_OLD = ''

OUT = []


def say(s=''):
    print(s)
    OUT.append(s)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cut(text, head, tail):
    assert text.count(head) == 1, 'head 不唯一: %r' % head
    i = text.index(head)
    j = text.index(tail, i)
    return text[:i] + text[j + len(tail):]


PLAN = [
    dict(n=60, m=20, d=2, bx=1, by=1, k=8, r=1.0, ignore_same=False),
    dict(n=60, m=20, d=3, bx=1, by=1, k=8, r=1.0, ignore_same=True),
    dict(n=80, m=24, d=2, bx=2, by=2, k=4, r=1.0, ignore_same=False),
    dict(n=80, m=24, d=2, bx=3, by=3, k=4, r=1.0, ignore_same=True),
    dict(n=50, m=18, d=2, bx=2, by=3, k=4, r=1.0, ignore_same=False),
    dict(n=50, m=18, d=2, bx=3, by=2, k=4, r=1.0, ignore_same=False),
    dict(n=3, m=5, d=2, bx=4, by=4, k=2, r=2.0, ignore_same=False),
    dict(n=12, m=6, d=2, bx=2, by=2, k=32, r=5.0, ignore_same=False),
    dict(n=40, m=10, d=2, bx=2, by=2, k=6, r=0.0, ignore_same=False),
    dict(n=64, m=16, d=3, bx=2, by=2, k=4, r=1.0, ignore_same=True, dtype='f16'),
    dict(n=100, m=8, d=2, bx=5, by=5, k=3, r=1.2, ignore_same=False),
    dict(n=7, m=1, d=2, bx=1, by=1, k=1, r=10.0, ignore_same=False),
]


def main():
    cur_bytes = open(REF, 'rb').read()
    cur = cur_bytes.decode('utf-8')
    say('=' * 94)
    say('[v233] tools/radius_ref.py 改动审计（只增不改）')
    say('=' * 94)
    say('当前     : %d B  md5=%s' % (len(cur_bytes),
                                  hashlib.md5(cur_bytes).hexdigest().upper()))
    assert b'\r' not in cur_bytes, 'ref 里出现 CR'
    t = cur
    t = cut(t, R1_NEW_HEAD, R1_NEW_TAIL)
    for nm, old, new in (('R2 DEFAULT_CELL', R2_NEW, R2_OLD),
                         ('R3 _norm_cell', R3_NEW, R3_OLD),
                         ('R4 golden', R4_NEW, R4_OLD),
                         ('R5 bruteforce', R5_NEW, R5_OLD)):
        n = t.count(old)
        assert n == 1, '%s 锚点 %d 处' % (nm, n)
        t = t.replace(old, new)
    t = cut(t, R6_NEW_HEAD, R6_NEW_TAIL)
    b = t.encode('utf-8')
    with open(OLD, 'wb') as fh:
        fh.write(b)
    got_md5 = hashlib.md5(b).hexdigest().upper()
    say('逆向还原 : %d B  md5=%s' % (len(b), got_md5))
    ok_md5 = got_md5 == OLD_MD5
    ok_size = len(b) == OLD_SIZE
    say('断言 1 还原出的文件 md5 == 改前 md5 (%s) : %s' % (OLD_MD5, ok_md5))
    say('断言 2 还原出的文件字节数 == %d : %s（实测 %d）' % (OLD_SIZE, ok_size, len(b)))
    if not (ok_md5 and ok_size):
        say('')
        say('!! 逆向还原对不上 ⇒ 当前文件还有别的改动，必须查清后再谈"只增不改"。')
        return 1

    REFN = load(REF, 'radius_ref_new')
    REFO = load(OLD, 'radius_ref_old')
    say('')
    say('旧 MATRIX = %d 格，新 MATRIX = %d 格' % (len(REFO.MATRIX), len(REFN.MATRIX)))
    ok_n = len(REFO.MATRIX) == OLD_CELLS and len(REFN.MATRIX) == OLD_CELLS + 1
    say('断言 3 格数 %d -> %d（应为 %d -> %d） : %s'
        % (len(REFO.MATRIX), len(REFN.MATRIX), OLD_CELLS, OLD_CELLS + 1, ok_n))
    idx = [i for i, c in enumerate(REFN.MATRIX) if c['name'] == NEW_NAME]
    same_cells = ([c for c in REFN.MATRIX if c['name'] != NEW_NAME] == REFO.MATRIX)
    say('断言 4 去掉新格后，新旧 MATRIX **逐项逐键相同**（新格在 %r 位，共 %d 格） : %s'
        % (idx, len(REFN.MATRIX), same_cells))
    say('          新格 = %r' % ({k: v for k, v in REFN.MATRIX[idx[0]].items()},))
    say('')

    cases = [
        REFN.gen_case(101, 60, 20, d=2, bx=1, by=1, k=8, r=1.0),
        REFN.gen_case(102, 80, 24, d=3, bx=2, by=2, k=4, r=1.0, ignore_same=True),
        REFN.gen_case(103, 50, 18, d=2, bx=2, by=3, k=4, r=1.0),
        REFN.gen_case(104, 50, 18, d=2, bx=3, by=2, k=4, r=1.6),
        REFN.gen_case(105, 100, 8, d=2, bx=5, by=5, k=3, r=1.2),
        REFN.gen_case(106, 9, 9, d=2, bx=3, by=3, k=3, r=5.0, same_points=True,
                      ignore_same=True),
        REFN.gen_case(107, 21, 7, d=2, bx=4, by=2, k=6, r=3.5, empty_x=2, empty_y=1),
        REFN.gen_case(108, 12, 6, d=2, bx=2, by=2, k=32, r=5.0),
        REFN.gen_case(109, 7, 1, d=2, bx=1, by=1, k=1, r=10.0),
        REFN.gen_case(110, 30, 10, d=3, bx=2, by=2, k=4, r=1.0, dtype='f16'),
    ]
    bad = 0
    for ci, case in enumerate(cases):
        for kk in range(OLD_CELLS):
            nm = REFO.MATRIX[kk]['name']
            a = REFO.golden(case, REFO.MATRIX[kk])
            c = REFN.golden(case, nm)
            if not np.array_equal(a, c):
                bad += 1
                if bad <= 5:
                    say('  !! case#%d 格 %s 变了：%d 个元素' % (ci, nm, int((a != c).sum())))
    say('断言 5 %d 用例 × %d 旧格 = %d 次 golden() 逐元素比 : %d 次不同'
        % (len(cases), OLD_CELLS, len(cases) * OLD_CELLS, bad))
    say('')

    # ---- 新格的语义独立复核：hits[-k:] vs 标量复算
    say('=' * 94)
    say('新格语义独立复核（稠密用例：每查询命中数 >> K，前 K 与后 K 必然不同）')
    say('=' * 94)
    dense = REFN.gen_case(4242, 60, 8, d=2, bx=1, by=1, k=4, r=100.0)
    a1 = REFN.golden(dense, 'wrap-attrlocal-global-scan')
    a2 = REFN.golden(dense, NEW_NAME)
    nq = int(dense.y.shape[0])
    tot = bad2 = 0
    shown = 0
    for i in range(nq):
        js = [j for j in range(60)]
        ref_last = js[-4:]
        got = a2[1, i * 4:(i + 1) * 4].tolist()
        tot += 1
        if got != ref_last:
            bad2 += 1
        if shown < 3:
            say('  i=%d  前 K=%s   后 K=%s' % (i, a1[1, i * 4:(i + 1) * 4].tolist(), got))
            shown += 1
    say('  %d/%d 条查询的槽位 == 全命中列表的**最后** K 个（hits[-k:]） : %s'
        % (tot - bad2, tot, bad2 == 0))
    say('  前 K 与后 K 在本用例上不同的元素数 : %d / %d'
        % (int((a1 != a2).sum()), a1.size))
    say('')

    say('=' * 94)
    say('新格 vs v218 格（wrap-attrlocal-global-scan）在 12 条 PLAN 用例上的可分辨性')
    say('=' * 94)
    sep = 0
    for i, kw in enumerate(PLAN):
        case = REFN.gen_case(2300 + i, **kw)
        a = REFN.golden(case, 'wrap-attrlocal-global-scan')
        c = REFN.golden(case, NEW_NAME)
        d = -1 if a.shape != c.shape else int((a != c).sum())
        sep += 1 if d else 0
        say('  case%02d bx=%d by=%d ign=%d k=%-2d r=%-4g : diff=%d %s'
            % (i, kw['bx'], kw['by'], int(kw['ignore_same']), kw['k'], kw['r'], d,
               '← 能分辨' if d else '同（本用例不可分辨）'))
    say('')
    say('⇒ %d/12 条 PLAN 用例上两格可分辨。' % sep)

    fail = 0
    for cond, name in ((ok_md5 and ok_size, '逆向 md5/字节数'),
                       (ok_n, '格数 67->68'),
                       (same_cells, '旧 67 格 dict 未变'),
                       (bad == 0, '旧格行为逐元素未变'),
                       (bad2 == 0, '新格 == hits[-k:]')):
        if not cond:
            fail += 1
            say('  !! 未通过：%s' % name)
    say('')
    say('RESULT: %s' % ('ALL PASS' if fail == 0 else 'FAIL (%d)' % fail))
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(OUT) + '\n')
    assert b'\r' not in open(LOG, 'rb').read()
    print('\n[log] build/_v233_02_refcheck.log')
    return 0 if fail == 0 else 1


if __name__ == '__main__':
    sys.exit(main())

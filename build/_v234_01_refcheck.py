# -*- coding: utf-8 -*-
"""[v234] radius_ref.py 改动审计：**只增不改**的可机器验证证明。

做法与 v233 同款：把当前 tools/radius_ref.py 上我做的 7 处改动**逐字反向替换**，得到
build/_v234_ref_old.py；若它的 md5 == 5D80B7E40A26B296F5D470207BADE8D2（= v233 交付时的值）
且字节数 == 92094，则"前向补丁 == 这些改动的逆" ⇒ 没有夹带任何其它改动。
再用两个模块对同一批用例跑**全部 68 个旧格**逐元素比 0 差；断言新 MATRIX = 旧 MATRIX + 1 格。

新格 `wrap-attrlocal-global-scan-localslot` 的独立复核**不复用新代码路径**：
命中列表本身与 v218 格逐位相同（只换落槽位置），所以用 v218 格的输出 + 一条"升序落槽"的
3 行放置规则重建期望值，再与新格逐元素比。
"""
import hashlib
import importlib.util
import io
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = os.path.join(ROOT, 'tools', 'radius_ref.py')
OLD = os.path.join(ROOT, 'build', '_v234_ref_old.py')
LOG = os.path.join(ROOT, 'build', '_v234_01_refcheck.log')

OLD_MD5 = '5D80B7E40A26B296F5D470207BADE8D2'     # = v233 交付时的 md5
OLD_SIZE = 92094
OLD_CELLS = 68
NEW_NAME = 'wrap-attrlocal-global-scan-localslot'
BASE_NAME = 'wrap-attrlocal-global-scan'         # = v218 的实现语义格

# ---- 7 处改动（NEW -> OLD），逐字
R1_HEAD = "# [v234] slot base: WHERE in the output buffer a query writes its K entries."
R1_TAIL = "SLOTS = ('global', 'local')\n"
R2_NEW = """                    fill=FILL, band='le', trunc='first', slots='global')"""
R2_OLD = """                    fill=FILL, band='le', trunc='first')"""
R3_NEW = """                         ('trunc', TRUNCS), ('slots', SLOTS)):"""
R3_OLD = """                         ('trunc', TRUNCS)):"""
R4_NEW = """        vals = abs_j if jframe == 'global' else abs_j - xf
        # [v234] 'local' slot base = batch-local query index (row0 still global i);
        # yb mirrors the kernel's gated offset: ptr_y[b] only when Bx > 1.
        if c.get('slots', 'global') == 'local':
            yb_s = int(py[b]) if bx > 1 else 0
            base = (i - yb_s) * k
            if base < 0:
                base = 0    # out of contract (ptr_y[0] > 0); the kernel would
                            # write before the buffer -- see NOTES §1.4
        else:
            base = i * k
"""
R4_OLD = """        vals = abs_j if jframe == 'global' else abs_j - xf
        base = i * k
"""
R5_NEW = """        # [v234] 'local' slot base: same rule as golden(), written out scalar so
        # the two implementations stay independent (ascending i => later wins).
        yb_s = int(py[b]) if bx > 1 else 0
        slot0 = ((i - yb_s) * k) if c.get('slots', 'global') == 'local' else i * k
        if slot0 < 0:
            slot0 = 0    # same out-of-contract clamp as golden()
        for s, (_, j) in enumerate(hits):
            slot = slot0 + s
"""
R5_OLD = """        for s, (_, j) in enumerate(hits):
            slot = i * k + s
"""
R6_HEAD = "    # [v234] slot base: use the query's BATCH-LOCAL index instead of the global"
R6_TAIL = "                      note='wrap pool + slot base = (i - ptr_y[b]) * K'))\n"
R7_HEAD = "        if c.get('slots', 'global') == 'local':\n            # [v234] a 'local' cell"
R7_TAIL = """            _a(0 <= hits <= m * k, f"{c['name']}: hit count {hits}")
            continue
"""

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


def place_from_base_cell(case, ref, base_out):
    """独立复核：命中列表取 v218 格（与 localslot 逐位相同），只重建"落哪个槽"。

    放置规则（3 行）：base_i = (i - zb)*K，zb = ptr_y[b] if Bx > 1 else 0，
    b = searchsorted(ptr_y, i, 'right') - 1 钳到 [0, By-1]；升序 i，后写覆盖先写。
    """
    x = np.ascontiguousarray(case.x)
    y = np.ascontiguousarray(case.y)
    m = int(y.shape[0])
    k = int(case.k)
    n = int(x.shape[0])
    px = np.ascontiguousarray(case.ptr_x, dtype=np.int64).reshape(-1)
    py = np.ascontiguousarray(case.ptr_y, dtype=np.int64).reshape(-1)
    if px.size < 2:
        px = np.array([0, n], dtype=np.int64)
    if py.size < 2:
        py = np.array([0, m], dtype=np.int64)
    bx = int(px.size) - 1
    by = int(py.size) - 1
    out = np.full((2, m * k), ref.FILL, dtype=np.int64)
    if out.shape[1] == 0:
        return out
    for i in range(m):
        b = int(np.searchsorted(py, i, side='right')) - 1
        b = min(max(b, 0), by - 1)
        # 该查询在 base 格里的命中串：紧跟在其私有块开头、row0 == i 的那一段
        seg0 = base_out[0, i * k:(i + 1) * k]
        seg1 = base_out[1, i * k:(i + 1) * k]
        cnt = 0
        while cnt < k and seg0[cnt] == i:
            cnt += 1
        base = ((i - int(py[b])) * k) if bx > 1 else (i * k)
        for s in range(cnt):
            out[0, base + s] = seg0[s]
            out[1, base + s] = seg1[s]
    return out


def main():
    cur_bytes = open(REF, 'rb').read()
    cur = cur_bytes.decode('utf-8')
    say('=' * 94)
    say('[v234] tools/radius_ref.py 改动审计（只增不改）')
    say('=' * 94)
    say('当前     : %d B  md5=%s' % (len(cur_bytes),
                                  hashlib.md5(cur_bytes).hexdigest().upper()))
    assert b'\r' not in cur_bytes, 'ref 里出现 CR'
    t = cur
    t = cut(t, R1_HEAD, R1_TAIL)
    for nm, new, old in (('R2 DEFAULT_CELL', R2_NEW, R2_OLD),
                         ('R3 _norm_cell', R3_NEW, R3_OLD),
                         ('R4 golden', R4_NEW, R4_OLD),
                         ('R5 bruteforce', R5_NEW, R5_OLD)):
        n = t.count(new)
        assert n == 1, '%s 锚点 %d 处' % (nm, n)
        t = t.replace(new, old)
    t = cut(t, R6_HEAD, R6_TAIL)
    t = cut(t, R7_HEAD, R7_TAIL)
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

    # ---- 新格独立复核：命中列表取 v218 格，只重建"落哪个槽"
    say('=' * 94)
    say('新格独立复核（不复用新代码路径：命中列表取 v218 格 + 3 行放置规则）')
    say('=' * 94)
    bad6 = 0
    for ci, kw in enumerate(PLAN):
        case = REFN.gen_case(2400 + ci, **kw)
        base_out = REFN.golden(case, BASE_NAME)
        got = REFN.golden(case, NEW_NAME)
        exp = place_from_base_cell(case, REFN, base_out)
        d = -1 if got.shape != exp.shape else int((got != exp).sum())
        if d != 0:
            bad6 += 1
        say('  case%02d bx=%d by=%d ign=%d k=%-2d r=%-4g : 重建差 %d 个元素 %s'
            % (ci, kw['bx'], kw['by'], int(kw['ignore_same']), kw['k'], kw['r'], d,
               '' if d == 0 else '← 不一致'))
    say('断言 6 12 条 PLAN 用例上"v218 命中串 + 升序落槽"重建 = 新格 : %s'
        % ('是' if bad6 == 0 else '否 %d 条不符' % bad6))
    say('')

    # ---- 结构性事实：bx == 1 恒等、by >= 2 时尾部空段
    say('=' * 94)
    say('结构性事实（新格自身）')
    say('=' * 94)
    all_bx1_same = True
    for ci, kw in enumerate(PLAN):
        if kw['bx'] != 1:
            continue
        case = REFN.gen_case(2400 + ci, **kw)
        a = REFN.golden(case, BASE_NAME)
        c = REFN.golden(case, NEW_NAME)
        eq = np.array_equal(a, c)
        all_bx1_same = all_bx1_same and eq
        say('  case%02d bx=1 by=%d : 新格 == v218 格 → %s' % (ci, kw['by'], eq))
    say('断言 7 所有 bx == 1 的 PLAN 用例上 新格 == v218 格（构造性恒等） : %s'
        % all_bx1_same)
    tail_ok = True
    for ci, kw in enumerate(PLAN):
        if kw['by'] < 2 or kw['k'] == 0 or kw['r'] <= 0:
            continue
        case = REFN.gen_case(2400 + ci, **kw)
        got = REFN.golden(case, NEW_NAME)
        m, k = int(np.ascontiguousarray(case.y).shape[0]), int(case.k)
        py = np.ascontiguousarray(case.ptr_y, dtype=np.int64).reshape(-1)
        cnts = [int(py[t + 1] - py[t]) for t in range(len(py) - 1)]
        covered = max(cnts) * k
        tail_empty = bool(np.all(got[:, covered:] == REFN.FILL)) if covered < m * k else True
        tail_ok = tail_ok and tail_empty
        fill = int(np.count_nonzero(got[0] >= 0))
        say('  case%02d by=%d 各批查询数=%s ⇒ 覆盖 [0,%d) / 总 %d 槽；'
            '尾部空=%s；非空槽=%d'
            % (ci, kw['by'], cnts, covered, m * k, tail_empty, fill))
    say('断言 8 by >= 2 的用例上，[最大批长*K, M*K) 整段是 (-1,-1)（本包必须靠预填兜底） : %s'
        % tail_ok)
    say('')

    say('=' * 94)
    say('新格 vs 两个旧格在 12 条 PLAN 用例上的可分辨性')
    say('=' * 94)
    sep_base = sep_last = 0
    for i, kw in enumerate(PLAN):
        case = REFN.gen_case(2300 + i, **kw)
        g = REFN.golden(case, NEW_NAME)
        a = REFN.golden(case, BASE_NAME)
        c = REFN.golden(case, 'wrap-attrlocal-global-scan-lastk')
        d1 = -1 if a.shape != g.shape else int((a != g).sum())
        d2 = -1 if c.shape != g.shape else int((c != g).sum())
        sep_base += 1 if d1 else 0
        sep_last += 1 if d2 else 0
        say('  case%02d bx=%d by=%d ign=%d k=%-2d r=%-4g : vs v218 %-5d vs lastk %-5d'
            % (i, kw['bx'], kw['by'], int(kw['ignore_same']), kw['k'], kw['r'], d1, d2))
    say('')
    say('⇒ vs v218 可分辨 %d/12，vs lastk 可分辨 %d/12。' % (sep_base, sep_last))

    fail = 0
    for cond, name in ((ok_md5 and ok_size, '逆向 md5/字节数'),
                       (ok_n, '格数 68->69'),
                       (same_cells, '旧 68 格 dict 未变'),
                       (bad == 0, '旧格行为逐元素未变'),
                       (bad6 == 0, '新格 == v218 命中串 + 升序落槽'),
                       (all_bx1_same, 'bx==1 恒等'),
                       (tail_ok, 'by>=2 尾部空段')):
        if not cond:
            fail += 1
            say('  !! 未通过：%s' % name)
    say('')
    say('RESULT: %s' % ('ALL PASS' if fail == 0 else 'FAIL (%d)' % fail))
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(OUT) + '\n')
    assert b'\r' not in open(LOG, 'rb').read()
    print('\n[log] build/_v234_01_refcheck.log')
    return 0 if fail == 0 else 1


if __name__ == '__main__':
    sys.exit(main())

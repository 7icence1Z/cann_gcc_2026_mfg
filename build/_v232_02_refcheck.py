# -*- coding: utf-8 -*-
"""[v232] radius_ref.py 改动审计：**只增不改**的可机器验证证明。

做法：把当前 tools/radius_ref.py 上我做的 4 处改动**逐字反向替换**，得到
build/_v232_ref_old.py；若它的 md5 == 4228BC78D18DB5A2A9985C7C0AE80AFA（任务书给的
改动前 md5）且字节数 == 86443，则"前向补丁 == 这些改动的逆"⇒ 没有夹带任何其它改动。
再用两个模块对同一批用例跑**全部旧格**，逐元素比 0 差；并断言新 MATRIX = 旧 MATRIX + 1 格。
"""
import hashlib
import importlib.util
import io
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = os.path.join(ROOT, 'tools', 'radius_ref.py')
OLD = os.path.join(ROOT, 'build', '_v232_ref_old.py')
LOG = os.path.join(ROOT, 'build', '_v232_02_refcheck.log')

OLD_MD5 = '4228BC78D18DB5A2A9985C7C0AE80AFA'
OLD_SIZE = 86443
OLD_CELLS = 66

# ---- 4 处改动（NEW -> OLD），逐字
R1_NEW = "STARTS = ('px', 'py', 'pxnext')"
R1_OLD = "STARTS = ('px', 'py')"
R2_NEW = """        # [v200] scan start pointer: 'px' = ptr_x[b_eff] for every pre-existing
        # cell; 'py' = ptr_y[b_eff] clamped to n (the pystart hypothesis);
        # 'pxnext' = [v232] ptr_x[b_eff + 1] (one batch later; n when
        # b_eff + 1 == bx, since ptr_x[Bx] = n per L267/L268).  The
        # local exclusion / local row1 origins use the same pointer.
        if c['start'] == 'py':
            xf = int(py[b_eff])
        elif c['start'] == 'pxnext':
            # [v232] bx == 1 is the kernel's own gate (args_.seg = (bx > 1)):
            # the xb block is skipped entirely, so the origin stays 0 -- with
            # ptr_x = [0, N] that is the same scan order as pxnext (= N) but a
            # different local-exclusion origin, and only this form is
            # bit-identical to the v232 kernel.  See NOTES §1.
            if bx > 1:
                xf = int(px[b_eff + 1]) if (b_eff + 1) < bx else int(n)
            else:
                xf = 0
        else:
            xf = int(px[b_eff])
        if xf > n:
            xf = n"""
R2_OLD = """        # [v200] scan start pointer: 'px' = ptr_x[b_eff] for every pre-existing
        # cell; 'py' = ptr_y[b_eff] clamped to n (the pystart hypothesis).  The
        # local exclusion / local row1 origins use the same pointer.
        xf = int(py[b_eff]) if c['start'] == 'py' else int(px[b_eff])
        if xf > n:
            xf = n"""
R3_NEW = """        # [v200] scan start pointer; see golden() for the same three lines.
        if c['start'] == 'py':
            xf = int(py[b_eff])
        elif c['start'] == 'pxnext':        # [v232], same bx == 1 gate as golden()
            if bx > 1:
                xf = int(px[b_eff + 1]) if (b_eff + 1) < bx else int(n)
            else:
                xf = 0
        else:
            xf = int(px[b_eff])
        if xf > n:
            xf = n"""
R3_OLD = """        # [v200] scan start pointer; see golden() for the same three lines.
        xf = int(py[b_eff]) if c['start'] == 'py' else int(px[b_eff])
        if xf > n:
            xf = n"""
R4_NEW_HEAD = "    # [v232] Off-by-one on the wrap origin: the scan opens ONE BATCH LATER, at"
R4_NEW_TAIL = "                           'later) instead of ptr_x[b] -- v232 off-by-one'))\n"
R4_OLD = ''
# STARTS 的 12 行注释块（整段删掉）
R5_NEW_HEAD = "# 'pxnext' : [v232] the scan window opens ONE BATCH LATER, at"
R5_NEW_TAIL = "#        \"case 1 is invisible\" statement).  See NOTES §1.\n"
R5_OLD = ''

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
    """删掉 [head ... tail] 这整段（含两端），断言唯一。"""
    assert text.count(head) == 1, 'head 不唯一: %r' % head
    i = text.index(head)
    j = text.index(tail, i)
    return text[:i] + text[j + len(tail):]


def main():
    cur = io.open(REF, encoding='utf-8', newline='').read()
    cur_bytes = open(REF, 'rb').read()
    say('=' * 92)
    say('[v232] tools/radius_ref.py 改动审计（只增不改）')
    say('=' * 92)
    say('当前     : %d B  md5=%s' % (len(cur_bytes),
                                  hashlib.md5(cur_bytes).hexdigest().upper()))
    assert b'\r' not in cur_bytes

    # ---- 反向替换
    t = cur
    n1 = t.count(R1_NEW)
    assert n1 == 1, 'R1 anchor %d' % n1
    t = t.replace(R1_NEW, R1_OLD)
    n2 = t.count(R2_NEW)
    assert n2 == 1, 'R2 anchor %d' % n2
    t = t.replace(R2_NEW, R2_OLD)
    n3 = t.count(R3_NEW)
    assert n3 == 1, 'R3 anchor %d' % n3
    t = t.replace(R3_NEW, R3_OLD)
    t = cut(t, R4_NEW_HEAD, R4_NEW_TAIL)
    t = cut(t, R5_NEW_HEAD, R5_NEW_TAIL)
    b = t.encode('utf-8')
    with open(OLD, 'wb') as fh:
        fh.write(b)
    say('逆向还原 : %d B  md5=%s' % (len(b), hashlib.md5(b).hexdigest().upper()))
    ok_md5 = hashlib.md5(b).hexdigest().upper() == OLD_MD5
    ok_size = len(b) == OLD_SIZE
    say('断言 1 恢复出的文件 md5 == 任务书给的改动前 md5 (%s) : %s'
        % (OLD_MD5, ok_md5))
    say('断言 2 恢复出的文件字节数 == %d : %s（实测 %d）'
        % (OLD_SIZE, ok_size, len(b)))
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
    NEW_NAME = 'wrap-nextstart-global-scan'
    NEW_IDX = [i for i, c in enumerate(REFN.MATRIX) if c['name'] == NEW_NAME]
    same_cells = ([c for c in REFN.MATRIX if c['name'] != NEW_NAME] == REFO.MATRIX)
    say('断言 4 去掉新格后，新旧 MATRIX **逐项逐键相同**（新格插在 %r 位，其后两格顺延） : %s'
        % (NEW_IDX, same_cells))
    say('          新格名 = %r' % (REFN.MATRIX[NEW_IDX[0]]['name'],))
    say('          新格 = %r' % ({k: v for k, v in REFN.MATRIX[NEW_IDX[0]].items()},))
    say('          新格是最后一格吗: %s（旧末格 %r 仍在其后）'
        % (NEW_IDX[0] == len(REFN.MATRIX) - 1, REFN.MATRIX[-1]['name']))
    say('')

    # ---- 旧格行为逐元素对比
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
        for k in range(OLD_CELLS):
            nm = REFO.MATRIX[k]['name']
            a = REFO.golden(case, REFO.MATRIX[k])
            c = REFN.golden(case, nm)
            if not np.array_equal(a, c):
                bad += 1
                if bad <= 5:
                    say('  !! case#%d 格 %s 变了：%d 个元素'
                        % (ci, nm, int((a != c).sum())))
    say('断言 5 %d 用例 × %d 旧格 = %d 次 golden() 逐元素比 : %d 次不同'
        % (len(cases), OLD_CELLS, len(cases) * OLD_CELLS, bad))
    say('')

    # ---- 两条回归恒等式（任务书点名要重跑确认）
    say('=' * 92)
    say('回归（任务书点名）：① v115 ≡ suffix-attrlocal-global-scan  '
        '② v218 ≡ wrap-attrlocal-global-scan')
    say('=' * 92)
    say('  这两条是**真 kernel** 的读数，由 build/_v232_03_cells.py（hostsim 跑 '
        'v115/v218 的 kernel）与 cell_diff 给出；本脚本只核 ref 侧：')
    say('  ① 的格存在且未变: %s' % ('suffix-attrlocal-global-scan' in REFO._CELL_BY_NAME
                                  and REFO._CELL_BY_NAME['suffix-attrlocal-global-scan']
                                  == REFN._CELL_BY_NAME['suffix-attrlocal-global-scan']))
    say('  ② 的格存在且未变: %s' % ('wrap-attrlocal-global-scan' in REFO._CELL_BY_NAME
                                  and REFO._CELL_BY_NAME['wrap-attrlocal-global-scan']
                                  == REFN._CELL_BY_NAME['wrap-attrlocal-global-scan']))
    say('')

    # ---- 新格与 v218 格在 12 个 PLAN 用例上是否可分辨
    say('=' * 92)
    say('新格 wrap-nextstart-global-scan vs v218 格 wrap-attrlocal-global-scan（ref 侧）')
    say('=' * 92)
    plan = [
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
    sep = 0
    for i, kw in enumerate(plan):
        case = REFN.gen_case(2300 + i, **kw)
        a = REFN.golden(case, 'wrap-attrlocal-global-scan')
        c = REFN.golden(case, 'wrap-nextstart-global-scan')
        d = -1 if a.shape != c.shape else int((a != c).sum())
        sep += 1 if d else 0
        say('  case%02d bx=%d by=%d ign=%d : diff=%d %s'
            % (i, kw['bx'], kw['by'], int(kw['ignore_same']), d,
               '← 能分辨' if d else '同（本用例不可分辨）'))
    say('')
    say('⇒ %d/12 条 PLAN 用例上两格可分辨。' % sep)

    fail = 0
    for cond, name in ((ok_md5 and ok_size, '逆向 md5/字节数'),
                       (ok_n, '格数 66->67'),
                       (same_cells, '旧 66 格 dict 未变'),
                       (bad == 0, '旧格行为逐元素未变')):
        if not cond:
            fail += 1
            say('  !! 未通过：%s' % name)
    say('')
    say('RESULT: %s' % ('ALL PASS' if fail == 0 else 'FAIL (%d)' % fail))
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(OUT) + '\n')
    assert b'\r' not in open(LOG, 'rb').read()
    print('\n[log] build/_v232_02_refcheck.log')
    return 0 if fail == 0 else 1


if __name__ == '__main__':
    sys.exit(main())

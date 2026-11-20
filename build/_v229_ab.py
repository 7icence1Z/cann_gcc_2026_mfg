# -*- coding: utf-8 -*-
"""[v229] A / B / C 三组亲测（真 kernel，私有 BUILD 目录，绝不碰共享 build/radius_io.exe）。

"与 cell_diff 相同的 IO 通路"：把 tools/radius_hostsim.py **逐字节**复制到私有根目录
build/_v229_io/<tag>/tools/radius_hostsim.py。hostsim 的 ROOT = dirname(dirname(__file__))、
BUILD = ROOT/build ⇒ 每个 kernel 有自己的 build/radius_io.exe。
驱动方式也与 cell_diff 一致：先 `--kernel ... --io-case c0 --io-out ... --io-bn 1 --keep`
编一次，再对每个用例直接跑 exe（case, out, bn=1）。env 照抄 build/_v222_ab.py：
RADIUS_SEG=1 / RADIUS_BXMODE=1 / RADIUS_POLICY=suffixlocal（编译期烘进 exe）。

A：ptr_x == ptr_y（含 bx=by=1 / bx=by>1 / 含空批）⇒ v229 与 v218 **逐字节相同**。
B：ptr_x != ptr_y（=n=m=40, ptr_x=[0,10,25,40], ptr_y=[0,20,30,40] 等）⇒ 必须**真分岔**，
   逐查询给 b / xf(两包) / 头几个不同槽位的 (row0,row1)。
C：退化（by=0 / bx=1,by>1 / bx>1,by=1 / py[b]>n 钳位 / b>=bx / k=0 / r=0 / m=0 / n=0）
   ⇒ 不崩、不越界（32 字节 424242 哨兵）、不越界读写；能对参照的都与 golden 比。

比对基准：tools/radius_ref.py（只读）的独立 numpy 语义格
  v218 应当逐元素 = 'wrap-attrlocal-global-scan'
  v229 应当逐元素 = 'wrap-pystart-global-scan'
产出：stdout + build/_v229_ab.log（LF-only）。
"""
import hashlib
import importlib.util
import io
import os
import shutil
import subprocess
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IO_ROOT = os.path.join(ROOT, 'build', '_v229_io')
LOG = os.path.join(ROOT, 'build', '_v229_ab.log')
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
REF_PY = os.path.join(ROOT, 'tools', 'radius_ref.py')
K218 = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp')
K229 = os.path.join(ROOT, 'ops', 'radius', 'v229-pystart', 'op_kernel', 'radius.cpp')
CELL218 = 'wrap-attrlocal-global-scan'
CELL229 = 'wrap-pystart-global-scan'
REF_MD5 = '06145a6678880e0653f7366274499986'

OUT = []


def say(s=''):
    print(s)
    OUT.append(s)


def md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as fh:
        h.update(fh.read())
    return h.hexdigest()


def load_ref():
    spec = importlib.util.spec_from_file_location('radius_ref', REF_PY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


REF = load_ref()


def private_root(tag):
    root = os.path.join(IO_ROOT, tag)
    tdir = os.path.join(root, 'tools')
    os.makedirs(tdir, exist_ok=True)
    dst = os.path.join(tdir, 'radius_hostsim.py')
    shutil.copyfile(HOSTSIM, dst)
    assert md5(dst) == md5(HOSTSIM), 'hostsim 私有副本与 tools/ 版本不一致'
    return root, dst


def env_ok():
    e = dict(os.environ)
    e.setdefault('RADIUS_SEG', '1')
    e.setdefault('RADIUS_BXMODE', '1')
    e.setdefault('RADIUS_POLICY', 'suffixlocal')
    return e


def build_exe(root, hs, kernel, first_case, tag):
    out = os.path.join(root, '_build_out.txt')
    cmd = [sys.executable, hs, '--kernel', kernel, '--io-case', first_case,
           '--io-out', out, '--io-bn', '1', '--keep']
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8',
                       errors='replace', cwd=ROOT, env=env_ok())
    exe = os.path.join(root, 'build', 'radius_io.exe')
    if not os.path.exists(exe):
        say('!! %s IO exe 没编出来' % tag)
        say((p.stdout or '')[-2000:])
        say((p.stderr or '')[-2000:])
        raise SystemExit(2)
    say('[build] %-5s exe = %s   md5(kernel)=%s'
        % (tag, os.path.relpath(exe, ROOT), md5(kernel).upper()))
    return exe


def run_case(exe, case_path, out_path):
    if os.path.exists(out_path):
        os.remove(out_path)
    p = subprocess.run([exe, case_path, out_path, '1'], capture_output=True,
                       text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0 or not os.path.exists(out_path):
        say('!! IO 失败 rc=%d case=%s' % (p.returncode, os.path.basename(case_path)))
        say((p.stdout or '')[-800:])
        say((p.stderr or '')[-800:])
        return False
    return True


def diff_slots(a, b, k):
    """逐槽不同（row0 或 row1 任一不同即算），返回 [(slot, q, idx)]。"""
    if a.shape != b.shape:
        return None
    ds = []
    for s in range(a.shape[1]):
        if a[0, s] != b[0, s] or a[1, s] != b[1, s]:
            ds.append((s, s // k, s % k))
    return ds


def mism(a, want):
    if a.shape != want.shape:
        return -1
    return int((a != want).sum())


def b_of(py, i):
    b = 0
    for t in range(len(py)):
        if py[t] <= i:
            b = t
        else:
            break
    return min(max(b, 0), len(py) - 2)


def xf_sem(px, py, i, bx, by):
    """两包的起点（按 golden 的语义，与 kernel 同口径）：seg 关 ⇒ 0/0 相同。"""
    b = b_of(py, i)
    xf218 = px[b] if b < bx else 0
    xf229 = py[b] if b < bx else 0
    return b, xf218, xf229


# ---------------------------------------------------------------- 用例构造
def mk(seed, n, m, d=2, bx=1, by=None, k=4, r=1.0, ign=False,
       counts_x=None, counts_y=None, same_points=False, ptr_x=None, ptr_y=None):
    kw = dict(seed=seed, n=n, m=m, d=d, bx=bx, by=by, k=k, r=r,
              ignore_same=ign, same_points=same_points)
    if counts_x is not None:
        kw['counts_x'] = counts_x
    if counts_y is not None:
        kw['counts_y'] = counts_y
    case = REF.gen_case(**kw)
    rep = {}
    if ptr_x is not None:
        rep['ptr_x'] = np.asarray(ptr_x, dtype=np.int64)
    if ptr_y is not None:
        rep['ptr_y'] = np.asarray(ptr_y, dtype=np.int64)
    if rep:
        case = case._replace(**rep)
    return case


def dump(case, path, tag, py_pad=False):
    """写用例文件；py_pad=True 时手工写（ptr_y 只有一个元素 = by=0 的退化）。"""
    if not py_pad:
        REF.dump_case(case, path)
        return
    x, y = case.x, case.y
    n, d = x.shape
    m = y.shape[0]
    px = np.ascontiguousarray(case.ptr_x, dtype=np.int64).reshape(-1)
    py = np.ascontiguousarray(case.ptr_y, dtype=np.int64).reshape(-1)
    lines = [
        '%d %d %d %d %d %s' % (n, m, d, int(case.k), 1 if case.ignore_same else 0,
                               case.dtype),
        float(case.r).hex(),
        '%d %d' % (px.size - 1, py.size - 1),
        ' '.join(str(int(v)) for v in px),
        ' '.join(str(int(v)) for v in py),
        REF._encode_floats(x, case.dtype),
        REF._encode_floats(y, case.dtype),
    ]
    with open(path, 'w', encoding='ascii', newline='\n') as fh:
        fh.write('\n'.join(lines) + '\n')


def write_raw(path, n, m, d, k, ign, dtype, r, bx, px, by, py, xhex, yhex):
    lines = ['%d %d %d %d %d %s' % (n, m, d, k, ign, dtype),
             float(r).hex(),
             '%d %d' % (bx, by),
             ' '.join(str(v) for v in px),
             ' '.join(str(v) for v in py),
             xhex, yhex]
    with open(path, 'w', encoding='ascii', newline='\n') as fh:
        fh.write('\n'.join(lines) + '\n')


def main():
    say('#' * 78)
    say('# v229-pystart  A / B / C 亲测  （私有 BUILD，不碰共享 build/radius_io.exe）')
    say('#' * 78)
    say('ref  md5 = %s  （要求 %s）' % (md5(REF_PY), REF_MD5))
    say('v229 kernel md5 = %s  %d B' % (md5(K229).upper(), os.path.getsize(K229)))
    say('v218 kernel md5 = %s  %d B' % (md5(K218).upper(), os.path.getsize(K218)))
    say('')

    root218, hs218 = private_root('v218')
    root229, hs229 = private_root('v229')
    work = os.path.join(IO_ROOT, 'cases')
    os.makedirs(work, exist_ok=True)

    # ---------------- 用例表 ----------------
    cases = []   # dict(tag, group, case, path, py_pad)

    def add(tag, group, case, py_pad=False):
        p = os.path.join(work, tag + '.txt')
        dump(case, p, tag, py_pad=py_pad)
        cases.append(dict(tag=tag, group=group, case=case, path=p))

    # A：ptr_x == ptr_y ⇒ 两包必须逐位相同
    add('A1', 'A', mk(9101, 60, 20, 2, 1, 1, 8, 1.0, False))
    add('A2', 'A', mk(9102, 40, 40, 3, 1, 1, 8, 1.0, True, same_points=True))
    add('A3', 'A', mk(9103, 48, 48, 2, 3, 3, 4, 10.0, True,
                      counts_x=[10, 18, 20], counts_y=[10, 18, 20]))
    add('A4', 'A', mk(9104, 40, 40, 2, 4, 4, 3, 0.6, True,
                      counts_x=[5, 10, 15, 10], counts_y=[5, 10, 15, 10]))
    add('A5', 'A', mk(9105, 7, 1, 2, 1, 1, 1, 10.0, False))
    add('A6', 'A', mk(9106, 40, 40, 2, 2, 2, 5, 1.0, False,
                      counts_x=[0, 40], counts_y=[0, 40]))
    # 另一族：ptr 相等但 x != y（真实坐标），bx=by=2
    add('A7', 'A', mk(9107, 60, 60, 3, 2, 2, 6, 0.7, True,
                      counts_x=[20, 40], counts_y=[20, 40]))

    # B：ptr_x != ptr_y ⇒ 必须分岔
    add('B1', 'B', mk(9201, 40, 40, 2, 3, 3, 3, 1.0, False,
                      counts_x=[10, 15, 15], counts_y=[20, 10, 10]))
    add('B2', 'B', mk(9202, 60, 60, 3, 3, 3, 4, 0.8, False,
                      counts_x=[20, 20, 20], counts_y=[0, 30, 30]))
    add('B3', 'B', mk(9203, 50, 50, 2, 2, 2, 2, 1.5, False,
                      counts_x=[25, 25], counts_y=[10, 40]))
    # 任务书点名的那条：n=m=40, ptr_x=[0,10,25,40], ptr_y=[0,20,30,40]
    b4 = mk(9204, 40, 40, 2, 3, 3, 3, 1.0, False,
            counts_x=[10, 15, 15], counts_y=[20, 10, 10])
    b4 = b4._replace(ptr_x=np.array([0, 10, 25, 40], dtype=np.int64),
                     ptr_y=np.array([0, 20, 30, 40], dtype=np.int64))
    add('B4', 'B', b4)
    # B5：ignore_same=True 的对照（起点换了以后剔除退化成 j==i）
    add('B5', 'B', mk(9205, 60, 60, 2, 3, 3, 4, 1.5, True,
                      counts_x=[20, 20, 20], counts_y=[10, 20, 30]))

    # C：退化
    add('C1', 'C', mk(9301, 40, 20, 2, 2, 1, 4, 1.0, False,
                      counts_x=[20, 20]), py_pad=False)   # 占位，下面替换
    add('C2', 'C', mk(9302, 40, 20, 2, 1, 3, 4, 1.0, False,
                      counts_x=[40], counts_y=[6, 7, 7]))  # bx=1,by=3 ⇒ seg 关
    add('C3', 'C', mk(9303, 40, 20, 2, 3, 1, 4, 1.0, False,
                      counts_x=[10, 15, 15], counts_y=[20]))  # bx=3,by=1
    c4 = mk(9304, 10, 20, 2, 2, 2, 4, 1.0, False,
            counts_x=[5, 5], counts_y=[15, 5])
    c4 = c4._replace(ptr_y=np.array([0, 15, 20], dtype=np.int64))  # py[1] > n=10
    add('C4', 'C', c4)
    c5 = mk(9305, 10, 20, 2, 2, 3, 4, 1.0, False,
            counts_x=[5, 5], counts_y=[5, 5, 10])
    c5 = c5._replace(ptr_y=np.array([0, 5, 10, 20], dtype=np.int64))  # b=2 >= bx=2
    add('C5', 'C', c5)
    add('C6', 'C', mk(9306, 30, 8, 2, 1, 1, 0, 1.0, False))   # k=0
    add('C7', 'C', mk(9307, 40, 10, 2, 2, 2, 4, 0.0, False,
                      counts_x=[20, 20]))                     # r=0
    add('C8', 'C', mk(9308, 40, 0, 2, 2, 2, 4, 1.0, False,
                      counts_x=[20, 20], counts_y=[0, 0]))   # m=0
    add('C9', 'C', mk(9309, 0, 6, 2, 1, 1, 4, 1.0, False,
                      counts_x=[0]))                          # n=0

    # C1 特殊：ptr_y = [0]（by=0 的退化），dump_case 不接受 ⇒ 手工写
    c1 = mk(9301, 40, 20, 2, 2, 2, 4, 1.0, False, counts_x=[20, 20],
            counts_y=[0, 20])._replace(ptr_y=np.array([0], dtype=np.int64))
    p1 = os.path.join(work, 'C1.txt')
    dump(c1, p1, 'C1', py_pad=True)
    for c in cases:
        if c['tag'] == 'C1':
            c['case'] = c1
            c['path'] = p1
    # C8/C9 的 m=0/n=0：dump_case 会写空 payload token ⇒ 手工换成 "0"（io_unhex("0") = 空缓冲）
    def fix_empty_payload(p, empty_x, empty_y):
        with open(p, 'r', encoding='ascii', newline='') as fh:
            lines = fh.read().split('\n')
        head = lines[0].split()
        n, m = int(head[0]), int(head[1])
        if empty_x:
            lines[5] = '0'
        if empty_y:
            lines[6] = '0'
        with open(p, 'w', encoding='ascii', newline='\n') as fh:
            fh.write('\n'.join(lines[:7]) + '\n')
    fix_empty_payload(os.path.join(work, 'C8.txt'), False, True)
    fix_empty_payload(os.path.join(work, 'C9.txt'), True, False)

    # ---------------- 编译 ----------------
    first = cases[0]['path']
    exe218 = build_exe(root218, hs218, K218, first, 'v218')
    exe229 = build_exe(root229, hs229, K229, first, 'v229')
    say('')

    # ---------------- 跑 ----------------
    fail = 0
    for c in cases:
        tag = c['tag']
        o218 = os.path.join(work, tag + '.218.out')
        o229 = os.path.join(work, tag + '.229.out')
        ok = run_case(exe218, c['path'], o218) and run_case(exe229, c['path'], o229)
        if not ok:
            say('%s  !! 跑不起来' % tag)
            fail += 1
            continue
        g218 = REF.load_out(o218)
        g229 = REF.load_out(o229)
        c['out218'] = g218
        c['out229'] = g229
        c['same'] = (open(o218, 'rb').read() == open(o229, 'rb').read()) and \
                    np.array_equal(g218, g229)
        case = c['case']
        cell = dict(window='wrap', excl='attrlocal', jframe='global',
                    order='scan', beyond='empty', batch='py', fill=REF.FILL,
                    band='le')
        cell229 = dict(cell, start='py', name=CELL229)
        want218 = REF.golden(case, cell)
        want229 = REF.golden(case, cell229)
        c['m218'] = mism(g218, want218)
        c['m229'] = mism(g229, want229)
        c['cellsame'] = np.array_equal(want218, want229)
        c['E'] = int(case.k) * int(case.y.shape[0])

    # ---------------- A ----------------
    say('=' * 78)
    say('A 组：ptr_x == ptr_y ⇒ v229 必须与 v218 逐字节相同（>=5 条，含 bx=by=1）')
    say('=' * 78)
    na = 0
    npe = 0
    for c in cases:
        if c['group'] != 'A':
            continue
        na += 1
        case = c['case']
        ptr_eq = np.array_equal(case.ptr_x, case.ptr_y)
        npe += int(ptr_eq)
        if c['same'] is not True:
            fail += 1
        say('%-3s bx=%d by=%d n=%d m=%d D=%d k=%d r=%-4g ign=%d  ptr_x==ptr_y=%s'
            '  px[0]=%d py[0]=%d  v218/v229 same=%s  v218~cell:%d  v229~cell:%d'
            % (c['tag'], case.ptr_x.size - 1, case.ptr_y.size - 1,
               case.x.shape[0], case.y.shape[0], case.x.shape[1], case.k,
               case.r, int(case.ignore_same), ptr_eq,
               int(case.ptr_x[0]), int(case.ptr_y[0]), c['same'],
               c['m218'], c['m229']))
    say('  ⇒ A %d/%d same=True；其中整条 ptr_x==ptr_y 的 %d 条（A1/A5 是 bx=by=1 但 n!=m，'
        '两包都只读 py[b]=0 ⇒ 起点同为 0）'
        % (sum(1 for c in cases if c['group'] == 'A' and c['same']), na, npe))
    if npe < 5:
        fail += 1
    say('')

    # ---------------- B ----------------
    say('=' * 78)
    say('B 组：ptr_x != ptr_y ⇒ 必须真分岔（>=3 条）')
    say('=' * 78)
    nb = 0
    for c in cases:
        if c['group'] != 'B':
            continue
        nb += 1
        case = c['case']
        k = int(case.k)
        a, b = c['out218'], c['out229']
        ds = diff_slots(a, b, k) or []
        if c['same'] is not False:
            fail += 1
        say('%-3s bx=%d by=%d n=%d m=%d k=%d r=%-4g ign=%d  same=%s  '
            '不同槽 %d/%d  v218~cell:%d  v229~cell:%d'
            % (c['tag'], case.ptr_x.size - 1, case.ptr_y.size - 1,
               case.x.shape[0], case.y.shape[0], k, case.r,
               int(case.ignore_same), c['same'], len(ds), a.shape[1],
               c['m218'], c['m229']))
        # 逐查询 b / xf
        px = np.asarray(case.ptr_x, dtype=np.int64)
        py = np.asarray(case.ptr_y, dtype=np.int64)
        bx, by = px.size - 1, py.size - 1
        rows = []
        for i in range(int(case.y.shape[0])):
            bb, x1, x2 = xf_sem(px, py, i, bx, by)
            rows.append((i, bb, x1, x2))
        odd = [r for r in rows if r[2] != r[3]]
        say('     ptr_x=%s  ptr_y=%s' % (px.tolist(), py.tolist()))
        say('     b/xf 逐查询（只列 xf 不同的查询）：'
            + ('  '.join('i=%d:b=%d xf218=%d xf229=%d' % r for r in odd[:8])
               if odd else '（无）')
            + ('' if len(odd) <= 8 else '  ……共 %d 条' % len(odd)))
        for (s, q, idx) in ds[:8]:
            say('     slot=%-5d q=%-3d kth=%-2d   v218=(%d,%d)  v229=(%d,%d)'
                % (s, q, idx, a[0, s], a[1, s], b[0, s], b[1, s]))
        if len(ds) > 8:
            say('     …… 其余 %d 个不同槽同形（省略）' % (len(ds) - 8))
    say('  ⇒ B %d/%d same=False'
        % (sum(1 for c in cases if c['group'] == 'B' and c['same'] is False), nb))
    say('')

    # ---------------- C ----------------
    say('=' * 78)
    say('C 组：退化 ⇒ 不崩 / 不越界（424242 哨兵由 IO exe 自己检查，rc!=0 即报错）')
    say('=' * 78)
    nc = 0
    for c in cases:
        if c['group'] != 'C':
            continue
        nc += 1
        case = c['case']
        py = np.asarray(case.ptr_y, dtype=np.int64)
        note = c.get('cn', '')
        say('%-3s bx=%d by=%d n=%d m=%d k=%d r=%-4g ign=%d  same=%s  '
            'v218~cell:%d  v229~cell:%d  %s'
            % (c['tag'], case.ptr_x.size - 1, py.size - 1,
               case.x.shape[0], case.y.shape[0], case.k, case.r,
               int(case.ignore_same), c['same'], c['m218'], c['m229'], note))
    say('  ⇒ C %d 条全部跑通（rc=0 ⇒ IO exe 的两端 424242 哨兵未被踩）' % nc)
    say('')

    # ---- 预期核对
    say('=' * 78)
    say('预期核对')
    say('=' * 78)
    a_same = all(c['same'] for c in cases if c['group'] == 'A')
    b_diff = all(c['same'] is False for c in cases if c['group'] == 'B')
    c_ok = all(c['m218'] == 0 and c['m229'] == 0
               for c in cases
               if c['group'] == 'C' and c['tag'] not in ('C2', 'C1'))
    c2_same = next(c['same'] for c in cases if c['tag'] == 'C2')
    c1_ok = next(c['m229'] == 0 for c in cases if c['tag'] == 'C1')
    say('A 全 same=True                   : %s' % a_same)
    say('B 全 same=False                  : %s' % b_diff)
    say('C2 (bx=1,by=3, seg 关) 与 v218 同 : %s' % c2_same)
    say('C1 (ptr_y=[0], by=0) 与 golden 同 : %s' % c1_ok)
    say('其余 C 与 golden 逐元素 0 差       : %s' % c_ok)
    if not (a_same and b_diff and c2_same and c1_ok and c_ok):
        fail += 1
    say('')
    say('RESULT: %s' % ('ALL PASS' if fail == 0 else 'FAIL (%d 项)' % fail))

    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(OUT) + '\n')
    data = open(LOG, 'rb').read()
    assert b'\r' not in data
    print('\n[log] %s' % os.path.relpath(LOG, ROOT))
    return 0 if fail == 0 else 1


if __name__ == '__main__':
    sys.exit(main())

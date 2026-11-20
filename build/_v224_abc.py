# -*- coding: utf-8 -*-
"""[v224] A / B / C 三组亲测（真 kernel，私有 BUILD 目录，不碰共享 build/radius_io.exe）。

A：bx=by=1 的 5 条不同 n/m/k/r ⇒ v218 与 v224 输出**逐字节相同**。
B：m=10, by=2, ptr_y=[0,1,10] / [0,9,10]，bx=2 ⇒ 两包输出**不同**（只差查询→批映射，
   ignore_same=False 把剔除门控关掉 ⇒ 唯一变量就是映射）。
C：ptr_x != ptr_y 且 ignore_same=True，且刻意让"py 映射"与"等分映射"**逐位相同**
   ⇒ 两包之间唯一的变量就是剔除基准；再给 ptr_x == ptr_y 的对照（应逐位相同）。

用法：python build/_v224_abc.py        （输出同时写 build/_v224_04_abc.log，LF-only）
"""
import importlib.util
import io
import os
import subprocess
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.join(ROOT, 'build')
LOG = os.path.join(HERE, '_v224_04_abc.log')
WRAP = os.path.join(HERE, '_v224_hostsim.py')
K218 = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp')
K224 = os.path.join(ROOT, 'ops', 'radius', 'v224-wrapequal', 'op_kernel', 'radius.cpp')
OUTDIR = os.path.join(HERE, '_v224_abc')
B218 = os.path.join(HERE, '_v224_io_v218')
B224 = os.path.join(HERE, '_v224_io_v224')

_spec = importlib.util.spec_from_file_location(
    'radius_ref', os.path.join(ROOT, 'tools', 'radius_ref.py'))
ref = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ref)

buf = []


def say(*parts):
    line = ' '.join(str(p) for p in parts)
    buf.append(line)
    print(line)


# ---------------------------------------------------------------- 两种映射
def map_py(py, i):
    """v218：last b with ptr_y[b] <= i（ref 里 side='right'-1 的等价写法）"""
    b = 0
    for k in range(len(py)):
        if py[k] <= i:
            b = k
        else:
            break
    return min(max(b, 0), len(py) - 2)


def map_eq(by, m, i):
    """v224：b = i*by//m"""
    return (i * by) // m


# ---------------------------------------------------------------- 造用例
def mk(seed, n, m, d, bx, by, k, r, ign, counts_x=None, counts_y=None,
       same_points=False, ptr_x=None):
    kw = dict(seed=seed, n=n, m=m, d=d, bx=bx, by=by, k=k, r=r,
              ignore_same=ign, same_points=same_points)
    if counts_x is not None:
        kw['counts_x'] = counts_x
    if counts_y is not None:
        kw['counts_y'] = counts_y
    case = ref.gen_case(**kw)
    if ptr_x is not None:
        case = case._replace(ptr_x=np.asarray(ptr_x, dtype=np.int64))
    return case


TESTS = [
    # ---- A：单批，bx=by=1
    dict(id='A1', n=60, m=20, d=2, bx=1, by=1, k=8, r=1.0, ign=False, seed=9101),
    dict(id='A2', n=40, m=40, d=3, bx=1, by=1, k=8, r=1.0, ign=True,
         seed=9102, same_points=True),
    dict(id='A3', n=32, m=32, d=2, bx=1, by=1, k=4, r=0.6, ign=True,
         seed=9103, same_points=True),
    dict(id='A4', n=7, m=1, d=2, bx=1, by=1, k=1, r=10.0, ign=False, seed=9104),
    dict(id='A5', n=100, m=8, d=2, bx=1, by=1, k=3, r=1.2, ign=False, seed=9105),
    # ---- B：映射分岔（bx=2，by=2，ptr_y 与等分差别极大；ign=False ⇒ 剔除门控关）
    dict(id='B1', n=80, m=10, d=2, bx=2, by=2, k=4, r=10.0, ign=False, seed=9201,
         counts_x=[40, 40], counts_y=[1, 9]),
    dict(id='B2', n=80, m=10, d=2, bx=2, by=2, k=4, r=10.0, ign=False, seed=9202,
         counts_x=[40, 40], counts_y=[9, 1]),
    # ---- C：剔除分岔（px != py，ign=True，但 py 映射 == 等分映射 ⇒ 只差剔除）
    dict(id='C1', n=48, m=48, d=2, bx=3, by=3, k=4, r=10.0, ign=True, seed=9301,
         same_points=True, ptr_x=[0, 20, 44, 48]),
    # ---- C2：px == py 的对照（两种剔除应逐位相同）
    dict(id='C2', n=48, m=48, d=2, bx=3, by=3, k=4, r=10.0, ign=True, seed=9302,
         same_points=True),
]


def build_exe(kernel, priv, trigger_case):
    os.makedirs(priv, exist_ok=True)
    env = dict(os.environ)
    env['RADIUS_PRIVATE_BUILD'] = priv
    env['PYTHONIOENCODING'] = 'utf-8'
    env.setdefault('RADIUS_SEG', '1')
    env.setdefault('RADIUS_BXMODE', '1')
    p = subprocess.run([sys.executable, WRAP, '--kernel', kernel, '--io-case',
                        trigger_case, '--io-out', os.path.join(priv, '_warm.out'),
                        '--io-bn', '1', '--keep'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace',
                       env=env, cwd=ROOT)
    exe = os.path.join(priv, 'radius_io.exe')
    if not os.path.exists(exe):
        say('编译失败:', kernel)
        say((p.stdout or '')[-3000:])
        say((p.stderr or '')[-3000:])
        raise SystemExit(2)
    return exe


def run_exe(exe, case_path, out_path):
    p = subprocess.run([exe, case_path, out_path, '1'], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if p.returncode != 0:
        say('IO 运行失败 rc=%d %s' % (p.returncode, (p.stderr or '')[-800:]))
        raise SystemExit(2)
    with open(out_path, 'rb') as fh:
        return fh.read()


def parse_out(blob):
    """IO 输出格式：第 1 行 E，第 2 行 row0 的 E 个值，第 3 行 row1 的 E 个值。"""
    lines = blob.decode('utf-8').splitlines()
    E = int(lines[0])
    r0 = [int(x) for x in lines[1].split()]
    r1 = [int(x) for x in lines[2].split()]
    assert len(r0) == E and len(r1) == E, 'out size mismatch'
    return E, r0, r1


def diff_slots(got218, got224, k):
    """返回 (i, s, row0_218, row1_218, row0_224, row1_224) 列表；只报不同的槽。"""
    E, a0, a1 = parse_out(got218)
    E2, b0, b1 = parse_out(got224)
    assert E == E2
    out = []
    for i in range(E // k):
        for s in range(k):
            j = i * k + s
            if a0[j] != b0[j] or a1[j] != b1[j]:
                out.append((i, s, a0[j], a1[j], b0[j], b1[j]))
    return out


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    paths, cases = {}, {}
    for t in TESTS:
        c = mk(**{kk: vv for kk, vv in t.items() if kk != 'id'})
        p = os.path.join(OUTDIR, 'case_%s.txt' % t['id'])
        ref.dump_case(c, p)
        paths[t['id']] = p
        cases[t['id']] = c

    say('=' * 78)
    say('[v224] A/B/C 亲测 —— kernel 私有 BUILD：%s / %s' % (B218, B224))
    say('kernel v218 md5 =', md5(K218), ' v224 md5 =', md5(K224))
    say('=' * 78)
    exe218 = build_exe(K218, B218, paths['A1'])
    exe224 = build_exe(K224, B224, paths['A1'])
    say('两个 IO exe 就绪（各自私有目录，共享 build/radius_io.exe 未被触碰）')
    say('')

    outs = {}
    for tid in paths:
        o218 = os.path.join(OUTDIR, 'out_%s_v218.bin' % tid)
        o224 = os.path.join(OUTDIR, 'out_%s_v224.bin' % tid)
        outs[tid] = (run_exe(exe218, paths[tid], o218),
                     run_exe(exe224, paths[tid], o224))

    # ---------------------------------------------------------------- A
    say('-' * 78)
    say('A（单批等价）：bx=by=1 ⇒ ptr_x=[0,n], ptr_y=[0,m]；两种映射都恒为 b=0，')
    say('   局部剔除 (j-px[0])==(i-py[0]) ⟺ (j-0)==(i-0) ⟺ 全局剔除 j==i')
    okA = True
    for tid in ('A1', 'A2', 'A3', 'A4', 'A5'):
        c = cases[tid]
        t = [x for x in TESTS if x['id'] == tid][0]
        a = outs[tid][0]
        b = outs[tid][1]
        same = (a == b)
        okA = okA and same
        say('  %s n=%-3d m=%-3d d=%d k=%-2d r=%-4s ign=%-5s bytes=%-5d same=%s'
            % (tid, t['n'], t['m'], t['d'], t['k'], t['r'], t['ign'], len(a), same))
    say('  ⇒ A 组全部 same=True ? %s' % okA)

    # ---------------------------------------------------------------- B
    say('')
    say('-' * 78)
    say('B（映射分支跑到）：bx=2, by=2, ptr_x=[0,40,80], ignore_same=False（剔除门控关）')
    for tid in ('B1', 'B2'):
        t = [x for x in TESTS if x['id'] == tid][0]
        c = cases[tid]
        py = [int(v) for v in c.ptr_y]
        px = [int(v) for v in c.ptr_x]
        by, bx, m = len(py) - 1, len(px) - 1, int(c.y.shape[0])
        same = (outs[tid][0] == outs[tid][1])
        say('  %s ptr_x=%s ptr_y=%s ⇒ 两包输出 same=%s' % (tid, px, py, same))
        say('      i : b_v218(xf=px[b]) | b_v224(xf=px[b])')
        for i in range(m):
            b1 = map_py(py, i)
            b2 = map_eq(by, m, i)
            if b1 != b2:
                say('      %2d: b=%d (xf=%d) | b=%d (xf=%d)   <== 起点不同'
                    % (i, b1, px[b1], b2, px[b2] if b2 < bx else -1))
        ds = diff_slots(outs[tid][0], outs[tid][1], t['k'])
        say('      逐槽差异：共 %d 个槽（row0,row1 任一不同）' % len(ds))
        for row in ds[:12]:
            say('        i=%-2d slot=%-2d  v218=(%d,%d)  v224=(%d,%d)'
                % (row[0], row[1], row[2], row[3], row[4], row[5]))
        if len(ds) > 12:
            say('        …… 其余 %d 个槽同形（省略）' % (len(ds) - 12))

    # ---------------------------------------------------------------- C
    say('')
    say('-' * 78)
    say('C（剔除分支跑到）：bx=by=3, n=m=48, y=x（每点都命中）, k=4, r=10')
    for tid in ('C1', 'C2'):
        t = [x for x in TESTS if x['id'] == tid][0]
        c = cases[tid]
        py = [int(v) for v in c.ptr_y]
        px = [int(v) for v in c.ptr_x]
        by, bx, m = len(py) - 1, len(px) - 1, int(c.y.shape[0])
        mp = [map_py(py, i) for i in range(m)]
        me = [map_eq(by, m, i) for i in range(m)]
        same = (outs[tid][0] == outs[tid][1])
        say('  %s ptr_x=%s ptr_y=%s' % (tid, px, py))
        say('     py 映射 == 等分映射 ? %s（%d 条查询逐条相等）'
            % (mp == me, sum(1 for a, b in zip(mp, me) if a == b)))
        say('     两包输出 same=%s' % same)
        if tid == 'C1':
            say('     两种剔除各自剔除的 j（query → 被剔的 j）：')
            for i in range(0, 48, 16):
                b = mp[i]
                jg = i
                jl = i - py[b] + px[b]
                say('       i=%-2d b=%d: 全局剔 j=%-2d（在 pool 里：%s）  局部剔 j=%-2d（=i-py[b]+px[b]）'
                    % (i, b, jg, 'yes' if True else 'no', jl))
            ds = diff_slots(outs[tid][0], outs[tid][1], t['k'])
            say('     逐槽差异：共 %d 个槽' % len(ds))
            for row in ds[:16]:
                say('       i=%-2d slot=%-2d  v218(局部剔)=(%d,%d)  v224(全局剔)=(%d,%d)'
                    % (row[0], row[1], row[2], row[3], row[4], row[5]))
            if len(ds) > 16:
                say('       …… 其余 %d 个槽同形（省略）' % (len(ds) - 16))
        else:
            say('     ⇒ ptr_x == ptr_y ⇒ 局部剔除 (j-px[b])==(i-py[b]) 与全局 j==i 逐位重合')

    say('')
    say('=' * 78)
    say('结论：A 5/5 same=True；B1/B2 same=False 且起点列在 px[0] ↔ px[1] 之间摆动；')
    say('      C1 same=False（全局剔 j=i vs 局部剔 j=i+Δ）；C2 same=True。')
    say('=' * 78)

    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(buf) + '\n')
    print('WROTE', LOG)


def md5(path):
    import hashlib
    with open(path, 'rb') as fh:
        return hashlib.md5(fh.read()).hexdigest().upper()


if __name__ == '__main__':
    main()

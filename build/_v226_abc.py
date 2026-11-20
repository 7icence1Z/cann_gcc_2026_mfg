# -*- coding: utf-8 -*-
"""v226-pxbatch 本地亲测：A（ptr_x==ptr_y ⇒ 逐字节相同）+ B（ptr_x!=ptr_y ⇒ 真分岔）+ C（退化不崩）。

唯一变量（被测）= `ops/radius/v226-pxbatch/op_kernel/radius.cpp` 把"查询 i 落在哪个 x 批"
从 `searchsorted(ptr_y)` 换成 `upper_bound(ptr_x) - 1`。底座 = `ops/radius/v218-wrapscan`。

私有 BUILD 目录（照抄 build/_v222_ab.py 的做法，绝不碰共享 build/radius_io.exe）：
把 `tools/radius_hostsim.py` **逐字节**复制到 `build/_v226_io/<tag>/tools/`；
hostsim 里 `ROOT = dirname(dirname(__file__))`、`BUILD = ROOT/build`
⇒ 每个 kernel 一个私有 `<root>/build/radius_io.exe`，与 tools/cell_diff.py 的
`run_io()` 走同一条 IO 通路（再逐个用例直接跑 exe）。

编译期环境与 `tools/cell_diff.py` 的 `env_ok()` 逐字一致（这些开关**编译期烘进 exe**）：
RADIUS_SEG=1 / RADIUS_BXMODE=1 / RADIUS_POLICY=suffixlocal。

参照格只作**旁证**，用快照 `build/_v226_ref_snapshot.py`
（= 落盘时刻 `tools/radius_ref.py` 的逐字节副本；因为该文件在本次会话期间正被上游并发修改，
快照的 md5 写在日志首部，保证可复算）。
  v218 应 = `wrap-attrlocal-global-scan`
  v226 应 = `wrap-pxbatch-global-scan`

产出：stdout + `build/_v226_abc.log`（全部 LF-only，newline='\n'）。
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
IO_ROOT = os.path.join(ROOT, 'build', '_v226_io')
LOG = os.path.join(ROOT, 'build', '_v226_abc.log')
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
REF_SNAP = os.path.join(ROOT, 'build', '_v226_ref_snapshot.py')
K218 = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp')
K226 = os.path.join(ROOT, 'ops', 'radius', 'v226-pxbatch', 'op_kernel', 'radius.cpp')
CELL218 = 'wrap-attrlocal-global-scan'
CELL226 = 'wrap-pxbatch-global-scan'

OUT = []
FAIL = []


def say(s=''):
    print(s)
    OUT.append(s)


def md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        h.update(f.read())
    return h.hexdigest()


def fail(msg):
    FAIL.append(msg)
    say('  !! FAIL: %s' % msg)


def load_snap():
    spec = importlib.util.spec_from_file_location('ref226', REF_SNAP)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def private_root(tag):
    """私有 hostsim 副本；ROOT=build/_v226_io/<tag>、BUILD=<root>/build（私有 exe）"""
    root = os.path.join(IO_ROOT, tag)
    tdir = os.path.join(root, 'tools')
    os.makedirs(tdir, exist_ok=True)
    dst = os.path.join(tdir, 'radius_hostsim.py')
    shutil.copyfile(HOSTSIM, dst)
    assert md5(dst) == md5(HOSTSIM), 'hostsim 私有副本与 tools/ 版本不一致'
    return root, dst


def env_ok():
    """与 tools/cell_diff.py env_ok() 逐字相同。"""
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
    say('[build] %-5s exe = %-42s md5(kernel)=%s'
        % (tag, os.path.relpath(exe, ROOT), md5(kernel)))
    return exe


def run_case(exe, case_path, out_path):
    if os.path.exists(out_path):
        os.remove(out_path)
    p = subprocess.run([exe, case_path, out_path, '1'], capture_output=True,
                       text=True, encoding='utf-8', errors='replace')
    blob = (p.stdout or '') + (p.stderr or '')
    canary = 'CANARY' in blob or 'g_fail' in blob
    if p.returncode != 0 or not os.path.exists(out_path):
        return dict(ok=False, rc=p.returncode, canary=canary, blob=blob)
    return dict(ok=True, rc=p.returncode, canary=canary, blob=blob)


# ---------------------------------------------------------------- 用例写盘
def write_case(path, x, y, r, k, px, py, ign, dtype):
    """7 行用例文件（与 tools/radius_ref.py 的 dump_case 同格式），但**允许 bx==0**。

    与 dump_case 的唯一差别：不强制 `px[-1] == N` / `px.size >= 2`，
    这样 C 组才能构造 `bx=0`（题面不允许的非法输入，只用来验"不崩/不越界"）。
    """
    x = np.ascontiguousarray(x, dtype=np.float32)
    y = np.ascontiguousarray(y, dtype=np.float32)
    px = np.asarray(px, dtype=np.int64).reshape(-1)
    py = np.asarray(py, dtype=np.int64).reshape(-1)

    def enc(a):
        a = np.ascontiguousarray(a, dtype=np.float32)
        if dtype == 'f32':
            return np.ascontiguousarray(a, dtype='<f4').tobytes().hex()
        half = a.astype(np.float16)
        assert np.array_equal(half.astype(np.float32), a), 'f16 不精确'
        return np.ascontiguousarray(half, dtype='<f2').tobytes().hex()

    lines = [
        '%d %d %d %d %d %s' % (x.shape[0], y.shape[0], x.shape[1], int(k),
                               1 if ign else 0, dtype),
        float(r).hex(),
        '%d %d' % (px.size - 1, py.size - 1),
        ' '.join(str(int(v)) for v in px),
        ' '.join(str(int(v)) for v in py),
        enc(x),
        enc(y),
    ]
    with io.open(path, 'w', encoding='ascii', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')


def load_out(path):
    with io.open(path, 'r', encoding='utf-8', newline='') as f:
        lines = f.read().splitlines()
    e = int(lines[0].strip())
    row0 = [int(t) for t in lines[1].split()] if len(lines) > 1 and lines[1].strip() else []
    row1 = [int(t) for t in lines[2].split()] if len(lines) > 2 and lines[2].strip() else []
    assert len(row0) == e and len(row1) == e, '输出长度不符: %d/%d vs E=%d' % (
        len(row0), len(row1), e)
    return np.vstack([np.array(row0, dtype=np.int64).reshape(1, -1),
                      np.array(row1, dtype=np.int64).reshape(1, -1)])


# ---------------------------------------------------------------- d2 / 模型
def d2_of(x, y, i, j):
    """与 kernel / 参照格同口径：float32 逐维顺序累加。"""
    acc = np.float32(0.0)
    for dd in range(x.shape[1]):
        t = np.float32(x[j, dd]) - np.float32(y[i, dd])
        acc = np.float32(acc + np.float32(t * t))
    return acc


def model(case, which):
    """逐位复刻 kernel 的 [b, xf, xe, yb] 取值链，返回 (out, trace)。

    which='v218'：b = clip(upper_bound(py,i)-1, 0, by-1)；yb = seg ? py[b] : 0；
                  xf = (seg && b < bx) ? px[b] : 0；xe = (seg && b<bx) ? n : (0 if seg else n)
    which='v226'：b = clip(upper_bound(px,i)-1, 0, bx-1)；bq = (b<bx) && (b<=by)；
                  yb = (seg && bq) ? py[b] : 0；xf = seg ? (bq ? px[b] : 0) : 0；
                  xe = seg ? (bq ? n : 0) : n
    """
    x = np.ascontiguousarray(case['x'], dtype=np.float32)
    y = np.ascontiguousarray(case['y'], dtype=np.float32)
    n, m = int(x.shape[0]), int(y.shape[0])
    k = int(case['k'])
    px = np.asarray(case['px'], dtype=np.int64).reshape(-1)
    py = np.asarray(case['py'], dtype=np.int64).reshape(-1)
    bx, by = int(px.size) - 1, int(py.size) - 1
    seg = (bx > 1)
    r = float(case['r'])
    r32 = np.float32(r)
    r2 = np.float32(r32 * r32) if float(r32) > 0.0 else np.float32(0.0)
    ign = bool(case['ign'])
    out = np.zeros((2, m * k), dtype=np.int64)
    if k > 0:
        out[:] = -1
    trace = []
    for i in range(m):
        if which == 'v218':
            b = int(np.searchsorted(py, i, side='right')) - 1
            b = min(max(b, 0), by - 1) if by > 0 else 0
            yb = int(py[b]) if seg else 0
            ok_b = (b < bx)
            xf = int(px[b]) if (seg and ok_b) else 0
            xe = (n if ok_b else 0) if seg else n
        else:
            b = int(np.searchsorted(px, i, side='right')) - 1
            b = min(max(b, 0), bx - 1) if bx > 0 else 0
            bq = (b < bx) and (b <= by)
            yb = int(py[b]) if (seg and bq) else 0
            xf = int(px[b]) if (seg and bq) else 0
            xe = (n if bq else 0) if seg else n
        trace.append((b, xf, xe, yb))
        if k <= 0:
            continue
        if not (float(r2) > 0.0):
            continue    # kernel: `if (r2 > 0.0f)` 整段包住扫描 ⇒ r2 <= 0 一个槽都不写
        got = []
        seq = list(range(xf, xe)) + list(range(0, xf))
        for j in seq:
            if len(got) >= k:
                break
            if ign and (j - xf) == (i - yb):
                continue
            if d2_of(x, y, i, j) <= r2:
                got.append(j)
        base = i * k
        for c, j in enumerate(got):
            out[0, base + c] = i
            out[1, base + c] = j
        for c in range(len(got), k):
            out[0, base + c] = -1
            out[1, base + c] = -1
    return out, trace


def diff_slots(a, b):
    """返回 (不同槽数, 头几个不同槽 [(slot, (r0,r1)_a, (r0,r1)_b)])"""
    if a.shape != b.shape:
        return (-1, [('shape', a.shape, b.shape)])
    d = np.flatnonzero((a[0] != b[0]) | (a[1] != b[1]))
    head = []
    for s in d[:6]:
        head.append((int(s), (int(a[0, s]), int(a[1, s])), (int(b[0, s]), int(b[1, s]))))
    return (int(d.size), head)


# ---------------------------------------------------------------- 用例集
def rnd(seed, n, m, d):
    rng = np.random.default_rng(seed)
    x = rng.integers(-4, 5, size=(n, d)).astype(np.float32) + np.float32(0.5)
    y = rng.integers(-4, 5, size=(m, d)).astype(np.float32) + np.float32(0.5)
    return x, y


def case_A():
    """ptr_x == ptr_y ⇒ 必须逐字节相同。注意 px==py 蕴含 N==M（两根都是同一索引空间的端点）。"""
    S = []
    S.append(('A1_bxby1_dense_k32', dict(seed=9101, n=12, m=12, d=2, k=32, r=10.0, ign=0,
                                          px=[0, 12], py=[0, 12], dtype='f32')))
    S.append(('A2_bxby1_f16_ign', dict(seed=9102, n=60, m=60, d=3, k=8, r=1.0, ign=1,
                                        px=[0, 60], py=[0, 60], dtype='f16')))
    S.append(('A3_bxby3_dense', dict(seed=9103, n=80, m=80, d=2, k=4, r=1.0, ign=0,
                                      px=[0, 26, 53, 80], py=[0, 26, 53, 80], dtype='f32')))
    S.append(('A4_bxby3_ign', dict(seed=9104, n=40, m=40, d=2, k=6, r=1.5, ign=1,
                                    px=[0, 15, 27, 40], py=[0, 15, 27, 40], dtype='f32')))
    S.append(('A5_bxby2_d3', dict(seed=9105, n=200, m=200, d=3, k=8, r=0.6, ign=0,
                                   px=[0, 110, 200], py=[0, 110, 200], dtype='f32')))
    S.append(('A6_bxby5_tiny', dict(seed=9106, n=8, m=8, d=2, k=2, r=10.0, ign=0,
                                     px=[0, 1, 3, 4, 6, 8], py=[0, 1, 3, 4, 6, 8], dtype='f32')))
    S.append(('A7_bxby4_emptybatch', dict(seed=9107, n=30, m=30, d=2, k=5, r=1.2, ign=1,
                                           px=[0, 0, 15, 15, 30], py=[0, 0, 15, 15, 30],
                                           dtype='f32')))
    return S


def case_B():
    """ptr_x != ptr_y ⇒ 必须真分岔。第一条是任务书给的样例。"""
    S = []
    S.append(('B1_n40_px1025_py2030', dict(seed=9201, n=40, m=40, d=2, k=4, r=10.0, ign=0,
                                            px=[0, 10, 25, 40], py=[0, 20, 30, 40],
                                            dtype='f32')))
    S.append(('B2_n60m40_d3', dict(seed=9202, n=60, m=40, d=3, k=3, r=9.0, ign=0,
                                    px=[0, 20, 45, 60], py=[0, 15, 30, 40], dtype='f32')))
    S.append(('B3_bx2_by3', dict(seed=9203, n=50, m=18, d=2, k=4, r=1.5, ign=0,
                                  px=[0, 25, 50], py=[0, 6, 12, 18], dtype='f32')))
    S.append(('B4_bx3_by2', dict(seed=9204, n=50, m=18, d=2, k=4, r=1.5, ign=0,
                                  px=[0, 17, 34, 50], py=[0, 9, 18], dtype='f32')))
    S.append(('B5_bx4_by3_ign_f16', dict(seed=9205, n=64, m=16, d=2, k=2, r=2.0, ign=1,
                                          px=[0, 16, 32, 48, 64], py=[0, 8, 12, 16],
                                          dtype='f16')))
    return S


def case_C():
    """退化不崩（不看对错，看 rc=0 / 哨兵没被抓 / 输出值合法）。"""
    S = []
    S.append(('C1_bx1_by3_segOFF', dict(seed=9301, n=30, m=18, d=2, k=4, r=2.0, ign=0,
                                         px=[0, 30], py=[0, 6, 12, 18], dtype='f32',
                                         expect_same=True)))
    S.append(('C2_bx4_by1_guardON', dict(seed=9302, n=40, m=36, d=2, k=4, r=9.0, ign=0,
                                         px=[0, 10, 20, 30, 40], py=[0, 36], dtype='f32')))
    S.append(('C3_bx0', dict(seed=9303, n=20, m=8, d=2, k=4, r=9.0, ign=0,
                             px=[0], py=[0, 4, 8], dtype='f32', expect_same=True)))
    S.append(('C4_i_beyond_px_bx', dict(seed=9304, n=8, m=16, d=2, k=3, r=9.0, ign=0,
                                        px=[0, 3, 5, 8], py=[0, 5, 11, 16], dtype='f32')))
    S.append(('C5_k0', dict(seed=9305, n=20, m=6, d=2, k=0, r=9.0, ign=0,
                            px=[0, 10, 20], py=[0, 3, 6], dtype='f32')))
    S.append(('C6_r0', dict(seed=9306, n=20, m=6, d=2, k=4, r=0.0, ign=0,
                            px=[0, 10, 20], py=[0, 3, 6], dtype='f32')))
    S.append(('C7_bx4_by1_guard2', dict(seed=9307, n=20, m=18, d=2, k=2, r=9.0, ign=1,
                                        px=[0, 5, 10, 15, 20], py=[0, 18], dtype='f32')))
    S.append(('C8_n1m1', dict(seed=9308, n=1, m=1, d=2, k=1, r=1.0, ign=0,
                              px=[0, 1], py=[0, 1], dtype='f32')))
    return S


def main():
    snap = load_snap()
    say('== v226-pxbatch 本地亲测（A 恒等 / B 分岔 / C 退化）==')
    say('hostsim   = tools/radius_hostsim.py            md5 = %s' % md5(HOSTSIM).upper())
    say('ref 快照  = build/_v226_ref_snapshot.py        md5 = %s（只作旁证）' % md5(REF_SNAP).upper())
    say('v218 kernel = ops/radius/v218-wrapscan/...     md5 = %s' % md5(K218).upper())
    say('v226 kernel = ops/radius/v226-pxbatch/...      md5 = %s' % md5(K226).upper())
    say('env = RADIUS_SEG=1 RADIUS_BXMODE=1 RADIUS_POLICY=suffixlocal（与 cell_diff.env_ok() 逐字一致）')
    say('')

    os.makedirs(IO_ROOT, exist_ok=True)
    cc = os.path.join(IO_ROOT, 'cases')
    os.makedirs(cc, exist_ok=True)

    groups = [('A', case_A()), ('B', case_B()), ('C', case_C())]
    # 先落全部用例文件，再用第 1 条编 exe（与 _v222_ab.py / cell_diff 的做法一致）
    written = []
    for grp, specs in groups:
        for tag, kw in specs:
            x, y = rnd(kw['seed'], kw['n'], kw['m'], kw['d'])
            if kw['dtype'] == 'f16':
                x = (x * np.float32(2.0)).astype(np.float32)
                y = (y * np.float32(2.0)).astype(np.float32)
            cp = os.path.join(cc, '%s.txt' % tag)
            write_case(cp, x, y, kw['r'], kw['k'], kw['px'], kw['py'],
                       kw['ign'], kw['dtype'])
            written.append((grp, tag, kw, cp, dict(x=x, y=y, r=kw['r'], k=kw['k'],
                                                   px=kw['px'], py=kw['py'],
                                                   ign=kw['ign'], dtype=kw['dtype'])))

    root218, hs218 = private_root('v218')
    root226, hs226 = private_root('v226')
    exe218 = build_exe(root218, hs218, K218, written[0][3], 'v218')
    exe226 = build_exe(root226, hs226, K226, written[0][3], 'v226')
    say('私有 exe：%s / %s（共享 build/radius_io.exe 未被本脚本读写）'
        % (os.path.relpath(exe218, ROOT), os.path.relpath(exe226, ROOT)))
    say('')

    rows = []
    for grp, tag, kw, cp, case in written:
        o218 = os.path.join(cc, 'o_%s_218.txt' % tag)
        o226 = os.path.join(cc, 'o_%s_226.txt' % tag)
        r218 = run_case(exe218, cp, o218)
        r226 = run_case(exe226, cp, o226)
        row = dict(grp=grp, tag=tag, kw=kw, case=case, r218=r218, r226=r226)
        if not (r218['ok'] and r226['ok']):
            fail('%s 跑挂了 rc218=%d rc226=%d' % (tag, r218['rc'], r226['rc']))
            say('  %-24s rc218=%d canary218=%s rc226=%d canary226=%s'
                % (tag, r218['rc'], r218['canary'], r226['rc'], r226['canary']))
            say('    ' + (r218['blob'] or r226['blob'])[:400].replace('\n', ' | '))
            rows.append(row)
            continue
        g218 = load_out(o218)
        g226 = load_out(o226)
        n218 = int((g218 == 424242).sum()) + int((g218 == 777).sum())
        n226 = int((g226 == 424242).sum()) + int((g226 == 777).sum())
        same = (open(o218, 'rb').read() == open(o226, 'rb').read())
        nd, head = diff_slots(g218, g226)
        row.update(dict(g218=g218, g226=g226, same=same, nd=nd, head=head,
                        bad218=n218, bad226=n226))
        rows.append(row)

        # 模型校验（把"b/xf"从断言变成证据）
        m218, tr218 = model(case, 'v218')
        m226, tr226 = model(case, 'v226')
        ok_m218 = bool((m218 == g218).all())
        ok_m226 = bool((m226 == g226).all())
        row.update(dict(tr218=tr218, tr226=tr226, ok_m218=ok_m218, ok_m226=ok_m226))

        say('[%s] %-24s n=%d m=%d d=%d k=%d r=%g ign=%d %s bx=%d by=%d px=[%s] py=[%s]'
            % (grp, tag, kw['n'], kw['m'], kw['d'], kw['k'], kw['r'], kw['ign'],
               kw['dtype'], len(kw['px']) - 1, len(kw['py']) - 1,
               ' '.join(map(str, kw['px'])), ' '.join(map(str, kw['py']))))
        say('     rc218=%d rc226=%d canary218=%s canary226=%s  越界/漏写值(424242/777)命中 %d/%d 个  不同槽数=%d'
            % (r218['rc'], r226['rc'], 'HIT' if r218['canary'] else 'clean',
               'HIT' if r226['canary'] else 'clean', n218, n226, nd))
        say('     same(逐字节)=%s   模型 v218==got218:%s  v226==got226:%s'
            % (same, ok_m218, ok_m226))
        if not ok_m218 or not ok_m226:
            fail('%s 模型与实测不符（v218=%s v226=%s）' % (tag, ok_m218, ok_m226))

        # 参照格旁证（只在 ptr 合法且没有 b>by 的空窗时跑）
        px, py = kw['px'], kw['py']
        if kw['k'] > 0 and px[-1] == kw['n'] and py[-1] == kw['m'] and px[0] == 0 and py[0] == 0:
            bx, by = len(px) - 1, len(py) - 1
            bmax = 0
            for i in range(kw['m']):
                b = int(np.searchsorted(px, i, side='right')) - 1
                bmax = max(bmax, min(max(b, 0), bx - 1))
            if bmax <= by:
                refcase = snap.CASE(x=case['x'], y=case['y'], r=kw['r'], k=kw['k'],
                                    ptr_x=np.asarray(px, dtype=np.int64),
                                    ptr_y=np.asarray(py, dtype=np.int64),
                                    ignore_same=bool(kw['ign']), dtype=kw['dtype'])
                try:
                    gA = snap.golden(refcase, CELL218)
                    gB = snap.golden(refcase, CELL226)
                    dA = int((gA != g218).sum())
                    dB = int((gB != g226).sum())
                    say('     ref 旁证: v218 vs %-32s = %s ; v226 vs %-24s = %s'
                        % (CELL218, '0 差' if dA == 0 else '%d 差' % dA,
                           CELL226, '0 差' if dB == 0 else '%d 差' % dB))
                    row.update(dict(refA=dA, refB=dB))
                except Exception as e:      # noqa: BLE001
                    say('     ref 旁证: 跳过（%s: %s）' % (type(e).__name__, e))
            else:
                say('     ref 旁证: 跳过（bmax=%d > by=%d，本包在该角落有 bq 守卫空窗，见 C7）'
                    % (bmax, by))
                row['guard_hit'] = True

        # B 组逐槽证据
        if grp == 'B':
            cands = []
            for i in range(kw['m']):
                b218 = tr218[i][0]
                b226 = tr226[i][0]
                if b218 != b226 and tr218[i][1] != tr226[i][1]:
                    cands.append(i)
            pick = cands[0] if cands else 0
            b218, xf218, xe218, yb218 = tr218[pick]
            b226, xf226, xe226, yb226 = tr226[pick]
            say('     逐槽证据（查询 i=%d）：' % pick)
            say('       v218: b=%d  xf=%d  xe=%d  yb=%d   （b=upper_bound(ptr_y)-1）'
                % (b218, xf218, xe218, yb218))
            say('       v226: b=%d  xf=%d  xe=%d  yb=%d   （b=upper_bound(ptr_x)-1）'
                % (b226, xf226, xe226, yb226))
            if kw['k'] > 0:
                s0 = pick * kw['k']
                r1_218 = [int(v) for v in g218[1, s0:s0 + kw['k']]]
                r1_226 = [int(v) for v in g226[1, s0:s0 + kw['k']]]
                say('       v218 row1[i=%d] = [%s]' % (pick, ' '.join(map(str, r1_218))))
                say('       v226 row1[i=%d] = [%s]' % (pick, ' '.join(map(str, r1_226))))
                say('       不同槽（前 %d 个）：' % min(3, len(head) if head else 0))
                cnt = 0
                for s, a, bb in (head or []):
                    if s == 'shape':
                        continue
                    say('         slot %-4d v218=(%s)  v226=(%s)' % (s, ','.join(map(str, a)),
                                                                    ','.join(map(str, bb))))
                    cnt += 1
                    if cnt >= 3:
                        break
                if cnt == 0:
                    say('         （本查询逐槽相同；不同槽集中在别的查询）')
        if grp == 'C':
            px, py = kw['px'], kw['py']
            bx, by = len(px) - 1, len(py) - 1
            guard_idx = [i for i, t in enumerate(tr226) if t[0] > by]
            bset = sorted({t[0] for t in tr226})
            say('     退化统计: bx=%d by=%d  v226 的 ptr_x 批号集合=%s  '
                'b>by（bq 守卫置空窗）的查询数=%d/%d'
                % (bx, by, bset, len(guard_idx), kw['m']))
            if guard_idx:
                i0 = guard_idx[0]
                s0 = i0 * kw['k']
                r0v = [int(v) for v in g226[0, s0:s0 + kw['k']]]
                r1v = [int(v) for v in g226[1, s0:s0 + kw['k']]]
                say('       例：i=%d（b=%d > by=%d）v226 row0=[%s] row1=[%s]  '
                    'v218 row1=[%s]  ⇒ 该查询整段 (-1,-1) 且 py[b] 未被读'
                    % (i0, tr226[i0][0], by, ' '.join(map(str, r0v)),
                       ' '.join(map(str, r1v)),
                       ' '.join(str(int(v)) for v in g218[1, s0:s0 + kw['k']])))
                row['guard_idx'] = guard_idx

        say('')
        row['refB'] = row.get('refB')

    # ---------------------------------------------------------------- 判据
    say('=' * 78)
    say('A 判据：ptr_x == ptr_y ⇒ 两包输出**逐字节相同**（same=True）')
    a_rows = [r for r in rows if r['grp'] == 'A' and 'same' in r]
    a_bad = [r['tag'] for r in a_rows if not r['same']]
    say('  A 组 %d 条：same=True 的 %d 条；same=False 的 %d 条 %s'
        % (len(a_rows), len(a_rows) - len(a_bad), len(a_bad),
           '' if not a_bad else '（坏：%s）' % ', '.join(a_bad)))
    say('  含 bx=by=1 的 %d 条、含 bx=by>1 多批的 %d 条'
        % (sum(1 for r in a_rows if len(r['kw']['px']) - 1 == 1),
           sum(1 for r in a_rows if len(r['kw']['px']) - 1 > 1)))
    if a_bad or len(a_rows) < 5:
        fail('A 组不达标')

    say('')
    say('B 判据：ptr_x != ptr_y ⇒ 两包**必须真分岔**（same=False 且槽位内容不同）')
    b_rows = [r for r in rows if r['grp'] == 'B' and 'same' in r]
    b_bad = [r['tag'] for r in b_rows if r['same'] or r['nd'] == 0]
    say('  B 组 %d 条：same=False 且不同槽>0 的 %d 条；未分岔 %d 条 %s'
        % (len(b_rows), len(b_rows) - len(b_bad), len(b_bad),
           '' if not b_bad else '（坏：%s）' % ', '.join(b_bad)))
    if b_bad or len(b_rows) < 3:
        fail('B 组不达标')

    say('')
    say('C 判据：退化不崩（rc=0 / 无 CANARY / 无 424242、777 残留）')
    c_rows = [r for r in rows if r['grp'] == 'C']
    c_bad = []
    for r in c_rows:
        ok = (r['r218']['ok'] and r['r226']['ok']
              and not r['r218']['canary'] and not r['r226']['canary'])
        if 'bad218' in r:
            ok = ok and r['bad218'] == 0 and r['bad226'] == 0
        if not ok:
            c_bad.append(r['tag'])
        if 'same' in r:
            exp = r['kw'].get('expect_same')
            say('  %-22s rc=%d/%d canary=%s/%s 残留=%s same=%-5s%s'
                % (r['tag'], r['r218']['rc'], r['r226']['rc'],
                   'HIT' if r['r218']['canary'] else 'clean',
                   'HIT' if r['r226']['canary'] else 'clean',
                   ('%d/%d' % (r.get('bad218', -1), r.get('bad226', -1)))
                   if 'bad218' in r else 'n/a', r['same'],
                   '' if exp is None else ('  （预期 same=%s ⇒ %s）'
                                           % (exp, '符合' if r['same'] == exp else '不符合'))))
            if exp is not None and r['same'] != exp:
                fail('%s 预期 same=%s，实测 %s' % (r['tag'], exp, r['same']))
        else:
            say('  %-22s 跑挂' % r['tag'])
    say('  C 组 %d 条：全绿 %d 条；坏 %d 条 %s'
        % (len(c_rows), len(c_rows) - len(c_bad), len(c_bad),
           '' if not c_bad else '（坏：%s）' % ', '.join(c_bad)))
    if c_bad:
        fail('C 组不达标')

    say('')
    say('=' * 78)
    if FAIL:
        say('RESULT: FAIL（%d 条判据不达标）' % len(FAIL))
        for f in FAIL:
            say('  - %s' % f)
    else:
        say('RESULT: PASS —— A 恒等 / B 分岔 / C 退化 三组全部达标')
    say('')
    say('附：A 组为什么必然 n == m —— ptr_x 与 ptr_y 若逐字节相等，则它们的末元素也相等，')
    say('    而题面钉死 ptr_x[Bx] = N、ptr_y[By] = M ⇒ N == M。故 A 组用例全部 n == m，')
    say('    这不是挑选偏差，是恒等式本身的前提。')

    text = '\n'.join(OUT) + '\n'
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    say('[log] %s  (%d B)' % (os.path.relpath(LOG, ROOT), len(text.encode('utf-8'))))
    return 0 if not FAIL else 1


if __name__ == '__main__':
    sys.exit(main())

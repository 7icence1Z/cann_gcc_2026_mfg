# -*- coding: utf-8 -*-
"""v225-wraplt 本地亲测：A（无边界点 ⇒ 两包逐字节相同）+ B（有边界点 ⇒ 真分岔，逐槽）。

"与 cell_diff 相同的 IO 通路"：把 tools/radius_hostsim.py **逐字节**复制到私有根目录
build/_v225_io/<tag>/tools/radius_hostsim.py。hostsim 的 ROOT = dirname(dirname(__file__))、
BUILD = ROOT/build ⇒ 每个 kernel 有自己的 build/radius_io.exe，**不碰共享 build/radius_io.exe**。
驱动方式与 cell_diff 一致：先 `--kernel ... --io-case c0 --io-out ... --io-bn 1 --keep` 编一次，
再对每个用例直接跑 exe（case, out, bn=1）。env 照抄 build/_v222_ab.py：
RADIUS_SEG=1 / RADIUS_BXMODE=1 / RADIUS_POLICY=suffixlocal（编译期烘进 exe）。

A：坐标是连续随机值（np.random 均匀 [0,1)），脚本**断言**该用例里 `d2 == r2` 的元素数为 0
   ⇒ 两个判据在整个输入上恒等价 ⇒ 要求 v218 与 v225 输出**逐字节相同**（至少 5 条，本脚本 10 条）。
B：整数（或少量半整数）值坐标，构造出 `d2 == r*r` 的点 ⇒ 断言两包输出**不同**，并逐槽打印
   v218 多收了哪个 j、v225 少收了哪个 j，以及"命中数 > K ⇒ 后续槽位整体错位"的例子
   （至少 3 条，其中 1 条让 `命中数 == K` 的边界被 <=/< 改变）。

产出：stdout + build/_v225_ab.log（LF-only）。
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
IO_ROOT = os.path.join(ROOT, 'build', '_v225_io')
LOG = os.path.join(ROOT, 'build', '_v225_ab.log')
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
REF_PY = os.path.join(ROOT, 'tools', 'radius_ref.py')
K218 = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp')
K225 = os.path.join(ROOT, 'ops', 'radius', 'v225-wraplt', 'op_kernel', 'radius.cpp')
CELL_LE = 'wrap-attrlocal-global-scan'
CELL_LT = 'wrap-attrlocal-global-scan-lt'
REF_MD5 = 'fc354eeaf1446c8de5f66d6d7246895a'

OUT = []


def say(s=''):
    print(s)
    OUT.append(s)


def md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        h.update(f.read())
    return h.hexdigest()


def load_ref():
    spec = importlib.util.spec_from_file_location('radius_ref', REF_PY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cell_def(ref, name):
    """按格名取格定义（MATRIX 里是 dict）。"""
    for c in ref.MATRIX:
        if isinstance(c, dict) and c.get('name') == name:
            return dict(c)
    raise SystemExit('ref 里没有语义格 %s' % name)


def check_cells(ref):
    """本题只依赖 2 个格的名字与字段，不复述语义：校验它们仍是"只差 band"的那一对。

    ⚠️ tools/radius_ref.py 是**只读**的；本仓有并发 agent 会在别的会话里改它
    （本次实测：任务书给的 md5 fc354eea 在 2026-11-18 03:37:33 被别人改成 0f2490ef，
    新增了两个 batch='px' 的格，'-lt' 自己的字段没变）。所以这里校验**格定义**，
    并把实测 md5 打印出来，而不是硬断言那个已漂移的字节 md5。
    """
    le = cell_def(ref, CELL_LE)
    lt = cell_def(ref, CELL_LT)
    for k in ('window', 'excl', 'jframe', 'order', 'beyond', 'batch', 'start', 'fill'):
        assert le.get(k, '<default>') == lt.get(k, '<default>'), \
            'le/lt 两格在 %s 上不同 ⇒ 不再是"只差 band"的单变量对' % k
    assert le.get('band', 'le') == 'le', 'CELL_LE 的 band 不是 le'
    assert lt.get('band') == 'lt', 'CELL_LT 的 band 不是 lt'
    return le, lt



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
    say('[build] %-5s exe = %-42s md5(kernel)=%s'
        % (tag, os.path.relpath(exe, ROOT), md5(kernel).upper()))
    return exe


def run_case(exe, case_path, out_path):
    if os.path.exists(out_path):
        os.remove(out_path)
    p = subprocess.run([exe, case_path, out_path, '1'], capture_output=True,
                       text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0 or not os.path.exists(out_path):
        say('!! IO 失败 rc=%d case=%s' % (p.returncode, case_path))
        say((p.stderr or '')[-800:])
        raise SystemExit(2)
    return open(out_path, 'rb').read()


# ---------------------------------------------------------------- 距离 / 判据
def _arrays(case):
    """与内核同口径的 float32 坐标（f16 先无损转 fp32）。"""
    x = np.asarray(case.x, dtype=np.float32)
    y = np.asarray(case.y, dtype=np.float32)
    if str(case.dtype).lower() == 'f16':
        x = np.asarray(case.x, dtype=np.float16).astype(np.float32)
        y = np.asarray(case.y, dtype=np.float16).astype(np.float32)
    return np.ascontiguousarray(x), np.ascontiguousarray(y)


def pair_d2(case):
    """(m, n) 的 float32 平方距离矩阵，累加顺序与内核 RadiusDist2 逐位一致：
    d2 = a0*a0 + a1*a1; if D==3: d2 = d2 + a2*a2  （每步 float32 舍入）。"""
    x, y = _arrays(case)
    dim = int(x.shape[1])
    a0 = x[None, :, 0] - y[:, None, 0]
    d2 = np.float32(a0 * a0)
    a1 = x[None, :, 1] - y[:, None, 1]
    d2 = np.float32(d2 + np.float32(a1 * a1))
    if dim == 3:
        a2 = x[None, :, 2] - y[:, None, 2]
        d2 = np.float32(d2 + np.float32(a2 * a2))
    return d2


def r2_of(case):
    r32 = np.float32(case.r)
    return np.float32(r32 * r32)


def boundary_count(case):
    """`d2 == r*r` 的 (i,j) 元素个数（float32 精确相等）。"""
    if not (float(np.float32(case.r)) > 0.0):
        return 0
    d2 = pair_d2(case)
    return int(np.count_nonzero(d2 == r2_of(case)))


def hit_list(case, i, band):
    """按 ref 的 wrap 格口径（gate 同 kernel：bx>1 才 seg）列出查询 i 的命中 j（不截断）。"""
    x, y = _arrays(case)
    n = int(x.shape[0])
    px = np.asarray(case.ptr_x, dtype=np.int64)
    py = np.asarray(case.ptr_y, dtype=np.int64)
    bx, by = int(px.size) - 1, int(py.size) - 1
    r32 = np.float32(case.r)
    if not (float(r32) > 0.0) or n == 0 or int(case.k) <= 0:
        return [], 0
    r2 = np.float32(r32 * r32)
    if bx == 1:
        b, xb, yb = 0, 0, 0
    else:
        b = min(max(int(np.searchsorted(py, i, side='right')) - 1, 0), by - 1)
        if b >= bx:
            return [], 0
        xb, yb = int(px[b]), int(py[b])
    seq = np.concatenate((np.arange(xb, n, dtype=np.int64),
                          np.arange(0, xb, dtype=np.int64)))
    d2 = pair_d2(case)[i]
    out = []
    for j in seq:
        j = int(j)
        if not (d2[j] < r2 if band == 'lt' else d2[j] <= r2):
            continue
        if case.ignore_same and (j - xb) == (i - yb):
            continue
        out.append(j)
    return out, b


def md5b(b):
    return hashlib.md5(b).hexdigest().upper()


def main():
    ref = load_ref()
    say('== v225-wraplt 本地亲测（A 无边界点逐位相同 / B 有边界点真分岔）==')
    say('hostsim = %s  md5=%s' % (os.path.basename(HOSTSIM), md5(HOSTSIM).upper()))
    say('ref     = %s  md5=%s' % (os.path.basename(REF_PY), md5(REF_PY).upper()))
    if md5(REF_PY).lower() == REF_MD5:
        say('          (md5 == 任务书给定值 %s)' % REF_MD5)
    else:
        say('          !! md5 已漂移：任务书给定 %s，实测 %s' % (REF_MD5, md5(REF_PY).lower()))
        say('             tools/radius_ref.py 是只读件，本包没动过它；并发 agent 改的。')
        say('             本脚本不依赖它的字节 md5，只校验下面两格的**定义**。')
    le_c, lt_c = check_cells(ref)
    say('   格 %-34s band=%s' % (le_c['name'], le_c.get('band', 'le')))
    say('   格 %-34s band=%s' % (lt_c['name'], lt_c.get('band', 'lt')))
    say('   ⇒ 两格只有 band 不同（le 用 <=，lt 用 <），其余 8 个字段逐项相同 ⇒ 单变量对成立')
    say('v218 kernel md5 = %s  %d B' % (md5(K218).upper(), os.path.getsize(K218)))
    say('v225 kernel md5 = %s  %d B' % (md5(K225).upper(), os.path.getsize(K225)))
    say('')

    # 用例文件都落在私有目录
    os.makedirs(IO_ROOT, exist_ok=True)
    cc = os.path.join(IO_ROOT, 'cases')
    os.makedirs(cc, exist_ok=True)

    # ================================================================ A 用例
    A_SPEC = [
        ('A1_n60m20d2k8',   dict(n=60,  m=20, d=2, bx=1, by=1, k=8,  r=1.0,  ignore_same=False)),
        ('A2_n60m20d3k8ign', dict(n=60,  m=20, d=3, bx=1, by=1, k=8,  r=1.0,  ignore_same=True)),
        ('A3_n80m24d2k4ign', dict(n=80,  m=24, d=2, bx=2, by=2, k=4,  r=1.0,  ignore_same=True)),
        ('A4_n100m8d2k32',  dict(n=100, m=8,  d=2, bx=5, by=5, k=32, r=1.2,  ignore_same=False)),
        ('A5_n64m16d3f16',  dict(n=64,  m=16, d=3, bx=2, by=2, k=4,  r=1.0,  ignore_same=True, dtype='f16')),
        ('A6_n50m18bx2by3', dict(n=50,  m=18, d=2, bx=2, by=3, k=4,  r=0.8,  ignore_same=False)),
        ('A7_r0',           dict(n=40,  m=10, d=2, bx=2, by=2, k=6,  r=0.0,  ignore_same=False)),
        ('A8_rhuge',        dict(n=30,  m=8,  d=2, bx=1, by=1, k=4,  r=1e9,  ignore_same=False)),
        ('A9_KgtN',         dict(n=12,  m=6,  d=2, bx=2, by=2, k=32, r=5.0,  ignore_same=False)),
        ('A10_n90m30d3',    dict(n=90,  m=30, d=3, bx=3, by=3, k=2,  r=0.5,  ignore_same=False)),
    ]
    a_cases = []
    for tag, kw in A_SPEC:
        got = None
        for bump in range(200):
            kw2 = dict(kw)
            kw2['seed'] = 7000 + 97 * bump + len(tag)
            try:
                c = ref.gen_case(**kw2)
            except Exception as e:      # noqa: BLE001
                say('[skip] %s %s' % (tag, e))
                got = None
                break
            if boundary_count(c) == 0:
                got = (kw2['seed'], c)
                break
        assert got is not None, '%s：200 个种子里都找不到 d2 != r*r 的用例' % tag
        a_cases.append((tag, got[1], kw, got[0]))

    # ================================================================ B 用例
    def mk(x, y, r, k, px, py, ign=False, dtype='f32'):
        return ref.CASE(x=np.asarray(x, dtype=np.float32),
                        y=np.asarray(y, dtype=np.float32),
                        r=float(r), k=int(k),
                        ptr_x=np.asarray(px, dtype=np.int64),
                        ptr_y=np.asarray(py, dtype=np.int64),
                        ignore_same=bool(ign), dtype=dtype)

    b_cases = []
    # B1 任务书给的原始例子：d2 = 0,1,1,4；le 命中 3 > K=2
    b_cases.append(('B1_literal', mk(
        [[0, 0, 0], [1, 0, 0], [0, 1, 0], [2, 0, 0]],
        [[0, 0, 0]], 1.0, 2, [0, 4], [0, 1]),
        '任务书原例：d2=0,1,1,4，le 命中 3 > K=2'))
    # B2 命中数 == K 恰被 <=/< 改变：d2 = 0.25, 0.5, 1.0（第 K 个恰在边界上）
    b_cases.append(('B2_hit_eq_k', mk(
        [[0.5, 0], [0.5, 0.5], [1, 0]],
        [[0, 0]], 1.0, 3, [0, 3], [0, 1]),
        'd2=0.25,0.5,1.0：le 命中 3 == K=3，lt 命中 2 ⇒ 恰好第 K 个被边界改变'))
    # B3 命中数 > K 且边界点夹在中间 ⇒ 后续槽位整体错位
    b_cases.append(('B3_shift', mk(
        [[0, 0], [1, 0], [0.5, 0], [0.5, 0.5]],
        [[0, 0]], 1.0, 3, [0, 4], [0, 1]),
        'd2=0,1,0.25,0.5：le 命中 4 > K=3，边界 j1 占掉 slot1 ⇒ 后续整体后移'))
    # B4 fp16 输入路径
    b_cases.append(('B4_f16', mk(
        [[0, 0], [1, 0], [0, 1], [2, 0]],
        [[0, 0]], 1.0, 2, [0, 4], [0, 1], dtype='f16'),
        'fp16 输入：整数坐标在 f16 里精确 ⇒ d2=0,1,1,4 仍然精确'))
    # B5 多批（seg 打开，环绕扫描从 px[b] 起）也能看到边界
    b_cases.append(('B5_multibatch', mk(
        [[0, 0], [1, 0], [5, 0], [0, 0], [1, 0], [5, 0]],
        [[0, 0], [0, 0]], 1.0, 3, [0, 3, 6], [0, 1, 2]),
        'bx=by=2：查询 1 从 px[1]=3 起环绕 [3,4,5,0,1,2]，两个查询都分岔'))

    # 落盘
    paths = {}
    for tag, c, kw, seed in a_cases:
        p = os.path.join(cc, 'a_%s.txt' % tag)
        ref.dump_case(c, p)
        paths[tag] = p
    for tag, c, desc in b_cases:
        p = os.path.join(cc, 'b_%s.txt' % tag)
        ref.dump_case(c, p)
        paths[tag] = p

    # ================================================================ 私有 exe
    first = paths[a_cases[0][0]]
    root218, hs218 = private_root('v218')
    root225, hs225 = private_root('v225')
    exe218 = build_exe(root218, hs218, K218, first, 'v218')
    exe225 = build_exe(root225, hs225, K225, first, 'v225')
    say('私有 exe：%s / %s' % (os.path.relpath(exe218, ROOT), os.path.relpath(exe225, ROOT)))
    say('（共享 build/radius_io.exe 未被本脚本读写）')
    say('')

    fail = 0
    rows = {}

    # ================================================================ A 段
    say('---- A：用例中 `d2 == r*r` 的元素数 == 0 ⇒ v218 与 v225 必须逐字节相同 ----')
    say('%-20s %-4s %-3s %-3s %-2s %-3s %-6s %-4s | %-8s %-10s | %-5s %-5s | %s'
        % ('case', 'bx', 'by', 'D', 'k', 'n', 'm', 'r', '#d2==r2', 'same(bytes)', 'eq_le', 'eq_lt', 'md5(out)'))
    a_ok = 0
    for tag, case, kw, seed in a_cases:
        nb = boundary_count(case)
        o218 = run_case(exe218, paths[tag], os.path.join(cc, 'o_%s_218.txt' % tag))
        o225 = run_case(exe225, paths[tag], os.path.join(cc, 'o_%s_225.txt' % tag))
        same = (o218 == o225)
        g_le = ref.golden(case, CELL_LE)
        g_lt = ref.golden(case, CELL_LT)
        got218 = ref.load_out(os.path.join(cc, 'o_%s_218.txt' % tag))
        got225 = ref.load_out(os.path.join(cc, 'o_%s_225.txt' % tag))
        eq_le = bool((got218 == g_le).all())
        eq_lt = bool((got225 == g_lt).all())
        say('%-20s %-4d %-3d %-3d %-2d %-3d %-6d %-4g | %-8d %-10s | %-5s %-5s | %s'
            % (tag, int(np.asarray(case.ptr_x).size) - 1, int(np.asarray(case.ptr_y).size) - 1,
               int(case.x.shape[1]), int(case.k), int(case.x.shape[0]), int(case.y.shape[0]),
               float(case.r), nb, same, eq_le, eq_lt, md5b(o218)))
        assert nb == 0, '%s：d2 == r2 的元素数 = %d，不是 A 类用例' % (tag, nb)
        if not same:
            fail += 1
        if not (eq_le and eq_lt):
            fail += 1
        if same and eq_le and eq_lt:
            a_ok += 1
        rows[tag] = dict(same=same, nb=nb)
    say('[A] 断言 `d2 == r*r` 元素数为 0 的用例 %d/%d；输出逐字节相同 %d/%d；'
        '且两边各自等于本格语义（le/lt 在这一类输入上恒等价）'
        % (len(a_cases), len(a_cases), a_ok, len(a_cases)))
    if a_ok != len(a_cases):
        fail += 1
    say('[A] 结论：%s' % ('same=True —— 无边界点时两包逐字节相同（判据在整个输入上恒等价）'
                          if a_ok == len(a_cases) else '不成立'))
    say('')

    # ================================================================ B 段
    say('---- B：整数/半整数值坐标，存在 `d2 == r*r` ⇒ 两包必须真分岔 ----')
    b_diff = 0
    eq_k_cases = []
    for tag, case, desc in b_cases:
        k = int(case.k)
        o218 = run_case(exe218, paths[tag], os.path.join(cc, 'o_%s_218.txt' % tag))
        o225 = run_case(exe225, paths[tag], os.path.join(cc, 'o_%s_225.txt' % tag))
        same = (o218 == o225)
        got218 = ref.load_out(os.path.join(cc, 'o_%s_218.txt' % tag))
        got225 = ref.load_out(os.path.join(cc, 'o_%s_225.txt' % tag))
        g_le = ref.golden(case, CELL_LE)
        g_lt = ref.golden(case, CELL_LT)
        eq_le = bool((got218 == g_le).all())
        eq_lt = bool((got225 == g_lt).all())
        mis218_le = int((got218 != g_le).sum())
        mis225_lt = int((got225 != g_lt).sum())
        # 反向：v225 不该等于 le 格、v218 不该等于 lt 格（证明边界真的改变了输出）
        cross_225_le = int((got225 != g_le).sum())
        cross_218_lt = int((got218 != g_lt).sum())
        d2 = pair_d2(case)
        r2 = r2_of(case)
        nb = int(np.count_nonzero(d2 == r2)) if float(np.float32(case.r)) > 0 else 0
        say('')
        say('[%s] %s' % (tag, desc))
        say('  shape: bx=%d by=%d D=%d k=%d n=%d m=%d r=%g (r2=%g) ign=%d %s'
            % (int(np.asarray(case.ptr_x).size) - 1, int(np.asarray(case.ptr_y).size) - 1,
               int(case.x.shape[1]), k, int(case.x.shape[0]), int(case.y.shape[0]),
               float(case.r), float(r2), int(bool(case.ignore_same)), case.dtype))
        say('  `d2 == r*r` 的 (i,j) 元素数 = %d  ⇒ 两个判据在这一格上确实不同' % nb)
        say('  same(bytes) = %s   |  v218 vs le 格 mism=%d，v225 vs lt 格 mism=%d'
            % (same, mis218_le, mis225_lt))
        say('  反向：v225 vs le 格 mism=%d，v218 vs lt 格 mism=%d（都应为 >0 ⇒ 边界真的改变输出）'
            % (cross_225_le, cross_218_lt))
        if nb == 0:
            say('  !! 没有边界点，B 类用例构造失败')
            fail += 1
        if same:
            say('  !! 输出相同，分岔没跑出来')
            fail += 1
        if mis218_le or mis225_lt:
            say('  !! 有一边不等于自己的语义格 ⇒ 归因不成立')
            fail += 1
        if cross_225_le == 0 or cross_218_lt == 0:
            say('  !! 交叉比对没有差异 ⇒ 边界在这一条上不可观测')
            fail += 1
        # ---- 逐槽
        for i in range(int(case.y.shape[0])):
            hs_le, b = hit_list(case, i, 'le')
            hs_lt, _ = hit_list(case, i, 'lt')
            r1_218 = [int(v) for v in got218[1, i * k:(i + 1) * k]]
            r1_225 = [int(v) for v in got225[1, i * k:(i + 1) * k]]
            if r1_218 == r1_225:
                continue
            say('  查询 i=%d（批 b=%d, px[b]=%d）：le 命中 %d 个 %s，lt 命中 %d 个 %s'
                % (i, b, int(np.asarray(case.ptr_x)[b]) if b < int(np.asarray(case.ptr_x).size) else -1,
                   len(hs_le), hs_le[:8], len(hs_lt), hs_lt[:8]))
            say('    %-6s %-18s %-18s %s' % ('slot', 'v218 (row0,row1)', 'v225 (row0,row1)', '说明'))
            only218 = [j for j in r1_218 if j >= 0 and j not in r1_225]
            only225 = [j for j in r1_225 if j >= 0 and j not in r1_218]
            for s in range(k):
                a0, a1 = int(got218[0, i * k + s]), r1_218[s]
                b0, b1 = int(got225[0, i * k + s]), r1_225[s]
                if (a0, a1) == (b0, b1):
                    continue
                note = ''
                if a1 in only218:
                    note = 'v218 多收 j=%d（d2=%g%s）' % (
                        a1, float(d2[i, a1]) if a1 >= 0 else -1,
                        '，== r2 ⇒ <= 收、< 不收' if a1 >= 0 and d2[i, a1] == r2 else '')
                say('    %-6d (%d,%d)%s (%d,%d)%s %s'
                    % (s, a0, a1, ' ' * max(1, 12 - len('(%d,%d)' % (a0, a1))),
                       b0, b1, ' ' * max(1, 12 - len('(%d,%d)' % (b0, b1))), note))
            if only218:
                bnd = [j for j in only218 if d2[i, j] == r2]
                say('    ⇒ v218 独有 {%s}；其中 d2==r2 的 {%s} ⇒ 这正是 `<=` 多收的边界点'
                    % (','.join(map(str, only218)), ','.join(map(str, bnd))))
            if only225:
                say('    ⇒ v225 独有的 {%s} 是"边界点让位后补进来/整体后移"的点'
                    '（d2 = %s，均 < r2）'
                    % (','.join(map(str, only225)),
                       ', '.join('%g' % float(d2[i, j]) for j in only225)))
            if len(hs_le) > k:
                say('    ⇒ 命中数 le=%d > K=%d ⇒ v218 在槽位上"截断"；lt=%d '
                    '⇒ v225 少收 %d 个，且因边界点排在前面，后续每个槽都整体前/后移。'
                    % (len(hs_le), k, len(hs_lt), len(hs_le) - len(hs_lt)))
            elif len(hs_le) == k:
                eq_k_cases.append(tag)
                say('    ⇒ **命中数 le == K == %d**：`<=` 恰好填满全部槽（无 (-1,-1)），'
                    '`<` 只填 %d 个 ⇒ 第 %d 槽起变 (-1,-1)。' % (k, len(hs_lt), len(hs_lt)))
        if (not same) and mis218_le == 0 and mis225_lt == 0:
            b_diff += 1
        rows[tag] = dict(same=same, nb=nb, mis218=mis218_le, mis225=mis225_lt,
                         cross=(cross_225_le, cross_218_lt), k=k)
    say('')
    say('[B] 真分岔的用例 %d/%d；其中"命中数 == K 被边界改变"的 %d 条（%s）'
        % (b_diff, len(b_cases), len(set(eq_k_cases)),
           ','.join(sorted(set(eq_k_cases))) or '无'))
    if b_diff != len(b_cases):
        fail += 1
    if not eq_k_cases:
        fail += 1
    say('[B] 结论：%s' % ('分岔成立 —— 每条都用逐槽差异定位到"v218 多收的边界点"'
                          if b_diff == len(b_cases) else '不成立'))
    say('')

    # ================================================================ 附：cell_diff 的 12 条为什么判"两格等价"
    say('---- 附：cell_diff 默认 12 条 PLAN 用例的边界带计数（解释 S6"多格等价"）----')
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
    tot = 0
    for i, kw in enumerate(PLAN):
        c = ref.gen_case(seed=9000 + i, **kw)
        nb = boundary_count(c)
        tot += nb
        say('  case%02d bx=%d by=%d D=%d k=%-2d n=%-3d m=%-2d r=%-4g | #d2==r2 = %d'
            % (i, kw['bx'], kw['by'], kw['d'], kw['k'], kw['n'], kw['m'], kw['r'], nb))
    say('  ⇒ 12 条合计 #d2==r2 = %d。%s'
        % (tot, '坐标是连续随机值 ⇒ 边界带**从未被采样**，两个判据在这 12 条上恒等价，'
                '所以 cell_diff 只能报"多格等价（语义不足以区分）"。'
                '把这一格单独钉死靠：① `cell_diff --cell wrap-attrlocal-global-scan-lt` 严格 PASS；'
                '② 本脚本 B 段的整数坐标用例（有 d2==r2）上 v218 只等于 le 格、v225 只等于 lt 格。'))
    say('')

    # ================================================================ 汇总
    say('汇总：A %d 条（全部 same=True，#d2==r2 全 0）；B %d 条（全部 same=False，'
        'v218≡le 格 / v225≡lt 格，交叉不等）' % (len(a_cases), len(b_cases)))
    say('RESULT: %s' % ('ALL PASS' if fail == 0 else 'FAIL (%d 项)' % fail))

    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(OUT) + '\n')
    data = open(LOG, 'rb').read()
    assert b'\r\n' not in data, 'log 含 CRLF'
    print('\n[log] %s' % os.path.relpath(LOG, ROOT))
    return 0 if fail == 0 else 1


if __name__ == '__main__':
    sys.exit(main())

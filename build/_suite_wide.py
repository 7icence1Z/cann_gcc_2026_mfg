# -*- coding: utf-8 -*-
"""v551-segwide 专用对拍台：**载入路径**唯一变量（逐块 DataCopyPad → 整块一次）。

为什么在 `_suite_seg.py` 之外再开一套（`_suite_seg.py` 一个字节都不动）：
  ① `_suite_seg.py` 的 8 格 n ∈ {512,1024,2500} **全部 n <= 4096** ⇒ 全部走新整块路，
     它**覆盖不到** fail-open 的另一半（n > SEGV_WIDE_N 退出整块路）；这里是唯一能考边界的地方。
  ② `_suite_seg.py` 只有 v313 一个入口（probe=1,bhead=0）。本包要顺带证明"没碰到别的入口"，
     所以这里跑两个入口，并在 bhead 入口上要求 `gmsk == 0`（v551 没有 bhead 向量臂 ⇒ 不该有任何向量调用）。

两列 A/B 与 `_suite_seg.py` 完全同构：
  A 列 = 同一份内核，不定义 RADIUS_HAVE_VEC（标量三区）
  B 列 = 同一份内核，定义   RADIUS_HAVE_VEC（向量三区，本包改成整块载入）
判据：A 与 B 落盘逐字节相同；且 B 列的 `dc`（GM→UB 的 DataCopyPad **调用次数**）在 n<=4096 的格上
     必须恰好等于 m（一条查询一次搬运）—— 这是"整块真的替掉了逐块"的构造性证据（不是性能证据）。

用法：python -X utf8 -B build\\_suite_wide.py [包名，默认 v551-segwide] [-v]
退出码 0 = 全绿。
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
VERBOSE = '-v' in sys.argv
PKG = argv[0] if argv else 'v551-segwide'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'research', '2dtile', '_suite_wide')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

CAP = 4096   # SEGV_WIDE_N：n <= CAP 走整块，n > CAP 走逐块（fail-open）

# name                  n     m     d  k   r     dtype ign   same  bx by half
CASES = [
    # ---- 沿用 `_suite_seg.py` 的 8 格（全部 n <= 4096 ⇒ 整块路）----
    ('seg-n512-d2-k16',    512,  20,   2, 16, 6.0,  'f32', False, False, 2, 2, 400),
    ('seg-n1024-d2-k16',   1024, 20,   2, 16, 6.0,  'f32', False, False, 2, 2, 400),
    ('seg-n2500-d2-k16',   2500, 20,   2, 16, 6.0,  'f32', False, False, 2, 2, 400),
    ('seg-n1024-d3-k16',   1024, 20,   3, 16, 6.0,  'f32', False, False, 2, 2, 120),
    ('seg-n1024-f16-k16',  1024, 20,   2, 16, 6.0,  'f16', False, False, 2, 2, 400),
    ('seg-n512-k4-dense',  512,  20,   2, 4,  12.0, 'f32', False, False, 2, 2, 4),
    ('seg-by4-n1024-k8',   1024, 20,   2, 8,  6.0,  'f32', False, False, 2, 4, 400),
    ('seg-ign-n1024',      1024, 1024, 2, 16, 6.0,  'f32', True,  True,  2, 2, 400),
    # ---- 新增：整块门的边界（4096 / 4097）—— 这两格是本套件存在的理由 ----
    ('wide-n4096-d2-k16',  4096, 20,   2, 16, 6.0,  'f32', False, False, 2, 2, 200),
    ('wide-n4097-d2-k16',  4097, 20,   2, 16, 6.0,  'f32', False, False, 2, 2, 200),
    # ---- 新增：远大于门（走逐块 fail-open），越大越吃"多块"----
    ('wide-n6000-d2-k16',  6000, 20,   2, 16, 6.0,  'f32', False, False, 2, 2, 200),
    ('wide-n8192-d2-k8',   8192, 20,   2, 8,  6.0,  'f32', False, False, 2, 2, 200),
    ('wide-n5000-d3-k16',  5000, 20,   3, 16, 6.0,  'f32', False, False, 2, 2, 60),
]
# 两个入口：(probe, bhead)。第一个 = v313 三区（c2/c8 的真路由），第二个 = bhead 两段。
ENTR = [(1, 0), (0, 1)]


def compose(vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/_suite_wide.py）  %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量三区',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (PKG, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (PKG, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (PKG, tag))
    print('  编译 OK: %s_%s.exe' % (PKG, tag))
    return exe


def parse_stat(err):
    d = {}
    for ln in (err or '').split('\n'):
        for pre in ('STAT ', 'GATE ', 'ST2 ', 'ST3 '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    if '=' in it:
                        k, v = it.split('=', 1)
                        try:
                            d[k] = int(v)
                        except ValueError:
                            pass
    return d


def hits(blob, k, m):
    """OUTBIN 里有多少槽不是 (-1,-1) —— 用来确认该格**不是空跑**（全 -1 的格对 A==B 零信息量）。"""
    t = blob.split()
    E = m * k
    c = 0
    for q in range(E):
        if t[1 + 2 * q] != '-1' or t[2 + 2 * q] != '-1':
            c += 1
    return c


def decode_diff(rA, rB, m, k):
    ta, tb = rA.split(), rB.split()
    lines = []
    diffs = [t for t in range(min(len(ta), len(tb))) if ta[t] != tb[t]]
    for t in diffs[:6]:
        if t == 0:
            lines.append('@0  E: A=%s B=%s' % (ta[t], tb[t]))
            continue
        u = t - 1
        row = 0 if u < m * k else 1
        slot = u % (m * k)
        lines.append('@%d  row%d q=%d c=%d: A=%s B=%s' % (t, row, slot // k, slot % k, ta[t], tb[t]))
    return lines, len(diffs)


def main():
    print('== v551 整块载入套件：%s   (%d 格 × %d 入口) ==' % (PKG, len(CASES), len(ENTR)))
    print('   整块门 n <= %d；n > %d 的格必须退回逐块（A==B 仍要成立）' % (CAP, CAP))
    pkgdir = os.path.join('ops', 'radius', PKG)
    if os.path.isdir(pkgdir):
        rc = subprocess.call([sys.executable, '-X', 'utf8', '-B',
                              os.path.join('build', '_segchk_pkg.py'), pkgdir])
        if rc != 0:
            print('RESULT: FAIL   判题包自洽体检未过')
            return 1
    exA = compose(False, 'A')
    exB = compose(True, 'B')
    bad = 0
    for (name, n, m, d, k, r, dt, ign, same, bx, by, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, bx=bx, by=by, half=half)
        for (prb, bh) in ENTR:
            tag = 'v313' if bh == 0 else 'bhead'
            oA = os.path.join(OUTD, '%s.%s.%s.A.txt' % (PKG, name, tag))
            oB = os.path.join(OUTD, '%s.%s.%s.B.txt' % (PKG, name, tag))
            rA, eA = ab.run(exA, c, oA, 1, 0, prb, bh)
            rB, eB = ab.run(exB, c, oB, 1, 0, prb, bh)
            if rA is None or rB is None:
                print('  %-20s %-6s 运行失败 A=%s B=%s' % (name, tag, eA, eB))
                bad += 1
                continue
            sB = parse_stat(eB)
            gmsk = sB.get('gmsk', -1)
            dc = sB.get('dc', -1)
            nh = hits(rA, k, m)
            ok = (rA == rB)
            # 入口期望：v313 入口 fp32 必须真跑向量支；bhead 入口（v551 无 fp16/无 bhead 向量臂）必须一次都不跑
            exp = ''
            if tag == 'v313':
                if dt == 'f16' and bh == 0:
                    exp = '（fp16 不走本支：gmsk 应为 0）' if gmsk == 0 else '!! fp16 竟然跑了向量支'
                elif gmsk <= 0:
                    exp = '!! 向量支没执行（gmsk=0）⇒ A==B 无信息量'
                    bad += 1
            else:
                if gmsk != 0:
                    exp = '!! bhead 入口出现了向量调用 gmsk=%d（v551 不该有）' % gmsk
                    bad += 1
            # 整块路的构造性证据：n <= CAP 且向量支真跑 ⇒ DataCopyPad 次数恰好 = m
            dcchk = ''
            if tag == 'v313' and dt == 'f32' and gmsk > 0 and n <= CAP:
                if dc != m:
                    dcchk = '  !! dc=%d 应等于 m=%d（整块没生效）' % (dc, m)
                    bad += 1
                else:
                    dcchk = '  dc=m 整块生效'
            if not ok:
                lines, nd = decode_diff(rA, rB, m, k)
                print('  %-20s %-6s A==B: False  gmsk B=%d dc B=%d hits=%d  差 %d token' % (
                    name, tag, gmsk, dc, nh, nd))
                for ln in lines:
                    print('        ' + ln)
                bad += 1
            else:
                print('  %-20s %-6s A==B: True   gmsk B=%-5d dc B=%-6d hits=%-4d%s%s%s' % (
                    name, tag, gmsk, dc, nh, dcchk, ('  ' + exp) if exp else '',
                    '' if nh else '  <-- 该格全空槽，零信息量'))
                if nh == 0:
                    bad += 1
                if VERBOSE:
                    print('      字节=%d' % len(rA))
    print('')
    print('RESULT: %s   (不一致/异常 共 %d 处; %d 格 × %d 入口)' % (
        'PASS' if bad == 0 else 'FAIL', bad, len(CASES), len(ENTR)))
    return 0 if bad == 0 else 1


sys.exit(main())

# -*- coding: utf-8 -*-
"""v1998-us4-bd12-batch —— 入口级语义门（派生自 build/v1990_us4/test_v1990.py）。

本脚本只做**语义**（"批量机身 ≡ 逐查询机身"）与**发射削减**（shim 计数器）两件事，
不产生任何时间数字（本机无 NPU/CANN，性能证据一律 `[UNVERIFIED]`）。

三个变异体（每个都只改 1 个字符级锚点，断言 count == 1）：
  S：`Tb = 1`（强制逐查询串行）      ⇒ 输出必须与 B **逐字节相同**（批量距离 ≡ 串行距离）
  C：`cmpBatch = false`（关整批比较）⇒ 输出必须与 B **逐字节相同**（整批 CompareScalar ≡ 逐查询）
  M：`qv` 少 +1（魔数链乘数错位）     ⇒ 输出必须与 B **不同**（整批魔数链是活代码，不是死码）

另加两条**发射数**判据（证明批量分支真跑到、且真省指令）：
  vec(B) < vec(S)   对所有 nq>=2 的用例
  vec(B) < vec(C)   对"整批比较可用"（`ign=0` ∧ `al % 256 == 0`）的用例
"""

import io
import os
import sys
import subprocess
import zlib

import numpy as np

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PKG = 'v1998-us4-bd12-batch'
PARENT = os.path.join(ROOT, 'build', 'v1990_us4', 'test_v1990.py')

# ---------------------------------------------------------------------------
# 复用父脚本的 STUB（平台符号面）+ ab2dt 工具模块。
# 方法：只 exec 到 `CASES = [` 之前（即 docstring + import + STUB + 父 compose），
#       父 compose 随后被本文件的 compose 覆盖；这样 STUB 一个字都不用抄第二遍。
# ---------------------------------------------------------------------------
_pns = {'__file__': PARENT, '__name__': 'test_v1990_head'}
_psrc = io.open(PARENT, encoding='utf-8').read()
assert '\nCASES = [' in _psrc, '父脚本结构变了'
exec(compile(_psrc.split('\nCASES = [')[0], PARENT, 'exec'), _pns, _pns)
ab = _pns['ab']
STUB = _pns['STUB']
BEGIN = _pns['BEGIN']
END = _pns['END']

KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
DRV = os.path.join(HERE, 'drvE.cpp')
OUTD = HERE
VERBOSE = '-v' in sys.argv


# ---------------------------------------------------------------------------
# 编译：B = 原样；S/C/M = 三个单锚点变异体
# ---------------------------------------------------------------------------
ANCH_TB = 'const int32_t Tb = ((int32_t)(NBB / al) > 4) ? 4 : (int32_t)(NBB / al);'
ANCH_CMP = 'const bool cmpBatch = (!a.ignSame) && ((al & 255u) == 0u);'
ANCH_MOFF = 'mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);'
ANCH_QV = 'Duplicate(qv[(uint32_t)(q * kk8)], (float)(int32_t)(qs0 + q + 1), (uint32_t)kk8i);'

MUTS = {
    'B': [],
    'S': [(ANCH_TB, 'const int32_t Tb = 1;   // [MUTANT-S] 强制逐查询串行')],
    # C = 关掉整批比较。注意**两处**必须一起改：`cmpBatch=false` 让写位移回到 0，
    #     读位移（mOff）也必须回到 0 —— 只改一处会造出"写 0 / 读 t*al/32"的错配，
    #     那测的不是内核、是我的变异体（第一次跑就踩了，见 NOTES）。
    'C': [(ANCH_CMP, 'const bool cmpBatch = false;   // [MUTANT-C] 关掉整批 CompareScalar'),
          (ANCH_MOFF, 'mk8U[0], true, nvu, {1, 1, 0, 0}, selv);   // [MUTANT-C] 写位移回 0')],
    'M': [(ANCH_QV, 'Duplicate(qv[(uint32_t)(q * kk8)], (float)(int32_t)(qs0 + q), (uint32_t)kk8i);   // [MUTANT-M] 少 +1')],
}


def compose(tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV, encoding='utf-8') as f:
        drv = f.read()
    with io.open(KERNEL, encoding='utf-8') as f:
        src = f.read()
    core = src.split(BEGIN, 1)[1].split(END, 1)[0]
    tail = src.split(END, 1)[1]
    for old, new in MUTS[tag]:
        assert core.count(old) == 1, '变异锚点变了 %s: %d 处' % (tag, core.count(old))
        core = core.replace(old, new)
    parts = [
        '// 自动生成，勿手改（build/v1998_us4/test_v1998.py）  %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        STUB, shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core, tail, drv,
    ]
    tu = os.path.join(OUTD, '_tuE_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_simE_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w',
                        '-I', os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel'),
                        '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK: _simE_%s.exe   (tu %d B)' % (tag, len('\n'.join(parts))))
    return exe


# ---------------------------------------------------------------------------
# 用例矩阵：5 个形状 × n ∈ {256,512,777,1024,2048} × ign ∈ {0,1} × bn ∈ {12,20}
#   形状 = (名, m, d, k, r, dtype, bx, by)
#   c1 / c7：d3 / m=75 / k=32（`k%8==0` ⇒ 走父包容量闸 `nq<=16 && nq*k<=1024`）
#   c8×3  ：d2 / f16 / by>1 / k%8!=0（`kAli` 支，`nq` 可到 28 ⇒ 覆盖"每核查询数远大于 4"）
# ---------------------------------------------------------------------------
SHAPES = [
    ('c1-d3-f32-m75-k32', 75, 3, 32, 0.50, 'f32', 1, 1),
    ('c7-d3-f16-m75-k32', 75, 3, 32, 0.50, 'f16', 1, 1),
    ('c8-by4-d2-f16-m200-k10', 200, 2, 10, 0.15, 'f16', 1, 4),
    ('c8-by4-d2-f16-m328-k7', 328, 2, 7, 0.12, 'f16', 1, 4),
    ('c8-by8-d2-f16-m256-k20', 256, 2, 20, 0.15, 'f16', 1, 8),
]
NS = [256, 512, 777, 1024, 2048]
IGNS = [0, 1]
BNS = [12, 20]


def gen(name, n, m, d, dtype):
    """造点云（与常设套件同口径：名字 crc32 派生种子 ⇒ 逐字节可复现）。"""
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    rng = np.random.RandomState(seed)
    x = rng.random_sample((n, d)).astype(np.float32)
    y = rng.random_sample((m, d)).astype(np.float32)
    if dtype == 'f16':
        x = x.astype(np.float16).astype(np.float32)
        y = y.astype(np.float16).astype(np.float32)
    return x.astype(np.float32), y.astype(np.float32)


def golden(x, y, k, r, ign=0, chunk=64):
    """题面朴素全量扫（独立实现，**不读 ptr_x/ptr_y**）；`d2` 按维序累加 fp32。

    `ign=1` ⇒ 剔除 `j == i`（题面 L279「跳过 `j == i` 的索引对」，全局号；本脚本 bx=1
    ⇒ y 行号 == 全局号，故直接 `ms[ii, i] = False`）。
    """
    n = x.shape[0]
    m = y.shape[0]
    dim = x.shape[1]
    rr = np.float32(r) * np.float32(r)
    o0 = np.full((m, k), -1, dtype=np.int64)
    o1 = np.full((m, k), -1, dtype=np.int64)
    for s in range(0, m, chunk):
        e = min(m, s + chunk)
        acc = np.zeros((e - s, n), dtype=np.float32)
        for dd in range(dim):
            t = (x[None, :, dd] - y[s:e, None, dd]).astype(np.float32)
            acc = (acc + (t * t).astype(np.float32)).astype(np.float32)
        ms = acc <= rr
        if ign:
            for ii in range(e - s):
                if s + ii < n:
                    ms[ii, s + ii] = False
        for ii in range(e - s):
            js = np.nonzero(ms[ii])[0][:k]
            if js.size:
                o0[s + ii, : js.size] = s + ii
                o1[s + ii, : js.size] = js
    return o0.reshape(-1), o1.reshape(-1)


def write_case(path, n, m, d, k, r, ign, fp16, bx, by, bn, x, y):
    if fp16:
        xb = x.astype(np.float16).tobytes()
        yb = y.astype(np.float16).tobytes()
    else:
        xb = x.astype(np.float32).tobytes()
        yb = y.astype(np.float32).tobytes()
    px = [int(n * i // bx) for i in range(bx + 1)]
    py = [int(m * i // by) for i in range(by + 1)]
    lines = ['%d %d %d %d %.9g %d %d %d %d %d' % (n, m, d, k, r, ign, fp16, bx, by, bn),
             ' '.join(str(v) for v in px),
             ' '.join(str(v) for v in py),
             'HEX ' + xb.hex().upper(),
             'HEX ' + yb.hex().upper()]
    with io.open(path, 'w', encoding='ascii', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')
    esz = 2 if fp16 else 4
    assert len(xb) == n * d * esz and len(yb) == m * d * esz


def read_out(path):
    with io.open(path, encoding='ascii') as f:
        toks = f.read().split()
    m, k = int(toks[0]), int(toks[1])
    vals = np.array([int(t) for t in toks[2:]], dtype=np.int64)
    assert vals.size == 2 * m * k, (vals.size, 2 * m * k)
    return vals[: m * k], vals[m * k:]


def parse_stats(err):
    rows, tot = [], None
    for ln in err.splitlines():
        s = ln.strip()
        if s.startswith('core '):
            d = {}
            for part in s.split('|')[1].split():
                if '=' in part:
                    key, val = part.split('=', 1)
                    try:
                        d[key] = int(val)
                    except ValueError:
                        pass
            d['bid'] = int(s.split()[1])
            d['ok'] = int(s.split('ok=')[1].split()[0])
            d['nq'] = int(s.split('nq=')[1].split()[0])
            rows.append(d)
        elif s.startswith('SUM:'):
            tot = s
    return rows, tot


def main():
    ex = {tag: compose(tag) for tag in ('B', 'S', 'C', 'M')}
    bad = 0
    ncase = 0
    print('')
    print('%-30s %-6s %-5s %-5s %-8s %-9s %-8s %-8s %s' %
          ('case', 'bn', 'ign', 'diff', 'enter', 'sumNq', 'vecB', 'vecS/C', 'verdict'))
    for (sname, m, d, k, r, dt, bx, by) in SHAPES:
        for n in NS:
            for ign in IGNS:
                for bn in BNS:
                    name = '%s-n%d-i%d-bn%d' % (sname, n, ign, bn)
                    ncase += 1
                    x, y = gen(name, n, m, d, dt)
                    fp16 = 1 if dt == 'f16' else 0
                    cf = os.path.join(OUTD, '_caseE_%s.txt' % name)
                    write_case(cf, n, m, d, k, r, ign, fp16, bx, by, bn, x, y)
                    g0, g1 = golden(x, y, k, r, ign)
                    outs, errs = {}, {}
                    rc_bad = []
                    for tag in ('B', 'S', 'C', 'M'):
                        op = os.path.join(OUTD, '_outE_%s.%s.txt' % (name, tag))
                        p = subprocess.run([ex[tag], cf, op], capture_output=True,
                                           text=True, encoding='utf-8', errors='replace')
                        outs[tag] = op
                        errs[tag] = p.stderr or ''
                        if p.returncode != 0:
                            rc_bad.append('%s=%s' % (tag, p.returncode))
                    if rc_bad:
                        bad += 1
                        print('%-30s %-6d %-5d RUN FAIL %s' % (sname, bn, ign, ','.join(rc_bad)))
                        sys.stderr.write(errs['B'][-1500:])
                        continue
                    b0, b1 = read_out(outs['B'])
                    diff = int(np.count_nonzero(b0 != g0)) + int(np.count_nonzero(b1 != g1))
                    miss = int(np.count_nonzero(b0 == -424242)) + int(np.count_nonzero(b1 == -424242))
                    diffS = 0
                    diffC = 0
                    diffM = 0
                    for tag, acc in (('S', 'dS'), ('C', 'dC'), ('M', 'dM')):
                        t0, t1 = read_out(outs[tag])
                        dd = int(np.count_nonzero(t0 != b0)) + int(np.count_nonzero(t1 != b1))
                        if tag == 'S':
                            diffS = dd
                        elif tag == 'C':
                            diffC = dd
                        else:
                            diffM = dd
                    rows, tot = parse_stats(errs['B'])
                    nEnter = sum(1 for rw in rows if rw['ok'] == 1)
                    sumNq = sum(rw['nq'] for rw in rows)
                    vec = {}
                    for tag in ('B', 'S', 'C', 'M'):
                        rs, tt = parse_stats(errs[tag])
                        vec[tag] = sum(rw.get('vec', 0) for rw in rs)
                    canary = int(tot.split('canary_bad=')[1].split()[0]) if tot else -1
                    al = ((n + 63) // 64) * 64
                    cmpOK = (ign == 0) and (al % 256 == 0)
                    maxNq = max((rw['nq'] for rw in rows), default=0)
                    # ---- 判据 ----
                    why = []
                    if diff != 0:
                        why.append('diff=%d' % diff)
                    if miss != 0:
                        why.append('miss=%d' % miss)
                    if sumNq != m:
                        why.append('sumNq=%d!=%d' % (sumNq, m))
                    if nEnter != bn:
                        why.append('enter=%d/%d' % (nEnter, bn))
                    if canary != 0:
                        why.append('canary=%d' % canary)
                    if any(rw['gmsk'] == 0 for rw in rows if rw['nq'] > 0):
                        why.append('gmsk=0')
                    if diffS != 0:
                        why.append('S!=B(%d)' % diffS)
                    if diffC != 0:
                        why.append('C!=B(%d)' % diffC)
                    if diffM == 0:
                        why.append('M==B(死码!)')
                    if maxNq >= 2 and not (vec['B'] < vec['S']):
                        why.append('vecB=%d!<vecS=%d' % (vec['B'], vec['S']))
                    if cmpOK and maxNq >= 2 and not (vec['B'] < vec['C']):
                        why.append('vecB=%d!<vecC=%d' % (vec['B'], vec['C']))
                    if why:
                        bad += 1
                    print('%-30s %-6d %-5d %-5d %-8s %-9s %-8d %-8s %s' %
                          (sname, bn, ign, diff, '%d/%d' % (nEnter, bn),
                           '%d==%d' % (sumNq, m), vec['B'],
                           '%d/%d' % (vec['S'], vec['C']),
                           'ok' if not why else 'FAIL:' + ';'.join(why)))
                    if VERBOSE:
                        print('     al=%d cmpOK=%s maxNq=%d diffS=%d diffC=%d diffM=%d '
                              'vecM=%d bar=%s' %
                              (al, cmpOK, maxNq, diffS, diffC, diffM, vec['M'],
                               (tot or '').split('bar=')[-1]))
                        print('     core ok/nq/gmsk/vec: ' +
                              ' '.join('%d:%d/%d/%d/%d' % (rw['bid'], rw['ok'], rw['nq'],
                                                            rw.get('gmsk', -1), rw.get('vec', -1))
                                       for rw in rows))
    print('')
    print('RESULT: %s   (%d 个用例不合格 / 共 %d)' %
          ('PASS' if bad == 0 else 'FAIL', bad, ncase))
    return 0 if bad == 0 else 1


sys.exit(main())

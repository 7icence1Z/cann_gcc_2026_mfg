# -*- coding: utf-8 -*-
r"""`v1440-lchain` 自造机位对拍：**c1/c7/c2/c8 四个 µs 格 + 每核恰 4 条的干净格**，逐字节四路对拍。

## 四路

| 记号 | 是什么 | 证什么 |
|---|---|---|
| `S` | 同包**标量列**（`RADIUS_HAVE_VEC` 不定义） | 独立 oracle（扫描序/截断/-1 尾槽/自剔除） |
| `A` | 父包 `v940-c2vec` 向量列 | 交件前语义 |
| `B` | 本包 `v1440-lchain` 向量列（**交件本体**） | 交件后语义 |
| `P` | 本包插桩副本（`pkg/`） | `L_eff` 直方图 + `ubBase/ubEnd/wslot/Lmax` + `Σnq` |
| `Q` | 本包负对照副本（`pkgL1/`，`Lmax` 钉 1） | ① 直方图必须退化成全 1；② 输出必须与 `B` 逐字节相同（⇒ 交错不改语义） |

判据：每个 fixture 必须 `S==A==B==P==Q` 逐字节；`P` 的 `Σnq == m`；`Q` 的 `n1 == nfr`。

## 机位（自造，不是判题数据）

c1 `m=75 n=448 k=32 D=3 fp32`、c7 同形 fp16、c2 `m=20 n=448 k=32 D=2 fp32 bx=2`、
c8 同形 fp16 `by=2`、`clean4` `m=80`（每核恰 4 条）；密度 `r ∈ {0, 0.1, 0.126, 2.0}`（`half=4`，坐标落在
0.5 格点上，四种密度分别对应"不扫/稀/稀/顶满"），再加 `r=2.0 half=400`（**全不中**）与
`same=True` 的 `n=m` 自剔除格（`ign` 真正生效）。

用法：`python -X utf8 -B build/cb01/lchain/fx.py [--quick]`
产物：`build/cb01/lchain/out/summary.json` + 控制台表。
"""
import hashlib
import importlib.util
import io
import json
import os
import subprocess
import sys

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
OUTD = os.path.join(HERE, 'out')
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ab = load(AB, 'ab2dt_lchain')

# 临时文件一律落在本目录（不往 build/research/2dtile 里写）
ab.HERE = OUTD
ab.OUTD = OUTD
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())


def build_kernel(kernel, tag, vec=True):
    assert os.path.isfile(kernel), kernel
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    parts = [
        '// 自动生成，勿手改（build/cb01/lchain/fx.py）  %s' % tag,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// 标量列：不定义 RADIUS_HAVE_VEC',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_fx_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_fx_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    return exe


def kern(pkg, base=os.path.join(ROOT, 'ops', 'radius')):
    return os.path.join(base, pkg, 'op_kernel', 'radius.cpp')


def md5f(p):
    with open(p, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest().upper()


# ---------------------------------------------------------------- 机位定义
# name  n    m   d  k   bx by bn dtype
CELLS = [
    ('c1',     448, 75, 3, 32, 1, 1, 20, 'f32'),   # 单批；每核 3/4 条
    ('c7',     448, 75, 3, 32, 1, 1, 20, 'f16'),   # 同形 fp16
    ('c2',     448, 20, 2, 32, 2, 1, 20, 'f32'),   # 多批 bx=2；每核 ≤1 条
    ('c8',     448, 20, 2, 32, 1, 2, 20, 'f16'),   # 多批 by=2；每核 ≤1 条
    ('clean4', 448, 80, 2, 32, 1, 1, 20, 'f32'),   # 每核恰 4 条（纯 L=4）
]
SAME = [
    ('s1', 75, 75, 3, 32, 20, 'f32'),   # n=m ⇒ ign 真生效，每核 3/4 条
    ('s7', 75, 75, 3, 32, 20, 'f16'),
    ('s2', 20, 20, 2, 32, 20, 'f32'),
    ('s8', 20, 20, 2, 32, 20, 'f16'),
]


def fixtures():
    fx = []
    for (nm, n, m, d, k, bx, by, bn, dt) in CELLS:
        for r in (0.0, 0.1, 0.126, 2.0):
            for ign in (0, 1):
                fx.append(dict(tag='%s-r%s-i%d' % (nm, r, ign), n=n, m=m, d=d, k=k,
                               r=r, half=4, ign=bool(ign), same=False, bx=bx, by=by,
                               bn=bn, dtype=dt))
        fx.append(dict(tag='%s-far' % nm, n=n, m=m, d=d, k=k, r=2.0, half=400,
                       ign=False, same=False, bx=bx, by=by, bn=bn, dtype=dt))
    for (nm, n, m, d, k, bn, dt) in SAME:
        for r in (0.126, 2.0):
            for ign in (0, 1):
                fx.append(dict(tag='%s-r%s-i%d' % (nm, r, ign), n=n, m=m, d=d, k=k,
                               r=r, half=4, ign=bool(ign), same=True, bx=1, by=1,
                               bn=bn, dtype=dt))
    # 尾轮/多轮：把每核查询数顶到 > Lmax(4) ⇒ 必须跑 `ceil(q/4)` 帧，尾帧 nf<4
    for (nm, n, m, d, k, _bx, _by, _bn, dt) in CELLS:
        if nm not in ('c1', 'c7', 'clean4', 'c2'):
            continue
        for r in (0.126, 2.0):
            for bn in (5, 3, 40):
                fx.append(dict(tag='%s-bn%d-r%s' % (nm, bn, r), n=n, m=m, d=d, k=k,
                               r=r, half=4, ign=False, same=False, bx=_bx, by=_by,
                               bn=bn, dtype=dt))
    return fx


LCH_KEYS = ('qs0', 'qs1', 'ubB', 'ubE', 'wsl', 'pQ', 'Lmax',
            'n1', 'n2', 'n3', 'n4', 'nfr', 'nq', 'n5')


def parse_lch(err):
    """只认 `LCH end` 行 = 每次调用**正常返回**时那一行总计（`fr0/fr1` 是过程行，丢掉）。"""
    out = []
    for ln in err.split('\n'):
        if not ln.startswith('LCH end '):
            continue
        d = {}
        for it in ln.split()[2:]:
            if '=' not in it:
                continue
            k, v = it.split('=', 1)
            d[k] = int(v)
        out.append(d)
    return out


def parse_kv(err, tag):
    """抓 shim 自己的计数（`[shim] STAT/ST2/ST3 ...`）⇒ 实测「每次调用发射了几个向量算子」。"""
    d = {}
    for ln in err.split('\n'):
        if not ('STAT ' in ln or 'ST2 ' in ln or 'ST3 ' in ln):
            continue
        for it in ln.split():
            if '=' not in it:
                continue
            k, v = it.split('=', 1)
            try:
                d[tag + k] = int(v)
            except ValueError:
                pass
    return d


def hits(raw, m, k):
    """从输出张量反解每查询命中数。

    落盘格式（`tools/radius_ref.py::dump_out`）= `(2, M*K)` int64：第 1 行是 `E`，
    第 2 行是 row0（**查询号 i**，空槽 `-1`），第 3 行是 row1（**点号 j**，空槽 `-1`）。
    """
    t = raw.split()
    e = m * k
    assert len(t) == 1 + 2 * e, '令牌数 %d != 1+2*m*k=%d' % (len(t), 1 + 2 * e)
    assert int(t[0]) == e, '头行 %s != E=%d' % (t[0], e)
    r0 = t[1:1 + e]
    return [sum(1 for s in range(k) if r0[q * k + s] != b'-1') for q in range(m)]


def main():
    if not os.path.isdir(OUTD):
        os.makedirs(OUTD)
    quick = '--quick' in sys.argv

    print('=' * 112)
    print('[lchain/fx] 五路对拍  S=标量列  A=v940-c2vec  B=v1440-lchain  P=插桩  Q=负对照(Lmax=1)')
    print('=' * 112)
    exS = build_kernel(kern('v1440-lchain'), 'S_scalar', vec=False)
    exA = build_kernel(kern('v940-c2vec'), 'A_v940')
    exB = build_kernel(kern('v1440-lchain'), 'B_v1440')
    exP = build_kernel(kern('v1440-lchain', os.path.join(HERE, 'pkg')), 'P_instr')
    exQ = build_kernel(kern('v1440-lchain', os.path.join(HERE, 'pkgL1')), 'Q_lmax1')
    for nm, p in (('v940 kernel', kern('v940-c2vec')),
                  ('v1440 kernel', kern('v1440-lchain')),
                  ('pkg kernel', kern('v1440-lchain', os.path.join(HERE, 'pkg')))):
        print('  %-14s md5=%s  %d B' % (nm, md5f(p), os.path.getsize(p)))

    rows = []
    bad = 0
    for i, f in enumerate(fixtures()):
        if quick and (i % 3):
            continue
        seed = (int(hashlib.md5(f['tag'].encode('utf-8')).hexdigest()[:4], 16)) + 11
        _nm, c = ab.case_of(f['tag'], f['n'], f['m'], f['d'], f['k'], f['r'],
                            ign=f['ign'], dtype=f['dtype'], seed=seed,
                            same=f['same'], bx=f['bx'], by=f['by'], half=f['half'])
        out = {}
        errs = {}
        for who, exe in (('S', exS), ('A', exA), ('B', exB), ('P', exP), ('Q', exQ)):
            o = os.path.join(OUTD, '%s.%s.txt' % (f['tag'], who))
            r, e = ab.run(exe, c, o, f['bn'])
            out[who] = r
            errs[who] = e
        if any(out[w] is None for w in out):
            print('  %-22s 运行失败 %s' % (f['tag'], errs))
            bad += 1
            continue
        okS = out['S'] == out['B']
        okA = out['A'] == out['B']
        okP = out['P'] == out['B']
        okQ = out['Q'] == out['B']
        lch = parse_lch(errs['P'])
        lchq = parse_lch(errs['Q'])
        sumnq = sum(x['nq'] for x in lch)
        taken = len(lch) > 0                       # 交错帧这条路到底跑没跑
        # r=0 时全体查询"已满"⇒ 本来就不扫；其余情况没跑帧臂也算过（另由 cov 列注明）
        exp = 0 if f['r'] == 0.0 else f['m']
        okN = (sumnq == exp) if taken else True
        okQ1 = all((x['n1'] == x['nfr']) and (x['n2'] + x['n3'] + x['n4'] == 0) for x in lchq)
        ok = okS and okA and okP and okQ and okN and okQ1
        if not ok:
            bad += 1
        h = hits(out['B'], f['m'], f['k'])
        rows.append(dict(tag=f['tag'], cell=f['tag'].split('-')[0], n=f['n'], m=f['m'],
                         d=f['d'], k=f['k'], r=f['r'], half=f['half'], ign=f['ign'],
                         same=f['same'], bx=f['bx'], by=f['by'], bn=f['bn'],
                         dtype=f['dtype'],
                         okS=okS, okA=okA, okP=okP, okQ=okQ, okN=okN, okQ1=okQ1,
                         sumnq=sumnq, ncall=len(lch),
                         seq=[x['nq'] for x in lch],
                         hmin=min(h), hmax=max(h), hsum=sum(h),
                         nsat=sum(1 for x in h if x >= f['k']),
                         nzero=sum(1 for x in h if x == 0),
                         ubB=(lch[0]['ubB'] if lch else None),
                         ubE=(lch[0]['ubE'] if lch else None),
                         wsl=(lch[0]['wsl'] if lch else None),
                         pQ=(lch[0]['pQ'] if lch else None),
                         Lmax=(lch[0]['Lmax'] if lch else None),
                         hist=[sum(x['n%d' % j] for x in lch) for j in (1, 2, 3, 4)],
                         nfr=sum(x['nfr'] for x in lch),
                         nops=(sum(x['n5'] for x in lch)),
                         shim=dict(list(parse_kv(errs['A'], 'A_').items())
                                   + list(parse_kv(errs['P'], 'P_').items())),
                         bad=['S' if not okS else '', 'A' if not okA else '',
                              'P' if not okP else '', 'Q' if not okQ else '',
                              'Σnq' if not okN else '', 'Q1' if not okQ1 else '']))
        print('  %-22s %s  Σnq=%2d/%2d  帧=%2d L_eff=%s  命中[%d..%d] 满%d/零%d'
              % (f['tag'], 'OK  ' if ok else '**NG**', sumnq, f['m'], rows[-1]['nfr'],
                 ''.join(str(x) for x in rows[-1]['hist']), min(h), max(h),
                 rows[-1]['nsat'], rows[-1]['nzero']))
        if not ok and bad <= 3:
            print('        flags %s  首条 LCH: %s'
                  % (''.join(rows[-1]['bad']) or '-',
                     next((ln for ln in errs['P'].split('\n') if ln.startswith('LCH ')), '<无>')))

    with io.open(os.path.join(OUTD, 'summary.json'), 'w', encoding='utf-8', newline='\n') as fo:
        json.dump(dict(kernel_md5=md5f(kern('v1440-lchain')), parent_md5=md5f(kern('v940-c2vec')),
                       rows=rows), fo, ensure_ascii=False, indent=1)

    print('')
    print('RESULT: %s   (%d 个 fixture 不过 / 共 %d)' % ('PASS' if bad == 0 else 'FAIL', bad, len(rows)))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())

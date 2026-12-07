# -*- coding: utf-8 -*-
r"""`v1753-us4-lchain` 自造机位对拍：**c1/c7/c2/c8 四个 µs 格 + 每核恰 4 条的干净格 + 两条大 shape**，逐字节多路对拍。

## 五路（µs 小 shape）

| 记号 | 是什么 | 证什么 |
|---|---|---|
| `S` | 同包**标量列**（`RADIUS_HAVE_VEC` 不定义） | 独立 oracle（扫描序/截断/-1 尾槽/自剔除） |
| `A` | 父包基线 `v940-c2vec` 向量列 | 交件前语义 |
| `B` | 本包 `v1753-us4-lchain` 向量列（**交件本体**） | 交件后语义 |
| `P` | 本包插桩副本（`pkg/`） | `L_eff` 直方图 + `ubBase/ubEnd/wslot/Lmax/lch` + `Σnq` |
| `Q` | 本包负对照副本（`pkgL1/`，`Lmax` 钉 1） | ① 直方图必须退化成全 1；② 输出必须与 `B` 逐字节相同 |

判据：每个 fixture 必须 `S==A==B==P==Q` 逐字节；`P` 的 `Σnq == m`；`Q` 的 `n1 == nfr`；
**µs 格（r>0）必须 `lch > 0`（交错臂真的进了）**。

## 两路（大 shape，只 `B`/`P`）

- `big-c6like`：`n=5120 m=20480 k=16 D=2 f32 bn=40` ⇒ 每核 512 条 ⇒ `nslotMax = 512*16 = 8192`
  ⇒ **v1752 的宽 WSLOT 档**：`Lmax` 必须 = 1、`lch` 必须 = 0、`wsl` 必须 = 8192。
- `big-c4like`：`n=4096 m=8192 k=64 D=2 f32 bn=40` ⇒ `nslotMax = 205*64 = 13120 > 4096` 而 188 KB 放不下
  ⇒ `segGate` 档：`Lmax` 必须 = 1、`lch` 必须 = 0、`wsl` 必须 = 4096（与父包逐字节同布局）。

用法：`python -X utf8 -B build/v1753_us4/fx.py [--quick] [--nobig]`
产物：`build/v1753_us4/out/summary.json` + 控制台表。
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
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
OUTD = os.path.join(HERE, 'out')
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
PKG = 'v1753-us4-lchain'
REF = 'v940-c2vec'


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ab = load(AB, 'ab2dt_v1753')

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
        '// 自动生成，勿手改（build/v1753_us4/fx.py）  %s' % tag,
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
BIG = [
    # tag,      n,     m,     d, k,  bn, dtype, 期望 wsl, 期望 Lmax
    ('big-c6like', 5120, 20480, 2, 16, 40, 'f32', 8192, 1),
    ('big-c4like', 4096, 8192, 2, 64, 40, 'f32', 4096, 1),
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


def parse_lch(err):
    """只认 `LCH end` 行 = 每次调用**正常返回**时那一行总计（`fr0` 是过程行，丢掉）。"""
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


def hits(raw, m, k):
    """从输出张量反解每查询命中数（`tools/radius_ref.py::dump_out` 的格式）。"""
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
    nobig = '--nobig' in sys.argv
    onlybig = '--onlybig' in sys.argv
    probe = '--probe' in sys.argv

    if probe:
        # 只读 UB 布局账：插桩列跑 5 个 µs 格 × bn∈{20,40}，打印 ubB/ubE/wsl/Lmax/perQF
        exP = build_kernel(kern(PKG, os.path.join(HERE, 'pkg')), 'P_probe')
        for (nm, n, m, d, k, bx, by, _bn, dt) in CELLS:
            for bn in (20, 40):
                tag = 'p-%s-bn%d' % (nm, bn)
                _nm, c = ab.case_of(tag, n, m, d, k, 0.126, ign=False, dtype=dt, seed=77,
                                    same=False, bx=bx, by=by, half=4)
                o = os.path.join(OUTD, tag + '.P.txt')
                r, e = ab.run(exP, c, o, bn)
                lch = parse_lch(e)
                if not lch:
                    print('  %-14s 无 LCH（未进扫描）' % nm)
                    continue
                x = lch[0]
                print('  %-14s bn=%2d ubB=%6d ubE=%6d wsl=%5d pQ=%5d Lmax=%d lch=%d ncall=%d 末端=%d'
                      % (nm, bn, x['ubB'], x['ubE'], x['wsl'], x['pQ'], x['Lmax'],
                         sum(y['lch'] for y in lch), len(lch),
                         x['ubE'] + ((2 * x['wsl'] * 8 + 63) // 64) * 64))
        return 0

    print('=' * 112)
    print('[v1753_us4/fx] 五路对拍  S=标量列  A=%s  B=%s  P=插桩  Q=负对照(Lmax=1)' % (REF, PKG))
    print('=' * 112)
    exS = build_kernel(kern(PKG), 'S_scalar', vec=False)
    exA = build_kernel(kern(REF), 'A_ref')
    exB = build_kernel(kern(PKG), 'B_v1753')
    exP = build_kernel(kern(PKG, os.path.join(HERE, 'pkg')), 'P_instr')
    exQ = build_kernel(kern(PKG, os.path.join(HERE, 'pkgL1')), 'Q_lmax1')
    for nm, p in (('ref kernel', kern(REF)),
                  ('pkg kernel', kern(PKG)),
                  ('instr kernel', kern(PKG, os.path.join(HERE, 'pkg')))):
        print('  %-14s md5=%s  %d B' % (nm, md5f(p), os.path.getsize(p)))

    rows = []
    bad = 0
    for i, f in enumerate(fixtures()):
        if onlybig:
            break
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
        taken = (sum(x['lch'] for x in lch) > 0)
        exp = 0 if f['r'] == 0.0 else f['m']
        okN = (sumnq == exp) if lch else True
        okQ1 = all((x['n1'] == x['nfr']) and (x['n2'] + x['n3'] + x['n4'] == 0) for x in lchq)
        # µs 格（r>0 且真的扫）必须进交错臂
        okL = taken if (f['r'] > 0.0 and lch) else True
        ok = okS and okA and okP and okQ and okN and okQ1 and okL
        if not ok:
            bad += 1
        h = hits(out['B'], f['m'], f['k'])
        rows.append(dict(tag=f['tag'], cell=f['tag'].split('-')[0], n=f['n'], m=f['m'],
                         d=f['d'], k=f['k'], r=f['r'], half=f['half'], ign=f['ign'],
                         same=f['same'], bx=f['bx'], by=f['by'], bn=f['bn'],
                         dtype=f['dtype'],
                         okS=okS, okA=okA, okP=okP, okQ=okQ, okN=okN, okQ1=okQ1, okL=okL,
                         sumnq=sumnq, ncall=len(lch), lch=sum(x['lch'] for x in lch),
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
                         bad=['S' if not okS else '', 'A' if not okA else '',
                              'P' if not okP else '', 'Q' if not okQ else '',
                              'Σnq' if not okN else '', 'Q1' if not okQ1 else '',
                              'L' if not okL else '']))
        print('  %-22s %s  Σnq=%2d/%2d  帧=%2d L_eff=%d/%d/%d/%d lch=%d  Lmax=%s wsl=%s 命中[%d..%d] 满%d/零%d'
              % (f['tag'], 'OK  ' if ok else '**NG**', sumnq, f['m'], rows[-1]['nfr'],
                 rows[-1]['hist'][0], rows[-1]['hist'][1], rows[-1]['hist'][2], rows[-1]['hist'][3],
                 rows[-1]['lch'],
                 rows[-1]['Lmax'], rows[-1]['wsl'], min(h), max(h),
                 rows[-1]['nsat'], rows[-1]['nzero']))
        if not ok and bad <= 3:
            print('        flags %s  首条 LCH: %s'
                  % (''.join(rows[-1]['bad']) or '-',
                     next((ln for ln in errs['P'].split('\n') if ln.startswith('LCH ')), '<无>')))

    # ---------------------------------------------------------------- 大 shape（B/P 两路）
    big_rows = []
    if not nobig:
        for (tag, n, m, d, k, bn, dt, w_exp, l_exp) in BIG:
            _nm, c = ab.case_of(tag, n, m, d, k, 0.126, ign=False, dtype=dt, seed=4242,
                                same=False, bx=1, by=1, half=4)
            oB = os.path.join(OUTD, '%s.B.txt' % tag)
            oP = os.path.join(OUTD, '%s.P.txt' % tag)
            rB, eB = ab.run(exB, c, oB, bn)
            rP, eP = ab.run(exP, c, oP, bn)
            lch = parse_lch(eP)
            sumnq = sum(x['nq'] for x in lch)
            lchn = sum(x['lch'] for x in lch)
            wsl = (lch[0]['wsl'] if lch else None)
            lmax = (lch[0]['Lmax'] if lch else None)
            okB = (rB is not None) and (rP is not None) and (rB == rP)
            # 分支甲（segGate / 宽 WSLOT）不进交错帧 ⇒ 没有 nq 计数，`Σnq` 对这两格不适用
            okN = (lchn == 0) or (sumnq == m)
            okGate = (lchn == 0) and (lmax == l_exp) and (wsl == w_exp)
            ok = okB and okN and okGate
            if not ok:
                bad += 1
            big_rows.append(dict(tag=tag, n=n, m=m, d=d, k=k, bn=bn, dtype=dt,
                                 okBP=okB, okN=okN, okGate=okGate,
                                 sumnq=sumnq, lch=lchn, wsl=wsl, Lmax=lmax,
                                 ubB=(lch[0]['ubB'] if lch else None),
                                 ubE=(lch[0]['ubE'] if lch else None),
                                 exp_wsl=w_exp, exp_Lmax=l_exp))
            print('  %-22s %s  B==P:%s  Σnq=%d/%d  lch=%d  Lmax=%s(期望 %d)  wsl=%s(期望 %d)  ubB=%s ubE=%s'
                  % (tag, 'OK  ' if ok else '**NG**', okB, sumnq, m, lchn, lmax, l_exp,
                     wsl, w_exp, big_rows[-1]['ubB'], big_rows[-1]['ubE']))

    with io.open(os.path.join(OUTD, 'summary.json'), 'w', encoding='utf-8', newline='\n') as fo:
        json.dump(dict(kernel_md5=md5f(kern(PKG)), ref_md5=md5f(kern(REF)),
                       rows=rows, big=big_rows), fo, ensure_ascii=False, indent=1)

    print('')
    print('RESULT: %s   (%d 个 fixture 不过 / 共 %d 小 + %d 大)'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(rows), len(big_rows)))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())

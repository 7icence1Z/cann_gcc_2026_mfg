# -*- coding: utf-8 -*-
"""cloud24_mk831_nbdense.py —— 把 fixture 的**命中密度**调到判题口径（10~20%），再比块宽。

上一步 `cloud24_mk831_nbsweep.py` 的实测：块访问/查 ≈ `mean_fill / NB`（256/304/352/416/512 对 512/448/384/320/256），
即 `lanes(查询) = ceil(fill/NB) * NB` —— 与模型一致。但那个 fixture 的命中率只有 ~0.8%
（判题口径是 10~20%，`AGENTS §0.0`），fill 平均 655/3980 ⇒ 所有宽度都要 2 块以上，**分辨不出判题情形**。

本脚本：
  ① 标定 `r` ⇒ 平均 fill 落在 213（= k/p，p≈15%）附近；
  ② 在该密度上比 NB ∈ {512, 384, 256} 的**块访问/查**与屏障数
     ⇒ 判题口径下 1 块是否够（够则 lane 数 = NB，256 就是 −50% 算术；不够则 256 反而多付块头）。

用法： python -X utf8 -B build\\cloud24_mk831_nbdense.py
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
SRC_PKG = 'v810-rowdma2-nof2'

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'c6nb_probe', 'v831sweep')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

OLD_ONE = "? (int64_t)512\n"
WIDTHS = [512, 384, 256]
N, M, D, K = 8191, 8000, 2, 32
RS = [24.0, 32.0, 40.0, 48.0, 56.0]


def variant_kernel(nb):
    d = os.path.join(OUTD, '_nb%d' % nb)
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, 'radius.cpp')
    if not os.path.isfile(p):
        text = open(os.path.join(ROOT, 'ops', 'radius', SRC_PKG,
                                 'op_kernel', 'radius.cpp'), 'rb').read().decode('utf-8')
        assert text.count(OLD_ONE) == 1
        open(p, 'wb').write(text.replace(OLD_ONE, "? (int64_t)%d\n" % nb, 1).encode('utf-8'))
    return p


def compose(kernel, vec, tag):
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    parts = [
        '// 自动生成，勿手改（build/cloud24_mk831_nbdense.py）  %s' % tag,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        core, drv,
    ]
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: ' + tag)
    return exe


def stats(err):
    d = {}
    for ln in err.split('\n'):
        for pre in ('STAT ', 'ST2 ', 'ST3 '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    if '=' in it:
                        k, v = it.split('=')
                        d[k] = v
    return d


def decode(blob, m, k):
    txt = blob.decode('ascii', 'replace').split()
    if not txt:
        return None, None
    E = int(txt[0])
    if E != m * k or len(txt) < 1 + 2 * E:
        return None, None
    a1 = [int(x) for x in txt[1 + E:1 + 2 * E]]
    fills = []
    for q in range(m):
        good = [x for x in a1[q * k:(q + 1) * k] if x >= 0]
        fills.append((max(good) + 1) if good else -1)
    return [f for f in fills if f > 0]


def main():
    exeA = compose(variant_kernel(512), False, 'A_dense')
    exes = {nb: compose(variant_kernel(nb), True, 'B%d_dense' % nb) for nb in WIDTHS}
    print('  编译 OK: A + B{%s}' % ','.join(str(w) for w in WIDTHS))
    print('')
    print('---- ① 密度标定（n=%d k=%d D=%d m=%d，n<8192 且 armWorth<0 ⇒ 走 grid 臂，同判题 c6）----'
          % (N, K, D, M))
    print('%-8s %8s %8s %9s %9s %9s' % ('r', '平均fill', '中位fill', 'P(fill≤256)', 'P(fill≤384)', '命中率'))
    best = None
    for r in RS:
        name = 'densecal-r%.1f' % r
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, N, M, D, K, r, ign=False, dtype='f32', seed=seed,
                            same=False, half=400)
        rA, _eA = ab.run(exeA, c, os.path.join(OUTD, 'A_%s.txt' % name), 1)
        if rA is None:
            print('%-8.1f A 列失败' % r)
            continue
        pos = decode(rA, M, K)
        if not pos:
            print('%-8.1f 无法解码' % r)
            continue
        pos_sorted = sorted(pos)
        mean = float(sum(pos)) / len(pos)
        med = pos_sorted[len(pos) // 2]
        f256 = 100.0 * sum(1 for f in pos if f <= 256) / len(pos)
        f384 = 100.0 * sum(1 for f in pos if f <= 384) / len(pos)
        rate = 100.0 * K / mean
        print('%-8.1f %8.1f %8.1f %8.1f%% %8.1f%% %8.2f%%'
              % (r, mean, med, f256, f384, rate))
        if best is None or abs(mean - 213.0) < abs(best[1] - 213.0):
            best = (r, mean, name, c)
    if best is None:
        raise SystemExit('标定失败')
    r, mean, name, c = best
    print('')
    print('---- ② 判题口径密度（r=%.1f, 平均 fill=%.1f ≈ k/0.15）下比块宽 ----' % (r, mean))
    for nb in WIDTHS:
        st = stats(ab.run(exes[nb], c, os.path.join(OUTD, 'B%d_%s.txt' % (nb, name)), 1)[1])
        gath = int(st.get('gath', 0))
        visits = gath // 2
        per = float(visits) / (M // 40)
        print('  NB=%-4d 块访问/查=%.3f  屏障=%s  向量调用=%s  ⇒ 每查询扫过的 lane 数 ≈ %d'
              % (nb, per, st.get('bar', '-'), st.get('vec', '-'), int(round(per * nb))))
    print('')
    print('  lane 数 = ceil(fill/NB)*NB ⇒ 若块访问/查 = 1.0，则 NB 就是每查询的 lane 数。')
    print('  ⚠️ 结构计数，不是时间；本机无 NPU ⇒ 一切 µs 数字 [UNVERIFIED]。')


main()

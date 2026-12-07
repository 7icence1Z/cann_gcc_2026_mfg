# -*- coding: utf-8 -*-
"""cloud24_mk831_nbsweep.py —— c6 档块宽的结构扫描（**计数器/命中位置，不是性能**）。

它回答唯一一个问题：**c6 档把 NB 从 512 压到 X，每查询的块访问次数会不会涨？**
  · 涨（=1 块变 2 块）⇒ lane 数没省，反而多付一次块头 + 一组屏障 ⇒ **亏**；
  · 不涨 ⇒ 5 趟算术的 lane 数从 512 掉到 X ⇒ 赚 `(512-X)` lane 的算术。

判据量（全部来自 A 列**标量链**的落盘，和真机无关）：
  fill(q) = 第 k 个命中点的**扫描下标**（= 输出行里最后一个非 -1 的 j）
  命中率   = 每查询平均命中数 / n         （`AGENTS §0.0` 的"判题数据命中率 10~20%"就是它）
  P(fill ≤ X) = 能在一个 X-lane 块内凑满 k 的查询比例
              ⇒ 这正是 NB=X 相对 512 能省下的算术比例。

用法： python -X utf8 -B build\\cloud24_mk831_nbsweep.py
"""
import importlib.util
import io
import os
import struct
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
WIDTHS = [512, 448, 384, 320, 256]
# (name, n, m, D, k, r)
CASES = [
    ('c6s-r2.0', 8191, 8000, 2, 32, 2.0),
    ('c6s-r3.0', 8191, 8000, 2, 32, 3.0),
    ('c6s-r4.0', 8191, 8000, 2, 32, 4.0),
    ('c6s-r6.0', 8191, 8000, 2, 32, 6.0),
    ('c6s-r8.0', 8191, 8000, 2, 32, 8.0),
]


def variant_kernel(nb):
    raw = open(os.path.join(ROOT, 'ops', 'radius', SRC_PKG, 'op_kernel', 'radius.cpp'),
               'rb').read()
    text = raw.decode('utf-8')
    assert text.count(OLD_ONE) == 1
    out = text.replace(OLD_ONE, "? (int64_t)%d\n" % nb, 1)
    d = os.path.join(OUTD, '_nb%d' % nb)
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, 'radius.cpp')
    with open(p, 'wb') as f:
        f.write(out.encode('utf-8'))
    return p


def compose(kernel, vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    parts = [
        '// 自动生成，勿手改（build/cloud24_mk831_nbsweep.py）  %s' % tag,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: ' + tag)
    return exe


def stats(err):
    d = {}
    for ln in err.split('\n'):
        for pre in ('STAT ', 'ST2 '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    if '=' in it:
                        k, v = it.split('=')
                        d[k] = v
    return d


def decode(blob, m, k):
    """落盘是**文本**：第 1 行 E，第 2 行 o0[E]，第 3 行 o1[E]（drv.cpp L195-199）。"""
    txt = blob.decode('ascii', 'replace').split()
    if not txt:
        return None, None
    E = int(txt[0])
    if len(txt) < 1 + 2 * E:
        return None, None
    a0 = [int(x) for x in txt[1:1 + E]]
    a1 = [int(x) for x in txt[1 + E:1 + 2 * E]]
    if E != m * k:
        return None, None
    # 自动判定哪一半是 o0（o0 的每行应当是同一个 i，逐行 +1）
    ok0 = all(a0[q * k] == q and a0[q * k + k - 1] in (q, -1) for q in range(min(m, 64)))
    if not ok0:
        a0, a1 = a1, a0
    hits = 0
    fills = []
    for q in range(m):
        row = a1[q * k:(q + 1) * k]
        good = [x for x in row if x >= 0]
        hits += len(good)
        fills.append((max(good) + 1) if good else -1)   # 第 k 个命中的下标 + 1 = fill
    return hits, fills


def main():
    exeA = compose(variant_kernel(512), False, 'A')
    exes = {nb: compose(variant_kernel(nb), True, 'B%d' % nb) for nb in WIDTHS}
    print('  编译 OK: A(标量链) + B{%s}' % ','.join(str(w) for w in WIDTHS))
    print('')
    print('%-10s %7s %7s | %s' % ('用例', '命中率', '块数/查', ' | '.join('NB=%-4d' % w for w in WIDTHS)))
    for (name, n, m, d, k, r) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=False, dtype='f32', seed=seed,
                            same=False, half=400)
        rA, _eA = ab.run(exeA, c, os.path.join(OUTD, 'A_%s.txt' % name), 1)
        if rA is None:
            print('%-10s A 列运行失败' % name)
            continue
        hits, fills = decode(rA, m, k)
        if fills is None:
            print('%-10s 落盘长度不对: %d B' % (name, len(rA)))
            continue
        pos = [f for f in fills if f > 0]
        rate = (float(sum(pos)) / len(pos) / float(n) * 100.0) if pos else 0.0
        cells = []
        row = {}
        for nb in WIDTHS:
            o = os.path.join(OUTD, 'B%d_%s.txt' % (nb, name))
            rB, eB = ab.run(exes[nb], c, o, 1)
            st = stats(eB)
            gath = int(st.get('gath', 0))          # Gather 次数 = 2 x 块访问（DD=2）
            visits = gath // 2
            frac = (100.0 * sum(1 for f in pos if f <= nb) / len(pos)) if pos else 0.0
            row[nb] = (visits, frac, int(st.get('bar', 0)), int(st.get('vec', 0)))
            cells.append('%5.1f%%' % frac)
        v512 = row[512][0]
        print('%-10s %6.1f%% %7.2f | %s' % (name, rate, float(v512) / max(1, m // 40),
                                            ' | '.join('%6s' % c2 for c2 in cells)))
        print('%-10s %7s %7s | %s' % ('  块访问', '', '',
              ' | '.join('%6d' % row[w][0] for w in WIDTHS)))
        print('%-10s %7s %7s | %s' % ('  屏障', '', '',
              ' | '.join('%6d' % row[w][2] for w in WIDTHS)))
        print('%-10s %7s %7s | %s' % ('  向量调用', '', '',
              ' | '.join('%6d' % row[w][3] for w in WIDTHS)))
        print('')
    print('注：★ 行列含义 —— 百分比 = P(fill ≤ NB)（相对 512 能省下的算术比例）；')
    print('    块访问 = 桩里 Gather 次数/2（DD=2），跨 40 核累计；屏障/向量调用同口径。')
    print('    ⚠️ 这些是**结构计数**，不是时间；本机无 NPU，任何 µs 结论都是 [UNVERIFIED]。')


main()

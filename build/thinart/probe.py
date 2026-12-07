# -*- coding: utf-8 -*-
"""[thinart] 本地 CPU shim 的「编译期实例化面」量尺。

只回答三件事（x86 + 本仓 CPU shim，绝对字节数无意义，符号集合与相对大小有意义）：
  1. `SMALL_US=1`（µs 四格）这一次实例化里，到底**有没有**编译出 CSR / cells / sort 这些族；
  2. `SMALL_US=0`（ms 四格）那一次里它们各占多少字节；
  3. `SMALL_US=1` 里真正剩下的、也是 c2/c8 在跑的族（GridScan / Tile4Scan / segvec / blocked）各多少字节。

用法：python -X utf8 -B build/thinart/probe.py
输出：build/thinart/nm_us.txt / nm_ms.txt / size.txt
"""
import io
import os
import re
import subprocess
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import ab2dt as ab          # noqa: E402
import run_suite as rs      # noqa: E402

PKG = 'v2502-wideops'
OUTD = os.path.join(ROOT, 'build', 'thinart', 'out')
os.makedirs(OUTD, exist_ok=True)

# 只保留前 5 条 DRVFIX（不动 64 B 对齐 / o0 边界检查），第 6 条自己写：
#   循环里直接调 `<..., SMALL_US=true>`；不引用 RadiusGlobalCSR（真机 TU 里没有
#   RADIUS_CPU_SHIM 那 4 条显式实例化，CSR 只由 `if constexpr (!SMALL_US && USE_CSR)` 拉进来）。
LOOP_OLD = '        RadiusRunRange<DD, FP16>(a);\n    }'
LOOP_NEW = '        RadiusRunRange<DD, FP16, %s>(a);\n    }'


def build(tag, small_us, patches=()):
    drv = io.open(ab.DRV, encoding='utf-8').read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX[:5]:
        assert drv.count(old) == 1, old[:50]
        drv = drv.replace(old, new)
    assert drv.count(LOOP_OLD) == 1
    drv = drv.replace(LOOP_OLD, LOOP_NEW % ('true' if small_us else 'false'))
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp'))
    for old, new in patches:
        assert core.count(old) == 1, '补丁锚点命中 %d 次: %s' % (core.count(old), old[:60])
        core = core.replace(old, new)
    tu = '\n'.join([
        '// thinart probe %s' % tag,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        rs.DECL,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1',
        rs.SHIMBASE, rs.SHIMTXT,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core,
        rs.RUNTIME,
        drv + rs.DUMP,
    ])
    cpp = os.path.join(OUTD, '_%s.cpp' % tag)
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    io.open(cpp, 'w', encoding='utf-8', newline='\n').write(tu)
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, cpp],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('compile failed: %s' % tag)
    dt = time.monotonic() - t0
    nm = subprocess.run(['C:\\mingw64\\bin\\nm.exe', '-S', '--defined-only', '--size-sort', exe],
                        capture_output=True, text=True, encoding='utf-8', errors='replace')
    io.open(os.path.join(OUTD, 'nm_%s.txt' % tag), 'w', encoding='utf-8', newline='\n').write(nm.stdout)
    sz = subprocess.run(['C:\\mingw64\\bin\\size.exe', exe],
                        capture_output=True, text=True, encoding='utf-8', errors='replace')
    return exe, dt, nm.stdout, sz.stdout


def parse(nmout):
    d = {}
    for ln in nmout.splitlines():
        m = re.match(r'^[0-9a-f]+\s+([0-9a-f]+)\s+[TtWw]\s+(\S+)$', ln.strip())
        if not m:
            continue
        n = int(m.group(1), 16)
        sym = m.group(2)
        d[sym] = d.get(sym, 0) + n
    return d


# 把 C++ 修饰名去修饰（只用 c++filt 的前几个关键字，便于人读）
def demangle(sym):
    try:
        p = subprocess.run(['C:\\mingw64\\bin\\c++filt.exe', sym], capture_output=True, text=True)
        return p.stdout.strip()
    except Exception:
        return sym


FAMS = {
    'GlobalCSR': 'RadiusGlobalCSR',
    'QueryCells': 'RadiusQueryCells',
    'CellExact': 'RadiusCellExact',
    'CellGroup': 'RadiusCellGroup',
    'UbDirect': 'RadiusUbDirect',
    'GridScan': 'RadiusGridScan',
    'Tile4Scan': 'RadiusTile4Scan',
    'RunSegVec': 'RadiusRunSegVec',
    'ScanBlock': 'RadiusScanBlock',
    'VecGateScan': 'RadiusVecGateScan',
    'SmallDirect': 'RadiusSmallDirect',
    'SortGP': 'RadiusSortGP',
    'SortCalib': 'RadiusSortCalib',
}


def main():
    res = {}
    for tag, su in (('us', True), ('ms', False)):
        exe, dt, nmout, sz = build(tag, su)
        syms = parse(nmout)
        res[tag] = syms
        print('[%s] %s  compile %.2f s' % (tag, os.path.basename(exe), dt))
        print('       ' + sz.strip().splitlines()[-1].strip())
        for fam, pat in FAMS.items():
            hit = [(s, n) for s, n in syms.items() if pat in demangle(s)]
            tot = sum(n for _, n in hit)
            print('       %-12s %6d B  (%d syms)  %s' % (
                fam, tot, len(hit), ', '.join('%d' % n for _, n in sorted(hit, key=lambda x: -x[1]))[:80]))
    # 落一份人类可读汇总
    with io.open(os.path.join(OUTD, 'summary.txt'), 'w', encoding='utf-8', newline='\n') as f:
        for tag in ('us', 'ms'):
            f.write('=== %s ===\n' % tag)
            for s, n in sorted(res[tag].items(), key=lambda x: -x[1]):
                f.write('%8d  %s\n' % (n, demangle(s)))
    print('写出 %s' % OUTD)


if __name__ == '__main__':
    main()

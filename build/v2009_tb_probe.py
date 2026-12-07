# -*- coding: utf-8 -*-
"""v2009-us4-cells-tb 两个机制的「非空炮」探针（AGENTS §9 ⑳ 的插桩要求）。

## 为什么必须另建

`_suite_cells.py` / `v1032_pc.py` 只报 `A==B`。两个新机制都是**纯指令数削减**
（`canB` 解 `DD==3` 的锁、批内 `CompareScalar` 由 `Tb` 条并成 1 条），语义上是恒等变换 ⇒
`A==B` 全绿**恰恰**是"机制没跑"和"机制跑了"共有的读数（AGENTS §9 ⑳ 的盲点）。
本脚本用三层读数把"跑没跑"钉死：

1. **计数差**（真读数，不是模型账）：CPU 桩的全局计数器
   `g_n_vec`（向量指令条数）、`g_n_cmp`（`CompareScalar` 次数）、`g_n_gmsk`（`GatherMask` 次数）、
   `g_n_bar`（屏障数）—— 父包 `v2006-us4-fast` vs 本包 `v2009-us4-cells-tb`，**同用例、同 `bn`**。
   ⇒ 机制 1 兑现的证据 = `DD==3` 用例的 `vec` 下降；机制 2 的证据 = `cmp` 下降。
2. **插桩打印**（`PROBE` 行）：把本包 kernel 复制到 `_probe_v2009/radius_probe.cpp`（**不进交付包**），
   在 `RadiusCellExactFast` 的批循环出口加一行 `fprintf`，直接打出
   `DD / used / al / as / Tb / stride / cmpB / canB / nq / rem / cov` ⇒ 每一格真实命中的批宽与分支。
3. **`cov` 汇总**：`cov` = 走配对路径的查询数 ⇒ `cov/Tb` = 真跑过的批数（0 就是"一次没跑"）。

用法: python -X utf8 -B build/v2009_tb_probe.py [bn]
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
BN = int(argv[0]) if argv else 40
PARENT = 'v2006-us4-fast'
CHILD = 'v2009-us4-cells-tb'

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'research', '2dtile', '_probe_v2009')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# 与 build/v1032_pc.py 逐字相同（判题机拓扑的那 8 格）
# name                    n      m      d  k    r     dtype  ign   same  half
CASES = [
    ('cells-c4like-k64',     20000,  6000, 2, 64,  6.0, 'f32', False, False, 400),
    ('cells-c4like-dense64', 20000,  6000, 2, 64,  2.0, 'f32', False, False, 4),
    ('cells-c4like-k8',      16384,  6144, 2, 8,   6.0, 'f32', False, False, 400),
    ('cells-c4like-k128',    24576,  6144, 2, 128, 6.0, 'f32', False, False, 400),
    ('cells-c4like-d3-k32',  20000,  6000, 3, 32,  6.0, 'f32', False, False, 400),
    ('cells-c5like-f16-k64', 61440,  5100, 3, 64,  6.0, 'f16', False, False, 400),
    ('cells-c5like-f16-d2',  61440,  5100, 2, 32,  6.0, 'f16', False, False, 400),
    ('cells-ign-k16',        20000, 20000, 2, 16,  6.0, 'f32', True,  True,  400),
]

PROBE_SRC = os.path.join(OUTD, 'radius_probe.cpp')
ANCHOR = '            cov = qq;\n'
PROBE_LINE = (
    '            fprintf(stderr, "PROBE DD=%d used=%d al=%d as=%d Tb=%d stride=%d'
    ' cmpB=%d canB=%d nq=%d rem=%d cov=%d\\n", (int)DD, used, al, as, Tb, stride,'
    ' (int)cmpB, (int)canB, nq, rem, cov);\n')


def kernel_of(pkg):
    return os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')


def make_probe_kernel(pkg):
    """把交付包 kernel 复制一份并只加一行 `fprintf`（**不进包、不交付**）。"""
    with io.open(kernel_of(pkg), 'r', encoding='utf-8') as f:
        src = f.read()
    if src.count(ANCHOR) != 1:
        raise SystemExit('插桩锚点不唯一：%d' % src.count(ANCHOR))
    src = src.replace(ANCHOR, ANCHOR + PROBE_LINE)
    with io.open(PROBE_SRC, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    return PROBE_SRC


def compose(kernel, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    parts = [
        '// 自动生成，勿手改（build/v2009_tb_probe.py）  %s  bn=%d' % (tag, BN),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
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
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK: %s.exe' % tag)
    return exe


def nums(err):
    d = {}
    for ln in (err or '').split('\n'):
        for pre in ('STAT ', 'ST2 ', 'ST3 '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    if '=' in it:
                        k, v = it.split('=')[:2]
                        try:
                            d[k] = int(v)
                        except ValueError:
                            pass
    return d


def probes(err):
    out = []
    for ln in (err or '').split('\n'):
        if ln.startswith('PROBE '):
            rec = {}
            for it in ln[len('PROBE '):].split():
                k, v = it.split('=')
                rec[k] = int(v)
            out.append(rec)
    return out


def main():
    print('=' * 118)
    print('[v2009] 两机制非空炮探针 · 判题机拓扑 bn=%d · 父包 %s → 本包 %s' % (BN, PARENT, CHILD))
    print('=' * 118)
    for pkg in (PARENT, CHILD):
        k = kernel_of(pkg)
        b = io.open(k, 'rb').read()
        print('  %-22s %7d B  md5 %s  crlf %d' % (pkg, len(b), __import__('hashlib').md5(b).hexdigest().upper(), b.count(b'\r\n')))
    print('')
    exP = compose(kernel_of(PARENT), 'P_' + PARENT)
    exC = compose(kernel_of(CHILD), 'C_' + CHILD)
    exD = compose(make_probe_kernel(CHILD), 'D_probe')

    hdr = ('  %-22s %18s %18s %16s %14s'
           % ('case', 'vec(P→C)', 'cmp(P→C)', 'gmsk(P→C)', 'bar(P→C)'))
    print(hdr)
    print('  ' + '-' * (len(hdr) - 2))
    hit_cmp, hit_vec, allprobe = 0, 0, {}
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        res = {}
        for tag, exe in (('P', exP), ('C', exC), ('D', exD)):
            o = os.path.join(OUTD, '%s.%s.txt' % (tag, name))
            raw, err = ab.run(exe, c, o, BN)
            if raw is None:
                raise SystemExit('%s 运行失败(%s): %s' % (name, tag, err[:200]))
            res[tag] = (raw, nums(err), probes(err))
        # 插桩副本与交付包必须逐字节同输出（否则"打印"改变了语义）
        same_bytes = (res['C'][0] == res['D'][0])
        p, q = res['P'][1], res['C'][1]

        def fmt(key):
            a, b = p.get(key, 0), q.get(key, 0)
            if a == 0 and b == 0:
                return '0/0'
            return '%d→%d' % (a, b) if a != b else '%d=' % a

        print('  %-22s %18s %18s %16s %14s  %s' % (
            name, fmt('vec'), fmt('cmp'), fmt('gmsk'), fmt('bar'),
            'OK' if same_bytes else '**插桩副本输出不一致**'))
        if q.get('cmp', 0) < p.get('cmp', 0):
            hit_cmp += 1
        if q.get('vec', 0) < p.get('vec', 0):
            hit_vec += 1
        for rec in res['D'][2]:
            key = (rec['DD'], rec['al'], rec['as'], rec['Tb'], rec['stride'], rec['cmpB'], rec['canB'])
            allprobe.setdefault(key, [0, 0])
            allprobe[key][0] += 1
            allprobe[key][1] += rec['cov'] // max(1, rec['Tb'])

    print('')
    print('== 插桩读数（`RadiusCellExactFast` 每次收尾调用一行；cov/Tb = 真跑过的批数）==')
    print('  %-4s %-6s %-6s %-4s %-7s %-6s %-6s %8s %10s' % (
        'DD', 'al', 'as', 'Tb', 'stride', 'cmpB', 'canB', 'calls', '批次合计'))
    for key in sorted(allprobe):
        dd, al, as_, tb, st, cb, cn = key
        print('  %-4d %-6d %-6d %-4d %-7d %-6d %-6d %8d %10d' % (
            dd, al, as_, tb, st, cb, cn, allprobe[key][0], allprobe[key][1]))
    print('')
    print('== 判据 ==')
    print('  ① 机制 2（批内 CompareScalar 合并）：`cmp` 下降的用例数 = %d / %d' % (hit_cmp, len(CASES)))
    print('  ② 机制 1（canB 解锁 DD==3）：`vec` 下降的用例数 = %d / %d' % (hit_vec, len(CASES)))
    print('  （`vec` 只会因"每查询的向量发射轮数"变化；`gmsk`/`bar` 也一并列出，便于判断是谁在动）')
    return 0 if (hit_cmp > 0) else 1


sys.exit(main())

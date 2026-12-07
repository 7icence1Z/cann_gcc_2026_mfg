# -*- coding: utf-8 -*-
"""cells 臂"到底有没有进"的探针（对 v940 与 v1640 同一份补丁，逐列可比）。

只回答一件事：`cells-c4like-k8` 上 v1640 的细分子路径**0 次**，到底是
(a) 我的包把 cells 臂弄坏了，还是 (b) **基线本来在那条形状上就不进 flush**。

做法：在**临时 TU**里（源文件一个字节不改）把两处文本替换成计数器：
  P0 `if (!spread) { return false; }`            → `spread` 为假 ⇒ `RadiusQueryCells` 直接放弃
  P1 `int size=RadiusCellRows<...>(...)`         → Σ 行数 / 非零行数的次数（= 真进 cells 臂的次数）
  P2 `RadiusCellExact<DD>(a,u,epoch,first,nq,used)` 在 Group 里的调用点 → 父版 Exact 被调的次数
     ⚠️ v940 里该调用点直接就是 `RadiusCellExact`，v1640 里是 `RadiusCellExactSplit`；
        所以 P2 对两列分别替换，保证"同一口径"。

用法: python -X utf8 -B build/roadc1640_probe.py <包名> [用例名...]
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

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0]
WANT = argv[1:]
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'research', '2dtile', '_roadc1640')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_pcase_%d.txt' % os.getpid())

CASES = [
    ('cells-c4like-k8',     16384,  6144,  2, 8,   6.0, 'f32', False, False, 400),
    ('cells-c4like-k64',    20000,  6000,  2, 64,  6.0, 'f32', False, False, 400),
    ('cells-c5like-f16-k64', 61440, 5100,  3, 64,  6.0, 'f16', False, False, 400),
]

P0_OLD = 'if (!spread) { return false; }'
P0_NEW = 'if (!spread) { ++g_p2[0]; return false; }'
P1_OLD = 'int size=RadiusCellRows<DD,FP16>(a,u,epoch,length,bin,width,cuts);'
P1_NEW = ('int size=RadiusCellRows<DD,FP16>(a,u,epoch,length,bin,width,cuts);'
          ' g_p2[1]+=size; if (size) { ++g_p2[2]; }')
P2_V940 = 'if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used)) { break; }'
P2_V1640 = 'if (!RadiusCellExactSplit<DD>(a,u,epoch,first,nq,used,lo,hi)) { break; }'
P2_NEW = '++g_p2[3]; if (!RadiusCellExactSplit<DD>(a,u,epoch,first,nq,used,lo,hi)) { break; }'

DEFS = 'static long long g_p2[4] = {0,0,0,0};\n'
DUMPER = (
    '\n'
    'static struct P2Dump {\n'
    '    ~P2Dump() { std::fprintf(stderr, "PRB %lld %lld %lld %lld\\n",\n'
    '                 g_p2[0], g_p2[1], g_p2[2], g_p2[3]); }\n'
    '} g_p2_dump;\n'
)


def compose():
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    hits = []
    for old, new, tag in ((P0_OLD, P0_NEW, 'P0'), (P1_OLD, P1_NEW, 'P1')):
        if old in core:
            core = core.replace(old, new, 1)
            hits.append(tag)
    if P2_V1640 in core:
        core = core.replace(P2_V1640, P2_NEW, 1)
        hits.append('P2')
    elif P2_V940 in core:
        core = core.replace(P2_V940, '++g_p2[3]; ' + P2_V940, 1)
        hits.append('P2')
    else:
        raise SystemExit('P2 补丁没命中（调用点文本变了？）')
    print('  补丁命中: %s' % '+'.join(hits))
    parts = [
        '// 自动生成，勿手改（build/roadc1640_probe.py）  %s' % PKG,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        DEFS,
        '#define RADIUS_HAVE_VEC 1',
        core, drv,
        DUMPER,
    ]
    tu = os.path.join(OUTD, '_tu_probe_%s.cpp' % PKG)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_probe_%s.exe' % PKG)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % PKG)
    return exe


def main():
    print('== cells 臂入口探针 · %s · bn=40 ==' % PKG)
    print('   P0 = `!spread` 放弃次数   P1 = Σ行数 / 非零行次数   P2 = Group flush 次数')
    exe = compose()
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        if WANT and name not in WANT:
            continue
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        out = os.path.join(OUTD, 'probe.%s.%s.txt' % (PKG, name))
        res, e = ab.run(exe, c, out, 40)
        if res is None:
            print('  %-22s 运行失败 %s' % (name, (e or '')[:90]))
            continue
        line = None
        for t in (e or '').split('\n'):
            if t.strip().startswith('PRB '):
                line = [int(x) for x in t.split()[1:5]]
        if line is None:
            print('  %-22s 没拿到 PRB 行' % name)
            continue
        print('  %-22s P0=%4d  Σ行=%6d 非零行=%4d  flush=%4d'
              % (name, line[0], line[1], line[2], line[3]))
    return 0


sys.exit(main())

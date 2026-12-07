# -*- coding: utf-8 -*-
"""A 包（v548-tabhoist）前提复核仪器：v545-segvec2 的两条门控臂**到底进没进**、表建在哪。

为什么要这台仪器
----------------
任务卡的 A 包前提是「`RadiusVecGateScan` / `RadiusVecGateScanHalf` 仍在**每条查询**里重建
`ix[t] = t*DD*4` 那张标量表」。这句话有两个可证伪成分：

  ① 表是不是每条查询建一次？（若建在函数入口、在查询循环之外 ⇒ 已经是**每核一次**）
  ② 这条臂**在判题形状上会不会被执行**？（不会被执行的臂，改它 = 恒零收益）

本脚本不用读代码猜，直接**插桩跑**：把 v545 的内核复制一份到 build/ 下（ops/ 一个字节不动），
在四个函数入口各插一条 `fprintf(stderr, ...)`，再用 `_suite_vec.py` 同一套 shim（`shim2dt.h`，
`Gather/GatherMask/CompareScalar/WholeReduceMax/Cast/Mul/DataCopyPad` 都是真语义实现）编一列
**定义 RADIUS_HAVE_VEC** 的 TU，喂判题 8 格的反解形状，数 stderr 里各标记的出现次数。

判读
----
  * `PROBE GRID` = `RadiusGridScan` 被调用（**对照组**：它必须出现，否则说明插桩本身没编进去）；
  * `PROBE VGS` / `PROBE VGSH` = 两条门控臂被调用；
  * `PROBE SCANQ` = 逐查询标量/向量支 `RadiusScanQuery`（seg 形状的对照组）。

用法： python -X utf8 -B build\\_v548a_probe.py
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
KSRC = os.path.join(ROOT, 'ops', 'radius', 'v545-segvec2', 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, '_v548a_probe')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())


def once(s, a, b, tag):
    n = s.count(a)
    assert n == 1, ('锚点不唯一: %s count=%d' % (tag, n), a.split('\n')[0][:80])
    return s.replace(a, b)


def probe_kernel():
    t = io.open(KSRC, encoding='utf-8', newline='').read()
    # ① RadiusGridScan（对照组：n>=256 且 !seg/bx==1 时必经）
    t = once(t,
             "    const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512\n",
             "    fprintf(stderr, \"PROBE GRID\\n\");\n"
             "    const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512\n",
             'RadiusGridScan 入口')
    # ② RadiusVecGateScan（fp32 门控臂）
    t = once(t,
             "    const float   r2s = a.r2 * 1.01f + 1e-30f;   // 预筛宽容阈（真命中的超集）\n",
             "    fprintf(stderr, \"PROBE VGS\\n\");\n"
             "    const float   r2s = a.r2 * 1.01f + 1e-30f;   // 预筛宽容阈（真命中的超集）\n",
             'RadiusVecGateScan 入口')
    # ③ RadiusVecGateScanHalf（fp16 门控臂）
    t = once(t,
             "    const float   r2s = a.r2 * 1.02f + 1e-4f;   // 预筛宽容阈（真命中的超集，见上）\n",
             "    fprintf(stderr, \"PROBE VGSH\\n\");\n"
             "    const float   r2s = a.r2 * 1.02f + 1e-4f;   // 预筛宽容阈（真命中的超集，见上）\n",
             'RadiusVecGateScanHalf 入口')
    # ④ RadiusScanQuery（seg 形状的对照组）
    t = once(t,
             "    (void)yb;\n    const int64_t slot = i * k;\n",
             "    (void)yb;\n    fprintf(stderr, \"PROBE SCANQ\\n\");\n    const int64_t slot = i * k;\n",
             'RadiusScanQuery 入口')
    os.makedirs(OUTD, exist_ok=True)
    p = os.path.join(OUTD, 'radius_probe.cpp')
    io.open(p, 'w', encoding='utf-8', newline='').write(t)
    return p


def compose(kernel, tag='B'):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    parts = [
        '// 自动生成，勿手改（build/_v548a_probe.py）  v545-segvec2 + 4 条入口插桩',
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_probe.cpp')
    io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
    exe = os.path.join(OUTD, '_probe.exe')
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败')
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


# 判题 8 格的反解形状（dtype / D / K / 单批或 bx==1 / n 的量级）
#   name                n      m    d   k    r    dt    bx by  probe
CASES = [
    ('c1-1025-d3-k32-f32',  1025,  75,  3,  32,  6.0, 'f32', 1, 1, 1),
    ('c7-1025-d3-k32-f16',  1025,  75,  3,  32,  6.0, 'f16', 1, 1, 1),
    ('c8-1025-d2-k8-f16',   1025,  20,  2,   8,  6.0, 'f16', 1, 2, 1),
    ('c2-1024-d2-k16-f32',  1024,  20,  2,  16,  6.0, 'f32', 2, 2, 1),
    ('c3-2049-d3-k64-f16',  2049, 400,  3,  64,  6.0, 'f16', 1, 1, 1),
    ('n256-d2-k8-f32',       256,  33,  2,   8,  6.0, 'f32', 1, 1, 0),
    ('n128-d2-k8-f32',       128,  33,  2,   8,  6.0, 'f32', 1, 1, 0),
    ('n4096-d3-k32-f32',    4096,  75,  3,  32,  6.0, 'f32', 1, 1, 0),
]

TAGS = ('PROBE GRID', 'PROBE VGS', 'PROBE VGSH', 'PROBE SCANQ')


def main():
    print('== v548-A 前提复核：门控臂是否可达 ==')
    k = probe_kernel()
    exe = compose(k)
    print('')
    print('  %-22s %6s %6s %6s %6s' % ('case', 'GRID', 'VGS', 'VGSH', 'SCANQ'))
    ever_vgs = 0
    for (name, n, m, d, kk, r, dt, bx, by, pr) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, kk, r, dtype=dt, seed=seed, bx=bx, by=by, half=400)
        o = os.path.join(OUTD, '%s.out.txt' % name)
        raw, err = ab.run(exe, c, o, 1, 0, pr)
        if raw is None:
            print('  %-22s 运行失败: %s' % (name, err[:200]))
            continue
        cnt = [err.count(t) for t in TAGS]
        ever_vgs += cnt[1] + cnt[2]
        print('  %-22s %6d %6d %6d %6d   bytes=%d' % (name, cnt[0], cnt[1], cnt[2], cnt[3], len(raw)))
    print('')
    print('RESULT: 门控臂总调用次数 = %d  ⇒ %s'
          % (ever_vgs, '两条门控臂在判题形状上**从未执行**' if ever_vgs == 0 else '有执行，前提可能成立'))
    return 0


sys.exit(main())

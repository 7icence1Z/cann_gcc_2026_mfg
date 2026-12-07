# -*- coding: utf-8 -*-
"""[v1802-c5gmask] 判题拓扑（bn=40）真形状逐字节对拍 + 快路执行计数 / 回退计数。

为什么不靠 _suite_vec.py：那是 bn=1，每核工作量≈0，（AGENTS §9-⑳）。本脚本把两包按 bn=40
跑同一批 D=3/fp16 cells 臂用例，比较原始输出字节；并用内存内补丁统计
「GatherMask 快路跑了几次 / 每次几个 512 点块 / 退回 Gather 几次 / rsvdCnt 不符几次」。
"""
import io
import os
import sys
import tempfile

ROOT = os.path.abspath('.')
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
sys.path.insert(0, os.path.join(ROOT, 'build'))
import ab2dt as ab              # noqa: E402
import v1720_sparse_gate as sg  # noqa: E402

BASE = 'v1791-small-direct-gm'
NEW = 'v1802-c5gmask'
BN = 40

# (name, d, dtype, n, m, k, r, ign, side, copy_half) —— 全部落在 cells 臂（armWorth>0 需 n 大、m≥512）
CASES = [
    ('c5-判定形状-61440-5100', 3, 'f16', 61440, 5100, 64, 2.0, False, 37.15, False),
    ('c5-65536-5376', 3, 'f16', 65536, 5376, 64, 2.0, False, 37.15, False),
    ('c5-57344-5148-r0.1', 3, 'f16', 57344, 5148, 64, 0.1, False, 37.15, False),
    ('c5-32768-2049-k128-ign', 3, 'f16', 32768, 2049, 128, 2.0, True, 37.15, False),
    ('c5-40000-1024-k8-同点集', 3, 'f16', 40000, 1024, 8, 1.5, False, 37.15, True),
    ('c5-61440-m513', 3, 'f16', 61440, 513, 64, 0.5, False, 37.15, False),
    ('c5-20000-5100', 3, 'f16', 20000, 5100, 64, 2.0, False, 37.15, False),
    ('c5-61440-5119-尾块1008', 3, 'f16', 61440, 5119, 64, 2.0, False, 37.15, False),
]

PROBE = r'''
struct VFStats {
    long long fast = 0, chunk = 0, fb = 0, bad = 0, load = 0, tail = 0, cells = 0, nq = 0;
    ~VFStats() {
        std::fprintf(stderr, "[VF] load=%lld fast=%lld chunk=%lld fb=%lld bad=%lld tail=%lld cells=%lld nq=%lld\n",
                     load, fast, chunk, fb, bad, tail, cells, nq);
    }
};
static VFStats g_vf;
'''


def probe_patch(core):
    txt = PROBE + core
    a = 'bool good = true;'
    assert txt.count(a) == 1, 'fast-path anchor'
    txt = txt.replace(a, a + ' ++g_vf.fast;')
    b = '                for (int d = 0; d < 3; ++d) {\n                    uint64_t c = 0;'
    assert txt.count(b) == 1, 'chunk-loop anchor'
    txt = txt.replace(b, '                ++g_vf.chunk;\n' + b)
    c = 'if (c != (uint64_t)np) { good = false; }'
    assert txt.count(c) == 1, 'guard anchor'
    txt = txt.replace(c, 'if (c != (uint64_t)np) { good = false; ++g_vf.bad; }')
    e = '            if (!good) {'
    assert txt.count(e) == 1, 'fallback anchor'
    txt = txt.replace(e, '            if (!good) { ++g_vf.fb;')
    g = 'int size=RadiusCellRows<DD,FP16>(a,u,epoch,length,bin,width,cuts);'
    assert txt.count(g) == 1, 'cells anchor'
    txt = txt.replace(g, g + ' if (size > 0) { ++g_vf.cells; g_vf.nq += size; }')
    f = '    int bulk = len & ~(FP16 ? 15 : 7);'
    assert txt.count(f) == 1, 'load anchor'
    txt = txt.replace(f, f + ' if (bulk) { ++g_vf.load; } if (bulk % 512) { ++g_vf.tail; }')
    return txt, {'hooks': ['fast', 'chunk', 'fb', 'bad', 'load', 'tail', 'cells', 'nq']}


def build(pkg, work, patched, tag):
    if patched:
        sg.SG_PROBE_HEADER = ''
        sg.instrument_core = probe_patch
    else:
        sg.SG_PROBE_HEADER = ''
        sg.instrument_core = lambda core: (core, {'hooks': []})
    exe, _ = sg.compose(pkg, True, tag, work, probe=True)
    return exe


def main():
    work = tempfile.mkdtemp(prefix='_v1802_')
    ab.CASE = os.path.join(work, '_case_vf.txt')
    cases = [sg.mk_case(*c) for c in CASES]
    exe_a = build(BASE, work, False, 'base')
    exe_b = build(NEW, work, False, 'new')
    exe_p = build(NEW, work, True, 'probe')
    rows, cnt = [], []
    ok_all = True
    for name, c in zip([x[0] for x in CASES], cases):
        ra, ea = ab.run(exe_a, c, os.path.join(work, '_a.txt'), bn=BN)
        rb, eb = ab.run(exe_b, c, os.path.join(work, '_b.txt'), bn=BN)
        if ra is None or rb is None:
            rows.append((name, 'CRASH', ((ea or '') + (eb or ''))[-300:]))
            ok_all = False
            continue
        same = (ra == rb)
        ok_all = ok_all and same
        rows.append((name, 'SAME' if same else 'DIFF', '%d B' % len(ra)))
        _, ep = ab.run(exe_p, c, os.path.join(work, '_p.txt'), bn=BN)
        d = {}
        for ln in (ep or '').splitlines():
            if ln.startswith('[VF] '):
                for tok in ln[5:].split():
                    k, v = tok.split('=')
                    d[k] = int(v)
        cnt.append((name, d))
    out = ['# v1802-c5gmask · bn=%d 真形状逐字节对拍（对照 %s）' % (BN, BASE), '',
           '| 用例 | 结果 | 字节 |', '|---|---|---|']
    for n, s, e in rows:
        out.append('| %s | %s | %s |' % (n, s, e))
    out += ['', '**总判**：%s' % ('ALL SAME' if ok_all else 'HAS DIFF'), '',
            '计数是 **40 核总和 / 整次运行**（shim 计数器全局累加）：`load` = 走了 DMA 的解交错次数、'
            '`fast` = 进 GatherMask 快路的次数、`chunk` = 512 点块循环次数（3 维在外层）、'
            '`fb` = 退回 Gather 的整段次数、`bad` = rsvdCnt 不符次数、`tail` = bulk 非 512 整倍的次数。', '',
            '| 用例 | load | fast | chunk | fb | bad | tail | cells | Σnq |',
            '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for n, d in cnt:
        out.append('| %s | %d | %d | %d | %d | %d | %d | %d | %d |' % (
            n, d.get('load', -1), d.get('fast', -1), d.get('chunk', -1),
            d.get('fb', -1), d.get('bad', -1), d.get('tail', -1),
            d.get('cells', -1), d.get('nq', -1)))
    io.open(os.path.join(ROOT, 'build', '_c5gmask_verify.txt'), 'w',
            encoding='utf-8', newline='\n').write('\n'.join(out) + '\n')
    print('RESULT: %s' % ('ALL SAME' if ok_all else 'HAS DIFF'))
    for n, s, e in rows:
        print('  %-26s %s %s' % (n, s, e))
    for n, d in cnt:
        print('  cells=%d nq=%d chunk=%d fb=%d bad=%d tail=%d' % (
            d.get('cells', -1), d.get('nq', -1), d.get('chunk', -1),
            d.get('fb', -1), d.get('bad', -1), d.get('tail', -1)))


if __name__ == '__main__':
    main()

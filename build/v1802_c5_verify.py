# -*- coding: utf-8 -*-
"""[v1802-c5lean] 判题拓扑（bn=40）真形状逐字节对拍 + 快路执行计数。

为什么不靠 _suite_vec.py：那是 bn=1，每核工作量≈0，cells 臂根本不代表判题形状（AGENTS §9-⑳）。
本脚本把两包都按 bn=40 跑同一批 D=3/fp16 用例，比较原始输出字节；并用内存内补丁统计
「GatherMask 快路跑了几次 / 退回 Gather 几次」。
"""
import io
import os
import sys
import tempfile

sys.path.insert(0, os.path.join('build', 'research', '2dtile'))
sys.path.insert(0, 'build')
import ab2dt as ab              # noqa: E402
import v1720_sparse_gate as sg  # noqa: E402

BASE = 'v1791-small-direct-gm'
NEW = 'v1802-c5lean'
BN = 40
CASE = 'c5-sparse-f16-k64'

# (name, d, dtype, n, m, k, r, ign, side, copy_half)  —— 全部走 cells 臂（armWorth>0 需 n 大、m≥512）
EXTRA = [
    ('c5-n65536-m5376', 3, 'f16', 65536, 5376, 64, 2.0, False, 37.15, False),
    ('c5-n57344-m5148-r01', 3, 'f16', 57344, 5148, 64, 0.1, False, 37.15, False),
    ('c5-n32768-m2049-k128-ign', 3, 'f16', 32768, 2049, 128, 2.0, True, 37.15, False),
    ('c5-n40000-m1024-k8', 3, 'f16', 40000, 1024, 8, 1.5, False, 37.15, True),
    ('c5-n61440-m511-r05', 3, 'f16', 61440, 511, 64, 0.5, False, 37.15, False),
]

PROBE = r'''
struct VFStats {
    long long fast = 0, fb = 0, big = 0, small = 0;
    ~VFStats() {
        std::fprintf(stderr, "[VF] fast=%lld fb=%lld off1=%lld off13=%lld\n", fast, fb, off1, off13);
    }
    long long off1 = 0, off13 = 0;
};
static VFStats g_vf;
'''


def probe_patch(core):
    txt = PROBE + core
    # 快路入口
    a = 'uint64_t got0 = 0, got1 = 0, got2 = 0;'
    assert txt.count(a) == 1, 'fast-path anchor'
    txt = txt.replace(a, a + ' ++g_vf.fast;')
    # 退回 Gather（缩进 16 格 = 只可能是 fallback 那一条）
    b = '                for (int d=0; d<DD; ++d) { Gather(u.plane(d), u.raw, u.stride, 4u*d, (uint32_t)bulk); }'
    assert txt.count(b) == 1, 'fallback anchor'
    txt = txt.replace(b, '                ++g_vf.fb;' + b)
    # 块数分布：bulk<=512 ⇒ 1 块；bulk==2048 ⇒ 4 块
    c = 'const int np = (bulk - off < 512) ? (bulk - off) : 512;'
    assert txt.count(c) == 1, 'chunk anchor'
    txt = txt.replace(c, c + ' if (off == 0) { if (bulk <= 512) { ++g_vf.off1; } }\n'
                           '                if (off == 1536) { ++g_vf.off13; }')
    return txt, {'hooks': ['fast', 'fb', 'chunks']}


def build(pkg, work, patched):
    exe = os.path.join(work, '_%s.exe' % pkg)
    case = os.path.join(work, '_case.txt')
    if patched:
        sg.SG_PROBE_HEADER = ''
        sg.instrument_core = probe_patch
    else:
        sg.SG_PROBE_HEADER = ''
        sg.instrument_core = lambda core: (core, {'hooks': []})
    sg.compose(pkg, True, 'vf', work, probe=True, out_exe=exe, out_case=case)
    return exe


def main():
    work = tempfile.mkdtemp(prefix='_v1802_')
    cases = [sg.mk_case(*c) for c in EXTRA]
    # 主用例直接取 sg.CASES 里的 c5
    rows = []
    exe_a = build(BASE, work, False)
    exe_b = build(NEW, work, False)
    exe_p = build(NEW, work, True)
    ok_all = True
    for c in (sg.CASES[4],) + tuple(cases):
        name = c[0]
        oa = os.path.join(work, '_a.txt')
        ob = os.path.join(work, '_b.txt')
        ra, ea = ab.run(exe_a, c, oa, bn=BN)
        rb, eb = ab.run(exe_b, c, ob, bn=BN)
        if ra is None or rb is None:
            rows.append((name, 'CRASH', (ea or '')[-200:] or (eb or '')[-200:]))
            ok_all = False
            continue
        same = (ra == rb)
        ok_all = ok_all and same
        rows.append((name, 'SAME' if same else 'DIFF', '%d B' % len(ra)))
    # 计数探针
    cnt = []
    for c in (sg.CASES[4],) + tuple(cases):
        op = os.path.join(work, '_p.txt')
        rp, ep = ab.run(exe_p, c, op, bn=BN)
        d = {}
        for ln in (ep or '').splitlines():
            if ln.startswith('[VF] '):
                for tok in ln[5:].split():
                    k, v = tok.split('=')
                    d[k] = int(v)
        cnt.append((c[0], d.get('fast', -1), d.get('fb', -1), d.get('off1', -1), d.get('off13', -1),
                    (rp == ra0) if False else ''))
    out = []
    out.append('# v1802-c5lean · bn=%d 真形状逐字节对拍（对照 %s）' % (BN, BASE))
    out.append('')
    out.append('| 用例 | 结果 | 字节 |')
    out.append('|---|---|---|')
    for n, s, e in rows:
        out.append('| %s | %s | %s |' % (n, s, e))
    out.append('')
    out.append('**总判**：%s' % ('ALL SAME' if ok_all else 'HAS DIFF'))
    out.append('')
    out.append('| 用例 | 快路块/核·40核 | 退回 Gather | 单块载入 | 4 块载入 |')
    out.append('|---|---:|---:|---:|---:|')
    for n, f, fb, o1, o13 in cnt:
        out.append('| %s | %d | %d | %d | %d |' % (n, f, fb, o1, o13))
    io.open('build/_c5lean_verify.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(out) + '\n')
    print('RESULT: %s' % ('ALL SAME' if ok_all else 'HAS DIFF'))
    for n, s, e in rows:
        print('  %-28s %s %s' % (n, s, e))
    for n, f, fb, o1, o13 in cnt:
        print('  %-28s fast=%d fb=%d 1blk=%d 4blk=%d' % (n, f, fb, o1, o13))


if __name__ == '__main__':
    main()

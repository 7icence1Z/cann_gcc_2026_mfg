# -*- coding: utf-8 -*-
"""[v1803-c5write] bn=40 逐字节对拍 + **flag 配平/顺序的机械校验**。

本地 shim 没有同步模型 ⇒ 逐字节相同只能证"数据对"，证不了"会不会挂"。所以本脚本把
`SetFlag<MTE3_V>` / `WaitFlag<MTE3_V>` 两处都插上记账，模拟信号量：
  · 只允许 wait 在有 set 未消费时发生（否则真机就是死等）⇒ `bad` 必须 0；
  · 出口每个 id 的未消费数必须回 0（否则把置位留给下一次调用）⇒ `out0/out1` 必须 0。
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
NEW = 'v1803-c5write'
BN = 40

CASES = [
    ('c5-判定形状-61440-5100', 3, 'f16', 61440, 5100, 64, 2.0, False, 37.15, False),
    ('c5-65536-5376', 3, 'f16', 65536, 5376, 64, 2.0, False, 37.15, False),
    ('c5-57344-5148-r0.1', 3, 'f16', 57344, 5148, 64, 0.1, False, 37.15, False),
    ('c5-32768-2049-k128-ign', 3, 'f16', 32768, 2049, 128, 2.0, True, 37.15, False),
    ('c5-61440-5119-尾块', 3, 'f16', 61440, 5119, 64, 2.0, False, 37.15, False),
    ('d2-f32-稠密-m5200', 2, 'f32', 30000, 5200, 64, 2.0, False, 37.15, False),
    ('d3-f32-m5200', 3, 'f32', 30000, 5200, 64, 2.0, False, 37.15, False),
    ('d2-f16-k32-m5200', 2, 'f16', 26000, 5200, 32, 2.0, False, 37.15, False),
]

PROBE = r'''
static long long VF_OUT[2] = {0, 0};
static long long VF_BAD = 0, VF_SETS = 0, VF_GRP = 0, VF_WT = 0;
#define VF_SET(i)  do { ++VF_OUT[i]; ++VF_SETS; } while (0)
#define VF_WAIT(i) do { ++VF_WT; if (VF_OUT[i] > 0) { --VF_OUT[i]; } else { ++VF_BAD; } } while (0)
struct VFDump { ~VFDump() {
    std::fprintf(stderr, "[VF] grp=%lld sets=%lld waits=%lld bad=%lld out0=%lld out1=%lld\n",
                 VF_GRP, VF_SETS, VF_WT, VF_BAD, VF_OUT[0], VF_OUT[1]); } };
static VFDump g_vfdump;
'''


def probe_patch(core):
    txt = PROBE + core
    a = '        if (hitCnt > 0) {'
    assert txt.count(a) == 1, 'tile-write anchor'
    txt = txt.replace(a, a + ' ++VF_GRP;')
    b = '            SetFlag<HardEvent::MTE3_V>(gid);'
    assert txt.count(b) == 1, 'set anchor'
    txt = txt.replace(b, b + ' VF_SET(gid);')
    c = '            if (q0 >= 16) { WaitFlag<HardEvent::MTE3_V>(gid); }'
    assert txt.count(c) == 1, 'mid-wait anchor'
    txt = txt.replace(c, '            if (q0 >= 16) { VF_WAIT(gid); WaitFlag<HardEvent::MTE3_V>(gid); }')
    d = '    if (wmask & 1) { WaitFlag<HardEvent::MTE3_V>(0); }'
    assert txt.count(d) == 1, 'drain0 anchor'
    txt = txt.replace(d, '    if (wmask & 1) { VF_WAIT(0); WaitFlag<HardEvent::MTE3_V>(0); }')
    e = '    if (wmask & 2) { WaitFlag<HardEvent::MTE3_V>(1); }'
    assert txt.count(e) == 1, 'drain1 anchor'
    txt = txt.replace(e, '    if (wmask & 2) { VF_WAIT(1); WaitFlag<HardEvent::MTE3_V>(1); }')
    return txt, {'hooks': ['grp', 'sets', 'waits', 'bad', 'out0', 'out1']}


# 基线也要数"整行写块跑了几次"，才知道 v1803 少等了几次
def probe_base(core):
    txt = PROBE + core
    a = '        if (hitCnt > 0) {'
    assert txt.count(a) == 1, 'base tile-write anchor'
    txt = txt.replace(a, a + ' ++VF_GRP;')
    return txt, {'hooks': ['grp']}


def build(pkg, work, patched, tag, base=False):
    sg.SG_PROBE_HEADER = ''
    if patched:
        sg.instrument_core = probe_base if base else probe_patch
    else:
        sg.instrument_core = lambda core: (core, {'hooks': []})
    exe, _ = sg.compose(pkg, True, tag, work, probe=True)
    return exe


def main():
    work = tempfile.mkdtemp(prefix='_v1803_')
    ab.CASE = os.path.join(work, '_case_vw.txt')
    cases = [sg.mk_case(*c) for c in CASES]
    exe_a = build(BASE, work, False, 'base')
    exe_b = build(NEW, work, False, 'new')
    exe_p = build(NEW, work, True, 'probe')
    exe_q = build(BASE, work, True, 'probebase', base=True)
    rows, cnt = [], []
    ok_all, ok_sync = True, True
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
        d = {}
        for ln in (ab.run(exe_p, c, os.path.join(work, '_p.txt'), bn=BN)[1] or '').splitlines():
            if ln.startswith('[VF] '):
                for tok in ln[5:].split():
                    k, v = tok.split('=')
                    d[k] = int(v)
        g = {}
        for ln in (ab.run(exe_q, c, os.path.join(work, '_q.txt'), bn=BN)[1] or '').splitlines():
            if ln.startswith('[VF] '):
                for tok in ln[5:].split():
                    k, v = tok.split('=')
                    g[k] = int(v)
        sync_ok = (d.get('bad', -1) == 0 and d.get('out0', -1) == 0 and d.get('out1', -1) == 0)
        ok_sync = ok_sync and sync_ok
        cnt.append((name, g.get('grp', -1), d.get('grp', -1), d.get('sets', -1),
                    d.get('waits', -1), d.get('bad', -1), d.get('out0', -1), d.get('out1', -1)))
    out = ['# v1803-c5write · bn=%d 逐字节对拍（对照 %s）+ flag 配平校验' % (BN, BASE), '',
           '| 用例 | 结果 | 字节 |', '|---|---|---|']
    for n, s, e in rows:
        out.append('| %s | %s | %s |' % (n, s, e))
    out += ['', '**逐字节总判**：%s' % ('ALL SAME' if ok_all else 'HAS DIFF'),
            '', '**flag 总判**：%s' % ('BALANCED（bad=0 且 out0=out1=0）' if ok_sync else 'BROKEN'), '',
            '计数是 40 核 / 整次运行的累计。`grp(基线)` = v1791 整行写块次数（每块硬排空 1 次），'
            '`grp(本包)` 同上，`sets/waits` = 本包 SetFlag/WaitFlag 总次数（应相等）。', '',
            '| 用例 | grp(基线) | grp(本包) | sets | waits | bad | out0 | out1 |',
            '|---|---:|---:|---:|---:|---:|---:|---:|']
    for r in cnt:
        out.append('| %s | %d | %d | %d | %d | %d | %d | %d |' % r)
    io.open(os.path.join(ROOT, 'build', '_c5write_verify.txt'), 'w',
            encoding='utf-8', newline='\n').write('\n'.join(out) + '\n')
    print('RESULT: %s / %s' % ('ALL SAME' if ok_all else 'HAS DIFF',
                               'SYNC BALANCED' if ok_sync else 'SYNC BROKEN'))
    for n, s, e in rows:
        print('  %-22s %s %s' % (n, s, e))
    for r in cnt:
        print('  grp_base=%-4d grp_new=%-4d sets=%-5d waits=%-5d bad=%d out=%d/%d' % r[1:])


if __name__ == '__main__':
    main()

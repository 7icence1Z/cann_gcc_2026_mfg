# -*- coding: utf-8 -*-
"""把 c6 `k=17` 档 Stage 6 的 RADIUS_PROBE 计数点插进 v2330-q1probe（只改这一个新包的 kernel）。
用法: python -X utf8 -B build/q1probe_patch.py
"""
import hashlib
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, 'ops', 'radius', 'v2330-q1probe', 'op_kernel', 'radius.cpp')
BASE_MD5 = 'DF7DB4AA221CCE2B6FB341D1BA30F3DD'

# Stage 6 区段（L4885 起、到 Stage 7 前的 vecOut0 之前），只在这个子串里打点
SEG0 = '    int32_t rowB = (int32_t)(((int32_t)RadiusCsrUB<DD>::pcap / 2) / kk8);\n'
SEG1 = '    const bool vecOut0 = (rowB * kk8 <= 2048);\n'


def hp(indent, lines):
    return ('#ifdef RADIUS_PROBE\n'
            + ''.join('%s%s\n' % (indent, l) for l in lines)
            + '#endif\n')


# A 在 Stage 6 区段之外（两个 syncAll 之前的 PipeBarrier 起）
PIN_A_OLD = ('    PipeBarrier<PIPE_ALL>();\n'
             '    syncAll();\n'
             '    DataCopyPad(u.dd, gCN[(uint32_t)q0], {1u, (uint32_t)(nq * 4), 0u, 0u, 0u}, padF);\n'
             '    PipeBarrier<PIPE_ALL>();\n'
             '    syncAll();\n')
PIN_A_NEW = ('    PipeBarrier<PIPE_ALL>();\n'
             + hp('    ', ['RadiusProbeHook(80, 1);'])
             + '    syncAll();\n'
             + hp('    ', ['RadiusProbeHook(83, (int32_t)(nq * 4));'])
             + '    DataCopyPad(u.dd, gCN[(uint32_t)q0], {1u, (uint32_t)(nq * 4), 0u, 0u, 0u}, padF);\n'
             '    PipeBarrier<PIPE_ALL>();\n'
             + hp('    ', ['RadiusProbeHook(81, 1);'])
             + '    syncAll();\n')

REGION_PINS = [
    # B. rowB 定下来之后：kW / kScal / 每核 nq
    ('    if (rowB > 64) { rowB = 64; }\n',
     '    if (rowB > 64) { rowB = 64; }\n'
     + hp('    ', ['RadiusProbeHook(78, kW ? 1 : 0);',
                   'RadiusProbeHook(79, kScal ? 1 : 0);',
                   'RadiusProbeHook(90, (int32_t)nq);'])),
    # C. 进不进 `else if (kW)` 压实分支
    ('    if (kW && kScal) {\n'
     '    } else if (kW) {\n',
     '    if (kW && kScal) {\n'
     '    } else if (kW) {\n'
     + hp('        ', ['RadiusProbeHook(89, 1);'])),
    # D. 批次循环头 + gST 回读
    ('        for (int32_t tb = 0; tb < (int32_t)nq; tb += rowB) {\n'
     '            int32_t nb = (int32_t)nq - tb; if (nb > rowB) { nb = rowB; }\n'
     '            DataCopyPad(u.row32, gST[(uint32_t)((q0 + tb) * rst)],\n',
     '        for (int32_t tb = 0; tb < (int32_t)nq; tb += rowB) {\n'
     '            int32_t nb = (int32_t)nq - tb; if (nb > rowB) { nb = rowB; }\n'
     + hp('            ', ['RadiusProbeHook(84, nb);',
                          'RadiusProbeHook(88, (int32_t)(nb * rst * 4));'])
     + '            DataCopyPad(u.row32, gST[(uint32_t)((q0 + tb) * rst)],\n'),
    # E. GatherMask（紧跟在 gST 回读 + PipeBarrier 之后）
    ('            PipeBarrier<PIPE_ALL>();\n'
     '            uint64_t nh = 0;\n',
     '            PipeBarrier<PIPE_ALL>();\n'
     '            uint64_t nh = 0;\n'
     + hp('            ', ['RadiusProbeHook(85, (int32_t)(nb * rst));'])),
    # F. Cast(int64<-int32)
    ('            Cast(u.row64(), u.spA.template ReinterpretCast<int32_t>(), RoundMode::CAST_NONE,\n'
     '                 (uint32_t)(nb * (int32_t)kk));\n',
     hp('            ', ['RadiusProbeHook(86, (int32_t)(nb * (int32_t)kk));'])
     + '            Cast(u.row64(), u.spA.template ReinterpretCast<int32_t>(), RoundMode::CAST_NONE,\n'
     '                 (uint32_t)(nb * (int32_t)kk));\n'),
    # G. gO1 落盘 DMA
    ('            RPAD((int64_t)(q0 + tb) * (int64_t)kk * 8, (int64_t)nb * (int64_t)kk8 * 8);\n'
     '            DataCopyPad(gO1[(uint32_t)((q0 + tb) * kk)], u.row64(),\n',
     hp('            ', ['RadiusProbeHook(87, (int32_t)(nb * (int32_t)kk * 8));'])
     + '            RPAD((int64_t)(q0 + tb) * (int64_t)kk * 8, (int64_t)nb * (int64_t)kk8 * 8);\n'
     '            DataCopyPad(gO1[(uint32_t)((q0 + tb) * kk)], u.row64(),\n'),
    # H. sync3（只在 kW 压实分支内）
    ('        }\n'
     '        PipeBarrier<PIPE_ALL>();\n'
     '        syncAll();\n'
     '    }\n',
     '        }\n'
     '        PipeBarrier<PIPE_ALL>();\n'
     + hp('        ', ['RadiusProbeHook(82, 1);'])
     + '        syncAll();\n'
     '    }\n'),
]


def main():
    d = io.open(P, 'rb').read()
    md5 = hashlib.md5(d).hexdigest().upper()
    if d.count(b'RadiusProbeHook(80') == 1:
        print('ALREADY_PATCHED md5=%s bytes=%d' % (md5, len(d)))
        return 0
    if md5 != BASE_MD5:
        raise SystemExit('拒绝：kernel 既不是基线也不是已打补丁形态 (md5=%s)' % md5)
    s = d.decode('utf-8')
    if '\r' in s:
        raise SystemExit('源文件含 CR')

    n = s.count(PIN_A_OLD)
    if n != 1:
        raise SystemExit('A 锚点命中 %d 次' % n)
    s = s.replace(PIN_A_OLD, PIN_A_NEW, 1)

    i0 = s.index(SEG0)
    i1 = s.index(SEG1, i0)
    region = s[i0:i1]
    for i, (old, new) in enumerate(REGION_PINS):
        c = region.count(old)
        if c != 1:
            raise SystemExit('区段锚点 %d 命中 %d 次: %r' % (i, c, old[:70]))
        region = region.replace(old, new, 1)
    s = s[:i0] + region + s[i1:]

    out = s.encode('utf-8')
    with io.open(P, 'wb') as f:
        f.write(out)
    print('PATCHED bytes=%d md5=%s crlf=%d hooks=%d' % (
        len(out), hashlib.md5(out).hexdigest().upper(), out.count(b'\r\n'),
        out.count(b'RadiusProbeHook')))
    return 0


if __name__ == '__main__':
    sys.exit(main())

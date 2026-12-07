# -*- coding: utf-8 -*-
"""build/copack/probe_flag.py —— 把 shim 的 SetFlag/WaitFlag 从空桩改成「记账 + 在飞条数」，
按 HardEvent 分桶，给出 c4 真形状的 次数/核 与 阻塞比（Set 与 Wait 之间已发射的 op 条数）。
只改内存里的 shim 文本；kernel 与 ops/ 一个字节不动。
"""
import importlib.util
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, ROOT)

NAMES = ['MTE2_V', 'V_MTE2', 'MTE3_V', 'V_MTE3', 'V_S', 'S_V', 'MTE2_MTE3', 'S_MTE3', 'MTE3_S']


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


DECL = (
    'static long long g_issue = 0;\n'
    'static long long g_sf_ev[16] = {0}, g_wf_ev[16] = {0};\n'
    'static long long g_ev_snap[16] = {0}, g_ev_inf[16] = {0}, g_ev_max[16] = {0};\n'
    'static long long g_ev_h[16][7] = {{0}};\n')

SET_OLD = 'template <HardEvent E> inline void SetFlag(int32_t) { ++g_n_sf; }'
SET_NEW = ('template <HardEvent E> inline void SetFlag(int32_t) { ++g_n_sf;\n'
           '  { const int k = (int32_t)E & 15; ++g_sf_ev[k]; g_ev_snap[k] = g_issue; } }')

WF_OLD = 'template <HardEvent E> inline void WaitFlag(int32_t) { ++g_n_wait; }'
WF_NEW = ('template <HardEvent E> inline void WaitFlag(int32_t) { ++g_n_wait;\n'
          '  { const int k = (int32_t)E & 15; ++g_wf_ev[k];\n'
          '    long long in = g_issue - g_ev_snap[k]; if (in < 0) { in = 0; }\n'
          '    g_ev_inf[k] += in; if (in > g_ev_max[k]) { g_ev_max[k] = in; }\n'
          '    if (in <= 0) { ++g_ev_h[k][0]; } else if (in < 4) { ++g_ev_h[k][1]; }\n'
          '    else if (in < 8) { ++g_ev_h[k][2]; } else if (in < 16) { ++g_ev_h[k][3]; }\n'
          '    else if (in < 32) { ++g_ev_h[k][4]; } else if (in < 64) { ++g_ev_h[k][5]; }\n'
          '    else { ++g_ev_h[k][6]; } } }')


def dump_text():
    lines = ['static struct FlagDump { ~FlagDump() {']
    for k, nm in enumerate(NAMES):
        lines.append('  fprintf(stderr, "EVT %s sf=%%lld wf=%%lld inf=%%lld mx=%%lld h=", '
                     'AscendC::g_sf_ev[%d], AscendC::g_wf_ev[%d], AscendC::g_ev_inf[%d], AscendC::g_ev_max[%d]);'
                     % (nm, k, k, k, k))
        lines.append('  for (int j = 0; j < 7; ++j) { fprintf(stderr, "%%s%%lld", j ? "," : "", AscendC::g_ev_h[%d][j]); }'
                     % k)
        lines.append('  fprintf(stderr, "\\n");')
    lines.append('  fprintf(stderr, "EVTSUM issue=%lld sf=%lld wf=%lld\\n", '
                 'AscendC::g_issue, AscendC::g_n_sf, AscendC::g_n_wait);')
    lines.append('} } g_flag_dump;')
    return '\n'.join(lines) + '\n'


def patch_shim(sb, st):
    a0 = 'static long long g_n_bar = 0;'
    assert sb.count(a0) == 1
    sb = sb.replace(a0, DECL + a0, 1)
    assert sb.count(SET_OLD) == 1
    sb = sb.replace(SET_OLD, SET_NEW)
    assert sb.count(WF_OLD) == 1
    sb = sb.replace(WF_OLD, WF_NEW)
    n1 = sb.count('++g_n_vec;')
    assert n1 > 0
    sb = sb.replace('++g_n_vec;', '++g_n_vec; ++g_issue;')
    n2 = sb.count('++g_n_dcc;')
    sb = sb.replace('++g_n_dcc;', '++g_n_dcc; ++g_issue;')
    n3 = sb.count('++g_n_gath;')
    sb = sb.replace('++g_n_gath;', '++g_n_gath; ++g_issue;')
    print('issue hooks: vec=%d dcc=%d gath=%d' % (n1, n2, n3))
    return sb, st + dump_text()


def main():
    which = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    rs = load('real_shape_bn40', os.path.join(ROOT, 'build', 'real_shape_bn40.py'))
    rs.PKG = 'v2587-copack'
    rs.RS.SHIMBASE, rs.RS.SHIMTXT = patch_shim(rs.RS.SHIMBASE, rs.RS.SHIMTXT)
    exe, cdt, nq = rs.build_exe(rs.PKG)
    name, n, m, d, k, r, dt, ign, same = rs.CASES[which]
    c = rs.ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                      seed=(rs.zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                      same=same, bx=1, by=1, half=400)[1]
    od = os.path.join(ROOT, 'build', 'copack', '_out')
    os.makedirs(od, exist_ok=True)
    out = os.path.join(od, 'flag_%s_%d.txt' % (name, os.getpid()))
    raw, err = rs.ab.run(exe, c, out, rs.BN)
    print('case=%s compile=%.1fs raw=%s' % (name, cdt, 'OK' if raw is not None else 'CRASH'))
    for ln in (err or '').split('\n'):
        if ln.startswith('EVT'):
            print(ln)
    for ln in (err or '').split('\n'):
        if ln.startswith('QB '):
            print(ln)
    if raw is not None:
        ok, msg, det = rs.RS.cmp_gold(raw, c)
        print('golden:', ok, msg)


if __name__ == '__main__':
    main()

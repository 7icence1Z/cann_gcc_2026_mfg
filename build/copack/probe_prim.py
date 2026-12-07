# -*- coding: utf-8 -*-
"""build/copack/probe_prim.py —— 只动 shim 文本（内存内），把 PIPE_ALL 从 bar 里分出来，
并把 SetFlag/WaitFlag 按 HardEvent 分桶、Duplicate 单独计数。不碰 kernel、不落盘改 shim。
用法：python -X utf8 -B build/copack/probe_prim.py
"""
import importlib.util
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, ROOT)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


DECL = (
    'static long long g_b_all = 0, g_b_v = 0, g_b_x = 0, g_dup = 0;\n'
    'static long long g_sf_ev[16] = {0}, g_wf_ev[16] = {0};\n')

DUMP = r'''
static struct PrimDump { ~PrimDump() {
  fprintf(stderr, "PRIM bar=%lld all=%lld v=%lld oth=%lld sf=%lld wf=%lld dup=%lld\n",
          AscendC::g_n_bar, AscendC::g_b_all, AscendC::g_b_v, AscendC::g_b_x,
          AscendC::g_n_sf, AscendC::g_n_wait, AscendC::g_dup);
  fprintf(stderr, "PRIMSF"); for (int i = 0; i < 16; ++i) { if (AscendC::g_sf_ev[i]) { fprintf(stderr, " %d:%lld", i, AscendC::g_sf_ev[i]); } }
  fprintf(stderr, "\nPRIMWF"); for (int i = 0; i < 16; ++i) { if (AscendC::g_wf_ev[i]) { fprintf(stderr, " %d:%lld", i, AscendC::g_wf_ev[i]); } }
  fprintf(stderr, "\n"); } } g_prim_dump;
'''


def patch_shim(sb, st):
    a1 = 'static long long g_n_bar = 0;'
    assert sb.count(a1) == 1
    sb = sb.replace(a1, DECL + a1, 1)

    a2 = 'template <int32_t P> inline void PipeBarrier() { ++g_n_bar; }'
    assert sb.count(a2) == 1, sb.count(a2)
    sb = sb.replace(a2,
                    'template <int32_t P> inline void PipeBarrier() { ++g_n_bar;\n'
                    '  if ((int32_t)P == (int32_t)PIPE_ALL) { ++g_b_all; }\n'
                    '  else if ((int32_t)P == (int32_t)PIPE_V) { ++g_b_v; }\n'
                    '  else { ++g_b_x; } }')

    a3 = 'template <HardEvent E> inline void SetFlag(int32_t) { ++g_n_sf; }'
    assert sb.count(a3) == 1
    sb = sb.replace(a3, 'template <HardEvent E> inline void SetFlag(int32_t) { ++g_n_sf; '
                        '++g_sf_ev[(int32_t)E & 15]; }')

    a4 = 'template <HardEvent E> inline void WaitFlag(int32_t) { ++g_n_wait; }'
    assert sb.count(a4) == 1
    sb = sb.replace(a4, 'template <HardEvent E> inline void WaitFlag(int32_t) { ++g_n_wait; '
                        '++g_wf_ev[(int32_t)E & 15]; }')

    a5 = 'inline void Duplicate(LocalTensor<T> dst, T v, uint32_t count) { ++g_n_vec;'
    if sb.count(a5) == 1:
        sb = sb.replace(a5, a5 + ' ++g_dup;')
    else:
        print('WARN duplicate anchor %d' % sb.count(a5))

    st = st + DUMP
    return sb, st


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
    out = os.path.join(od, 'prim_%s_%d.txt' % (name, os.getpid()))
    raw, err = rs.ab.run(exe, c, out, rs.BN)
    print('case=%s compile=%.1fs raw=%s' % (name, cdt, 'OK' if raw is not None else 'CRASH'))
    for ln in (err or '').split('\n'):
        if ln.startswith('PRIM') or ln.startswith('PM ') or ln.startswith('CP ') \
                or ln.startswith('QB ') or ln.startswith('SORT '):
            print(ln)
    if raw is not None:
        ok, msg, det = rs.RS.cmp_gold(raw, c)
        print('golden:', ok, msg)


if __name__ == '__main__':
    main()

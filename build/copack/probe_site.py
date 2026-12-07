# -*- coding: utf-8 -*-
"""build/copack/probe_site.py —— 给 c4 执行路径上每一个 PipeBarrier<PIPE_ALL> 站点打点，
一次编译拿到逐站点次数，用来对账「实测 158 道/核 vs 静态 80」。
patch 后必 restore；用完核 md5。 用法：python -X utf8 -B build/copack/probe_site.py [patch|restore|run]
"""
import importlib.util
import hashlib
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, ROOT)
PKG = 'v2587-copack'
SRC = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
BAK = os.path.join(ROOT, 'build', 'copack', '_merge', 'site_bak.cpp')
MD5 = 'a46f45ecf0f33429d3eaf1fc625b69c6'
DECL_ANCHOR = '// ========== [v2041] 任意 64 对齐长度'

DECL = r'''
static long long g_pp_site[30] = {0};
static struct PPSiteDump { ~PPSiteDump() {
  fprintf(stderr, "PPS");
  for (int i = 0; i < 30; ++i) { fprintf(stderr, " %d:%lld", i, g_pp_site[i]); }
  fprintf(stderr, "\n"); } } g_pps_d;
'''

# (site, 1-based 行号) —— 按行号插入，避免中文锚点被控制台编码破坏
SITES = [(0, 5100), (1, 5105), (2, 5197), (4, 5321), (3, 5300), (5, 5375), (6, 5508), (7, 5539),
         (8, 5252), (9, 5274), (10, 5627), (11, 5651), (12, 5660), (13, 5667), (14, 5676),
         (15, 5693), (16, 5705), (17, 5713), (18, 5724), (19, 5741), (20, 5748), (21, 5778),
         (22, 5782), (23, 5787)]


def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest()


def do_patch():
    os.makedirs(os.path.dirname(BAK), exist_ok=True)
    if not os.path.exists(BAK):
        shutil.copy2(SRC, BAK)
    lines = io.open(BAK, encoding='utf-8', newline='').read().split('\n')
    assert any(DECL_ANCHOR in x for x in lines)
    idx = [i for i, x in enumerate(lines) if DECL_ANCHOR in x][0]
    for k, ln in sorted(SITES, key=lambda z: -z[1]):
        assert 'PipeBarrier<PIPE_ALL>' in lines[ln - 1], (k, ln, lines[ln - 1][:60])
        ind = len(lines[ln - 1]) - len(lines[ln - 1].lstrip())
        lines.insert(ln, ' ' * ind + '++g_pp_site[%d];' % k)
        print('site %d @L%d ok' % (k, ln))
    lines.insert(idx, DECL.rstrip('\n'))
    io.open(SRC, 'w', encoding='utf-8', newline='\n').write('\n'.join(lines))

    print('patched ->', md5(SRC))


def do_restore():
    shutil.copy2(BAK, SRC)
    m = md5(SRC)
    print('restored md5', m, 'OK' if m == MD5 else '*** MISMATCH ***')


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def do_run(which=0):
    rs = load('real_shape_bn40', os.path.join(ROOT, 'build', 'real_shape_bn40.py'))
    rs.PKG = PKG
    exe, cdt, nq = rs.build_exe(PKG)
    name, n, m, d, k, r, dt, ign, same = rs.CASES[which]
    c = rs.ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                      seed=(rs.zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                      same=same, bx=1, by=1, half=400)[1]
    od = os.path.join(ROOT, 'build', 'copack', '_out')
    os.makedirs(od, exist_ok=True)
    out = os.path.join(od, 'site_%s_%d.txt' % (name, os.getpid()))
    raw, err = rs.ab.run(exe, c, out, rs.BN)
    print('case=%s compile=%.1fs raw=%s' % (name, cdt, 'OK' if raw is not None else 'CRASH'))
    for ln in (err or '').split('\n'):
        if ln.startswith('PPS') or ln.startswith('QB ') or ln.startswith('SORT '):
            print(ln)
    if raw is not None:
        ok, msg, det = rs.RS.cmp_gold(raw, c)
        print('golden:', ok, msg)


if __name__ == '__main__':
    act = sys.argv[1] if len(sys.argv) > 1 else 'run'
    try:
        if act in ('patch', 'run'):
            do_patch()
        if act in ('run',):
            do_run(int(sys.argv[2]) if len(sys.argv) > 2 else 0)
    finally:
        if act in ('patch', 'run') and os.path.exists(BAK):
            do_restore()

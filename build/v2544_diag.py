# -*- coding: utf-8 -*-
# [v2544-c4forge] 一次性诊断：cells 臂在本机到底走到哪一步
#
# 背景：`build/v2544_cells.py` 的变异体阶梯三条探针（臂级掩码 / 逐查询 flush / 本包改的收尾写）
# 一条都没被抓 ⇒ 本机连 cells 臂都没进。这个脚本往核心插 5 个 fprintf 探针，
# 直接问出"闸在哪一条上被否掉"。
#
# 用法: python -X utf8 -B build/v2544_diag.py [包名] [--bn=40]
import importlib.util
import io
import os
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUTD = os.path.join(HERE, 'v2544_cells')
os.makedirs(OUTD, exist_ok=True)

_spec = importlib.util.spec_from_file_location(
    'rs2202', os.path.join(HERE, 'v2202_suite', 'run_suite.py'))
rs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rs)
ab = rs.ab
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())
rs.OUTD = OUTD

PROBES = [
    # 1) `RadiusQueryCells` 准入闸被否
    ('        a0!=0 || a1!=0 || b0<slots || b1<slots) { return false; }',
     '        a0!=0 || a1!=0 || b0<slots || b1<slots) { fprintf(stderr,"[V2544 REJECT] m=%d n=%d k=%d r=%g o0mod64=%llu a0=%lld a1=%lld b0=%lld b1=%lld slots=%lld\\n",(int)a.m,(int)a.n,(int)a.k,(double)a.r,(unsigned long long)((uint64_t)(uintptr_t)a.o0&63ull),(long long)a0,(long long)a1,(long long)b0,(long long)b1,(long long)slots); return false; }'),
    # 2) 闸过了
    ('    const int nc = (a.n > 32768) ? 40 : 80;',
     '    const int nc = (a.n > 32768) ? 40 : 80;\n'
     '    fprintf(stderr,"[V2544 ARM] m=%d n=%d k=%d nc=%d qs0=%lld qs1=%lld\\n",(int)a.m,(int)a.n,(int)a.k,nc,(long long)qs0,(long long)qs1);'),
    # 3) 真进了 `RadiusCellGroup`（注意 `used` 是 L2112 的局部变量，探针必须插在它之后）
    ('    int used=0;',
     '    int used=0;\n'
     '    fprintf(stderr,"[V2544 GROUP] nq=%d first=%d\\n",nq,first);'),
    # 4) 进了本包改的收尾快路
    ('        const bool dwCopy = ((kk & 7) == 0);',
     '        fprintf(stderr,"[V2544 FAST] rem=%d qb=%d canB=%d\\n",rem,qb,(int)canB);\n'
     '        const bool dwCopy = ((kk & 7) == 0);'),
    # 5) 收尾走的是逐查询慢路
    ('                if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used,true)) { break; }',
     '                fprintf(stderr,"[V2544 SLOWEXACT] nq=%d used=%d\\n",nq,used);\n'
     '                if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used,true)) { break; }'),
]

MUTS = []


def main(argv):
    pkg = argv[1] if len(argv) > 1 and not argv[1].startswith('-') else 'v2544-c4forge'
    bn = 40
    for a in argv[1:]:
        if a.startswith('--bn='):
            bn = int(a.split('=', 1)[1])
    spec = ('cells-sp-r002', 20000, 4000, 2, 64, 0.02, 'f32', 0, False, 400)
    name, n, m, d, k, r, dt, ign, same, hf = spec
    c = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                   seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                   same=same, bx=1, by=1, half=hf)[1]

    _orig = ab.SIM.extract_core

    def _mut(path):
        t = _orig(path)
        for old, new in PROBES:
            assert t.count(old) == 1, '探针锚点命中 %d 次: %s' % (t.count(old), old[:60])
            t = t.replace(old, new)
        return t

    ab.SIM.extract_core = _mut
    try:
        exe, sec = rs.build_exe(pkg, tag='_diag')
    finally:
        ab.SIM.extract_core = _orig
    print('编译 %.1f s → %s' % (sec, os.path.basename(exe)))
    out = os.path.join(OUTD, '%s_%s_diag_b%d.txt' % (pkg, name, bn))
    raw, err = ab.run(exe, c, out, bn)
    print('raw=%s' % ('None' if raw is None else '%d 字' % len(raw)))
    lines = (err or '').split('\n')
    tag = {}
    for ln in lines:
        if ln.startswith('[V2544'):
            head = ln.split(']')[0] + ']'
            tag[head] = tag.get(head, 0) + 1
    print('--- 探针计数 ---')
    for kk in sorted(tag):
        print('  %-18s %d 次' % (kk, tag[kk]))
    print('--- 全部探针行（去重前 24 行）---')
    seen = set()
    shown = 0
    for ln in lines:
        if ln.startswith('[V2544') and ln not in seen:
            seen.add(ln)
            print('  ' + ln[:190])
            shown += 1
            if shown >= 24:
                break
    other = [ln for ln in lines if ln.strip() and not ln.startswith('[V2544')][:12]
    if other:
        print('--- stderr 其它 ---')
        for ln in other:
            print('  ' + ln[:190])
    if raw is not None:
        ok, msg, det = rs.cmp_gold(raw, c)
        print('golden: %s %s %s' % ('PASS' if ok else 'FAIL', msg, det or ''))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))

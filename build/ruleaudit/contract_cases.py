# -*- coding: utf-8 -*-
# =====================================================================
# 契约退化用例（与 run_suite 的 34 条 CASES 互补，只打题面最易写错的 5 个点）
#
#   ct-r0-same-ign0-f32  C14：r=0 ⇒ 该查询整段 (-1,-1)，**即使 x==y 且 ignore_same_index=False**
#                            （d2=0<=0 会收自身；题面用显式特例盖过判定式）—— 34 条里只有 same=False 的 r0，
#                            随机点几乎不会恰好 d2==0，故抓不住缺 guard 的实现。
#   ct-r0-same-ign1-f16  C14+C15+C03：fp16 + k=13（∉8倍数）下的同一特例
#   ct-k13-by2-d3-f32    C12+C07：by>1（查询分 2 批）∧ k=13（行步长非 32 B 整倍），D=3
#   ct-nohit-d3k5        C06/C08：全无命中 ⇒ 全槽 (-1,-1)（D=3、k=5）
#   ct-k1-d2             C07/C09：max_num_neighbors=1 的槽位边界
#
# 用法： python -X utf8 -B build/ruleaudit/contract_cases.py [包名]   （默认 v2552-us4all）
# 输出： 逐用例 PASS/FAIL + 首个差异；退出码 = 失败数
# =====================================================================
import os
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as rs  # noqa: E402

ab = rs.ab
OUT = os.path.join(HERE, 'evidence', 'out')
os.makedirs(OUT, exist_ok=True)

#   name,                    n,    m,    d,  k,   r,  dt, ign, same, half, bx, by, bns
CASES = [
    ('ct-r0-same-ign0-f32', 1025, 1025, 2,  8, 0.0, 'f32', 0, True,  400, 1, 1, (1, 40)),
    ('ct-r0-same-ign1-f16', 1025, 1025, 2, 13, 0.0, 'f16', 1, True,  400, 1, 1, (1,)),
    ('ct-k13-by2-d3-f32',   4097,   40, 3, 13, 6.0, 'f32', 0, False, 400, 1, 2, (1,)),
    ('ct-nohit-d3k5',       4097,   33, 3,  5, 6.0, 'f32', 0, False, 400, 1, 1, (1,)),
    ('ct-k1-d2',            1025,   33, 2,  1, 6.0, 'f32', 0, False, 400, 1, 1, (1,)),
]


def main(argv):
    pkg = argv[1] if len(argv) > 1 else 'v2552-us4all'
    flt = argv[2] if len(argv) > 2 else ''      # 只跑名字含该子串的用例（变异定位用）
    exe, cdt = rs.build_exe(pkg, '_ct')
    print('=' * 100)
    print('[contract_cases] %s —— 编译 %.2f s%s' % (pkg, cdt, ('  filter=%s' % flt) if flt else ''))
    print('=' * 100)
    nfail = ntot = 0
    for spec in CASES:
        name, n, m, d, k, r, dt, ign, same, hf, bx, by, bns = spec
        if flt and flt not in name:
            continue
        _, c = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                          nohit=(name.startswith('ct-nohit')), same=same,
                          bx=bx, by=by, half=hf)
        ntot += len(bns)
        for bn in bns:
            outp = os.path.join(OUT, '%s_%s_b%d.txt' % (pkg, name, bn))
            raw, err = ab.run(exe, c, outp, bn)
            if raw is None:
                print('%-22s b%-2d  CRASH  %s' % (name, bn, (err or '')[-160:]))
                nfail += 1
                continue
            ok, msg, det = rs.cmp_gold(raw, c)
            if not ok:
                nfail += 1
            print('%-22s b%-2d  %s  %s%s' % (name, bn, 'PASS' if ok else 'FAIL',
                                             msg, ('  ' + det) if det else ''))
    print('-' * 100)
    print('FAIL=%d / %d' % (nfail, ntot))
    return nfail


if __name__ == '__main__':
    raise SystemExit(min(main(sys.argv), 120))

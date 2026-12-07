# -*- coding: utf-8 -*-
# =====================================================================
# [v2262] 分块路的**变异证据**：证明专项用例真的进了 `chunky == true` 分支
#
# 为什么需要：分块专项表 23/23 全绿**不能**证明分块路跑过 —— 只要 `chunky` 恒假，
#   全表会走老路照样全绿（AGENTS §9-⑳ 的同类盲点：`v1032-cellgroup` 五门全绿而新分支
#   一次没跑）。判据只有一条：**只影响 `chunky == true` 的变异必须把用例打红**。
#
# 三发：
#   m1 off    —— `chunky` 恒假。期望 **23/23 全绿** ⇒ 老路径与父包等价（回归保护）。
#   m2 acc    —— `nSl[ti] += cap` 变 `+= cap + 1`（跨块游标错一格）。期望**稀疏档全红**：
#                `r=1/3/6` 的查询命中要跨 2~4 块才攒满 ⇒ 必被抓；`r=60` 一块就满 ⇒ 抓不到。
#   m3 same   —— `pp = qi - cbase` 变 `pp = qi`（`ignSame` 用全局号当块内号的经典错）。
#                期望**只有 `ign=1` 的三例红** ⇒ 反证 `ignore_same_index` 跨块有覆盖。
#
# 用法：python -B build/v2262_mut.py [--pkg=v2262-us4-chunk]
# =====================================================================
import io
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CASES = os.path.join('build', 'v2262_cases_chunk.json')

MUTS = [
    ('m1-off',
     'const bool chunky = (!segA) && (nvf > CSU) && (nq <= (int64_t)Tb0);',
     'const bool chunky = false && (!segA) && (nvf > CSU) && (nq <= (int64_t)Tb0);',
     'chunky 恒假（期望全绿 = 老路径等价）'),
    ('m2-acc',
     'nSl[ti] += cap;',
     'nSl[ti] += cap + 1;',
     '跨块游标错一格（期望稀疏档红）'),
    ('m3-same',
     'const int64_t pp = qi - (int64_t)cbase;',
     'const int64_t pp = qi;',
     'ignSame 用全局号当块内号（期望只有 ign=1 红）'),
]

RE_ROW = re.compile(r'^(chk-[A-Za-z0-9_.\-]+)\s+b\d+\s+(PASS|FAIL)')


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def wr(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def run(pkg):
    r = subprocess.run([sys.executable, '-B', os.path.join('build', 'v2225_gate.py'),
                        '--pkg=' + pkg, '--cases=file:' + CASES],
                       cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = r.stdout.decode('utf-8', 'replace')
    rows = []
    for ln in out.split('\n'):
        m = RE_ROW.match(ln.strip())
        if m:
            rows.append((m.group(1), m.group(2)))
    return rows, out


def main(argv):
    pkg = 'v2262-us4-chunk'
    for a in argv[1:]:
        if a.startswith('--pkg='):
            pkg = a.split('=', 1)[1]
    kp = os.path.join('ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    orig = rd(kp)
    try:
        base, _ = run(pkg)
        print('[v2262_mut] 基准 %d 例：PASS %d / FAIL %d'
              % (len(base), sum(1 for x in base if x[1] == 'PASS'),
                 sum(1 for x in base if x[1] == 'FAIL')))
        base_bad = set(n for n, s in base if s == 'FAIL')
        summary = []
        for tag, frm, to, desc in MUTS:
            if orig.count(frm) != 1:
                raise SystemExit('[FATAL] %s 锚点命中 %d 次：%s' % (tag, orig.count(frm), frm[:50]))
            wr(kp, orig.replace(frm, to, 1))
            rows, out = run(pkg)
            if len(rows) != len(base):
                wr(kp, orig)
                raise SystemExit('[FATAL] %s 用例数 %d != 基准 %d\n%s'
                                 % (tag, len(rows), len(base), out[-2000:]))
            red = sorted(n for n, s in rows if s == 'FAIL' and n not in base_bad)
            summary.append((tag, desc, red))
            print('[v2262_mut] %-8s 新打红 %2d 例：%s'
                  % (tag, len(red), (', '.join(x.replace('chk-', '') for x in red))[:300]))
            if not red:
                print('           !!! 这一发**没抓住**任何新用例 —— 该变异在本表上不可见')
    finally:
        wr(kp, orig)
        assert rd(kp) == orig, 'kernel 未能复原'

    print('-' * 100)
    ok = True
    m1 = dict((t, r) for t, _, r in summary)
    if m1.get('m1-off'):
        ok = False
        print('[判据 m1] FAIL：关掉 chunky 还有 %d 例红 ⇒ 老路径与父包不等价' % len(m1['m1-off']))
    else:
        print('[判据 m1] PASS：chunky 恒假 ⇒ 全绿（老路径逐位等价）')
    if m1.get('m2-acc'):
        print('[判据 m2] PASS：%d 例抓到跨块游标错' % len(m1['m2-acc']))
    else:
        ok = False
        print('[判据 m2] FAIL：跨块累积错误**没抓住** ⇒ 本表对分块累积零覆盖')
    m3 = m1.get('m3-same') or []
    is_m3_ok = (len(m3) >= 2) and all('ign' in n or 'same' in n or n.startswith('chk-f') for n in m3)
    if is_m3_ok:
        print('[判据 m3] PASS：只有 ign/same 档被抓（%d 例）⇒ ignSame 跨块有覆盖' % len(m3))
    else:
        ok = False
        print('[判据 m3] FAIL：抓到的集合不对（%d 例：%s）' % (len(m3), m3))
    print('RESULT: %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))

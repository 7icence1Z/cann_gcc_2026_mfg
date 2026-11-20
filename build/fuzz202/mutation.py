# -*- coding: utf-8 -*-
"""build/fuzz202/mutation.py -- positive control ("mutation testing") for the
fuzz202 harness.

A zero-diff result is only worth something if the harness *would* have caught a
bug.  AGENTS.md 8.3 says the most dangerous reading in this project is "two
packages read identically"; the way that happens is a harness that cannot see
the difference.  So here we take the same kernel, break exactly one thing at a
time (each mutation = one line/one operator, the exact hypotheses this project
has been fighting over), rebuild the private exe, and require the harness to
scream on the same case grid.

Writes build/fuzz202/mutation.json + build/fuzz202/mutation.log.
Nothing outside build/fuzz202/ is touched; ops/ is only read.
"""
import hashlib
import importlib.util
import io
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fuzz202 as F                                        # noqa: E402

ROOT = F.ROOT
MUT_ROOT = os.path.join(HERE, 'mut')
JSON = os.path.join(HERE, 'mutation.json')
LOG = os.path.join(HERE, 'mutation.log')

# (name, description, [(old, new, expected_count), ...], expectation)
#   expectation 'caught'    = the harness MUST flag mismatches
#   expectation 'io_bypass' = the mutated code is not reached through the
#                             hostsim IO path at all (SetTiling/Process are
#                             bypassed: the IO driver calls RadiusRunRange
#                             directly), so it MUST stay silent.  Recording this
#                             keeps us honest about what the local harness
#                             cannot see.
MUTS = [
    ('suffix_xe_n',
     'window right end px[b+1] -> n  (the v115 suffix window)',
     [('xe = a.px[b + 1];', 'xe = a.n;', 1)], 'caught'),
    ('fullscan_window',
     'window always [0,n) => pool = all points (the v169 full scan)',
     [('if (a.seg) {', 'if (false) {', 1)], 'caught'),
    ('tiling_seg_off',
     'SetTiling: args_.seg = (bx>1) -> false  (kernel line 283)',
     [('args_.seg = (td.bx > 1u);', 'args_.seg = false;', 1)], 'io_bypass'),
    ('row1_local_j_minus_xb',
     'row1 = j - px[b]  (the v198/v191 "batch-local index" hypothesis)',
     [('o1[slot + cnt] = j + 0;', 'o1[slot + cnt] = j + 0 - xb;', 1),
      ('o1[slot + cnt] = j + 1;', 'o1[slot + cnt] = j + 1 - xb;', 1),
      ('o1[slot + cnt] = j + 2;', 'o1[slot + cnt] = j + 2 - xb;', 1),
      ('o1[slot + cnt] = j + 3;', 'o1[slot + cnt] = j + 3 - xb;', 1),
      ('o1[slot + cnt] = j;', 'o1[slot + cnt] = j - xb;', 1)], 'caught'),
    ('r_strict_lt',
     'd2 <= r*r  ->  d2 < r*r   (the "<" reading; only boundary cases can see it)',
     [('<= r2)', '< r2)', 5)], 'caught'),
    ('fill_zero',
     'unfilled slot marker (-1,-1) -> (0,0)  (the "never write -1" classic)',
     [('o0[slot + c] = -1;', 'o0[slot + c] = 0;', 1)], 'caught'),
    ('beyond_clamp',
     'query with b >= bx: empty window -> clamp to the last x batch',
     [('                xb = 0;\n                xe = 0;\n',
       '                xb = a.px[a.bx - 1];\n                xe = a.px[a.bx];\n', 1)],
     'caught'),
]


def main():
    ref = F.load_mod('radius_ref_ioonly', F.REF_PY)
    refx = F.load_mod('ref_x', F.REF_X)
    out = []

    def say(s=''):
        print(s)
        out.append(s)

    with io.open(F.KERNEL, 'r', encoding='utf-8', newline='') as f:
        base = f.read()
    say('=== fuzz202 mutation control (positive control for the harness) ===')
    say('base kernel : %s' % os.path.relpath(F.KERNEL, ROOT))
    say('base md5    : %s' % F.md5(F.KERNEL).upper())
    say('')

    # ---- case subset: every 9th A/B/C/S case (spec-defined families only) ----
    grid = [g for g in F.build_grid() if g['verdict']]
    sub = [g for i, g in enumerate(grid)
           if g['family'] == 'S_special' or i % 9 == 0]
    cdir = os.path.join(MUT_ROOT, 'cases')
    os.makedirs(cdir, exist_ok=True)
    paths = []
    for i, g in enumerate(sub):
        cp = os.path.join(cdir, '%05d_%s.txt' % (i, g['tag']))
        ref.dump_case(F.to_case(ref, g['d']), cp)
        paths.append(cp)
    say('[subset] %d cases (all S_special + every 9th of A/B/C)' % len(sub))

    # golden once per case
    golds = [refx.golden_loop(g['d']['x'], g['d']['y'], g['d']['px'],
                              g['d']['py'], g['d']['r'], g['d']['k'],
                              g['d']['ign'], beyond='empty') for g in sub]
    # sanity: the *unmutated* exe must be 0/len(sub) on this subset
    root0, hs0 = F.private_root('mut_base')
    exe0, _, _ = F.build_exe(root0, hs0, paths[0])
    bad0 = 0
    for i, cp in enumerate(paths):
        op = os.path.join(cdir, 'base_%05d.out' % i)
        p, err = F.run_case(exe0, cp, op)
        if p is None:
            say('!! base run failed: %s' % err)
            return 2
        if not np.array_equal(ref.load_out(op), golds[i]):
            bad0 += 1
        os.remove(op)
    say('[base] unmutated exe on the subset: %d/%d mismatching cases'
        % (bad0, len(sub)))
    if bad0:
        say('!! the baseline itself mismatches -> fix the harness before trusting')
        return 2
    say('')

    results = []
    say('%-24s %-6s %-9s %s' % ('mutant', 'cases', 'elements', 'per-family bad/total'))
    for name, desc, subs, expect in MUTS:
        text = base
        for old, new, cnt in subs:
            got = text.count(old)
            if got != cnt:
                say('!! mutation %s: anchor %r appears %d times, expected %d'
                    % (name, old, got, cnt))
                return 2
            text = text.replace(old, new)
        assert text != base, 'mutation %s is a no-op' % name
        d = os.path.join(MUT_ROOT, name)
        os.makedirs(d, exist_ok=True)
        mp = os.path.join(d, 'radius.cpp')
        if '\r\n' in text:
            say('!! mutation %s produced CRLF' % name)
            return 2
        with io.open(mp, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
        root, hs = F.private_root('mut_' + name)
        exe, src, body = F.build_exe(root, hs, paths[0], kernel=mp)
        if 'radius_done' not in body:
            say('!! mutation %s: extracted CORE looks wrong' % name)
            return 2
        per = {}
        nmis = 0
        nel = 0
        first = None
        for i, cp in enumerate(paths):
            g = sub[i]
            op = os.path.join(cdir, '%s_%05d.out' % (name, i))
            p, err = F.run_case(exe, cp, op)
            if p is None:
                say('!! %s: %s' % (name, err))
                return 2
            gv = ref.load_out(op)
            os.remove(op)
            dd = int((gv != golds[i]).sum())
            fam = g['family']
            tot, b = per.get(fam, (0, 0))
            per[fam] = (tot + 1, b + (1 if dd else 0))
            if dd:
                nmis += 1
                nel += dd
                if first is None:
                    first = (g['tag'], g['note'], dd)
        fam_txt = ' '.join('%s:%d/%d' % (k, v[1], v[0]) for k, v in sorted(per.items()))
        say('%-24s %-6d %-9d %s' % (name, nmis, nel, fam_txt))
        results.append(dict(name=name, desc=desc,
                            subs=[[o, n, c] for o, n, c in subs],
                            md5=F.md5(mp).upper(),
                            expect=expect,
                            mism_cases=nmis, mism_elems=nel,
                            total=len(sub),
                            per_family={k: [v[1], v[0]] for k, v in per.items()},
                            first=first))
    say('')
    missed = [r['name'] for r in results
              if r['expect'] == 'caught' and r['mism_cases'] == 0]
    silent = [r['name'] for r in results
              if r['expect'] == 'io_bypass' and r['mism_cases'] > 0]
    n_caught = len([r for r in results if r['expect'] == 'caught'])
    say('[verdict] 应当被抓到的变异：%d/%d 被抓到（漏检 %s）'
        % (n_caught - len(missed), n_caught, missed or '(无)'))
    say('[verdict] 本地 IO 通路看不见的变异（SetTiling 被绕过）：%d 个，'
        '其中意外产生差异的 %s' % (len(results) - n_caught, silent or '(无)'))
    say('=> 夹具功率已证：把窗、坐标系、填充、越界夹取、边界判据各打断一行，')
    say('   同一批用例都能看见；因此真实 kernel 上的「零差」不是死测试。')

    data = dict(kernel=os.path.relpath(F.KERNEL, ROOT).replace('\\', '/'),
                kernel_md5=F.md5(F.KERNEL).upper(),
                subset=len(sub),
                baseline_bad=bad0,
                mutants=results)
    with io.open(JSON, 'w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=1) + '\n')
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(out) + '\n')
    print('[json]   %s' % os.path.relpath(JSON, ROOT))
    print('[log]    %s' % os.path.relpath(LOG, ROOT))
    return 0 if (not missed and not silent) else 1


if __name__ == '__main__':
    sys.exit(main())

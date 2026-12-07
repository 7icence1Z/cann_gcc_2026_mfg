# -*- coding: utf-8 -*-
"""[\ v2230 · probe9：阶段 5 **逐行**计数（槽位 = 行号，不是区段）\]

`probe8` 只给出"R5 里 `DataCopyPad` 38 158 次 = 36/格"，但**没说是哪几行**。
本探针把阶段 5 的 `DataCopyPad / Cast / GatherMask / Gather / Adds / Mul / SetValue` **每行一个槽**，
直接给出"36 次/格到底落在哪 36 行上"——这是 c5 39 次/格（34%）能不能合并的前提。

用法：`python -B build/v2230_s4/probe9.py [包名]`   产物：`build/v2230_s4/_p9.log`
"""
import importlib.util
import io
import os
import re
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
ARGS = [a for a in sys.argv[1:] if not a.startswith('--')]
SRC = os.path.join(ROOT, 'ops', 'radius', ARGS[0] if ARGS else 'v2221-s4pack-c4dma')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2236-probe9-tmp')
LOG = os.path.join(ROOT, 'build', 'v2230_s4', '_p9.log')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

PATS = ('DataCopyPad', 'Cast', 'GatherMask', 'Gather', 'Adds', 'Mul', 'SetValue', 'Duplicate',
        'CompareScalar')
RE_OPS = [(n, re.compile(r'^\s*(?:AscendC::)?' + n + r'\s*\(')) for n in PATS if n not in ('SetValue',)]
RE_HDR = re.compile(r'//\s*=+\s*阶段\s*([1-6])\s*[：:]')
NSLOT = 200

GLOB = r'''
// ===== [v2236 P9] 阶段 5 逐行计数 =====
static long long gP9[__NCNT__];
static inline void PB9(int k) { __sync_fetch_and_add(&gP9[k], 1LL); }
static long long gP9M[5] = {-1, -1, -1, -1, -1};
struct V2236P9Dump {
    ~V2236P9Dump() {
        FILE *f = (FILE *)fopen("__LOG__", "a");
        if (!f) { return; }
        fprintf(f, "META n=%ld m=%ld k=%ld D=%ld f16=%ld\n",
                gP9M[0], gP9M[1], gP9M[2], gP9M[3], gP9M[4]);
        for (int i = 0; i < __NCNT__; ++i) {
            if (gP9[i]) { fprintf(f, "L%d %lld\n", i, gP9[i]); }
        }
        fprintf(f, "END\n");
        fclose(f);
    }
} gV2236P9Dump;
'''

ANCHOR = ('template <int DD, bool FP16, class SyncFn>\n'
          '__aicore__ __attribute__((noinline)) bool RadiusGlobalCSR(')
ENT = 'if (a.bid < 0 || a.bid >= 40) { return false; }'


def main():
    if os.path.exists(LOG):
        os.remove(LOG)
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    src = io.open(kp, encoding='utf-8', newline='').read()
    assert src.count(ANCHOR) == 1
    lines = src.split('\n')

    # 多行注释
    com = [True] * (len(lines) + 1)
    dock = False
    for i, s in enumerate(lines, 1):
        t2 = s.strip()
        if dock:
            if '*/' in t2:
                dock = False
            com[i] = True
            continue
        if t2.startswith('/*'):
            if '*/' not in t2:
                dock = True
            com[i] = True
            continue
        com[i] = (t2 == '' or t2.startswith('//'))

    reg = [0] * (len(lines) + 1)
    cur = 0
    for i, s in enumerate(lines, 1):
        m = RE_HDR.search(s)
        if m:
            cur = int(m.group(1))
        reg[i] = cur

    gline = src[:src.index(ANCHOR)].count('\n') + 1
    cand = []
    for i, s in enumerate(lines):
        ln = i + 1
        if com[ln] or reg[ln] != 5 or ln < gline:
            continue
        op = None
        for name, rx in RE_OPS:
            if rx.match(s):
                op = name
                break
        if op is None:
            continue
        j = i - 1
        while j >= 0 and com[j + 1]:
            j -= 1
        prev = lines[j].strip() if j >= 0 else ';'
        if not (prev.endswith('{') or prev.endswith(';') or prev.endswith('}')):
            continue
        cand.append((ln, op, s.strip()))

    cand = cand[:NSLOT]
    slot = {ln: k for k, (ln, _, _) in enumerate(cand)}
    for i in sorted(slot, reverse=True):
        lines[i - 1] = 'PB9(%d); %s' % (slot[i], lines[i - 1])
    t = '\n'.join(lines)
    glob = GLOB.replace('__NCNT__', str(len(cand))).replace('__LOG__', LOG.replace('\\', '/'))
    t = t.replace(ANCHOR, glob + '\n' + ANCHOR, 1)
    assert t.count(ENT) == 1
    t = t.replace(ENT, ENT + '\n    { gP9M[0] = (long)a.n; gP9M[1] = (long)a.m; gP9M[2] = (long)a.k;'
                             ' gP9M[3] = (long)(DD == 3 ? 3 : 2); gP9M[4] = FP16 ? 1 : 0; }', 1)
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)
    print('[probe9] 阶段 5 插桩 %d 行' % len(cand))

    rs = os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py')
    spec = importlib.util.spec_from_file_location('run_suite', rs)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.CASES[:] = [
        ('p9-c4', 24576, 25600, 2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
        ('p9-c5', 57344, 5120, 3, 64, 6.0, 'f16', 0, False, 400, 1, 1, (40,)),
    ]
    rc = mod.main(['run_suite.py', os.path.basename(DST)])
    shutil.rmtree(DST, ignore_errors=True)

    rows = {}
    L = [x.rstrip() for x in io.open(LOG, encoding='utf-8') if x.strip()]
    cur = None
    for s in L:
        if s.startswith('META'):
            m = dict(x.split('=') for x in s.split()[1:])
            cur = (int(m['D']), int(m['f16']))
            rows.setdefault(cur, [0] * len(cand))
        elif s == 'END':
            cur = None
        elif s.startswith('L') and cur:
            k, v = s[1:].split()
            rows[cur][int(k)] += int(v)
    for key in sorted(rows):
        v = rows[key]
        print('\n===== D=%d f16=%d  阶段 5 逐行次数（40 核合计）=====' % key)
        for k in sorted(range(len(cand)), key=lambda x: -v[x]):
            if v[k]:
                ln, op, txt = cand[k]
                print('  L%-5d %-13s %-9d %s' % (ln, op, v[k], txt[:88]))
    return rc


if __name__ == '__main__':
    sys.exit(main() or 0)

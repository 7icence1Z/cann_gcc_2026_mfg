# -*- coding: utf-8 -*-
"""[\ v2230 · probe8：整份 kernel 的 op 级执行次数普查（7 区段 × 16 类 op）\]

目的：把 c4 的 55%（≈415k cycle/核）残差钉到具体行/具体原语上，回答"6× 差距花在哪"。

做法：**行首前缀插桩** `PBC(slot);`（不包裹任何调用 ⇒ 不破坏 `run_suite` 的锚点；
`probe6` 的失败教训就是"包裹调用原语"）。只插"上一非空行以 `{` / `;` / `}` 结尾"的语句行，
避免 `if (x)\n    Adds(...)` 这类无花括号体被改成语义不等价。

两个实测过的坑（本脚本已绕开）：
1. 探针本体**插到文件头会被 `run_suite` 的 TU 前处理吃掉**（TU 里只剩使用处、没有声明）⇒
   必须插在 `RadiusGlobalCSR` 之前的中段。代价是**该点之前不计入**（`RadiusGridScan` 等阶段 0 辅助路）——
   对 c4/c5 无损：它们 `CELLS=40 / GRID=0`，那条路一次都不进（AGENTS §0.4）。
2. 区段识别必须用 `// =+ 阶段 N：` 的正则，`// ===== [v2060] 阶段 2/4 的...` 这类注释会误伤。

用法：`python -B build/v2230_s4/probe8.py [包名]`   产物：`build/v2230_s4/_p8.log`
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
DST = os.path.join(ROOT, 'ops', 'radius', 'v2235-probe8-tmp')
LOG = os.path.join(ROOT, 'build', 'v2230_s4', '_p8.log')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

OPS = ['Adds', 'Mul', 'Add', 'Sub', 'CompareScalar', 'GatherMask', 'Gather', 'Cast',
       'Duplicate', 'GetValue', 'SetValue', 'DataCopyPad', 'DataCopy', 'Sort32', 'MrgSort', 'Other']
NREG = 7
NCNT = NREG * len(OPS)
RE_HDR = re.compile(r'//\s*=+\s*阶段\s*([1-6])\s*[：:]')
RE_OTHER = r'\b(Select|Mins|Maxs|Abs|Exp|Sqrt|Reciprocal|Div|Lerp|Not|And|Or)\s*\('
RE_OPS = [(n, re.compile(r'^\s*' + n + r'\s*\(')) for n in
          ('Adds', 'Mul', 'Add', 'Sub', 'CompareScalar', 'GatherMask', 'Gather', 'Cast',
           'Duplicate', 'DataCopyPad', 'DataCopy', 'Sort32', 'MrgSort')]
RE_GV = re.compile(r'^\s*(?:const\s+|auto\s+)?[\w:<>]+\s+\w+\s*=.*\.(GetValue|SetValue)\s*\(')

GLOB = r'''
// ===== [v2235 P8] op 级次数计数（临时探针包，正式包零字节） =====
static long long gP8[__NCNT__];
static inline void PBC(int k) { __sync_fetch_and_add(&gP8[k], 1LL); }
static long long gP8M[6] = {-1, -1, -1, -1, -1, -1};
struct V2235P8Dump {
    ~V2235P8Dump() {
        FILE *f = (FILE *)fopen("__LOG__", "a");
        if (!f) { return; }
        fprintf(f, "META n=%ld m=%ld k=%ld D=%ld f16=%ld\n",
                gP8M[0], gP8M[1], gP8M[2], gP8M[3], gP8M[4]);
        fprintf(f, "P8");
        for (int i = 0; i < __NCNT__; ++i) { fprintf(f, " %lld", gP8[i]); }
        fprintf(f, "\n");
        fclose(f);
    }
} gV2235P8Dump;
'''

ANCHOR = ('template <int DD, bool FP16, class SyncFn>\n'
          '__aicore__ __attribute__((noinline)) bool RadiusGlobalCSR(')
ENT = 'if (a.bid < 0 || a.bid >= 40) { return false; }'


def mark_comments(lines):
    """True = 该行是注释/空行（不可插桩，也不可当"上一行"）"""
    out = [True] * (len(lines) + 1)
    dock = False
    for i, s in enumerate(lines, 1):
        t2 = s.strip()
        if dock:
            if '*/' in t2:
                dock = False
            out[i] = True
            continue
        if t2.startswith('/*'):
            if '*/' not in t2:
                dock = True
            out[i] = True
            continue
        out[i] = (t2 == '' or t2.startswith('//'))
    return out


def main():
    if os.path.exists(LOG):
        os.remove(LOG)
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    t0 = io.open(kp, encoding='utf-8', newline='').read()

    assert t0.count(ANCHOR) == 1, 'GLOB 锚点 %d' % t0.count(ANCHOR)
    gline = t0[:t0.index(ANCHOR)].count('\n') + 1          # 探针可插的最早行

    lines = t0.split('\n')
    com = mark_comments(lines)

    # 区段
    reg = [0] * (len(lines) + 1)
    cur = 0
    for i, s in enumerate(lines, 1):
        m = RE_HDR.search(s)
        if m:
            cur = int(m.group(1))
        reg[i] = cur

    hits, skipped = {}, []
    for i, s in enumerate(lines):
        ln = i + 1
        if com[ln] or ln < gline:
            continue
        op = None
        for name, rx in RE_OPS:
            if rx.match(s):
                op = name
                break
        if op is None:
            if RE_GV.match(s):
                op = 'GetValue' if '.GetValue' in s else 'SetValue'
            elif re.search(RE_OTHER, s) and s.lstrip()[:1].isalpha():
                op = 'Other'
        if op is None:
            continue
        j = i - 1
        while j >= 0 and com[j + 1]:
            j -= 1
        prev = lines[j].strip() if j >= 0 else ';'
        if not (prev.endswith('{') or prev.endswith(';') or prev.endswith('}')):
            skipped.append((ln, op, prev[:56]))
            continue
        hits[ln] = (reg[ln], op)

    idx = {o: k for k, o in enumerate(OPS)}
    for ln in sorted(hits, reverse=True):
        r, op = hits[ln]
        lines[ln - 1] = 'PBC(%d); %s' % (r * len(OPS) + idx[op], lines[ln - 1])
    t = '\n'.join(lines)

    glob = GLOB.replace('__NCNT__', str(NCNT)).replace('__LOG__', LOG.replace('\\', '/'))
    t = t.replace(ANCHOR, glob + '\n' + ANCHOR, 1)
    assert t.count(ENT) == 1
    t = t.replace(ENT, ENT + '\n    { gP8M[0] = (long)a.n; gP8M[1] = (long)a.m;'
                             ' gP8M[2] = (long)a.k; gP8M[3] = (long)(DD == 3 ? 3 : 2);'
                             ' gP8M[4] = FP16 ? 1 : 0; }', 1)
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)

    print('[probe8] 插桩 %d 行（>= L%d），跳过 %d 行（无花括号体）' % (len(hits), gline, len(skipped)))
    for ln, op, prev in skipped[:12]:
        print('   skip L%-5d %-13s prev=%r' % (ln, op, prev))

    rs = os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py')
    spec = importlib.util.spec_from_file_location('run_suite', rs)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.CASES[:] = [
        ('p8-c4-n24k-m25600', 24576, 25600, 2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
        ('p8-c5-n57k-m5120-f16', 57344, 5120, 3, 64, 6.0, 'f16', 0, False, 400, 1, 1, (40,)),
    ]
    rc = mod.main(['run_suite.py', os.path.basename(DST)])
    shutil.rmtree(DST, ignore_errors=True)

    if os.path.exists(LOG):
        L = [x.strip() for x in io.open(LOG, encoding='utf-8') if x.strip()]
        rows, i = [], 0
        while i < len(L):
            if L[i].startswith('META') and i + 1 < len(L) and L[i + 1].startswith('P8 '):
                rows.append((dict(x.split('=') for x in L[i].split()[1:]),
                             [int(x) for x in L[i + 1].split()[1:]]))
                i += 2
            else:
                i += 1
        tot = {}
        for m, v in rows:
            a = tot.setdefault((int(m['D']), int(m['f16'])), [0] * NCNT)
            for k in range(NCNT):
                a[k] += v[k]
        for key in sorted(tot):
            a = tot[key]
            print('\n===== D=%d f16=%d —— 40 核合计 op 执行次数 =====' % key)
            hdr = '%-22s' % 'op' + ''.join('%-10s' % ('R%d' % r) for r in range(NREG))
            print(hdr)
            for k, op in enumerate(OPS):
                row = [a[r * len(OPS) + k] for r in range(NREG)]
                if sum(row):
                    print('%-22s' % op + ''.join('%-10d' % x for x in row))
    return rc


if __name__ == '__main__':
    sys.exit(main() or 0)

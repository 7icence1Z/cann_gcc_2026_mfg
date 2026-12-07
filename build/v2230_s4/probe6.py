# -*- coding: utf-8 -*-
"""v2230 · 全核原语普查（7 区 × 14 类，原子计数，无基线无丢包）

`anatomy.py` 的分行读数已被证伪（跨线程基线污染 4.2~9.8×，见 REPORT.md）。
本脚本给出**逐区段、逐原语类的真实执行次数**：把每处原语调用包成
`{ <调用>; PXC(id); }`（加花括号 ⇒ 不会造成悬垂 else，也不会改变语义），
每区段每类一个原子计数器。

用法 `python -B build/v2230_s4/probe6.py [包名]` → 日志 `build/v2230_s4/_s6.log`
"""
import importlib.util
import io
import os
import re
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', (sys.argv[1] if len(sys.argv) > 1 else 'v2227-c4c5-newarch'))
DST = os.path.join(ROOT, 'ops', 'radius', 'v2232-probe-tmp')
LOG = os.path.join(ROOT, 'build', 'v2230_s4', '_s6.log')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

RH = '// ================= 阶段 %d'
REG = [RH % i for i in (1, 2, 3, 4, 5, 6)]
# 只数同步原语：它们不是 run_suite.py 的插桩锚点，可以安全包 {}；
# 其余原语（DataCopyPad/Cast/GatherMask/RadiusSortPool 等）是门禁自己的锚点，包了会把门禁打断。
PN = ['PIPE_ALL', 'PIPE_V', 'SetFlag', 'WaitFlag']
NP = len(PN)
CALL = {4: 'DataCopyPad(', 5: 'Sort32(', 6: 'MrgSort', 7: 'GatherMask(', 8: 'Gather(',
        9: 'CompareScalar(', 10: 'Duplicate(', 11: 'WholeReduceMax(', 12: 'Select(', 13: 'RadiusSortPool'}
STMT = {0: 'PipeBarrier<PIPE_ALL>();', 1: 'PipeBarrier<PIPE_V>();'}
FLAG = {2: r'SetFlag<[^<>]*>\(0\);', 3: r'WaitFlag<[^<>]*>\(0\);'}

GLOB_T = r'''
// ===== [v2230 CENSUS] 逐区逐原语原子计数（临时探针包，正式包零字节） =====
#include <cstdio>
static long long gPX[__NC__];
static inline void PXC(int k) { __sync_fetch_and_add(&gPX[k], 1LL); }
static long long gPXMeta[5] = {-1, -1, -1, -1, -1};
struct V2232Dump {
    ~V2232Dump() {
        void *fp = (void *)fopen("__LOG__", "a");
        if (!fp) { return; }
        FILE *f = (FILE *)fp;
        fprintf(f, "META n=%ld m=%ld k=%ld D=%ld f16=%ld\n",
                gPXMeta[0], gPXMeta[1], gPXMeta[2], gPXMeta[3], gPXMeta[4]);
        for (int r = 0; r < __NR__; ++r) {
            fprintf(f, "RX%d", r);
            for (int p = 0; p < __NP__; ++p) { fprintf(f, " %lld", gPX[r * __NP__ + p]); }
            fprintf(f, "\n");
        }
        fclose(f);
    }
} gV2232Dump;
'''

MISS = []


def callend(t, k, needle):
    """从 needle 起点找到该调用的右括号下标；找不到返回 -1。"""
    j = k + len(needle) - 1
    if t[j] != '(':
        # needle 不含 '('（MrgSort / RadiusSortPool）⇒ 跳过模板实参后找第一个 '('
        e = k + len(needle)
        depth = 0
        while e < len(t):
            c = t[e]
            if c == '<':
                depth += 1
            elif c == '>':
                depth -= 1
            elif c == '(' and depth <= 0:
                break
            elif c in ';{}':
                return -1
            e += 1
        if e >= len(t):
            return -1
        j = e
    depth, e = 0, j
    while e < len(t):
        if t[e] == '(':
            depth += 1
        elif t[e] == ')':
            depth -= 1
            if depth == 0:
                return e
        e += 1
    return -1


def census(t, needle, cid):
    pos, skip = [], 0
    i = 0
    while True:
        k = t.find(needle, i)
        if k < 0:
            break
        i = k + 1
        e = callend(t, k, needle)
        if e >= 0 and e + 1 < len(t) and t[e + 1] == ';':
            pos.append((k, e))
        else:
            skip += 1
    for k, e in reversed(pos):
        t = t[:k] + '{' + t[k:e + 1] + ' PXC(%d); }' % cid + t[e + 1:]
    return t, len(pos), skip


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    t = io.open(kp, encoding='utf-8', newline='').read()

    cuts = [0]
    for pat in REG:
        k = t.find(pat)
        if k < 0:
            MISS.append('阶段标题未命中: %r' % pat)
        cuts.append(k)
    cuts.append(len(t))
    nr = len(cuts) - 1
    stat = {}
    for r in reversed(range(nr)):
        s, e = cuts[r], cuts[r + 1]
        sl = t[s:e]
        for p in range(NP):
            cid = r * NP + p
            if p in STMT:
                n = sl.count(STMT[p])
                if n:
                    sl = sl.replace(STMT[p], '{' + STMT[p] + ' PXC(%d); }' % cid)
                stat[(r, p)] = (n, 0)
            elif p in FLAG:
                mm = re.findall(FLAG[p], sl)
                sl = re.sub(FLAG[p], lambda m: '{' + m.group(0) + ' PXC(%d); }' % cid, sl)
                stat[(r, p)] = (len(mm), 0)
            else:
                stat[(r, p)] = (0, 0)
        t = t[:s] + sl + t[e:]

    print('[census] 静态命中次数（区段 × 原语类）：')
    print('%-8s' % '区段' + ''.join('%12s' % p for p in PN))
    for r in range(nr):
        print('%-8s' % ('helper' if r == 0 else '阶段%d' % r)
              + ''.join('%12d' % stat.get((r, p), (0, 0))[0] for p in range(NP)))
    sk = sum(v[1] for v in stat.values())
    if sk:
        MISS.append('非"调用;语句"位被跳过 %d 处（多为表达式内调用，不计数）' % sk)

    ent = 'if (a.bid < 0 || a.bid >= 40) { return false; }'
    if t.count(ent) == 1:
        t = t.replace(ent, ent + '\n    { gPXMeta[0] = (long)a.n; gPXMeta[1] = (long)a.m;'
                      ' gPXMeta[2] = (long)a.k; gPXMeta[3] = (long)(DD == 3 ? 3 : 2);'
                      ' gPXMeta[4] = FP16 ? 1 : 0; }', 1)
    else:
        MISS.append('入口锚点 %d 次' % t.count(ent))
    t = GLOB_T.replace('__NC__', str(nr * NP)).replace('__NR__', str(nr)).replace('__NP__', str(NP)) \
        .replace('__LOG__', LOG.replace('\\', '/')) + t
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)
    for m in MISS:
        print('[census] ' + m)
    if os.path.exists(LOG):
        os.remove(LOG)

    rs = os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py')
    spec = importlib.util.spec_from_file_location('run_suite', rs)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.CASES[:] = [
        ('s6-c4-n16k-m25600', 16385, 25600, 2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
        ('s6-c5-n57k-m5120',  57344,  5120, 3, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ]
    rc = mod.main(['run_suite.py', os.path.basename(DST)])
    shutil.rmtree(DST, ignore_errors=True)
    print('[census] 临时包已删')
    return rc


if __name__ == '__main__':
    sys.exit(main() or 0)

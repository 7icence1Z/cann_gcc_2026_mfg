# -*- coding: utf-8 -*-
"""probe10：测阶段 5 **每查询命中数 `nh`** 的分布（v2247 后排序的唯一判据）。

后排序（跳过 `RadiusSortPoolG` 前排序，只排压出来的 `nh` 个命中）是否划算，
完全取决于 `nh` 的分布：`nh<=32` ⇒ 1 次 Sort32 + 0 次 MrgSort；`nh<=64` ⇒ 2+1；
`nh>64` ⇒ 3 次以上 + MrgSort。本探针直接把直方图打出来。

用法：`python -B build/v2230_s4/probe10.py [包名]`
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
DST = os.path.join(ROOT, 'ops', 'radius', 'v2237-probe10-tmp')
LOG = os.path.join(ROOT, 'build', 'v2230_s4', '_p10.log')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# 直方图桶：0, 1-8, 9-16, 17-32, 33-64, 65-128, 129-256, 257+
EDGES = [1, 9, 17, 33, 65, 129, 257, 1 << 30]
ANCHOR = ('template <int DD, bool FP16, class SyncFn>\n'
          '__aicore__ __attribute__((noinline)) bool RadiusGlobalCSR(')
ENT = 'if (a.bid < 0 || a.bid >= 40) { return false; }'
# 命中数读取点（快路）
HIT = 'const int32_t nhx = (int32_t)nhv[tq];'

GLOB = r'''
// ===== [v2237 P10] 每查询命中数直方图 =====
static long long gP10H[8];
static long long gP10N[4] = {0, 0, 0, 0};   // [0]=queries [1]=D [2]=f16 [3]=poolG 次数
static inline void P10NH(long long v) {
    if (v <= 0) { __sync_fetch_and_add(&gP10H[0], 1LL); return; }
    if (v < 9) { __sync_fetch_and_add(&gP10H[1], 1LL); return; }
    if (v < 17) { __sync_fetch_and_add(&gP10H[2], 1LL); return; }
    if (v < 33) { __sync_fetch_and_add(&gP10H[3], 1LL); return; }
    if (v < 65) { __sync_fetch_and_add(&gP10H[4], 1LL); return; }
    if (v < 129) { __sync_fetch_and_add(&gP10H[5], 1LL); return; }
    if (v < 257) { __sync_fetch_and_add(&gP10H[6], 1LL); return; }
    __sync_fetch_and_add(&gP10H[7], 1LL);
}
struct V2237P10Dump {
    ~V2237P10Dump() {
        FILE *f = (FILE *)fopen("__LOG__", "a");
        if (!f) { return; }
        fprintf(f, "META D=%lld f16=%lld\n", gP10N[1], gP10N[2]);
        for (int i = 0; i < 8; ++i) { fprintf(f, "H%d %lld\n", i, gP10H[i]); }
        fprintf(f, "END\n");
        fclose(f);
    }
} gV2237P10Dump;
'''


def main():
    if os.path.exists(LOG):
        os.remove(LOG)
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    src = io.open(kp, encoding='utf-8', newline='').read()
    assert src.count(ANCHOR) == 1 and src.count(HIT) == 1, (src.count(ANCHOR), src.count(HIT))
    src = src.replace(ANCHOR, GLOB.replace('__LOG__', LOG.replace('\\', '/')) + '\n' + ANCHOR, 1)
    src = src.replace(ENT, ENT + '\n    { gP10N[1] = (long long)(DD == 3 ? 3 : 2);'
                             ' gP10N[2] = FP16 ? 1 : 0; }', 1)
    src = src.replace(HIT, 'const int32_t nhx = (int32_t)nhv[tq]; P10NH((long long)nhx);', 1)
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(src)
    print('[probe10] 命中数直方图已插桩')

    rs = os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py')
    spec = importlib.util.spec_from_file_location('run_suite', rs)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.CASES[:] = [
        ('p10-c4', 24576, 25600, 2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
        ('p10-c5', 57344, 5120, 3, 64, 6.0, 'f16', 0, False, 400, 1, 1, (40,)),
    ]
    rc = mod.main(['run_suite.py', os.path.basename(DST)])
    shutil.rmtree(DST, ignore_errors=True)

    rows = {}
    cur = None
    for s in [x.rstrip() for x in io.open(LOG, encoding='utf-8') if x.strip()]:
        if s.startswith('META'):
            m = dict(x.split('=') for x in s.split()[1:])
            cur = (int(m['D']), int(m['f16']))
            rows[cur] = [0] * 8
        elif s == 'END':
            cur = None
        elif s.startswith('H') and cur:
            k, v = s[1:].split()
            rows[cur][int(k)] += int(v)
    for key in sorted(rows):
        h = rows[key]
        tot = sum(h) or 1
        print('\n===== D=%d f16=%d  每查询命中数 nh 直方图（40 核合计 %d 条查询）=====' % (key[0], key[1], tot))
        lab = ['nh=0', '1-8', '9-16', '17-32', '33-64', '65-128', '129-256', '257+']
        csum = 0
        for i, nm in enumerate(lab):
            csum += h[i]
            print('  %-8s %8d  %5.1f%%   累计 %5.1f%%' % (nm, h[i], 100.0 * h[i] / tot, 100.0 * csum / tot))
    return rc


if __name__ == '__main__':
    sys.exit(main() or 0)

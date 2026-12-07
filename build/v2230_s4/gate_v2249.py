# -*- coding: utf-8 -*-
"""v2249 门禁之二：**密度扫**（判题稀疏→超稠密）+ 路径触发计数。

- 逐字节对拍由 `run_suite` 的 golden 完成；本脚本只负责挑密度 + 记 nh 分布 / 后排序触发次数。
- 规则⑳：另出 `bn=40` 的 `spOK`（每核 ok=1 的格数）与 `Σnq` 校验（run_suite 已校验 nq）。
"""
import importlib.util
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2249-c5-postsort-ins')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2250-gate-tmp')
LOG = os.path.join(ROOT, 'build', 'v2230_s4', '_v2249_gate.log')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

ANCHOR = ('template <int DD, bool FP16, class SyncFn>\n'
          '__aicore__ __attribute__((noinline)) bool RadiusGlobalCSR(')
GATE = 'const bool postS = spOK && (!useHalo) && (qn <= 8);'
HN = 'const int32_t hn = (int32_t)nhv[tq];'

GLOB = r'''
// ===== [v2250 GATE] nh 直方图 + 后排序触发计数 =====
static long long gG11H[8];
static long long gG11N[4];   // [0]=查询 [1]=D [2]=f16 [3]=postS 生效格
static inline void G11NH(long long v) {
    if (v <= 0) { __sync_fetch_and_add(&gG11H[0], 1LL); return; }
    if (v < 9) { __sync_fetch_and_add(&gG11H[1], 1LL); return; }
    if (v < 17) { __sync_fetch_and_add(&gG11H[2], 1LL); return; }
    if (v < 33) { __sync_fetch_and_add(&gG11H[3], 1LL); return; }
    if (v < 65) { __sync_fetch_and_add(&gG11H[4], 1LL); return; }
    if (v < 129) { __sync_fetch_and_add(&gG11H[5], 1LL); return; }
    if (v < 257) { __sync_fetch_and_add(&gG11H[6], 1LL); return; }
    __sync_fetch_and_add(&gG11H[7], 1LL);
}
struct V2250Dump {
    ~V2250Dump() {
        FILE *f = (FILE *)fopen("__LOG__", "a");
        if (!f) { return; }
        fprintf(f, "META D=%lld f16=%lld postS=%lld\n", gG11N[1], gG11N[2], gG11N[3]);
        for (int i = 0; i < 8; ++i) { fprintf(f, "H%d %lld\n", i, gG11H[i]); }
        fprintf(f, "END\n");
        fclose(f);
    }
} gV2250Dump;
'''

CASES = [
    ('g-d3-f16-r6', 57344, 5120, 3, 64, 6.0, 'f16', 0, False, 400, 1, 1, (40,)),
    ('g-d3-f16-r12', 57344, 5120, 3, 64, 12.0, 'f16', 0, False, 400, 1, 1, (40,)),
    ('g-d3-f16-r20', 57344, 5120, 3, 64, 20.0, 'f16', 0, False, 400, 1, 1, (40,)),
    ('g-d3-f16-r30', 57344, 5120, 3, 64, 30.0, 'f16', 0, False, 400, 1, 1, (40,)),
    ('g-d2-f32-r6', 24576, 25600, 2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('g-d2-f32-r20', 24576, 25600, 2, 64, 20.0, 'f32', 0, False, 400, 1, 1, (40,)),
    # ---- ignSame=true 专项（二分快速路在 `postS` 下失效的回归守卫）----
    ('g-d3-f16-ign', 4096, 1280, 3, 64, 6.0, 'f16', 1, False, 400, 1, 1, (40,)),
    ('g-d3-f16-ign-big', 57344, 5120, 3, 64, 6.0, 'f16', 1, False, 400, 1, 1, (40,)),
    ('g-d3-f16-ign-r12', 57344, 5120, 3, 64, 12.0, 'f16', 1, False, 400, 1, 1, (40,)),
]
IGN_CASES = [c for c in CASES if c[7] == 1]
FIX = 'if ((!postS) && (a.r2 < 1.0e29f)) {'
BUG = 'if (a.r2 < 1.0e29f) {'


def bugrepro():
    """把 `!postS` 门**拆掉**跑 ignSame 用例：必须 FAIL，否则说明这条用例没有判别力。"""
    tmp = os.path.join(ROOT, 'ops', 'radius', 'v2251-bugrepro-tmp')
    if os.path.isdir(tmp):
        shutil.rmtree(tmp)
    shutil.copytree(SRC, tmp)
    kp = os.path.join(tmp, 'op_kernel', 'radius.cpp')
    t = io.open(kp, encoding='utf-8', newline='').read()
    assert t.count(FIX) == 1, 'fix anchor missing'
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(t.replace(FIX, BUG, 1))
    rs = os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py')
    spec = importlib.util.spec_from_file_location('run_suite_bug', rs)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.CASES[:] = IGN_CASES
    print('\n>>> [BUGREPRO] 拆掉 `!postS` 门后跑 %d 条 ignSame 用例（期望 FAIL）' % len(IGN_CASES))
    rc = mod.main(['run_suite.py', os.path.basename(tmp)])
    shutil.rmtree(tmp, ignore_errors=True)
    print('>>> [BUGREPRO] 判定：%s' % ('❌ FAIL = 用例有判别力，修复必要 ✓'
                                     if rc else '⚠️ 仍 PASS = 该用例没打到这条路径'))
    return rc



def main():
    if os.path.exists(LOG):
        os.remove(LOG)
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    t = io.open(kp, encoding='utf-8', newline='').read()
    for a in (ANCHOR, GATE, HN):
        assert t.count(a) == 1, (a[:40], t.count(a))
    t = t.replace(ANCHOR, GLOB.replace('__LOG__', LOG.replace('\\', '/')) + '\n' + ANCHOR, 1)
    t = t.replace(GATE, GATE + ' if (postS) { __sync_fetch_and_add(&gG11N[3], 1LL); }', 1)
    t = t.replace(HN, HN + ' G11NH((long long)hn);', 1)
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)

    rs = os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py')
    spec = importlib.util.spec_from_file_location('run_suite', rs)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.CASES[:] = CASES
    rc = mod.main(['run_suite.py', os.path.basename(DST)])
    shutil.rmtree(DST, ignore_errors=True)

    rows, cur = {}, None
    for s in [x.rstrip() for x in io.open(LOG, encoding='utf-8') if x.strip()]:
        if s.startswith('META'):
            m = dict(x.split('=') for x in s.split()[1:])
            cur = (int(m['D']), int(m['f16']))
            rows[cur] = [0] * 8
            print('  [META] D=%s f16=%s postS 生效格=%s' % (m['D'], m['f16'], m['postS']))
        elif s == 'END':
            cur = None
        elif s.startswith('H') and cur:
            k, v = s[1:].split()
            rows[cur][int(k)] += int(v)
    lab = ['nh=0', '1-8', '9-16', '17-32', '33-64', '65-128', '129-256', '257+']
    for key in sorted(rows):
        h = rows[key]
        tot = sum(h) or 1
        print('\n===== D=%d f16=%d  nh 直方图（%d 查询）=====' % (key[0], key[1], tot))
        for i, nm in enumerate(lab):
            if h[i]:
                print('  %-8s %8d  %5.1f%%' % (nm, h[i], 100.0 * h[i] / tot))
    return rc


if __name__ == '__main__':
    sys.exit(main() or 0)

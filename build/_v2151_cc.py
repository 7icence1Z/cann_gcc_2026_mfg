# -*- coding: utf-8 -*-
"""build/_v2151_cc.py —— v2151 的 TU 生成器（编译 + 插桩补丁）。

与 `build/_v2147_cc.py` 逐块同形，只有三处不同：
  1. 计数器前缀 `g_v2151_*`（避免与 v2147 的 TU 串味）；
  2. 插桩锚点按 v2151 的源码重推（③b 摊销闸 / ⑤ 健康闸已搬进 for 循环体内）；
  3. 新增两个观测量：`w3`（最坏一条查询扫的 lane）与 `att`（建表尝试次数，1 = 一次过，>1 = 折过半）。
只写 `build/v2151_out/**`，不改任何既有文件。
"""
import importlib.util
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


v36 = _load(os.path.join(HERE, 'v2136_verify.py'), 'v2136_verify')
ab = v36.ab

OUTD = os.path.join(HERE, 'v2151_out')
os.makedirs(OUTD, exist_ok=True)

# 驱动需要 `a.bn / a.bid`（生产 host 会设；冻结的 `drv.cpp` **不设** ⇒ 不补这两行，
# 任何以 `a.bn > 0` 为闸门的臂（含父包 `RadiusUbDirect`）在本地**永不执行**）。
DRV_HEAD = (
    '        a.bn = bn;\n'
    '        a.bid = bid;\n'
    '        AscendC::g_v2151_q = 0; AscendC::g_v2151_sc = 0;\n'
    '        AscendC::g_v2151_gy = 0; AscendC::g_v2151_br = 0;\n'
    '        AscendC::g_v2151_st = 0; AscendC::g_v2151_mx = 0; AscendC::g_v2151_n = 0;\n'
    '        AscendC::g_v2151_w3 = 0; AscendC::g_v2151_att = 0;\n'
    '        AscendC::g_n_set = 0; AscendC::g_n_get = 0; AscendC::g_n_vec = 0;\n'
    '        AscendC::g_n_get_gm = 0; AscendC::g_n_gmsk = 0;\n'
)
DRV_TAIL = (
    '        fprintf(stderr, "CORE bid=%lld bn=%lld q0=%lld q1=%lld r0=%lld r1=%lld '
    'arm=%lld sc=%lld gy=%lld mx=%lld nn=%lld br=%lld st=%lld w3=%lld att=%lld '
    'set=%lld get=%lld vec=%lld gm=%lld gmsk=%lld\\n",\n'
    '                (long long)bid, (long long)bn, (long long)a.q0, (long long)a.q1,\n'
    '                (long long)c.M * bid / bn, (long long)c.M * (bid + 1) / bn,\n'
    '                AscendC::g_v2151_q, AscendC::g_v2151_sc, AscendC::g_v2151_gy,\n'
    '                AscendC::g_v2151_mx, AscendC::g_v2151_n, AscendC::g_v2151_br,\n'
    '                AscendC::g_v2151_st, AscendC::g_v2151_w3, AscendC::g_v2151_att,\n'
    '                AscendC::g_n_set, AscendC::g_n_get,\n'
    '                AscendC::g_n_vec, AscendC::g_n_get_gm, AscendC::g_n_gmsk);\n'
)

STAT_DECL = ('\nnamespace AscendC {\n'
             'static long long g_v2151_q = 0;\n'
             'static long long g_v2151_sc = 0;\n'
             'static long long g_v2151_gy = 0;\n'
             'static long long g_v2151_br = 0;\n'
             'static long long g_v2151_st = 0;\n'
             'static long long g_v2151_mx = 0;\n'
             'static long long g_v2151_n = 0;\n'
             'static long long g_v2151_w3 = 0;\n'
             'static long long g_v2151_att = 0;\n'
             '}\n')

BIGCAP = 1300000
MY_BIG_DECL = ('#define V2136_BIGCAP ((int64_t)%d)\n'
               'static int64_t v2136_bigbuf[2 * %d + 2 * 64] __attribute__((aligned(64)));\n'
               % (BIGCAP, BIGCAP))

ST1_OLD = ('            const int64_t qi = qg + qq;\n'
           '            const float yy0 = yi.GetValue((uint32_t)(qq * DD));\n'
           '            const float yy1 = yi.GetValue((uint32_t)(qq * DD + 1));\n'
           '            // ---- 带定位：与 ④ 用**同一张** float 阈值表 ⇒ 判定逐位一致 ----')
ST1_NEW = ('            const int64_t qi = qg + qq; AscendC::g_v2151_q += 1;\n'
           '            const float yy0 = yi.GetValue((uint32_t)(qq * DD));\n'
           '            const float yy1 = yi.GetValue((uint32_t)(qq * DD + 1));\n'
           '            // ---- 带定位：与 ④ 用**同一张** float 阈值表 ⇒ 判定逐位一致 ----')
ST2_OLD = '                scan[s] = nch;'
ST2_NEW = '                scan[s] = nch; AscendC::g_v2151_sc += (long long)nchR;'
# ⑤ 健康闸（v2151：两条判据，折半重算在两条之间）
ST3_OLD = '            if ((int64_t)w3 * 5 > (int64_t)n) { break; }'
ST3_NEW = ('            AscendC::g_v2151_gy = gy;\n'
           '            AscendC::g_v2151_br = (long long)(bandH * 1000.0f / a.r);\n'
           '            AscendC::g_v2151_mx = mx;\n'
           '            AscendC::g_v2151_w3 = w3;\n'
           '            AscendC::g_v2151_att = att + 1;\n'
           '            AscendC::g_v2151_st = 5;\n'
           '            if ((int64_t)w3 * 5 > (int64_t)n) { break; }')

# 阶段跟踪：定位「哪一道闸把它挡掉」（只在本地 TU 里插，绝不进包）
#   st=1 过了入口闸 / st=2 过了 alN / st=3 进了一次建表尝试 / st=4 过了摊销闸 / st=5 建完（进 ⑤）/ st=6 服务
ST_STAGES = [
    ('    const int32_t kk32 = (int32_t)kk;\n'
     '    const int64_t bn_u  = a.bn;\n'
     '    const int64_t bid_u = a.bid;',
     '    AscendC::g_v2151_st = 1; AscendC::g_v2151_n = (long long)n;\n'
     '    const int32_t kk32 = (int32_t)kk;\n'
     '    const int64_t bn_u  = a.bn;\n'
     '    const int64_t bid_u = a.bid;'),
    ('    const uint32_t alN  = (uint32_t)(((n + 511) / 512) * 512);   // 512 的倍数，<= 8192',
     '    AscendC::g_v2151_st = 2;\n'
     '    const uint32_t alN  = (uint32_t)(((n + 511) / 512) * 512);   // 512 的倍数，<= 8192'),
    ('        const float bandH = spanY / (float)gy;',
     '        AscendC::g_v2151_st = 3;\n'
     '        const float bandH = spanY / (float)gy;'),
    ('        //   ===== ④ 稳定分带：逐带「**区间**掩码（下限 GE ∧ 上限 LT）」压实到 ordD =====',
     '        AscendC::g_v2151_st = 4;\n'
     '        //   ===== ④ 稳定分带：逐带「**区间**掩码（下限 GE ∧ 上限 LT）」压实到 ordD ====='),
    ('    return true;\n    }\n}\n#endif  // RADIUS_HAVE_VEC\n\n'
     'template <int DD, bool FP16, bool SMALL_US = false, bool USE_CSR = false>',
     '    AscendC::g_v2151_st = 6;\n    return true;\n    }\n}\n#endif  // RADIUS_HAVE_VEC\n\n'
     'template <int DD, bool FP16, bool SMALL_US = false, bool USE_CSR = false>'),
]


def build_tu(kernel_path, stat=True):
    shim = io.open(ab.SHIM, encoding='utf-8').read()
    assert shim.count(v36.HE_OLD) == 1
    shim = shim.replace(v36.HE_OLD, v36.HE_NEW)
    drv = io.open(ab.DRV, encoding='utf-8').read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    for old, new in v36.DRV_ALIGN:
        assert drv.count(old) == 1, '[drv align] %s' % old[:40]
        drv = drv.replace(old, new)
    drv = MY_BIG_DECL + drv
    assert drv.count(v36.DRV_OLD) == 1
    drv = drv.replace(v36.DRV_OLD, DRV_HEAD + '        RadiusRunRange<DD, FP16>(a);\n' + DRV_TAIL + '    }')
    core = ab.SIM.extract_core(kernel_path)
    if stat:
        for old, new in ((ST1_OLD, ST1_NEW), (ST2_OLD, ST2_NEW), (ST3_OLD, ST3_NEW)):
            assert core.count(old) == 1, '[stat] %d %s' % (core.count(old), old[:50])
            core = core.replace(old, new)
        for old, new in ST_STAGES:
            assert core.count(old) == 1, '[stage] %d %s' % (core.count(old), old[:50].replace('\n', '|'))
            core = core.replace(old, new)
    parts = [ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim, v36.SORT_STUB, STAT_DECL,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core, drv]
    return '\n'.join(parts)


def compile_tu(tu_text, tag):
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write(tu_text)
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        err = (p.stdout or '') + (p.stderr or '')
        lines = err.split('\n')
        keep = [l for l in lines if 'error' in l or 'Error' in l][:40]
        sys.stderr.write('\n'.join(keep) if keep else err[-4000:])
        return None
    return exe


def main():
    kb = os.path.join(ROOT, 'ops/radius/v2151-c6-ub2d-safe/op_kernel/radius.cpp')
    exe = compile_tu(build_tu(kb), 'smoke')
    if exe is None:
        print('COMPILE FAIL')
        return 1
    print('COMPILE OK', os.path.basename(exe), os.path.getsize(exe))
    return 0


if __name__ == '__main__':
    sys.exit(main())

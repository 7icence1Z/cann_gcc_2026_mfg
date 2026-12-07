# -*- coding: utf-8 -*-
# =============================================================================
# [v2145] 逐区域 / 逐算子的 lane 账本（**只做仪器，不改任何既有包**）
#
#   目的：c5（D=3, fp16, n~61440, m~5.1e3, k>=64）现在判题 194.19 us，
#         tbest 67.390 => 2.88x。要决定"改哪里"，先要一张**可执行的** lane 账。
#
#   做法：复用 build/v2117_probe.py 的插桩机器（shim2dt.h + 排序桩 + 40 线程驱动），
#        额外做三件事（全部只发生在**生成的 TU 文本**里，源包一个字节不动）：
#         ① 在 6 个"阶段"注释锚点前插入 `RadiusProbeHook(5x,0)` ⇒ 设置当前 region；
#         ② shim 里每个 lane 算子把 count 记到 g_reg[region] 与 g_opl[op][region]；
#         ③ CompareScalar / GatherMask / Gather / Sort32 / MrgSort 也分区域计数。
#
#   ⚠️ 读数语义：**指令/lane 计数，不是时间**。时间只能由 lane 数 x 有效价换算，
#      本仓有效价 = 0.156 cycle/lane（FACTS §17.1/§23），且需按 §5 第 4 条标 [UNVERIFIED]。
#   ⚠️ 该驱动喂的是 **fp32** 坐标（不是 half），所以它量的是 c5 的**结构**（池长/查询数/
#      区域占比），不是 fp16 档的 Cast 尾账；行数/格子数/池长与 fp16 档相同。
# =============================================================================
import importlib.util
import io
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTD = os.path.join(ROOT, 'build', 'v2145_lane_out')
os.makedirs(OUTD, exist_ok=True)


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
ab = _load(AB, 'ab2dt')
P = _load(os.path.join(ROOT, 'build', 'v2117_probe.py'), 'v2117_probe')

SHIM = P.SHIM
DRV = P.DRV
LANE_OPS = ['Duplicate', 'Adds', 'Muls', 'Maxs', 'Mins', 'Add', 'Sub', 'Mul']

# ---- 去掉 v2117 的旧 PROBE_STUB，只留排序族桩 ---------------------------------
SORT_ONLY = P.SORT_STUB[:P.SORT_STUB.index('static thread_local long long g_pb[16]')]
SORT_ONLY = SORT_ONLY.replace('++g_n_sort32;', '++g_n_sort32; ++g_reg[g_cur][5];')
SORT_ONLY = SORT_ONLY.replace('++g_n_mrgsort;', '++g_n_mrgsort; ++g_reg[g_cur][6];')

# ---- 我的计数器（放在 shim 之前，shim 里也要用得到） ---------------------------
MYGLOB = r'''
static thread_local int g_cur = 0;
// [region][0 lane, 1 vecCalls, 2 cmpLane, 3 gmaskLane, 4 gather, 5 sort32, 6 mrgsort, 7 ubRW]
static thread_local long long g_reg[8][8] = {{0}};
static thread_local long long g_opl[8][8] = {{0}};   // [op][region]
static thread_local long long g_pb[16] = {0};
static thread_local long long g_pb2[8] = {0};
static thread_local long long g_d[8] = {0};
'''

HOOK = r'''
inline void RadiusProbeHook(int id, int v) {
    if (id >= 50 && id < 58) { g_cur = id - 50; return; }
    if (id >= 60 && id < 68) { g_d[id - 60] += v; return; }
    if (id < 0) { return; }
    if (id >= 16) { if (id < 24) { g_pb2[id - 16] += v; } g_reg[g_cur][7]++; return; }
    if (id == 11 || id == 14 || id == 15) { g_pb[id] += v; return; }
    ++g_pb[id];
    if (id == 5) { g_pb[5] += v; }
}
'''

# ---- 阶段锚点（逐字取自 op_kernel/radius.cpp） ---------------------------------
MARKS = [
    (1, '// ================= 阶段 1：本核点集 bbox'),
    (2, '// ================= 阶段 2：点直方图'),
    (3, '// ================= 阶段 3：直方图归约'),
    (4, '// ================= 阶段 4：点重排'),
    (5, 'Duplicate(u.ppx, POISON, al);'),
    (6, 'CompareScalar(u.msk, dB, a.r2, CMPMODE::LE, (uint32_t)w);'),
    (7, '// ================= 阶段 6：读本核行区间的 cnt'),
]
RNAME = {0: 'entry/args', 1: 'S1 bbox', 2: 'S2 hist', 3: 'S3 reduce',
         4: 'S4 reorder', 5: 'S5 fill', 6: 'S5 query', 7: 'S6 rows'}

# 只在诊断档插入的额外探针：(锚点, 插入的语句)
DBG_INS = [
    ('Duplicate(u.ppx, POISON, al);',
     'RadiusProbeHook(60, (int32_t)al); RadiusProbeHook(61, 1);'),
    ('const int32_t w = nb * as;',
     'RadiusProbeHook(62, nb); RadiusProbeHook(63, as);'),
    ('if (qn <= 0) { continue; }',
     'RadiusProbeHook(64, qn);'),
    ('const int32_t al64 = (used + 63) & ~63;',
     'RadiusProbeHook(65, (int32_t)used);'),
]


def patch_shim(shim):
    shim = shim.replace('static long long g_n_vec = 0;',
                        'static long long g_n_vec = 0;\nstatic long long g_n_lane = 0;', 1)
    for oi, op in enumerate(LANE_OPS):
        old = 'inline void %s(LocalTensor<T> dst' % op
        idx = shim.find(old)
        if idx < 0:
            raise SystemExit('lane 锚点缺失: ' + op)
        seg = shim.find('{ ++g_n_vec;', idx)
        if seg < 0:
            raise SystemExit('lane 计数锚点缺失: ' + op)
        add = ('{ ++g_n_vec; g_n_lane += (long long)count;'
               ' g_reg[g_cur][0] += (long long)count; ++g_reg[g_cur][1];'
               ' g_opl[%d][g_cur] += (long long)count;' % oi)
        shim = shim[:seg] + add + shim[seg + len('{ ++g_n_vec;'):]
    shim = shim.replace('++g_n_vec; ++g_n_cmp;',
                        '++g_n_vec; ++g_n_cmp; g_reg[g_cur][0] += (long long)calCount;'
                        ' ++g_reg[g_cur][1]; g_reg[g_cur][2] += (long long)calCount;', 1)
    shim = shim.replace('(void)srcMode; ++g_n_vec; ++g_n_gmsk;',
                        '(void)srcMode; ++g_n_vec; ++g_n_gmsk; g_reg[g_cur][0] += (long long)calCount;'
                        ' ++g_reg[g_cur][1]; g_reg[g_cur][3] += (long long)calCount;', 1)
    shim = shim.replace('++g_n_gath;', '++g_n_gath; ++g_reg[g_cur][4];')
    for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
        shim = shim.replace(pat, 'static thread_local ' + pat[len('static '):])
    return shim


def patch_drv(drv):
    # 线程内清零 + 收表（在 cnt[] 赋值后把 8x8 两张表抄进共享数组）
    old = '            for (int i = 0; i < 24; ++i) cnt[t * 24 + i] = c[i];'
    if old not in drv:
        raise SystemExit('DRV 收表锚点缺失')
    new = old + '''
            for (int r = 0; r < 8; ++r) {
                for (int c2 = 0; c2 < 8; ++c2) { g_regT[(t * 8 + r) * 8 + c2] = g_reg[r][c2]; }
            }
            for (int o2 = 0; o2 < 8; ++o2) {
                for (int r = 0; r < 8; ++r) { g_oplT[(t * 8 + o2) * 8 + r] = g_opl[o2][r]; }
            }
            for (int o2 = 0; o2 < 8; ++o2) { g_dT[t * 8 + o2] = g_d[o2]; }'''
    drv = drv.replace(old, new, 1)
    old2 = '            bool ok = false;'
    drv = drv.replace(old2, '''            for (int r = 0; r < 8; ++r) { for (int c2 = 0; c2 < 8; ++c2) { g_reg[r][c2] = 0; } }
            for (int o2 = 0; o2 < 8; ++o2) { for (int r = 0; r < 8; ++r) { g_opl[o2][r] = 0; } }
''' + old2, 1)
    drv = drv.replace('    std::printf("\\n");\n    return 0;\n}',
                      '''    std::printf("\\nREG");
    for (int r = 0; r < 8; ++r) {
        long long s[8] = {0};
        for (int t = 0; t < 40; ++t) for (int c2 = 0; c2 < 8; ++c2) { s[c2] += g_regT[(t * 8 + r) * 8 + c2]; }
        for (int c2 = 0; c2 < 8; ++c2) { std::printf(" %lld", s[c2]); }
        std::printf(" |");
    }
    std::printf("\\nOPL");
    for (int o2 = 0; o2 < 8; ++o2) {
        for (int r = 0; r < 8; ++r) {
            long long s = 0;
            for (int t = 0; t < 40; ++t) { s += g_oplT[(t * 8 + o2) * 8 + r]; }
            std::printf(" %lld", s);
        }
        std::printf(" |");
    }
    std::printf("\\nDBG");
    for (int o2 = 0; o2 < 8; ++o2) {
        long long s = 0;
        for (int t = 0; t < 40; ++t) { s += g_dT[t * 8 + o2]; }
        std::printf(" d%d=%lld", o2, s);
    }
    std::printf("\\n");
    return 0;
}''', 1)
    drv = drv.replace('static HostBar g_bar(40);',
                      'static long long g_regT[40 * 8 * 8];\n'
                      'static long long g_oplT[8 * 40 * 8];\n'
                      'static long long g_dT[40 * 8];\n'
                      'static HostBar g_bar(40);', 1)
    return drv


def compose(kernel_path, tag):
    shim = patch_shim(io.open(SHIM, encoding='utf-8').read())
    drv = patch_drv(DRV)
    core = ab.SIM.extract_core(kernel_path)
    for rid, anchor in MARKS:
        if anchor not in core:
            raise SystemExit('阶段锚点缺失 r%d: %s' % (rid, anchor[:40]))
        core = core.replace(anchor, 'RadiusProbeHook(5%d, 0);\n' % rid + anchor, 1)
    for anchor, ins in DBG_INS:
        if anchor not in core:
            raise SystemExit('诊断锚点缺失: ' + anchor[:40])
        core = core.replace(anchor, ins + '\n' + anchor, 1)
    parts = [
        '// auto-generated by build/v2145_lane.py  %s' % tag,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        MYGLOB, shim, SORT_ONLY, HOOK,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        '#define RADIUS_PROBE 1',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('compile failed: ' + tag)
    return exe


def profile(kernel_path, tag, cases):
    exe = compose(kernel_path, tag)
    out = []
    for name, n, m, d, k, r, ign, same in cases:
        p = subprocess.run([exe, str(n), str(m), str(d), str(k), '%.4f' % r, str(ign), str(same)],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        if p.returncode != 0:
            print(name, 'RUN FAIL', p.returncode, (p.stderr or '')[-500:])
            continue
        kv = dict(re.findall(r'(\w+)=(-?\d+)', p.stdout))
        reg = None
        for ln in p.stdout.split('\n'):
            if ln.startswith('REG '):
                reg = [[int(x) for x in blk.split()] for blk in ln[4:].split('|')[:8]]
            if ln.startswith('OPL '):
                opl = [[int(x) for x in blk.split()] for blk in ln[4:].split('|')[:8]]
        out.append((name, kv, reg, opl))
    return out


def show(res):
    for name, kv, reg, opl in res:
        q = int(kv['nqsum'])
        tot = sum(r[0] for r in reg) if reg else 0
        print('=' * 104)
        print('%s  nq=%d  nq/core=%.1f  spok=%s nosok=%s qsArm=%s | lane_total=%d  lane/query=%.0f'
              % (name, q, q / 40.0, kv.get('spok_cells'), kv.get('nosok_cells'),
                 kv.get('qsArm'), tot, tot / max(1, q)))
        print('%-10s %12s %8s %8s %8s %8s %8s %8s %8s' % (
            'region', 'lane', 'lane/q', 'vecC', 'cmpL', 'gmaskL', 'gather', 'sort32', 'mrgsort'))
        for r in range(8):
            if not reg:
                break
            v = reg[r]
            if v[0] == 0 and v[1] == 0:
                continue
            print('%-10s %12d %8.0f %8d %8d %8d %8d %8d %8d' % (
                RNAME[r], v[0], v[0] / max(1, q), v[1], v[2], v[3], v[4], v[5], v[6]))
        if opl:
            print('%-10s' % 'op\\region', end='')
            for r in range(8):
                print('%10s' % RNAME[r][:9], end='')
            print()
            for oi, op in enumerate(LANE_OPS):
                if sum(opl[oi]) == 0:
                    continue
                print('%-20s' % op, end='')
                for r in range(8):
                    print('%10d' % opl[oi][r], end='')
                print('  (%.1f%%)' % (100.0 * sum(opl[oi]) / max(1, sum(sum(x) for x in opl))))
        print()


CASES = [
    # name, n, m, d, k, r, ign, same
    ('c5-d3-k64', 61440, 5120, 3, 64, 0.1000, 0, 0),
    ('c5-d3-k32', 61440, 4095, 3, 32, 0.1000, 0, 0),
]


def main():
    kern = os.path.join(ROOT, 'ops', 'radius', 'v2136-c2-thin-unlock', 'op_kernel', 'radius.cpp')
    tag = 'base'
    for a in sys.argv[1:]:
        if a.endswith('.cpp') or a.startswith('ops/'):
            kern = os.path.join(ROOT, a)
        else:
            tag = a
    cases = CASES
    show(profile(kern, tag, cases))
    return 0


if __name__ == '__main__':
    sys.exit(main())

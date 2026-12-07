# -*- coding: utf-8 -*-
# =============================================================================
# [v2148 · 第一步] `RadiusGlobalCSR` 判题拓扑（bn=40）的**逐阶段资源解剖**
#
#   为什么做这一张表：`v2142-c4-break` 把 c4 第 5 阶段 `ignSame` 的 6 条宽向量链
#   （模型账里占 41.6 % 的 lane）换成 `CompareScalar<NE>` + 一条 `And`，判题读数
#   419.368 → 421.325 µs ⇒ **向量算术 lane 不是 c4 的墙**。那么墙在哪？
#   本脚本只做仪器：数**每一类资源**在**每一个阶段**被用了多少次，不做时间结论。
#
#   仪器来源（全部既有、只读）：
#     * shim            = build/v2098_us4/shim2098.h   （本机 CPU 语义桩）
#     * DRV / SORT_STUB = build/v2117_probe.py         （40 线程真 SyncAll 驱动）
#     * 阶段锚点        = build/v2145_lane.py          （逐 region 计数那套）
#   本脚本把它们拼起来并**加宽**到 16 列资源：lane / 向量发射 / cmp lane / gmask lane /
#   Gather / Sort32 / MrgSort / **PipeBarrier** / **MTE2 次数+字节** / **MTE3 次数+字节** /
#   **UB 标量读+写** / **GM 标量读** / **SetFlag+WaitFlag**。
#
#   ⚠️ 读数语义：**指令/字节计数，不是时间**。本机无 NPU。
# =============================================================================
import importlib.util
import io
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTD = os.path.join(ROOT, 'build', 'v2148_anatomy_out')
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

NR = 8      # region 数
NC = 16     # 每 region 的资源列数
CN = ['lane', 'vecC', 'cmpL', 'gmL', 'gath', 's32', 'mrg', 'bar',
      'm2#', 'm2B', 'm3#', 'm3B', 'ubR', 'ubW', 'gmR', 'flag']
CNAME = dict(zip(CN, [
    'lane 数（向量活跃元素）', '向量指令发射次数', 'CompareScalar lane', 'GatherMask lane',
    'Gather 次数', 'Sort32 次数', 'MrgSort 次数', 'PipeBarrier 次数',
    'MTE2（GM->UB）发射次数', 'MTE2 字节', 'MTE3（UB->GM）发射次数', 'MTE3 字节',
    'UB 标量读 GetValue', 'UB 标量写 SetValue', 'GM 标量读', 'SetFlag+WaitFlag 次数']))

# ---- 去掉 v2117 的旧 PROBE_STUB，只留排序族桩 ---------------------------------
SORT_ONLY = P.SORT_STUB[:P.SORT_STUB.index('static thread_local long long g_pb[16]')]
SORT_ONLY = SORT_ONLY.replace('++g_n_sort32;', '++g_n_sort32; ++g_reg[g_cur][5];')
SORT_ONLY = SORT_ONLY.replace('++g_n_mrgsort;', '++g_n_mrgsort; ++g_reg[g_cur][6];')

MYGLOB = r'''
static thread_local int g_cur = 0;
// [region][0 lane,1 vecC,2 cmpL,3 gmL,4 gath,5 s32,6 mrg,7 bar,
//          8 m2#,9 m2B,10 m3#,11 m3B,12 ubR,13 ubW,14 gmR,15 flag]
static thread_local long long g_reg[8][16] = {{0}};
static thread_local long long g_pb[16] = {0};
static thread_local long long g_pb2[8] = {0};
static thread_local long long g_d[16] = {0};
'''

HOOK = r'''
inline void RadiusProbeHook(int id, int v) {
    if (id >= 50 && id < 58) { g_cur = id - 50; return; }
    if (id >= 60 && id < 76) { g_d[id - 60] += v; return; }
    if (id < 0) { return; }
    if (id >= 16) { if (id < 24) { g_pb2[id - 16] += v; } ++g_reg[g_cur][7]; return; }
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
     'RadiusProbeHook(62, nb); RadiusProbeHook(63, as); RadiusProbeHook(66, 1);'),
    ('if (qn <= 0) { continue; }',
     'RadiusProbeHook(64, qn);'),
    ('const int32_t al64 = (used + 63) & ~63;',
     'RadiusProbeHook(65, (int32_t)used);'),
    # ---- 逐站点定位（c4 的 305 次/查询 UB 标量访问到底在哪）----
    # 67: spOK 臂的 ignSame `Adds` 链（= c4 独有，ignSame=1）
    ('const int32_t qi2 = (int32_t)u.qif.GetValue((uint32_t)(q + ts));',
     'RadiusProbeHook(67, 1);'),
    # 68: spOK 臂 (28 空格缩进那份) 的 qif 标量读
    ('                            const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));',
     'RadiusProbeHook(68, 1);'),
    # 69: 非 spOK / 标量臂入口
    ('const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));\n                    uint64_t nh = 0;',
     'RadiusProbeHook(69, 1);'),
    # 70: 阶段 6 是否走 vecOut0 向量臂
    ('const bool vecOut0 = (rowB * kk8 <= 2048);',
     'RadiusProbeHook(70, (rowB * kk8 <= 2048) ? 1 : 0);'),
    # 71: 阶段 6 非向量臂的 `u.dd` 标量读次数
    ('const int32_t cnt = (int32_t)(u.dd.GetValue((uint32_t)(tb + r2)) + 0.5f);',
     'RadiusProbeHook(71, 1);'),
    # 72: 阶段 6 非向量臂的 `-1` 标量补槽次数
    ('u.row32.SetValue((uint32_t)(r2 * kk8 + s), (int32_t)-1);',
     'RadiusProbeHook(72, 1);'),
    # 73: 阶段 5 回写里的 kW&&kScal 标量行写
    ('RADIUS_ROWSCAL(a.o1, (int64_t)qi * kk, u.row32, (int64_t)tq * kk8, kk);',
     'RadiusProbeHook(73, 1);'),
    # 74: 阶段 5 的 !kW `Cast`（每批一次）
    ('Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));',
     'RadiusProbeHook(74, 1);'),
]


def _sub1(shim, old, new, tag):
    if shim.count(old) != 1:
        raise SystemExit('[v2148] shim 锚点 %s 出现 %d 次（须恰 1 次）' % (tag, shim.count(old)))
    return shim.replace(old, new, 1)


REG = 'g_reg[g_cur]'


def patch_shim(shim):
    shim = _sub1(shim, 'static long long g_n_vec = 0;',
                 'static long long g_n_vec = 0;\nstatic long long g_n_lane = 0;', 'g_n_vec')
    for oi, op in enumerate(LANE_OPS):
        old = 'inline void %s(LocalTensor<T> dst' % op
        idx = shim.find(old)
        if idx < 0:
            raise SystemExit('lane 锚点缺失: ' + op)
        body = '{ ++g_n_vec;'
        seg = shim.find(body, idx)
        if seg < 0:
            raise SystemExit('lane 计数锚点缺失: ' + op)
        add = ('{ ++g_n_vec; g_n_lane += (long long)count; %s[0] += (long long)count;'
               ' ++%s[1];' % (REG, REG))
        shim = shim[:seg] + add + shim[seg + len(body):]
    shim = _sub1(shim, '++g_n_vec; ++g_n_cmp;',
                 '++g_n_vec; ++g_n_cmp; %s[0] += (long long)calCount; ++%s[1];'
                 ' %s[2] += (long long)calCount;' % (REG, REG, REG), 'cmp')
    shim = _sub1(shim, '(void)srcMode; ++g_n_vec; ++g_n_gmsk;',
                 '(void)srcMode; ++g_n_vec; ++g_n_gmsk; %s[0] += (long long)calCount;'
                 ' ++%s[1]; %s[3] += (long long)calCount;' % (REG, REG, REG), 'gmask')
    shim = _sub1(shim, '++g_n_gath;', '++g_n_gath; ++%s[4];' % REG, 'gather')
    # 屏障
    shim = _sub1(shim, 'template <int32_t P> inline void PipeBarrier() { ++g_n_bar; }',
                 'template <int32_t P> inline void PipeBarrier() { ++g_n_bar; ++%s[7]; }' % REG, 'bar')
    # flags
    shim = _sub1(shim, 'template <HardEvent E> inline void SetFlag(int32_t) { ++g_n_sf; }',
                 'template <HardEvent E> inline void SetFlag(int32_t) { ++g_n_sf; ++%s[15]; }' % REG,
                 'setflag')
    shim = _sub1(shim, 'template <HardEvent E> inline void WaitFlag(int32_t) { ++g_n_wait; }',
                 'template <HardEvent E> inline void WaitFlag(int32_t) { ++g_n_wait; ++%s[15]; }' % REG,
                 'waitflag')
    # UB 标量读写
    shim = _sub1(shim, 'T GetValue(uint32_t i) const { ++g_n_get; return p[i]; }',
                 'T GetValue(uint32_t i) const { ++g_n_get; ++%s[12]; return p[i]; }' % REG, 'ubget')
    shim = _sub1(shim, 'void SetValue(uint32_t i, T v) { ++g_n_set; p[i] = v; }',
                 'void SetValue(uint32_t i, T v) { ++g_n_set; ++%s[13]; p[i] = v; }' % REG, 'ubset')
    # GM 标量读
    shim = _sub1(shim, 'T GetValue(uint32_t i) const { ++g_n_get_gm; return p[i]; }',
                 'T GetValue(uint32_t i) const { ++g_n_get_gm; ++%s[14]; return p[i]; }' % REG, 'gmget')
    # DataCopy GM->UB
    shim = _sub1(shim, '''    ++g_n_dcc; ++g_n_dc;
    g_n_dc += (long long)count - 1;''',
                 '''    ++g_n_dcc; ++g_n_dc;
    ++%s[8]; %s[9] += (long long)count * (long long)sizeof(T);
    g_n_dc += (long long)count - 1;''' % (REG, REG), 'dc2ub')
    # DataCopy UB->GM
    shim = _sub1(shim, '''inline void DataCopy(GlobalTensor<T> dst, const LocalTensor<T> &src, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i];''',
                 '''inline void DataCopy(GlobalTensor<T> dst, const LocalTensor<T> &src, uint32_t count) {
    ++%s[10]; %s[11] += (long long)count * (long long)sizeof(T);
    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i];''' % (REG, REG), 'dc2gm')
    # DataCopyPad UB->GM
    shim = _sub1(shim, '''inline void DataCopyPad(GlobalTensor<T> dst, const LocalTensor<T> &src, DataCopyExtParams p) {
    const uint32_t n = p.blockLen / (uint32_t)sizeof(T);''',
                 '''inline void DataCopyPad(GlobalTensor<T> dst, const LocalTensor<T> &src, DataCopyExtParams p) {
    ++%s[10]; %s[11] += (long long)p.blockLen * (long long)p.blockCount;
    const uint32_t n = p.blockLen / (uint32_t)sizeof(T);''' % (REG, REG), 'pad2gm')
    # DataCopyPad GM->UB
    shim = _sub1(shim, '''    (void)pp;
    ++g_n_dc;
    const uint32_t esz = (uint32_t)sizeof(T);''',
                 '''    (void)pp;
    ++g_n_dc;
    ++%s[8]; %s[9] += (long long)p.blockLen * (long long)p.blockCount;
    const uint32_t esz = (uint32_t)sizeof(T);''' % (REG, REG), 'pad2ub')
    # 线程内静态（每个线程一份计数器）
    for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm',
                'static long long g_pb'):
        shim = shim.replace(pat, 'static thread_local ' + pat[len('static '):])
    return shim


def patch_drv(drv):
    drv = _sub1(drv, 'static HostBar g_bar(40);',
                'static long long g_regT[40 * %d * %d];\n'
                'static long long g_dT[40 * 16];\n'
                'static HostBar g_bar(40);' % (NR, NC), 'drv glob')
    drv = _sub1(drv, '            bool ok = false;',
                '''            for (int r = 0; r < %d; ++r) { for (int c2 = 0; c2 < %d; ++c2) { g_reg[r][c2] = 0; } }
            for (int o2 = 0; o2 < 16; ++o2) { g_d[o2] = 0; }
            bool ok = false;''' % (NR, NC), 'drv reset')
    old = '            for (int i = 0; i < 24; ++i) cnt[t * 24 + i] = c[i];'
    drv = _sub1(drv, old, old + '''
            for (int r = 0; r < %d; ++r) {
                for (int c2 = 0; c2 < %d; ++c2) { g_regT[(t * %d + r) * %d + c2] = g_reg[r][c2]; }
            }
            for (int o2 = 0; o2 < 16; ++o2) { g_dT[t * 16 + o2] = g_d[o2]; }''' % (NR, NC, NR, NC),
                'drv collect')
    tail = '    std::printf("\\n");\n    return 0;\n}'
    drv = _sub1(drv, tail, '''    if (argc >= 9) {
        std::FILE *fp = std::fopen(argv[8], "wb");
        if (fp) {
            std::fwrite(o0p, 8, (size_t)(m * k), fp);
            std::fwrite(o0p + (size_t)(m * k), 8, (size_t)(m * k), fp);
            std::fclose(fp);
        }
    }
    std::printf("\\n");
    for (int r = 0; r < %d; ++r) {
        std::printf("REG%%d", r);
        for (int c2 = 0; c2 < %d; ++c2) {
            long long s = 0;
            for (int t = 0; t < 40; ++t) { s += g_regT[(t * %d + r) * %d + c2]; }
            std::printf(" %%lld", s);
        }
        std::printf("\\n");
    }
    for (int o2 = 0; o2 < 16; ++o2) {
        std::printf("DBG%%d", o2);
        for (int t = 0; t < 40; ++t) { std::printf(" %%lld", g_dT[t * 16 + o2]); }
        std::printf("\\n");
    }
    std::printf("\\n");
    return 0;
}''' % (NR, NC, NR, NC), 'drv print')
    return drv


def compose(kernel_path, tag, fp16=False):
    shim = patch_shim(io.open(SHIM, encoding='utf-8').read())
    drv = patch_drv(DRV)
    core = ab.SIM.extract_core(kernel_path)
    # [v2063] 的本地 Cast 补丁用 SetValue/GetValue 逐元素实现 ⇒ 会**污染 UB 标量计数**
    #   （实测占 91%，把每查询 ~27 次虚报成 ~305 次）。改成裸指针拷贝，只保留次数口径。
    core = _sub1(core, 'for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int64_t)src.GetValue((uint32_t)k)); }',
                 'for (int32_t k = 0; k < count; ++k) { dst.p[k] = (int64_t)src.p[k]; }', 'cast64')
    core = _sub1(core, 'for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int32_t)src.GetValue((uint32_t)k)); }',
                 'for (int32_t k = 0; k < count; ++k) { dst.p[k] = (int32_t)src.p[k]; }', 'cast32')
    for rid, anchor in MARKS:
        if anchor not in core:
            raise SystemExit('阶段锚点缺失 r%d: %s' % (rid, anchor[:40]))
        core = core.replace(anchor, 'RadiusProbeHook(5%d, 0);\n' % rid + anchor, 1)
    for anchor, ins in DBG_INS:
        if anchor not in core:
            raise SystemExit('诊断锚点缺失: ' + anchor[:40])
        core = core.replace(anchor, ins + '\n' + anchor, 1)
    parts = [
        '// auto-generated by build/v2148_anatomy.py  %s' % tag,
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


def run(exe, case, dump=None):
    name, n, m, d, k, r, ign, same = case
    argv = [exe, str(n), str(m), str(d), str(k), '%.4f' % r, str(ign), str(same)]
    if dump is not None:
        argv.append(dump)
    p = subprocess.run(argv,
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        raise SystemExit('%s RUN FAIL rc=%d %s' % (name, p.returncode, (p.stderr or '')[-800:]))
    kv = dict(re.findall(r'(\w+)=(-?\d+)', p.stdout))
    reg = [[0] * NC for _ in range(NR)]
    dbg = [[0] * 40 for _ in range(16)]
    for ln in p.stdout.split('\n'):
        if ln.startswith('REG') and ln[3:4].isdigit():
            r = int(ln[3])
            reg[r] = [int(x) for x in ln.split()[1:]]
        elif ln.startswith('DBG') and ln[3:5].strip().isdigit():
            i = int(re.match(r'DBG(\d+)', ln).group(1))
            dbg[i] = [int(x) for x in ln.split()[1:]]
    return name, kv, reg, dbg


# ---------------------------------------------------------------- 价格模型 ----
# 仓内标定表（AGENTS §0.7 第 5 条 / v2134 §1 价位真源），全部 [UNVERIFIED]
PRICE = {
    'lane_eff': 0.156,     # 有效价（v2134/v2145 用的那套，反解自判题读数）
    'lane_tight': 0.036,   # 紧凑宽 op 实测价（FACTS §17.1/§23）
    'vec_issue': 14.6,     # 一条向量 op 的固定发射价
    'bar': 1.04,           # 一道 PipeBarrier
    'ub': 7.4,             # 一次 UB 标量访问
    'gm': 73.0,            # 一次 GM 标量读
    'gmst': 20.0,          # 一次 GM 标量存（本仪器数不到存，只数读）
    'dma': 30.0,           # 一次 DMA 发射
    'flag': 8.0,           # 一次 SetFlag/WaitFlag（v836：8 次 drain 只花 8 cycle）
}


def cyc(reg, key):
    """把某 region 的一列资源按价格换成 cycle（[UNVERIFIED]）。"""
    m = {'lane': ('lane_eff', 0), 'vec': ('vec_issue', 1), 'cmp': ('lane_eff', 2),
         'gm': ('lane_eff', 3), 'gath': ('vec_issue', 4), 'm2': ('dma', 8), 'm3': ('dma', 10),
         'ub': ('ub', 12), 'ubw': ('ub', 13), 'gmR': ('gm', 14), 'bar': ('bar', 7),
         'flag': ('flag', 15)}
    k, col = m[key]
    return reg[col] * PRICE[k]


CASES = [
    # name, n, m, d, k, r, ign, same           (驱动喂 fp32 坐标)
    ('c4-judge', 20480, 22272, 2, 32, 0.126, 1, 0),
    ('c4-alt', 20480, 8192, 2, 32, 0.126, 1, 0),
    ('c3-judge', 16384, 1252, 2, 64, 0.126, 0, 0),
    ('c5-judge', 61440, 4095, 3, 32, 0.100, 0, 0),
    ('c5-alt', 61440, 5120, 3, 64, 0.100, 0, 0),
]


def show(name, kv, reg, dbg):
    nq = int(kv.get('nqsum', '0'))
    nqcore = nq / 40.0
    cells = sum(dbg[1])
    batches = sum(dbg[6])
    alsum = sum(dbg[0])
    usedsum = sum(dbg[5])
    qnsum = sum(dbg[4])
    Ss = sum(dbg[7])
    print('=' * 118)
    print('%s  nq=%d (%.1f/核)  cells=%d (%.2f/核)  batches=%d (%.2f/核)  '
          'al均=%.1f  used均=%.1f  qn/格均=%.1f  ΣS/40=%.1f'
          % (name, nq, nqcore, cells, cells / 40.0, batches, batches / 40.0,
             alsum / max(1, cells), usedsum / max(1, cells), qnsum / max(1, cells), Ss / 40.0))
    print('  RESULT ok=%s nqsum=%s spok=%s nosok=%s qsArm=%s halo=%s gs=%s cp=%s viol=%s'
          % (kv.get('ok'), kv.get('nqsum'), kv.get('spok_cells'), kv.get('nosok_cells'),
             kv.get('qsArm'), kv.get('halo'), kv.get('gs'), kv.get('cp'), kv.get('viol')))
    print('  %-11s' % 'region', end='')
    for c in CN:
        print('%12s' % c, end='')
    print()
    print('  %-11s' % '', end='')
    for c in CN:
        print('%12s' % CNAME[c][:10], end='')
    print()
    tot = [0] * NC
    for r in range(NR):
        v = reg[r]
        if not any(v):
            continue
        for i in range(NC):
            tot[i] += v[i]
        print('  %-11s' % RNAME[r], end='')
        for i in range(NC):
            print('%12d' % v[i], end='')
        print()
    print('  %-11s' % 'TOTAL', end='')
    for i in range(NC):
        print('%12d' % tot[i], end='')
    print()
    # 每查询平摊
    print('  %-11s' % '/查询', end='')
    for i in CN:
        print('%12.1f' % (tot[NC and list(CN).index(i)] / max(1, nq)), end='')
    print()
    # 每格平摊
    print('  %-11s' % '/格', end='')
    for i in CN:
        print('%12.1f' % (tot[list(CN).index(i)] / max(1, cells)), end='')
    print()
    # 价格模型：按 region 换算 cycle + 占比
    print('  %-11s %10s %10s %10s %10s %10s %10s %10s %10s' % (
        '', 'lane', 'vec', 'gmask', 'm2', 'm3', 'ub', 'gmR', 'cyc合计'))
    totcyc = 0.0
    rows = []
    for r in range(NR):
        v = reg[r]
        if not any(v):
            continue
        d = {k: cyc(v, k) for k in ('lane', 'vec', 'gm', 'gath', 'm2', 'm3', 'ub', 'ubw', 'gmR', 'bar', 'flag')}
        s = sum(d.values())
        totcyc += s
        rows.append((r, d, s))
    for r, d, s in rows:
        print('  %-11s %10.0f %10.0f %10.0f %10.0f %10.0f %10.0f %10.0f %10.0f  (%.1f%%)' % (
            RNAME[r], d['lane'], d['vec'], d['gath'], d['m2'], d['m3'], d['ub'], d['gmR'], s,
            100.0 * s / max(1.0, totcyc)))
    # 按资源类汇总：这是"墙在哪一类"的直接答案
    allc = {k: sum(cyc(reg[r], k) for r in range(NR))
            for k in ('lane', 'vec', 'gm', 'gath', 'm2', 'm3', 'ub', 'ubw', 'gmR', 'bar', 'flag')}
    st = sum(allc.values())
    print('  ---- 按资源类（40 核合计 cycle，[UNVERIFIED] 价） ----')
    for k in ('lane', 'vec', 'gm', 'gath', 'm2', 'm3', 'ub', 'ubw', 'gmR', 'bar', 'flag'):
        print('    %-6s %12.0f  %5.1f%%' % (k, allc[k], 100.0 * allc[k] / max(1.0, st)))
    print('    %-6s %12.0f  （换算 %s cycle/核 = %.1f µs @1.8GHz）'
          % ('合计', st, ('%.0f' % (st / 40.0)), st / 40.0 / 1800.0))
    # UB 标量访问的逐 region 拆分（S2/S4 逐元素通道的关键读数）
    print('  ---- 逐元素标量通道（S2 hist + S4 reorder）----')
    for r in (2, 4):
        v = reg[r]
        print('    %-10s ubR=%d ubW=%d gmR=%d m2#=%d m3#=%d  标量总访问=%d (%.1f/查询)'
              % (RNAME[r], v[12], v[13], v[14], v[8], v[10], v[12] + v[13] + v[14],
                 (v[12] + v[13] + v[14]) / max(1, nq)))
    print('  ---- 屏障明细（逐 region）----')
    print('    ' + '  '.join('%s=%d' % (RNAME[r], reg[r][7]) for r in range(NR) if reg[r][7]))
    print('  ---- 站点计数（40 核合计；DBGk = g_d[k]）----')
    DN = {0: 'Σal（每格）', 1: '格数', 2: 'Σnb（=nq）', 3: 'Σas', 4: 'Σqn', 5: 'Σused',
          6: '批数', 7: 'ignSame Adds 链次数(67)', 8: 'spOK 臂 qif 读次数(68)',
          9: '标量臂入口次数(69)', 10: 'vecOut0 真次数(70)', 11: 'S6 非向量臂 dd 读(71)',
          12: 'S6 -1 补槽次数(72)', 13: 'S5 kW&&kScal 行写(73)', 14: 'S5 !kW Cast(74)'}
    for k in sorted(DN):
        v = dbg[k]
        s = sum(v)
        if s == 0 and k not in (0, 1, 2, 3, 4, 5, 6):
            continue
        print('    DBG%-2d %-26s Σ=%-10d 每核 %-9.2f 每查询 %-8.2f  min=%d max=%d'
              % (k, DN[k], s, s / 40.0, s / max(1, nq), min(v), max(v)))
    print()


def main():
    kern = os.path.join(ROOT, 'ops', 'radius', 'v2136-c2-thin-unlock', 'op_kernel', 'radius.cpp')
    tag = 'base'
    pick = None
    for a in sys.argv[1:]:
        if a.endswith('.cpp'):
            kern = a if os.path.isabs(a) else os.path.join(ROOT, a)
        elif a.startswith('ops/'):
            kern = os.path.join(ROOT, a)
        elif '=' in a:
            tag = a
        else:
            pick = a
    cases = [c for c in CASES if pick is None or pick in c[0]]
    exe = compose(kern, tag)
    for c in cases:
        # 落盘 o0/o1 供跨包逐字节比对（`dump_<tag>_<case>.bin`）
        show(*run(exe, c, os.path.join(OUTD, 'dump_%s_%s.bin' % (tag, c[0]))))
    return 0


if __name__ == '__main__':
    sys.exit(main())

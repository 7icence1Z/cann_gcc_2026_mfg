# -*- coding: utf-8 -*-
# =====================================================================
# [v2202_suite] 本地 g++ 编译 + **朴素全量扫 golden** 逐字节对拍
#
# 为什么需要这个脚本：
#   `build/_suite_vec.py` 的 TU 只拼冻结的 `build/research/2dtile/shim2dt.h`，而它**没有排序模型**
#   （无 `Sort32` / `MrgSort` / `MrgSortSrcList`，也没有 `Cast(float<-int32)`）⇒ `v2202-c5-cidfold`、
#   `v2217-c4c5-ignlane` 在本仓**从来编译不过**。本脚本把 `build/v2202_suite/shim_sort.h`
#   （在冻结 shim 之上补齐排序族）拼进 TU，用同一套 `RadiusRunRange` 真跑，然后：
#     ① 与 `tools/radius_ref.py::golden(case, cell)` 的**全量扫**结果逐 token 比；
#     ② 打印排序链活性计数（Sort32/MrgSort 调用数与 proposal 数、排池自检 `spCal`、
#        `spOK`、`RadiusSortPoolG` 命中数）—— 证明排序分支**真的跑了**，不是"绕过去了也全绿"。
#
# 用法：
#   python -B build/v2202_suite/run_suite.py v2202-c5-cidfold
#   python -B build/v2202_suite/run_suite.py v2217-c4c5-ignlane
#   python -B build/v2202_suite/run_suite.py v2202-c5-cidfold --keep   # 保留 _out/ 中间文件
#   python -B build/v2202_suite/run_suite.py v2202-c5-cidfold --mutant=asc32  # 变异体（期望被抓）
#
# 每次运行都先跑 `unit_sort.cpp`：**绕过 kernel** 直接对 Sort32/MrgSort 的语义逐位对拍。
#   这是必要的，因为端到端对拍的排序分支被 kernel 自己的 `RadiusSortCalib` 自检门住
#   （排序写错 ⇒ 自检先失败 ⇒ 回落标量链，端到端照样 PASS；三个变异体实测全部存活）。
# =====================================================================
import io
import os
import re
import shutil
import struct
import subprocess
import sys
import time
import zlib

import numpy as np

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
OUTD = os.path.join(HERE, '_out')

sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import ab2dt as ab  # noqa: E402  （只用它的 GXX/DRV/SIM/REF/case_of/run，不跑它的 main）

# 固定临时 case 文件名（ab2dt.CASE）改成 PID 专属，避免与别的脚本并行时串味（AGENTS §8.3）
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

SHIMTXT = io.open(os.path.join(HERE, 'shim_sort.h'), encoding='utf-8').read()
# 冻结 shim 的伪 UB 是**一个全局数组**；40 核伪并发下必须每线程一份（每个 AIV 有独立 UB）。
# 冻结文件不能改 ⇒ 把它的正文读进来、只替换这一行后内联进 TU（shim_sort.h 用 V2202_SHIM_INLINED 跳过 include）。
SHIMBASE = io.open(ab.SHIM, encoding='utf-8').read()
_OLD = 'static unsigned char g_vec_ub[192 * 1024] __attribute__((aligned(32)));'
assert SHIMBASE.count(_OLD) == 1
SHIMBASE = SHIMBASE.replace(_OLD, 'static thread_local unsigned char g_vec_ub[192 * 1024] __attribute__((aligned(32)));')
# ===== [halfgate] 本目录独有的扩展：给冻结基座的 half 补算术/比较（见 shim_half.h）=====
#   冻结基座把 half 定义成位容器、不做半精度算术 ⇒ 标准 run_suite.py 编不过 `Maxs<half>` 一族。
#   这里把新目录的 shim_half.h 正文追加进 TU；它自带 HALFGATE_SPLICED 门，不会二次 include 基座。
SHIMBASE = (SHIMBASE + '\n#define HALFGATE_SPLICED 1\n'
            + io.open(os.path.join(HERE, 'shim_half.h'), encoding='utf-8').read())

# ---------------------------------------------------------------------------
# 变异体（AGENTS §8.3 / §9 ⑳：**必须证明这套对拍抓得住"排序写错"**，否则 PASS 只是"绕过去了"）。
#   只在内存里改 shim 文本，不落盘、不碰冻结文件。用法 `--mutant=asc32`：期望判 FAIL（=被抓）。
# ---------------------------------------------------------------------------
MUTANTS = {
    # 降序 → 升序（Sort32 的两处比较都翻）
    'asc32': [('ord[j - 1u]] < kv) {', 'ord[j - 1u]] > kv) {', 2)],
    # MrgSort 把"对数"当"元素数"读（4 路归并的长度错一倍）
    'mrgelem': [('cnt[k] = (uint32_t)elemCountList[k];',
                 'cnt[k] = 2u * (uint32_t)elemCountList[k];', 1)],
    # Sort32 第二槽写 score 而不是 payload（交错对写错）
    'payval': [('d32.p[dof + 2u * i + 1u]           = srcIndex.p[so + o];',
                'd32.p[dof + 2u * i + 1u]           = (uint32_t)srcValue.p[so + o];', 1)],
}


def apply_mutant(name):
    assert name in MUTANTS, '未知变异体 %s（可选 %s）' % (name, '/'.join(MUTANTS))
    global SHIMTXT
    for old, new, cnt in MUTANTS[name]:
        assert SHIMTXT.count(old) == cnt, '变异锚点命中 %d 次（期望 %d）: %s' % (
            SHIMTXT.count(old), cnt, old[:60])
        SHIMTXT = SHIMTXT.replace(old, new)


# ---------------------------------------------------------------------------
# 40 核伪并发运行时（拼在驱动前面）。
#   为什么必需：`RadiusGlobalCSR` 是真机的 **40 核** 算法 —— stage2 每核写自己那一行
#   点/查询直方图到 GM（o0），`syncAll() // #2` 之后 stage3 才归约 40 行；stage4/5/6
#   同理。本地单进程**顺序**跑 bid=0..39 会让 stage3 读到其它核还没写的 0 行 ⇒ 结果错、
#   而且排序链根本进不去（整池排序只在 CSR 臂里）。这里用 40 个 std::thread + 一个
#   可重用屏障忠实模拟这 40 个 AIV：UB 用 thread_local（见上），o0/o1 是同一进程地址
#   空间的 `big`（= 共享 GM），`SyncFn` 用真屏障。
# ---------------------------------------------------------------------------
RUNTIME = r'''
#include <thread>
#include <mutex>
#include <condition_variable>

struct V2202Bar {
    std::mutex mu;
    std::condition_variable cv;
    int n;
    int cnt = 0;
    int gen = 0;
    explicit V2202Bar(int n_) : n(n_) {}
    void wait() {
        std::unique_lock<std::mutex> lk(mu);
        const int g = gen;
        if (++cnt == n) { cnt = 0; ++gen; cv.notify_all(); return; }
        cv.wait(lk, [&] { return gen != g; });
    }
};
struct V2202Sync {
    V2202Bar *b;
    void operator()() const { b->wait(); }
};
'''


# ---- 驱动补丁（真机 o0/o1 是 GM，恒 32 B 对齐；`RadiusGlobalCSR` 要求 **64 B**）----
DRVFIX = [
    ('    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);',
     '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 16), 424242);'),
    ('    __gm__ int64_t *o0 = big.data() + PAD;',
     '    __gm__ int64_t *o0 = big.data() + PAD;\n'
     '    {   // [v2202_suite] 64 B 对齐（真机 GM 基址恒对齐；CSR 臂的门 `o0&63==0`）\n'
     '        const uintptr_t u = (uintptr_t)o0;\n'
     '        o0 += (int64_t)((((uint32_t)64u - (uint32_t)(u & 63u)) & 63u) >> 3);\n'
     '    }'),
    ('        if (big[(size_t)t] != 424242 || big[(size_t)(2 * E + PAD + t)] != 424242) {',
     '        if (o0[-1 - (int64_t)t] != 424242 || o0[2 * E + (int64_t)t] != 424242) {'),
    ('    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + t)]; }',
     '    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = o0[t]; }'),
    # `a.bn/a.bid` 是 `RadiusGlobalCSR` 的准入量（`a.bn != 40` 直接 return false）
    ('        a.qblk = qblk;                         // host 下发的分块宽度（0 = 逐查询扫描）',
     '        a.qblk = qblk;                         // host 下发的分块宽度（0 = 逐查询扫描）\n'
     '        a.bn = bn; a.bid = bid;                // [v2202_suite] CSR 准入 + 本核号'),
    # 把 40 个 bid 收进 vector：CSR 档要 40 线程同时跑（真机 40 个 AIV），其余档仍顺序跑。
    ('    for (int64_t bid = 0; bid < bn; ++bid) {',
     '    std::vector<RadiusCoreArgs> av((size_t)bn);\n'
     '    for (int64_t bid = 0; bid < bn; ++bid) {'),
    ('        RadiusRunRange<DD, FP16>(a);\n    }',
     '        av[(size_t)bid] = a;\n'
     '    }\n'
     '    // [v2202_suite] 真机 c4/c5：40 核全走 `RadiusGlobalCSR`（CELLS=40/GRID=0）。\n'
     '    if (bn == 40 && !av[0].seg) {\n'
     '        V2202Bar bar((int)bn);\n'
     '        std::vector<int> okv((size_t)bn, 0);\n'
     '        {\n'
     '            std::vector<std::thread> th;\n'
     '            for (int64_t bid = 0; bid < bn; ++bid) {\n'
     '                th.emplace_back([&av, &okv, &bar, bid]() {\n'
     '                    const bool r = RadiusGlobalCSR<DD, FP16>(av[(size_t)bid], V2202Sync{&bar});\n'
     '                    __atomic_fetch_add(r ? &g_v2202_csr_ok : &g_v2202_csr_no, 1, __ATOMIC_RELAXED);\n'
     '                    okv[(size_t)bid] = r ? 1 : 0;\n'
     '                });\n'
     '            }\n'
     '            for (size_t t = 0; t < th.size(); ++t) { th[t].join(); }\n'
     '        }\n'
     '        for (int64_t bid = 0; bid < bn; ++bid) {\n'
     '            if (!okv[(size_t)bid]) { RadiusRunRange<DD, FP16>(av[(size_t)bid]); }\n'
     '        }\n'
     '    } else {\n'
     '        for (int64_t bid = 0; bid < bn; ++bid) { RadiusRunRange<DD, FP16>(av[(size_t)bid]); }\n'
     '    }'),
]

# ---- 排序链活性计数（插进 TU 文本，不改任何冻结文件）----
DECL = (
    'static long long g_v2202_calib = 0;   // RadiusSortCalib 调用次数\n'
    'static long long g_v2202_spcal = 0;   // 自检通过次数\n'
    'static long long g_v2202_spok  = 0;   // spOK 次数（整池排序臂）\n'
    'static long long g_v2202_poolg = 0;   // RadiusSortPoolG 命中次数\n'
    'static long long g_v2202_qsarm = 0;   // 96-lane TOP-2 小排序臂次数\n'
    'static long long g_v2202_csr_ok = 0;  // RadiusGlobalCSR 返回 true 的核数\n'
    'static long long g_v2202_csr_no = 0;  // RadiusGlobalCSR 返回 false 的核数（回落 RunRange）\n'
    '// 40 核伪并发 ⇒ 计数用 __atomic_fetch_add（见 INJ）\n'
)
DUMP = (
    '\nnamespace { struct V2202Dump { ~V2202Dump() {\n'
    '    fprintf(stderr, "SORT sort32=%lld spairs=%lld mrg=%lld mpairs=%lld '
    'calib=%lld spcal=%lld spok=%lld poolg=%lld qsarm=%lld csrok=%lld csrno=%lld\\n",\n'
    '        AscendC::g_sort32_calls, AscendC::g_sort32_pairs,\n'
    '        AscendC::g_mrgsort_calls, AscendC::g_mrgsort_pairs,\n'
    '        g_v2202_calib, g_v2202_spcal, g_v2202_spok, g_v2202_poolg, g_v2202_qsarm,\n'
    '        g_v2202_csr_ok, g_v2202_csr_no);\n'
    '} } g_v2202_dump; }\n'
)

INJ = [
    # 1) 自检调用点
    ('        spNmax = RadiusSortCalib<DD>(u, spPbase, u.sramp, u.off8, spLeg96);',
     '        __atomic_fetch_add(&g_v2202_calib, 1, __ATOMIC_RELAXED);\n'
     '        spNmax = RadiusSortCalib<DD>(u, spPbase, u.sramp, u.off8, spLeg96);'),
    # 2) spCal / spOK（紧跟赋值，同样在 `if ((!useHalo) && (spOK || qsWant))` 体内）
    ('                spOK = spCal && (al64 <= spNmax);',
     '                spOK = spCal && (al64 <= spNmax);\n'
     '                if (spCal) { __atomic_fetch_add(&g_v2202_spcal, 1, __ATOMIC_RELAXED); }\n'
     '                if (spOK)  { __atomic_fetch_add(&g_v2202_spok, 1, __ATOMIC_RELAXED); }'),
    # 3) TOP-2 小排序臂
    ('            const bool qsArm = qsWant && spCal && (spLeg96 != 0);',
     '            const bool qsArm = qsWant && spCal && (spLeg96 != 0);\n'
     '            if (qsArm) { __atomic_fetch_add(&g_v2202_qsarm, 1, __ATOMIC_RELAXED); }'),
    # 4) 整池排序落地点
    ('RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8);',
     '__atomic_fetch_add(&g_v2202_poolg, 1, __ATOMIC_RELAXED); '
     'RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8);'),
]


def build_exe(pkg, tag=''):
    """把包 core + 本目录 shim + 打过补丁的驱动拼成一个 TU，g++ 编译，返回 (exe, 秒)。"""
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX 锚点不唯一/不存在: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in INJ:
        assert core.count(old) == 1, '%s: 插桩锚点命中 %d 次: %s' % (pkg, core.count(old), old[:70])
        core = core.replace(old, new)
    parts = [
        '// 自动生成，勿手改（build/v2202_suite/run_suite.py）  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1',
        SHIMBASE,
        SHIMTXT,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core,
        RUNTIME,
        drv + DUMP,
    ]
    tu = os.path.join(OUTD, '_tu_%s%s.cpp' % (pkg, tag))
    exe = os.path.join(OUTD, '_%s%s.exe' % (pkg, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    dt = time.monotonic() - t0
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % pkg)
    return exe, dt


def parse_all(err):
    d = {}
    for ln in (err or '').split('\n'):
        for pre in ('STAT ', 'GATE ', 'ST2 ', 'ST3 ', 'SORT '):
            if not ln.startswith(pre):
                continue
            for it in ln[len(pre):].split():
                kv = it.split('=', 1)
                if len(kv) == 2:
                    try:
                        d[kv[0]] = int(kv[1])
                    except ValueError:
                        pass
    return d


# ---------------------------------------------------------------------------
# 单元自检：**绕过 kernel** 直接验 `shim_sort.h` 的 Sort32 / MrgSort 语义。
#   C++ 侧只打印 IN/OUT，参考实现在这里（Python），避免"桩和参考一起错"。
# ---------------------------------------------------------------------------
def build_unit_exe(tag=''):
    unit = io.open(os.path.join(HERE, 'unit_sort.cpp'), encoding='utf-8').read()
    parts = [
        '// 自动生成，勿手改（build/v2202_suite/run_suite.py · unit）',
        '#include <cstdint>',
        '#include <cstdio>',
        '#include <cstring>',
        '#define FPGATE_LAND 8',
        '#define V2202_SHIM_INLINED 1',
        SHIMBASE,
        SHIMTXT,
        unit,
    ]
    tu = os.path.join(OUTD, '_tu_unit%s.cpp' % tag)
    exe = os.path.join(OUTD, '_unit%s.exe' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    dt = time.monotonic() - t0
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('单元自检编译失败')
    return exe, dt


def _fl(bits):
    """`%08x` 打出来的 float 位型 ⇒ float。"""
    return struct.unpack('<f', struct.pack('<I', int(bits, 16)))[0]


def _sorted_desc(pairs):
    """稳定降序：(score_bits, payload) 列表 ⇒ 期望的输出列表。"""
    return sorted(pairs, key=lambda x: -_fl(x[0]))


def check_unit(txt):
    """解析 C++ 打印的 IN/OUT，与 Python 参考实现逐位比；返回 (ok, 失败说明列表)。"""
    tok = txt.split()
    pos = [0]
    sec = {}

    def take(n):
        v = tok[pos[0]:pos[0] + n]
        pos[0] += n
        return v

    def pairs(tag):
        name = take(1)
        assert name and name[0] == tag, 'tag 顺序错: %r != %r' % (name, tag)
        n = int(take(1)[0])
        v = take(2 * n)
        return [(v[2 * i], int(v[2 * i + 1])) for i in range(n)]

    def vals(tag):
        name = take(1)
        assert name and name[0] == tag, 'tag 顺序错: %r != %r' % (name, tag)
        n = int(take(1)[0])
        return take(n), n

    sec['in32a'] = pairs('IN32A')
    sec['out32a'] = pairs('OUT32A')
    vb, nb = vals('IN32B')
    sec['in32b'] = [(b, i) for i, b in enumerate(vb)]
    sec['out32b'] = pairs('OUT32B')
    for k in range(4):
        sec['inm%d' % k] = pairs('INM%d' % k)
    sn = take(1)
    assert sn and sn[0] == 'SNUM', 'SNUM 缺失: %r' % (sn,)
    sec['snum'] = [int(x) for x in take(4)]
    sec['outm'] = pairs('OUTM')
    sec['inm2b'] = pairs('INM2')
    sn2 = take(1)
    assert sn2 and sn2[0] == 'SNUM2', 'SNUM2 缺失'
    sec['snum2'] = [int(x) for x in take(4)]
    sec['outm2'] = pairs('OUTM2')
    assert pos[0] == len(tok) - 2 and tok[-2:] == ['UNIT', 'END'], '尾部多余/缺失: %r' % (tok[pos[0]:],)

    bad = []

    def cmp(tag, got, exp):
        if got != exp:
            for i, (a, b) in enumerate(zip(got, exp)):
                if a != b:
                    bad.append('%s[%d] got(%s,%s) exp(%s,%s)' % (
                        tag, i, a[0], a[1], b[0], b[1]))
                    return
            bad.append('%s 长度 %d != %d' % (tag, len(got), len(exp)))

    # A. 4 参 Sort32：逐 32 组稳定降序、payload 原值
    exp_a = []
    for g in range(3):
        exp_a += _sorted_desc(sec['in32a'][32 * g:32 * g + 32])
    cmp('OUT32A', sec['out32a'], exp_a)

    # B. 3 参 Sort32：payload = 组内全局下标（= 1 参入参的原始位置）
    exp_b = []
    for g in range(2):
        exp_b += _sorted_desc(sec['in32b'][32 * g:32 * g + 32])
    cmp('OUT32B', sec['out32b'], exp_b)

    # C. MrgSort：4 路（等值时前面的路优先）
    def merge(roads, valid):
        cur = [0, 0, 0, 0]
        out = []
        while True:
            best = None
            for k in range(4):
                if not (valid >> k) & 1:
                    continue
                if cur[k] >= len(roads[k]):
                    continue
                if best is None or _fl(roads[k][cur[k]][0]) > _fl(roads[best][cur[best]][0]):
                    best = k
            if best is None:
                return out
            out.append(roads[best][cur[best]])
            cur[best] += 1

    roads = [sec['inm%d' % k] for k in range(4)]
    cmp('OUTM', sec['outm'], merge(roads, 15))
    if sec['snum'] != [len(r) for r in roads]:
        bad.append('SNUM %r != %r' % (sec['snum'], [len(r) for r in roads]))
    roads2 = list(roads)
    roads2[2] = sec['inm2b']
    cmp('OUTM2', sec['outm2'], merge(roads2, 13))   # 0b1101：关掉 road1
    # `sortedNum[k]` = 被 validBit 采纳的各路对数（无效路写 0）
    if sec['snum2'] != [9, 0, 5, 4]:
        bad.append('SNUM2 %r != [9, 0, 5, 4]' % (sec['snum2'],))
    return (len(bad) == 0), bad


def run_unit():
    """编译 + 运行单元自检；返回 (ok, 编译秒, 运行秒, 失败说明)。"""
    exe, cdt = build_unit_exe()
    t0 = time.monotonic()
    p = subprocess.run([exe], capture_output=True, text=True, encoding='utf-8', errors='replace')
    rdt = time.monotonic() - t0
    if p.returncode != 0 or 'UNIT END' not in (p.stdout or ''):
        return False, cdt, rdt, ['单元自检运行失败: %s' % ((p.stderr or p.stdout or '')[-300:])]
    ok, bad = check_unit(p.stdout or '')
    return ok, cdt, rdt, bad


# 契约 cell（AGENTS §6 / data/STATEMENT_MAP.md）：全量扫、闭区间、`ignore_same` 按**全局号**门控、
#   输出 row1 = 全局 j、首 K 按扫描序截断、空槽 (-1,-1)、不跨 batch。
CELL = {'window': 'closed', 'excl': 'attr', 'jframe': 'global', 'order': 'scan'}
CELL_NOTE = (
    '单批(bx=by=1) 用 closed-attr-global-scan（= 朴素全量扫，题面契约）；\n'
    '           多批按 `build/v2187_verify.py::cell_of` 由**判题读数反解**出的同一套规则取格：\n'
    '           bx>1 ⇒ wrap-attr-global-scan（全量池、扫描序从 ptr_x[b] 起绕回）；\n'
    '           by>bx ⇒ wrap-...+beyondclamp（b>=Bx 的查询钳到末个 x 批）。'
)


def cell_name(c):
    """与 `build/v2187_verify.py::cell_of` 逐字同规则（判题 golden 的多批语义）。"""
    bx = int(np.asarray(c.ptr_x).shape[0]) - 1
    by = int(np.asarray(c.ptr_y).shape[0]) - 1
    if bx > 1 or by > 1:
        return 'wrap-attr-global-scan-beyondclamp' if by > bx else 'wrap-attr-global-scan'
    return 'closed-attr-global-scan'


def cmp_gold(raw, case):
    """逐 token 比 golden；返回 (是否全等, 说明, 首个差异描述)。"""
    g = ab.REF.golden(case, cell_name(case))   # (2, M*K) int64
    toks = raw.split()
    if not toks:
        return False, 'EMPTY', '-'
    E = int(toks[0])
    if E != g.shape[1]:
        return False, 'E %d/%d' % (E, g.shape[1]), '-'
    if len(toks) != 1 + 2 * E:
        return False, 'TOK %d/%d' % (len(toks), 1 + 2 * E), '-'
    got = np.array([int(t) for t in toks[1:]], dtype=np.int64).reshape(2, E)
    bad = got != g
    nb = int(bad.sum())
    if nb == 0:
        return True, 'OK', ''
    idx = np.argwhere(bad)
    qs = sorted(set(int(x[1] // case.k) for x in idx))
    ds = []
    for x in idx[:3]:
        p = int(x[1])
        ds.append('q%d[s%d] got(%d,%d) gold(%d,%d)' % (
            p // case.k, p % case.k, got[0, p], got[1, p], g[0, p], g[1, p]))
    det = '%d tok / q%s%s' % (nb, ('%d..%d' % (qs[0], qs[-1])) if len(qs) > 1 else str(qs[0]),
                              ('  ' + '; '.join(ds)) if ds else '')
    return False, 'DIFF', det


# ---------------------------------------------------------------------------
# 用例：覆盖 c1..c8 的七个 shape 旋钮（fp16 / D3 / K>=64 / seg(bx,by) / m、n 量级）
#   + k=5 / k=64 / r=0 / 无命中 / 顶满 K / ignore_same 同点集 / bn=40 判题拓扑
#   + n 跨判题分箱（c6 <8192、c4 [16384,24576)、c5 [57344,65536) 本机降量取形态）
# ---------------------------------------------------------------------------
CASES = [
    # ---- A. CSR 臂（真机 c4/c5 的 40 核形态）：m>=512 / n>=4096 / k>=16(D2f16) 或 32、
    #         !seg、bn=40 ⇒ 走 `RadiusGlobalCSR`，排序链（Sort32/MrgSort/RadiusSortPoolG）才真跑。
    #         m/n 的量级由**容量闸**反推（`gO = m*k*8` 必须装下 H 组 + 平面 + 查询面），
    #         否则 40 核会在阶段 0 一致 `return false` 回落标量链（那也是合法行为，见最后两条 reject）----
    # name                        n      m     d  k   r      dtype ign same half bx by  bns
    ('csr-c4-d2k64-f32',      16385,  512,   2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (1, 40)),
    ('csr-c4-n24k',           24576, 1280,   2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('csr-c4-m1600',           8192, 1600,   2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('csr-c5-d3k64-f32',       4096, 1280,   3, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('csr-c5-d3k64-f16',       4096, 1280,   3, 64, 6.0, 'f16', 0, False, 400, 1, 1, (40,)),
    ('csr-c5-d3k64-ign',       4096, 1280,   3, 64, 6.0, 'f32', 1, False, 400, 1, 1, (40,)),
    ('csr-c3-d2k64-f16',      16385,  512,   2, 64, 6.0, 'f16', 0, False, 400, 1, 1, (40,)),
    ('csr-k32-d2-f32',         4096,  512,   2, 32, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('csr-k16-d2-f16',         8192, 1024,   2, 16, 6.0, 'f16', 0, False, 400, 1, 1, (40,)),
    ('csr-c6-k12-n8k',         8192, 4096,   2, 12, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('csr-c6-k10-n6k',         6000, 4096,   2, 10, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    # 门槛之外：容量闸装不下 ⇒ 40 核**一致** `return false`（不碰任何 syncAll，故不会挂死），
    #   结果仍必须与 golden 逐字节相同（回落标量链）。
    ('rej-d3-m512',           16385,  512,   3, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('rej-kw-m512',            8192,  512,   2, 12, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    # ---- B. 非 CSR 路（bn=1 的单核 / seg 多批 / 退化形状）：只证 shim 没把别的臂带坏 ----
    ('c1-d3k8-f32',            8192,   75,   3,  8, 6.0, 'f32', 0, False, 400, 1, 1, (1, 40)),
    ('c3-d2k64-f16',           4097,   33,   2, 64, 6.0, 'f16', 0, False, 400, 1, 1, (1,)),
    ('c4-d2k64-f32',          16385,   33,   2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (1,)),
    ('c5-d3k64-f16',          16385,   33,   3, 64, 6.0, 'f16', 0, False, 400, 1, 1, (1,)),
    ('c6-d2k8-f32',            4097,   33,   2,  8, 6.0, 'f32', 0, False, 400, 1, 1, (1,)),
    ('c7-d3k8-f16',            1025,   75,   3,  8, 6.0, 'f16', 0, False, 400, 1, 1, (1, 40)),
    ('k5-d2k5-f32',            2049,   33,   2,  5, 6.0, 'f32', 0, False, 400, 1, 1, (1,)),
    ('ign-same-d2k16',         1025, 1025,   2, 16, 6.0, 'f32', 1, True,  400, 1, 1, (1,)),
    ('dense-d3k64-f16-fullk',  4097,   33,   3, 64, 2.0, 'f16', 0, False,   4, 1, 1, (1,)),
    ('dense-d2k8-f32-fullk',   4097,   33,   2,  8, 2.0, 'f32', 0, False,   4, 1, 1, (1,)),
    ('nohit-d2k8-f32',         4097,   33,   2,  8, 6.0, 'f32', 0, False, 400, 1, 1, (1,)),
    ('r0-d2k8-f32',            1025,   33,   2,  8, 0.0, 'f32', 0, False, 400, 1, 1, (1,)),
    ('bigpool-d2k64-f32',     24576,   33,   2, 64, 6.0, 'f32', 0, False, 200, 1, 1, (1,)),
    # ---- C. seg（多批）：c2 = bx>1、c8 = bx=1∧by>1 ----
    ('c8-d2k8-f16-by2',        4097,   40,   2,  8, 6.0, 'f16', 0, False, 400, 1, 2, (1,)),
    ('c2-d2k8-f32-bx2by2',     4097,   40,   2,  8, 6.0, 'f32', 0, False, 400, 2, 2, (1, 20)),
    ('k64-d3-f32-seg',         4097,   40,   3, 64, 6.0, 'f32', 0, False, 400, 2, 1, (1,)),
    ('c8-ign-d2k8-f16-by2',    4097,   40,   2,  8, 6.0, 'f16', 1, False, 400, 1, 2, (1,)),
]


def main(argv):
    if len(argv) < 2 or argv[1].startswith('-'):
        raise SystemExit('用法: python -B build/v2202_suite/run_suite.py <包名> [--keep] [--mutant=asc32|mrgelem|payval]')
    pkg = argv[1]
    keep = '--keep' in argv
    mut = None
    for a in argv[2:]:
        if a.startswith('--mutant='):
            mut = a.split('=', 1)[1]
    pkgdir = os.path.join(ROOT, 'ops', 'radius', pkg)
    if not os.path.isdir(pkgdir):
        raise SystemExit('包不存在: %s' % pkgdir)
    os.makedirs(OUTD, exist_ok=True)
    if mut:
        apply_mutant(mut)

    print('=' * 112)
    print('[v2202_suite] %s —— g++ 整文件编译 + 朴素全量扫 golden 逐字节对拍' % pkg)
    print('  shim :%s' % os.path.relpath(os.path.join(HERE, 'shim_sort.h'), ROOT).replace('\\', '/'))
    if mut:
        print('  MUTANT: %s  （期望本跑 **FAIL**：证明对拍抓得住排序写错）' % mut)
    print('  golden: tools/radius_ref.py  %s' % CELL_NOTE)
    print('=' * 112)

    exe, cdt = build_exe(pkg, ('_mut_' + mut) if mut else '')
    print('编译: OK  %.2f s  (%s)' % (cdt, os.path.basename(exe)))

    # 先跑**绕过 kernel** 的语义单元自检（排序写错时端到端会被 kernel 自检门掩盖）
    uok, ucdt, urdt, ubad = run_unit()
    print('单元自检: %s  (%.2f s 编译 + %.2f s 运行)' % ('PASS' if uok else 'FAIL', ucdt, urdt))
    for b in ubad[:6]:
        print('    └ %s' % b)

    rows = []
    npass = nfail = 0
    tot_run = 0.0
    best = None      # 排序链活性最强的一行
    for spec in CASES:
        name, n, m, d, k, r, dt, ign, same, hf, bx, by, bns = spec
        case = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                          nohit=(name == 'nohit-d2k8-f32'), same=same,
                          bx=bx, by=by, half=hf)
        # case_of 返回 (name, case)；nohit 由名字分支置位
        c = case[1]
        for bn in bns:
            tag = '%s_b%d' % (name, bn)
            out = os.path.join(OUTD, '%s_%s.txt' % (pkg, tag))
            t0 = time.monotonic()
            raw, err = ab.run(exe, c, out, bn)
            rd = time.monotonic() - t0
            tot_run += rd
            if raw is None:
                print('%-26s b%-2d  CRASH  %s' % (name, bn, (err or '')[-200:]))
                rows.append((name, bn, False, 'CRASH', {}, rd))
                nfail += 1
                continue
            ok, msg, det = cmp_gold(raw, c)
            st = parse_all(err)
            npass += 1 if ok else 0
            nfail += 0 if ok else 1
            desc = msg + (('  ' + det) if det else '')
            rows.append((name, bn, ok, desc, st, rd))
            if best is None or st.get('spairs', 0) > best[1].get('spairs', 0):
                best = (name, st)
            cn = cell_name(c)
            ctag = {'closed-attr-global-scan': 'closed',
                    'wrap-attr-global-scan': 'wrap',
                    'wrap-attr-global-scan-beyondclamp': 'wrap+'}[cn]
            print('%-24s b%-2d %-5s %-4s sort32=%-5d mrg=%-5d calib=%-4d spOK=%-4d poolG=%-4d csr=%-2d %5.0f ms' % (
                name, bn, 'PASS' if ok else 'FAIL', ctag, st.get('sort32', 0),
                st.get('mrg', 0), st.get('calib', 0), st.get('spok', 0),
                st.get('poolg', 0), st.get('csrok', 0), rd * 1e3))
            if not ok:
                print('        └ %s' % desc)

    print('-' * 112)
    print('用例 %d/%d PASS' % (npass, npass + nfail))
    print('排序链覆盖: Sort32>0 的用例 %d 个；MrgSort>0 的用例 %d 个；RadiusSortPoolG>0 的用例 %d 个' % (
        sum(1 for x in rows if x[4].get('sort32', 0) > 0),
        sum(1 for x in rows if x[4].get('mrg', 0) > 0),
        sum(1 for x in rows if x[4].get('poolg', 0) > 0)))
    if best:
        print('最强一发: %-24s Sort32 %d 次 / %d proposal；MrgSort %d 次 / %d proposal' % (
            best[0], best[1].get('sort32', 0), best[1].get('spairs', 0),
            best[1].get('mrg', 0), best[1].get('mpairs', 0)))
    print('单元自检(Sort32/MrgSort 语义, 绕过 kernel): %s  编译 %.2f s + 运行 %.2f s' % (
        'PASS' if uok else 'FAIL', ucdt, urdt))
    for b in ubad[:6]:
        print('        └ %s' % b)
    print('总编译 %.2f s + 总运行 %.2f s' % (cdt + ucdt, tot_run + urdt))
    if not keep:
        # `_out/` 是本脚本自己的临时目录（TU / exe / 逐例 dump），非 --keep 时整空
        for f in os.listdir(OUTD):
            try:
                os.remove(os.path.join(OUTD, f))
            except OSError:
                pass
    if mut:
        if nfail or not uok:
            print('MUTANT %s: 端到端 %d 例差异 / 单元自检 %s ⇒ **被抓**'
                  % (mut, nfail, 'FAIL' if not uok else 'PASS'))
            print('RESULT: MUTANT CAUGHT')
            return 0
        print('MUTANT %s: 端到端与单元自检都仍然 PASS ⇒ 抓取力为零' % mut)
        print('RESULT: MUTANT SURVIVED')
        return 1
    if nfail or not uok:
        print('RESULT: FAIL')
        return 1
    if not any(x[4].get('sort32', 0) > 0 for x in rows):
        print('RESULT: FAIL（一次 Sort32 都没跑 ⇒ 排序语义零证据）')
        return 1
    print('RESULT: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))

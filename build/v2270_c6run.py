# -*- coding: utf-8 -*-
"""v2260-c5c6-combo 验收驱动（第三版：直插驱动层，绕开 Process 门）。

⚠️ 前两版为什么给了假读数（必须留在案）：
  1) 新臂调用点在 `KernelRadius::Process()` L6029；而本地驱动 `drv.cpp` 直接调
     `RadiusRunRange<DD,FP16>(a)` ⇒ **新臂从来没被执行过**，所有"18/18 全绿"都是老路给的。
  2) `bn == 40 && !seg` 时驱动还会**先**直调 `RadiusGlobalCSR`（40 核），它也写正确输出。
  3) 新臂自己的门 `bnv != 40` 让 bn=1 直接 return false ⇒ 即使门禁放宽也没进。
  ⇒ 本版做法：在驱动层把 `RadiusRunRange(av[bid])` 换成
     `C6Run(av[bid])`（先试新臂，成功就 return，失败才回落）⇒ 与 `Process`、`SMALL_US`、`USE_CSR` 全部无关；
     同时把新臂的 `bnv != 40` 放宽（bn=1/3 也能跑），并用 bn ∈ {1,3}（40 会被 CSR 直调抢走）。

三个模式：
  reach  —— 新臂过门后立刻 `return true`（一个字节也不写）⇒ 必须**全 FAIL**
            （若 PASS ⇒ 该用例的 arm 其实 return false 了、是老路写的 ⇒ 覆盖洞）
  fix    —— 真身（只放宽 bnv 门）⇒ 必须全 PASS
  negctl —— 同一批用例跑仍有 `a.x` bug 的 v2228 ⇒ 必须全 FAIL（证明这套用例能抓住那个 bug）
"""
import importlib.util
import io
import os
import shutil
import subprocess
import sys
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = r'D:\cann_gcc_2026_mfg'
SUITE = os.path.join(ROOT, 'build', 'v2202_suite')
sys.path.insert(0, SUITE)
os.chdir(ROOT)

spec = importlib.util.spec_from_file_location('rs', os.path.join(SUITE, 'run_suite.py'))
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)
ab = rs.ab

OUTD = os.path.join(HERE, '_out')
BNGATE = '    if (bnv != 40 || bidv < 0 || bidv >= bnv) { return false; }'
NQ = '    if (nq == 0) { return true; }'
RUNONE = 'RadiusRunRange<DD, FP16>(av[(size_t)bid])'
WRAP = (
    'namespace v36test { struct C6Sync { void operator()() const {} }; }   // [v2270] 同步器要有 operator()\n'
    'static long long g_c6_call = 0, g_c6_true = 0;\n'
    'template <int DD, bool FP16> static void C6Run(const RadiusCoreArgs &a) {\n'
    '    RadiusCoreArgs aa = a;\n'
    '    ++g_c6_call;\n'
    '    if (RadiusGlobalCSR<DD, FP16>(aa, v36test::C6Sync{})) { ++g_c6_true; return; }\n'
    '    RadiusRunRange<DD, FP16>(aa);\n'
    '}\n'
    'namespace { struct C6Dbg { ~C6Dbg() {\n'
    '    fprintf(stderr, "C6DBG call=%lld true=%lld\\n", g_c6_call, g_c6_true); } } g_c6dbg; }\n'
)
ARMHEAD = ('template <int DD, bool FP16, class SyncFn>\n'
           '__aicore__ __attribute__((noinline)) bool RadiusGlobalCSR(')

GX = '    if ((reinterpret_cast<uint64_t>(a.x) & 31u) != 0u) { return false; }'
GY = '    if ((reinterpret_cast<uint64_t>(a.y) & 31u) != 0u) { return false; }'
ALL23 = [
    ('c6-k12-n8192-ru6',        8192, 4320,  2, 12, 6.000, 'f32', 0, 400, 0),
    ('c6-k31-n8192-ru6',        8192, 4320,  2, 31, 6.000, 'f32', 0, 400, 0),
    ('c6-k12-n8192-dense',      8192, 4320,  2, 12, 2.000, 'f32', 0, 4,   0),
    ('c6-k12-n8192-r0126',      8192, 4320,  2, 12, 0.126, 'f32', 0, 400, 0),
    ('c6-k9-n8192-ru6',         8192, 4320,  2,  9, 6.000, 'f32', 0, 400, 0),
    ('c6-k16-n8192-ignoff',     8192, 4320,  2, 16, 6.000, 'f32', 0, 400, 0),
    ('c6-k12-n6000-ru6',        6000, 4320,  2, 12, 6.000, 'f32', 0, 400, 0),
    ('nohit-k12-n8192',         8192, 4320,  2, 12, 6.000, 'f32', 0, 400, 1),
    ('n8off-k12-n6003',         6003, 4320,  2, 12, 6.000, 'f32', 0, 400, 0),
    ('n8off-k31-n7001',         7001, 4320,  2, 31, 6.000, 'f32', 0, 400, 0),
]
SMOKE = ALL23[:1]
# 主控要的覆盖矩阵（第 11 字段 = same：True ⇒ 查询集与点集同一份 ⇒ y == x）
COVER = [
    ('c6-k12-n8192-r0',         8192, 4320,  2, 12, 0.000, 'f32', 0, 400, 0, 0),
    ('c6-k32-n8192',            8192, 4320,  2, 32, 6.000, 'f32', 0, 400, 0, 0),
    ('c6-k12-dense-nh_gt_k',    8192, 4320,  2, 12, 40.00, 'f32', 0, 400, 0),
    ('c6-k12-sparse-nh0',       8192, 4320,  2, 12, 0.100, 'f32', 0, 400, 0),
    ('c6-k12-n6003',            6003, 4320,  2, 12, 6.000, 'f32', 0, 400, 0),
]
# same=True（y == x）要求 n == m ⇒ 单独一组、只在 bn=1 上跑（bn=3 时 qa 不保证 4 对齐）
COVER_SAME = [
    ('c6-k12-n8192-same',       8192, 8192,  2, 12, 6.000, 'f32', 0, 400, 0, 1),
    ('c6-k12-n8192-same-ign',   8192, 8192,  2, 12, 6.000, 'f32', 1, 400, 0, 1),
    ('c6-k31-n8192-same',       8192, 8192,  2, 31, 6.000, 'f32', 0, 400, 0, 1),
]
BNS = (1, 3)


def build_tu(pkg, tag, bnv_relax=True, arm_ret_true=False, dbg_print=False, force_c6=False,
             force_probe=False, drop_probe_gate=False, relax_align=False):
    drv = '\n'.join(l for l in io.open(ab.DRV, encoding='utf-8').read().split('\n')
                    if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX 锚点失效: %s' % old[:50]
        drv = drv.replace(old, new)
    if force_c6:
        A40 = '    if (bn == 40 && !av[0].seg) {'
        assert drv.count(A40) == 1, 'bn40 锚点 %d' % drv.count(A40)
        drv = drv.replace(A40, '    if (false && bn == 40 && !av[0].seg) {   // TEST-ONLY')
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in rs.INJ:
        assert core.count(old) == 1, '%s: INJ 锚点 %d 次' % (pkg, core.count(old))
        core = core.replace(old, new)
    # [v2254] 包里已经删掉 `bnv != 40`（真机复盘后放宽入口）⇒ 本地放宽变成幂等操作
    NB_LINE = '    if (bnv < 1 || bidv < 0 || bidv >= bnv) { return false; }'
    if bnv_relax:
        if core.count(BNGATE) == 1:
            core = core.replace(BNGATE, NB_LINE)
        elif core.count(NB_LINE) == 1:
            pass
        else:
            pass   # [v2270] v2265+ 已无 bnv 门（两侧都 0 次）=> 放宽为幂等空操作
    else:
        assert core.count(BNGATE) == 1 or core.count(NB_LINE) == 1, 'bnv 门锚点失效'
    # [v2261 诊断] 判题机 `SetTiling` 里 `args_.probe = !gate322`，而 gate322 的第一个合取项是
    #   `(bx>1 || by>1)` ⇒ 单批（c6 的 bx=by=1）时恒假 ⇒ `a.probe` 恒真 ⇒ 臂的 `|| a.probe` 恒拒绝。
    #   本地桩把 probe 硬编码成 0，所以本地永远 40/40 进（这正是 T78/T83/T84 三次逐 µs 相同的根因）。
    if force_probe:
        PA = 'args_.probe = !gate322;'
        assert core.count(PA) == 1, 'probe 赋值锚点 %d' % core.count(PA)
        core = core.replace(PA, 'args_.probe = 1;   /* TEST-ONLY: 模拟判题机单批 */')
    if drop_probe_gate:
        PG = 'if (a.seg || a.bx != 1 || a.by != 1 || a.probe) { return false; }'
        assert core.count(PG) == 1, 'probe 门锚点 %d' % core.count(PG)
        core = core.replace(PG, 'if (a.seg || a.bx != 1 || a.by != 1) { return false; }')
    if relax_align:
        iaa = core.index('bool RadiusGlobalCSR')
        head6, fnc6 = core[:iaa], core[iaa:]
        L6 = fnc6.split('\n')
        h6 = [i for i, l in enumerate(L6) if 'a.o0) & 63u' in l]
        assert len(h6) == 1, 'o0 64B 锚点 %d' % len(h6)
        i6 = h6[0]
        assert 'a.o1) & 63u' in L6[i6 + 1], 'o1 64B 锚点失配'
        L6[i6] = L6[i6].replace('& 63u', '& 31u')
        L6[i6 + 1] = L6[i6 + 1].replace('& 63u', '& 31u')
        core = head6 + '\n'.join(L6)
    # [v2270] v2265+ 里臂改名 RadiusGlobalCSR，对齐门改成 (uint64_t)a.o0/o1 & 63u。
    # 桩缓冲不是 64 B 对齐 ⇒ 只在测试 TU 里放行这两道；包与真机门不动。
    ia = core.index('bool RadiusGlobalCSR')
    headc, fnc = core[:ia], core[ia:]
    for g in ('    if (((uint64_t)a.o0 & 63u) != 0ull) { return false; }',
              '    if (((uint64_t)a.o1 & 63u) != 0ull) { return false; }'):
        assert fnc.count(g) == 1, '对齐门锚点 %d' % fnc.count(g)
        fnc = fnc.replace(g, '    // TEST-ONLY: 桩缓冲非 64 B 对齐，跳过此门（包内保留）')
    core = headc + fnc
    # [v2270 probe] 只进测试 TU：统计合并臂批次数与回退次数
    _p1 = '                    bool kwCont = false;'
    assert core.count(_p1) == 1, 'kwCont 锚点 %d' % core.count(_p1)
    core = core.replace(_p1, _p1 + '\n'
        '                    if (kW && (!kScal)) { fprintf(stderr, "KWBATCH\\n"); }')
    _p2 = '                                kwCont = false; break;'
    assert core.count(_p2) == 1, 'kwfall 锚点 %d' % core.count(_p2)
    core = core.replace(_p2, '                                fprintf(stderr, "KWFALL\\n"); ' + _p2.strip())
    if dbg_print:
        # 只在测试 TU 里注入：内核自己的桶界 / 每查询窗口 / 每块命中数（与 Python 模型对账）
        a1 = '        of[4] = dcur;'
        assert core.count(a1) == 1, 'OF 锚点 %d' % core.count(a1)
        core = core.replace(a1, a1 + '\n        { static int _pr = 0; if (_pr < 2) { ++_pr;'
                                   '\n          fprintf(stderr, "OFDBG %d %d %d %d %d cA=%d c1=%.4f c2=%.4f c3=%.4f xs=%.4f..%.4f\\n",'
                                   '\n                  of[0], of[1], of[2], of[3], of[4], cA, c1, c2, c3, xs0, xs1); } }')
        a2 = '            const int32_t lo = of[b0], hi = of[b1 + 1];'
        assert core.count(a2) == 1, 'LO 锚点 %d' % core.count(a2)
        core = core.replace(a2, a2 + '\n            { if (qi < 40) { fprintf(stderr, "QDBG qi=%d b=%d,%d lo=%d hi=%d\\n",'
                                     '\n              (int)qi, b0, b1, lo, hi); } }')
        a3 = '                const int32_t nh = (int32_t)sel;'
        assert core.count(a3) == 1, 'NH 锚点 %d' % core.count(a3)
        core = core.replace(a3, a3 + '\n                { if (qi < 40) { fprintf(stderr, "HDBG qi=%d bs=%d ln=%d nh=%d\\n",'
                                     '\n                  (int)qi, bs, ln, (int)sel); } }')
        a4 = '        { static int _pr = 0; if (_pr < 2) { ++_pr;'
        assert core.count(a4) == 1, 'POOL 锚点 %d' % core.count(a4)
        core = core.replace(a4, '        { if (n32 == 8192) { fprintf(stderr, "POOLX");'
                                '\n            for (int32_t _i = 0; _i < of[4]; ++_i) { fprintf(stderr, " %.9g", (double)s0x.GetValue((uint32_t)_i)); }'
                                '\n            fprintf(stderr, "\\nPOOLJ");'
                                '\n            for (int32_t _i = 0; _i < of[4]; ++_i) { fprintf(stderr, " %d", (int)(s0j.GetValue((uint32_t)_i) >> 2)); }'
                                '\n            fprintf(stderr, "\\n"); } }\n' + a4)
        # 装载后的 s0x / s0j（毒尾之前），用于区分"装载坏"还是"二分坏"
        a5 = '    for (int32_t t = n32; t < n8; ++t) { s0x.SetValue((uint32_t)t, 1.0e30f); s0j.SetValue((uint32_t)t, 0); }'
        assert core.count(a5) == 1, 'LOAD 锚点 %d' % core.count(a5)
        core = core.replace(a5, '    if (n32 == 8192) { fprintf(stderr, "LOADX");'
                                '\n        for (int32_t _i = 0; _i < n32; ++_i) { fprintf(stderr, " %.9g", (double)s0x.GetValue((uint32_t)_i)); }'
                                '\n        fprintf(stderr, "\\nLOADJ");'
                                '\n        for (int32_t _i = 0; _i < n32; ++_i) { fprintf(stderr, " %d", (int)(s0j.GetValue((uint32_t)_i) >> 2)); }'
                                '\n        fprintf(stderr, "\\n"); }\n' + a5)
        # level 0 之后的 p1x（尚未被哨兵覆盖前）
        a6 = '    Duplicate(s0x, 1.0e30f, (uint32_t)capP);'
        assert core.count(a6) == 1, 'P1 锚点 %d' % core.count(a6)
        core = core.replace(a6, '    if (n32 == 8192) { fprintf(stderr, "P1X");'
                                '\n        for (int32_t _i = 0; _i < n32; ++_i) { fprintf(stderr, " %.9g", (double)p1x.GetValue((uint32_t)_i)); }'
                                '\n        fprintf(stderr, "\\nP1J");'
                                '\n        for (int32_t _i = 0; _i < n32; ++_i) { fprintf(stderr, " %d", (int)(p1j.GetValue((uint32_t)_i) >> 2)); }'
                                '\n        fprintf(stderr, "\\n"); }\n' + a6)
    if arm_ret_true:
        assert core.count(NQ) == 1
        core = core.replace(
            NQ,
            NQ + '\n    { ++g_c6_canary; __gm__ int64_t *pp = reinterpret_cast<__gm__ int64_t *>(a.o0);'
                 '\n      pp[0] = -999999LL; }   // REACH：写哨兵后立刻退，不回落'
                 '\n    return true;')
        assert core.count(ARMHEAD) == 1
        core = core.replace(ARMHEAD, 'static long long g_c6_canary = 0;\n' + ARMHEAD)
    # 驱动层：先试新臂
    assert drv.count(RUNONE) == 2, 'RunRange 调用点 %d' % drv.count(RUNONE)
    drv = drv.replace(RUNONE, 'C6Run<DD, FP16>(av[(size_t)bid])')
    drv = WRAP + drv
    parts = [
        '// 自动生成，勿手改（build/v2260_merge/run_fix.py） pkg=%s%s'
        % (pkg, ' REACH' if arm_ret_true else ''),
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        rs.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', rs.SHIMBASE, rs.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, rs.RUNTIME, drv + rs.DUMP,
    ]
    os.makedirs(OUTD, exist_ok=True)
    tu = os.path.join(OUTD, '_tu_%s%s.cpp' % (pkg, tag))
    exe = os.path.join(OUTD, '_%s%s.exe' % (pkg, tag))
    io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s%s' % (pkg, tag))
    print('[%s%s] 编译 OK %.2f s' % (pkg, tag, time.monotonic() - t0))
    return exe


def run(srcpkg, tag, cases, want, arm_ret_true=False, dbg_print=False, force_c6=False, bns=None,
        force_probe=False, drop_probe_gate=False, relax_align=False):
    exe = build_tu(srcpkg, tag, bnv_relax=True, arm_ret_true=arm_ret_true, dbg_print=dbg_print,
                    force_c6=force_c6, force_probe=force_probe, drop_probe_gate=drop_probe_gate,
                    relax_align=relax_align)
    bns = BNS if bns is None else bns
    npass = nfail = 0
    for cs in cases:
        (name, n, m, d, k, r, dt, ign, hf, nhit) = cs[:10]
        sameF = bool(cs[10]) if len(cs) > 10 else False
        c = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                       seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                       nohit=bool(nhit), same=sameF, bx=1, by=1, half=hf)[1]
        for bn in bns:
            out = os.path.join(OUTD, 'F36_%s_%s_b%d.txt' % (tag.strip('_'), name, bn))
            raw, err = ab.run(exe, c, out, bn)
            for ln in (err or '').split('\n'):
                if dbg_print or 'C6DBG' in ln or 'CANARY' in ln or 'KW' in ln:
                    print('   stderr: %s' % ln.strip())
            if err:
                _b = err.count('KWBATCH'); _f = err.count('KWFALL')
                print('   KWSTAT batch=%d fall=%d' % (_b, _f))
            if raw is None:
                print('%-22s b%-2d  CRASH  %s' % (name, bn, (err or '')[-140:]))
                nfail += 1
                continue
            rr = rs.cmp_gold(raw, c)
            ok = bool(rr[0])
            print('%-22s b%-2d  %s  %s' % (name, bn, 'PASS' if ok else 'FAIL',
                                           '' if ok else (str(rr[2])[:220] or str(rr[1])[:100])))
            npass += 1 if ok else 0
            nfail += 0 if ok else 1
    tot = len(cases) * len(bns)
    print('---- %s%s：PASS=%d FAIL=%d / %d  期望=%s' % (srcpkg, ' REACH' if arm_ret_true else '',
                                                    npass, nfail, tot, want))
    return 0 if ((nfail == 0) if want == 'pass' else (npass == 0)) else 1


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else 'smoke'
    if mode == 'reach':
        return run('v2260-c5c6-combo', '_v60r', SMOKE, 'fail', arm_ret_true=True)
    if mode == 'smoke':
        return run('v2260-c5c6-combo', '_v60s', SMOKE, 'pass')
    if mode == 'fix':
        return run('v2260-c5c6-combo', '_v60t', ALL23, 'pass')
    if mode == 'dbg':
        return run('v2260-c5c6-combo', '_v60d', SMOKE, 'pass', dbg_print=True)
    if mode == 'cover':
        r1 = run('v2260-c5c6-combo', '_v60v', COVER_SAME, 'pass', bns=(1,))
        r2 = run('v2260-c5c6-combo', '_v60v', COVER, 'pass', force_c6=True, bns=(1, 3, 40))
        return 0 if (r1 == 0 and r2 == 0) else 1
    if mode == 'negctl':
        return run('v2228-c6-newfam', '_v60n', ALL23, 'fail')
    print('mode? reach|smoke|fix|cover|negctl|dbg')
    return 2


if __name__ == '__main__':
    sys.exit(main())

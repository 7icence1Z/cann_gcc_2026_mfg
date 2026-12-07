# -*- coding: utf-8 -*-
"""[v2524-c6seg] 活性证据探针：把 `-DV2524_C6SEG_PROBE` 打开编译，跑 c6 形状（bn=40），
打印段数 / 段级预填次数 / 标量补丁次数 / DataCopyPad 发数，并断言
`段级预填次数 == 段数` 且 `补丁次数 == 命中数`。

做法与 `build/v2202_suite/run_suite.py::build_exe` 完全同款（同 `ab.SIM.extract_core`、同 shim、
同驱动），只多两处：① g++ 加 `-DV2524_C6SEG_PROBE`；② TU 尾部追加一个静态对象，
在进程退出时把内核里的静态计数器打到 stderr（不改驱动、不改 run_suite）。

用法：python -B build/c6res2/v2524_probe.py [包名] [case名] [bn]
"""
import io
import os
import subprocess
import sys
import time

sys.stdout.reconfigure(encoding='utf-8')

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.join(ROOT, 'build', 'v2202_suite')
sys.path.insert(0, HERE)
import run_suite as rs                                    # noqa: E402
ab = rs.ab                                                # noqa: E402  (run_suite 已经把它导进来)

REPORTER = r'''
#include <cstdio>
#ifdef V2524_C6SEG_PROBE
struct V2524Reporter {
    ~V2524Reporter() {
        std::fprintf(stderr,
            "P2524 launch=%lld seg=%lld prefill=%lld patch=%lld nh=%lld trunc=%lld dcp=%lld queries=%lld\n",
            g_v2524_launch, g_v2524_seg, g_v2524_prefill, g_v2524_patch,
            g_v2524_nh, g_v2524_trunc, g_v2524_dcp, g_v2524_queries);
        std::fprintf(stderr, "P2524CHK prefill_eq_seg=%d patch_eq_nh=%d launch_gt0=%d\n",
            (g_v2524_prefill == g_v2524_seg) ? 1 : 0,
            (g_v2524_patch == g_v2524_nh) ? 1 : 0,
            (g_v2524_launch > 0) ? 1 : 0);
    }
} g_v2524_reporter;
#endif
'''


def build_exe_probe(pkg, tag='_probe'):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX 锚点不唯一/不存在: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in rs.INJ:
        assert core.count(old) == 1, '%s: 插桩锚点命中 %d 次: %s' % (pkg, core.count(old), old[:70])
        core = core.replace(old, new)
    parts = [
        '// 自动生成，勿手改（build/c6res2/v2524_probe.py）  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        rs.DECL,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1',
        rs.SHIMBASE, rs.SHIMTXT,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core,
        rs.RUNTIME,
        drv + rs.DUMP,
        REPORTER,
    ]
    tu = os.path.join(rs.OUTD, '_tu_%s%s.cpp' % (pkg, tag))
    exe = os.path.join(rs.OUTD, '_%s%s.exe' % (pkg, tag))
    os.makedirs(rs.OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-DV2524_C6SEG_PROBE',
                        '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    dt = time.monotonic() - t0
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % pkg)
    print('编译: OK  %.2f s  %s' % (dt, os.path.basename(exe)))
    return exe


def _parse(err):
    got = {}
    for ln in (err or '').split('\n'):
        if ln.startswith('P2524CHK ') or ln.startswith('P2524 '):
            for it in ln.split(' ', 1)[1].split():
                kv = it.split('=', 1)
                if len(kv) == 2:
                    got[kv[0]] = kv[1]
    return got


def run_all(pkg):
    """对全部 34 用例 × 其自带 bns 跑一遍，统计**本臂真实进入次数**（盲点第 20 条）。"""
    import zlib
    exe = build_exe_probe(pkg, '_all')
    ncase = 0
    hit = 0
    print('%-26s %4s %5s %5s %6s %6s %6s %6s  %s'
          % ('case', 'bn', 'n', 'k', 'launch', 'seg', 'prefill', 'patch', 'verdict'))
    print('-' * 104)
    for spec in rs.CASES:
        name, n, m, d, k, r, dt_, ign, same, hf, bx, by, bns = spec
        c = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt_,
                       seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                       nohit=(name == 'nohit-d2k8-f32'), same=same,
                       bx=bx, by=by, half=hf)[1]
        for bn in bns:
            ncase += 1
            out = os.path.join(rs.OUTD, '%s_%s_b%d_all.txt' % (pkg, name, bn))
            raw, err = ab.run(exe, c, out, bn)
            got = _parse(err)
            ok = None
            try:
                ok = rs.cmp_gold(raw, c)[0] if raw is not None else False
            except Exception:                             # noqa: BLE001
                ok = False
            if got.get('launch', '0') != '0':
                hit += 1
            chk = ''
            if got.get('launch', '0') != '0':
                chk = 'prefill==seg:%s patch==nh:%s'
                chk = chk % (got.get('prefill_eq_seg'), got.get('patch_eq_nh'))
            print('%-26s %4d %5d %5d %6s %6s %6s %6s  %s %s'
                  % (name, bn, n, k, got.get('launch', '-'), got.get('seg', '-'),
                     got.get('prefill', '-'), got.get('patch', '-'),
                     'PASS' if ok else 'FAIL', chk))
    print('-' * 104)
    print('用例 %d 次；本臂 launch>0 的 %d 次' % (ncase, hit))
    print('RESULT: %s' % ('PASS（本臂在本地被真实覆盖）' if hit else
                          '无覆盖 —— 34/34 对这条机制等于零信息，必须靠 bn=40 真形状'))
    return 0 if hit else 3


def run_c6real(pkg, bn=40, n=1960, m=4315, k=32, r=0.126):
    """**c6 真实档**：`D=2 / FP32 / k=32 / 单批(!seg) / n≈1960 / bn=40`。
    34 用例里唯一覆盖本臂的那条是 `k=8, r=6.0`（稠密），**不是判题形状** ⇒ 这条补上形状覆盖。"""
    exe = build_exe_probe(pkg, '_c6real')
    c = ab.case_of('c6real-d2k32-f32', n, m, 2, k, r, ign=False, dtype='f32',
                   seed=9973, nohit=False, same=False, bx=1, by=1, half=400)[1]
    print('用例 c6real-d2k32-f32  n=%d m=%d D=2 k=%d r=%s f32 单批  bn=%d' % (n, m, k, r, bn))
    out = os.path.join(rs.OUTD, '%s_c6real_b%d.txt' % (pkg, bn))
    t0 = time.monotonic()
    raw, err = ab.run(exe, c, out, bn)
    print('运行: %.3f s  输出=%s' % (time.monotonic() - t0, 'None' if raw is None else '%d token' % len(raw)))
    if raw is None:
        print('!! 崩溃: %s' % (err or '')[-500:])
    ok = False
    try:
        ok = rs.cmp_gold(raw, c)[0] if raw is not None else False
    except Exception as e:                                # noqa: BLE001
        print('cmp_gold 失败: %r' % (e,))
    got = _parse(err)
    print('对拍: %s' % ('PASS' if ok else 'FAIL'))
    if not got:
        print('!! 探针没有输出（本臂没进，或 -D 没生效）')
        print((err or '')[-1200:])
        return 2
    for kk in ['launch', 'seg', 'prefill', 'patch', 'nh', 'trunc', 'dcp', 'queries']:
        print('  %-9s %s' % (kk, got.get(kk, '?')))
    print('  派生: 每段预填 %s / 每段补丁 %s / **每查询补丁 %s** / 每查询向量 op 1 条(GatherMask)'
          % (_div(got.get('prefill'), got.get('seg')), _div(got.get('patch'), got.get('seg')),
             _div(got.get('patch'), got.get('queries'))))
    print('  断言: prefill==seg ⇒ %s ; patch==nh ⇒ %s ; launch>0 ⇒ %s'
          % (got.get('prefill_eq_seg'), got.get('patch_eq_nh'), got.get('launch_gt0')))
    good = (got.get('prefill_eq_seg') == '1' and got.get('patch_eq_nh') == '1'
            and got.get('launch_gt0') == '1' and ok)
    print('RESULT: %s' % ('PASS' if good else 'FAIL'))
    return 0 if good else 1


def run_sweep(pkg):
    """同一份二进制扫 (n, k, bn)：定位 `RadiusTile4Scan` 的**进臂闸**到底卡哪个变量。"""
    exe = build_exe_probe(pkg, '_sweep')
    print('%-6s %-7s %-6s %-4s %-4s %-8s %-8s %-7s %s'
          % ('n', 'm', 'r', 'k', 'bn', 'launch', 'seg', 'patch', '对拍'))
    print('-' * 78)
    for (n, m, k, bn) in ((4096, 15232, 32, 40), (4096, 15232, 32, 1),
                          (1960, 4315, 32, 40), (4096, 4315, 32, 40)):
        for r in (0.126, 6.0):
            c = ab.case_of('sw', n, m, 2, k, r, ign=False, dtype='f32',
                           seed=9973, nohit=False, same=False, bx=1, by=1, half=400)[1]
            out = os.path.join(rs.OUTD, '%s_sw3_%d_%d_%d_%g.txt' % (pkg, n, m, bn, r))
            raw, err = ab.run(exe, c, out, bn)
            got = _parse(err)
            ok = False
            try:
                ok = rs.cmp_gold(raw, c)[0] if raw is not None else False
            except Exception:                          # noqa: BLE001
                ok = False
            print('%-6d %-7d %-6g %-4d %-4d %-8s %-8s %-7s %s'
                  % (n, m, r, k, bn, got.get('launch', '-'), got.get('seg', '-'),
                     got.get('patch', '-'), 'PASS' if ok else 'FAIL'))
    return 0


TRACE_A = 'if (n < 1024 || n > 65536) { return false; }'
TRACE_B = 'if (tailCap <= SEQB + 4u * (PST * 4u + MST)) { return false; }'
TRACE_TXT = ('if (true) { std::fprintf(stderr, "TR in n=%lld m=%lld k=%lld nq=%lld seg=%d bx=%lld by=%lld '
             'head=%lld n0=%lld qs0=%lld qs1=%lld a0=%lld b0=%lld a1=%lld b1=%lld ***\\n", '
             '(long long)n, (long long)a.m, (long long)kk, (long long)nq, (int)a.seg, '
             '(long long)a.bx, (long long)a.by, (long long)a.head, (long long)a.n0, '
             '(long long)qs0, (long long)qs1, (long long)a0, (long long)b0, (long long)a1, (long long)b1); }\n')


ALIGN_X = False
BYPASS_ALIGN = {'g11_x': True, 'g12_y': True, 'g13_o0': True, 'g14_o1': True}

TRACE_GATES = [
    ('g01_n', 'if (n < 1024 || n > 65536) { return false; }'),
    ('g02_kk', 'if (kk < 8 || kk > 512 || ((kk & 7) != 0)) { return false; }'),
    ('g03_nq', 'if (nq < 1) { return false; }'),
    ('g04_seg', 'if (a.seg || a.ignSame) { return false; }'),
    ('g05_bxby', 'if (a.bx != 1 || a.by != 1) { return false; }'),
    ('g06_head', 'if (a.head != 0 || a.n0 != 0) { return false; }'),
    ('g07_r2', 'if (!(a.r > 0.0f) || !(a.r2 > 0.0f) || !(a.r2 <= 3.4e38f)) { return false; }'),
    ('g08_m', 'if (a.m <= 0 || a.m > 16777215) { return false; }'),
    ('g09_range', 'if (!(a0 <= sbase && b0 >= sbase + nslot && a1 <= sbase && b1 >= sbase + nslot)) { return false; }'),
    ('g10_align', 'if (((sbase * 8) & 31) != 0 || ((nslot * 8) & 31) != 0) { return false; }'),
    ('g11_x', 'if ((reinterpret_cast<uint64_t>(a.x) & 31u) != 0) { return false; }'),
    ('g12_y', 'if ((reinterpret_cast<uint64_t>(a.y) & 31u) != 0) { return false; }'),
    ('g13_o0', 'if ((reinterpret_cast<uint64_t>(a.o0) & 31u) != 0) { return false; }'),
    ('g14_o1', 'if ((reinterpret_cast<uint64_t>(a.o1) & 31u) != 0) { return false; }'),
    ('g15_qchunk', 'if (qchunk < 4) { return false; }                // `kk > 512` 已挡，这里是兜底'),
    ('g16_kk32', 'if (kk > 32) { return false; }'),
    ('g17_tail', 'if (tailCap <= SEQB + 4u * (PST * 4u + MST)) { return false; }'),
]


def run_trace(pkg):
    """不改包，只在**内存里的 TU 文本**上插打印：定位 `RadiusTile4Scan` 到底卡哪个闸。"""
    import io as _io
    orig = build_exe_probe
    calls = {'n': 0}

    def patched(core):                                    # 由 build_exe_probe 内部调用
        pass

    # 直接复用 build_exe_probe 的流程，但先把 extract_core 换成带插桩的版本
    real_extract = ab.SIM.extract_core

    def extract_traced(path):
        core = real_extract(path)
        assert core.count(TRACE_A) == 1, 'TRACE_A 锚点 %d 次' % core.count(TRACE_A)
        core = core.replace(TRACE_A, TRACE_TXT + TRACE_A)
        for tag, needle in TRACE_GATES:
            n0 = core.count(needle)
            assert n0 == 1, '闸门 %s 锚点 %d 次' % (tag, n0)
            assert '{ return false; }' in needle, tag
            if ALIGN_X and BYPASS_ALIGN.get(tag):
                # 真机 GM 基址 512 B 对齐；本机 g++ 仿真的 malloc 不保证 ⇒ 这道闸只在仿真里误杀。
                # 探针 TU 里放行，**不改包**（包里的闸原样在）。
                body = needle.replace(
                    '{ return false; }',
                    '{ /* BypassedAlign: 真机 512 B 对齐，仿真分配器不保证 */ }')
            else:
                body = needle.replace(
                    '{ return false; }',
                    '{ std::fprintf(stderr, "TR bail %s ***\\n"); return false; }' % tag)
            core = core.replace(needle, body)
        return core
        return core

    ab.SIM.extract_core = extract_traced
    try:
        exe = build_exe_probe(pkg, '_trace')
    finally:
        ab.SIM.extract_core = real_extract
    for (n, m, k, bn, r) in ((4097, 33, 8, 1, 6.0), (1960, 4315, 32, 40, 6.0),
                             (1960, 4315, 32, 1, 6.0), (2048, 512, 32, 1, 6.0)):
        c = ab.case_of('tr', n, m, 2, k, r, ign=False, dtype='f32', seed=9973,
                       nohit=False, same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(rs.OUTD, '%s_tr_%d_%d_%d.txt' % (pkg, n, k, bn))
        raw, err = ab.run(exe, c, out, bn)
        got = _parse(err)
        tr = [l for l in (err or '').split('\n') if l.startswith('TR ')]
        print('n=%-5d m=%-6d k=%-3d bn=%-3d r=%-5g launch=%-3s seg=%-4s patch=%-5s'
              % (n, m, k, bn, r, got.get('launch', '-'), got.get('seg', '-'), got.get('patch', '-')))
        for l in tr[:6]:
            print('    %s' % l)
        if not tr:
            print('    （没到 gate1：更早的闸就 return false 了）')
    return 0


def main(argv):
    pkg = argv[1] if len(argv) > 1 else 'v2524-c6seg'
    want = argv[2] if len(argv) > 2 else 'c6-d2k8-f32'
    bn = int(argv[3]) if len(argv) > 3 else 40
    if want == 'ALL':
        return run_all(pkg)
    if want == 'C6REALX':
        return run_c6realx(pkg)
    if want == 'TRACE':
        return run_trace(pkg)
    if want == 'SWEEP':
        return run_sweep(pkg)
    if want == 'C6REAL':
        return run_c6real(pkg, bn)
    spec = None
    for s in rs.CASES:
        if s[0] == want:
            spec = s
            break
    if spec is None:
        raise SystemExit('用例不存在: %s（可选：%s）' % (want, ' '.join(s[0] for s in rs.CASES[:12])))
    name, n, m, d, k, r, dt_, ign, same, hf, bx, by, _bns = spec
    c = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt_,
                   seed=(__import__('zlib').crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                   nohit=False, same=same, bx=bx, by=by, half=hf)[1]
    print('用例 %s  n=%d m=%d D=%d k=%d r=%s dt=%s ign=%d same=%d bx=%d by=%d  bn=%d'
          % (name, n, m, d, k, r, dt_, ign, same, bx, by, bn))
    exe = build_exe_probe(pkg)
    out = os.path.join(rs.OUTD, '%s_%s_b%d_probe.txt' % (pkg, name, bn))
    t0 = time.monotonic()
    raw, err = ab.run(exe, c, out, bn)
    print('运行: %.3f s  输出=%s' % (time.monotonic() - t0, 'None' if raw is None else '%d token' % len(raw)))
    if raw is None:
        print('!! 崩溃: %s' % (err or '')[-400:])

    # 与朴素全量扫 golden 对拍（证明带探针编译的二进制**结果仍然正确**）
    ok = msg = None
    try:
        ok, msg, _det = rs.cmp_gold(raw, c)
    except Exception as e:                                # noqa: BLE001
        msg = 'cmp_gold 失败: %r' % (e,)
    print('对拍: %s  %s' % ('PASS' if ok else 'FAIL', (msg or '')[:200]))

    got = {}
    for ln in (err or '').split('\n'):
        if ln.startswith('P2524CHK ') or ln.startswith('P2524 '):
            for it in ln.split(' ', 1)[1].split():
                kv = it.split('=', 1)
                if len(kv) == 2:
                    got[kv[0]] = kv[1]
    if not got:
        print('!! 探针没有输出（说明本臂一次都没进，或 -D 没生效）')
        print((err or '')[-1500:])
        return 2
    keys = ['launch', 'seg', 'prefill', 'patch', 'nh', 'trunc', 'dcp', 'queries']
    print('-' * 96)
    print('活性证据（[模型] 本机 g++ 仿真，非真机）：')
    for kk in keys:
        print('  %-9s %s' % (kk, got.get(kk, '?')))
    print('  派生: 每段预填 %s 次 / 每段补丁 %s 次 / 每查询补丁 %s 次 / 每查询向量 op(GatherMask) 1 条'
          % (_div(got.get('prefill'), got.get('seg')), _div(got.get('patch'), got.get('seg')),
             _div(got.get('patch'), got.get('queries'))))
    print('  断言: prefill==seg ⇒ %s ; patch==nh ⇒ %s ; launch>0 ⇒ %s'
          % (got.get('prefill_eq_seg'), got.get('patch_eq_nh'), got.get('launch_gt0')))
    good = (got.get('prefill_eq_seg') == '1' and got.get('patch_eq_nh') == '1'
            and got.get('launch_gt0') == '1' and ok)
    print('RESULT: %s' % ('PASS' if good else 'FAIL'))
    return 0 if good else 1


def _div(a, b):
    try:
        a = float(a)
        b = float(b)
        return ('%.3f' % (a / b)) if b else '?'
    except (TypeError, ValueError):
        return '?'


def run_c6realx(pkg):
    """c6 真实档 + 对齐闸放行：n=1960 m=4315 D=2 k=32 FP32 单批 bn=40。
    只放行 a.x/a.y/a.o0/a.o1 与 31 的四道（真机 GM 基址 512 B 对齐，本机 g++ 仿真不保证），
    其余 13 道闸全部原样保留。"""
    global ALIGN_X
    ALIGN_X = True
    real_extract = ab.SIM.extract_core

    def extract_traced(path):
        core = real_extract(path)
        for tag, needle in TRACE_GATES:
            assert core.count(needle) == 1, tag
            if BYPASS_ALIGN.get(tag):
                body = needle.replace('{ return false; }', '{ /* BypassedAlign */ }')
                core = core.replace(needle, body)
        return core

    ab.SIM.extract_core = extract_traced
    try:
        exe = build_exe_probe(pkg, '_c6realx')
    finally:
        ab.SIM.extract_core = real_extract
    rc = 0
    for bn in (40, 1):
        c = ab.case_of('c6real-d2k32-f32', 1960, 4315, 2, 32, 6.0, ign=False, dtype='f32',
                       seed=9973, nohit=False, same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(rs.OUTD, '%s_c6realx_b%d.txt' % (pkg, bn))
        print('=== c6realx  n=1960 m=4315 k=32 D=2 f32 !seg  bn=%d ===' % bn)
        raw, err = ab.run(exe, c, out, bn)
        ok = False
        try:
            ok = rs.cmp_gold(raw, c)[0] if raw is not None else False
        except Exception as e:                             # noqa: BLE001
            print('cmp err %r' % (e,))
        got = _parse(err)
        for kk in ('launch', 'seg', 'prefill', 'patch', 'nh', 'trunc', 'dcp', 'queries'):
            print('  %-9s %s' % (kk, got.get(kk, '?')))
        print('  派生: 每段预填 %s / 每段补丁 %s / 每查询补丁 %s'
              % (_div(got.get('prefill'), got.get('seg')), _div(got.get('patch'), got.get('seg')),
                 _div(got.get('patch'), got.get('queries'))))
        print('  断言 prefill==seg => %s ; patch==nh => %s ; launch>0 => %s ; 对拍 %s'
              % (got.get('prefill_eq_seg'), got.get('patch_eq_nh'), got.get('launch_gt0'),
                 'PASS' if ok else 'FAIL'))
        good = (got.get('prefill_eq_seg') == '1' and got.get('patch_eq_nh') == '1'
                and got.get('launch_gt0') == '1' and ok)
        print('  RESULT: %s' % ('PASS' if good else 'FAIL'))
        if not good:
            rc = 1
    return rc


if __name__ == '__main__':
    sys.exit(main(sys.argv))

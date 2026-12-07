# -*- coding: utf-8 -*-
"""探针：`RadiusQueryCells` 的入口闸为什么拒（只给本地诊断，不是门禁）。

把 L1911-1913 的合取闸拆成逐位计数器 + 记 `b0/slots`，再数 `spread` 与真正进臂。

用法: python -X utf8 -B build/v1942_cellsnovs/probe_why.py <half> <r> [m] [n]
"""
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
PKG = 'v1942-cells-novs'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')

import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, '_probe')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case.txt')

INSERT = '''
static long long w_gate=0,w_m=0,w_n=0,w_k=0,w_r=0,w_al=0,w_ab=0,w_b0=0,w_sl=0,w_spread=0,w_enter=0,w_call=0;
static long long g_rows_calls=0,g_size_sum=0,g_ent=0,g_nq=0,g_flush=0;
static long long g_probe=0,g_mx=0,g_mid=0,g_bad=0,g_slab=0,g_cap=0,g_pk=0,g_cnt=0,g_all=0;
'''
GATE = ('    if (a.m<512 || a.m>65536 || a.n<1024 || a.n>0x1000000 || a.k<=0 || (a.k&7) ||\n'
        '        !(a.r>0.0f) || !(a.r2<=3.402823466e38f) || (reinterpret_cast<uint64_t>(a.o0)&63u) ||\n'
        '        a0!=0 || a1!=0 || b0<slots || b1<slots) { return false; }')
GATE_X = ('    if (a.m<512 || a.m>65536 || a.n<1024 || a.n>0x1000000 || a.k<=0 || (a.k&7) ||\n'
          '        !(a.r>0.0f) || !(a.r2<=3.402823466e38f) || (reinterpret_cast<uint64_t>(a.o0)&63u) ||\n'
          '        a0!=0 || a1!=0 || b0<slots || b1<slots) { ++w_gate;'
          ' w_m=(int)(a.m<512||a.m>65536); w_n=(int)(a.n<1024||a.n>0x1000000);'
          ' w_k=(int)(a.k<=0||(a.k&7)); w_r=(int)(!(a.r>0.0f)||!(a.r2<=3.402823466e38f));'
          ' w_al=(int)((reinterpret_cast<uint64_t>(a.o0)&63u)!=0);'
          ' w_ab=(int)(a0!=0||a1!=0||b0<slots||b1<slots); w_b0=b0; w_sl=slots; return false; }')
SPR = '    if (!spread) { return false; }'
SPR_X = '    if (!spread) { ++w_spread; return false; } ++w_enter;'
CALL = ('        if (a.bx == 1 && a.by == 1 && armWorth &&\n'
        '            RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }')
CALL_X = ('        ++w_call;\n' + CALL)
ROWS = '            int size=RadiusCellRows<DD,FP16>(a,u,epoch,length,bin,width,cuts);'
ROWS_X = (ROWS + '\n            { ++g_rows_calls; g_size_sum += size; }')
ENT = '    bool cleanSinglePass = true;'
ENT_X = '    { ++g_ent; g_nq += nq; }\n    bool cleanSinglePass = true;'
FLU = '        if (used && st+len==a.n) {'
FLU_X = '        if (used && st+len==a.n) { ++g_flush;'
SLAB = '    int used=0;'
SLAB_X = '    int used=0; if (!g_slab) { g_slab=u.slab; g_cap=u.capacity; g_pk=u.packet; }'
PRB = '        if (used > u.packet) {'
PRB_X = '        if (used > u.packet) { ++g_probe; if (used > g_mx) { g_mx = used; }'
MID = '                cleanSinglePass = false;'
MID_X = '                ++g_mid; cleanSinglePass = false;'
BAD = '                if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used,true)) { break; }'
BAD_X = '                if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used,true)) { ++g_bad; break; }'
CNT = '            int end = used+(int)count;'
CNT_X = '            g_cnt += count; ++g_all; int end = used+(int)count;'


def _one(s, a, b, what):
    if s.count(a) != 1:
        raise SystemExit('锚点「%s」不是 1 处（%d）' % (what, s.count(a)))
    return s.replace(a, b)


def main():
    half = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    r = float(sys.argv[2]) if len(sys.argv) > 2 else 2.0
    m = int(sys.argv[3]) if len(sys.argv) > 3 else 16000
    n = int(sys.argv[4]) if len(sys.argv) > 4 else 20000
    d = int(sys.argv[5]) if len(sys.argv) > 5 else 2

    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    core = _one(core, GATE, GATE_X, '入口闸')
    core = _one(core, SPR, SPR_X, 'spread 闸')
    core = _one(core, CALL, CALL_X, '进臂调用')
    core = _one(core, ROWS, ROWS_X, 'Rows 调用')
    core = _one(core, ENT, ENT_X, 'Group 入口')
    core = _one(core, FLU, FLU_X, 'flush 闸')
    core = _one(core, SLAB, SLAB_X, 'used 声明')
    core = _one(core, PRB, PRB_X, '中途探测')
    core = _one(core, MID, MID_X, '中途 flush')
    core = _one(core, BAD, BAD_X, 'Exact 收尾失败')
    core = _one(core, CNT, CNT_X, 'count 累加')
    drv = _one(drv, '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);',
               '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);', 'alloc')
    ST3 = ('    fprintf(stderr, "ST3 cmp=%lld gmsk=%lld cvi=%lld\\n",\n'
           '            (long long)g_n_cmp, (long long)g_n_gmsk, (long long)g_n_cvi);')
    drv = _one(drv, ST3, ST3 + ('\n    fprintf(stderr, "WHY call=%lld gate=%lld m=%lld n=%lld k=%lld r=%lld'
                                ' al=%lld ab=%lld b0=%lld slots=%lld spread=%lld enter=%lld\\n",'
                                ' w_call,w_gate,w_m,w_n,w_k,w_r,w_al,w_ab,w_b0,w_sl,w_spread,w_enter);'
                                '\n    fprintf(stderr, "GRP rows=%lld size=%lld ent=%lld nq=%lld flush=%lld\\n",'
                                ' g_rows_calls,g_size_sum,g_ent,g_nq,g_flush);'
                                '\n    fprintf(stderr, "USE probe=%lld mx=%lld mid=%lld bad=%lld'
                                ' slab=%lld cap=%lld pk=%lld cnt=%lld nslab=%lld\\n",'
                                ' g_probe,g_mx,g_mid,g_bad,g_slab,g_cap,g_pk,g_cnt,g_all);'),
               'ST3 打印点')
    parts = ['// 探针（build/v1942_cellsnovs/probe_why.py）', ab.SIM.PRELUDE, ab.SIM.HELPER,
             ab.SIM.HALF_REF, INSERT, shim, 'using namespace AscendC;',
             '#define RADIUS_HAVE_VEC 1', core, drv]
    tu = os.path.join(OUTD, '_tu_probe.cpp')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_probe.exe')
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败')
    _nm, c = ab.case_of('probe', n, m, d, 64, r, ign=False, dtype='f32' if d == 2 else 'f16',
                        seed=7, same=False, half=half)
    ab.REF.dump_case(c, ab.CASE)
    out = os.path.join(OUTD, 'out.txt')
    p = subprocess.run([exe, ab.CASE, out, '1', '40', '0', '0', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    for ln in (p.stderr or '').split('\n'):
        if (ln.startswith('WHY') or ln.startswith('ST3') or ln.startswith('GRP')
                or ln.startswith('USE')):
            print(ln)
    return 0


sys.exit(main())

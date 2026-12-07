# -*- coding: utf-8 -*-
"""c5arm_probe：把 `RadiusQueryCells<3,True>`（c5 真正跑的机器）拆开量。

在 `build/laneprobe.py` 的 lane/逐原语预算之上，再加两样**只有 cells 臂才有意义**的读数：
  ① **相位**：`thread_local g_ph` 在 CellLoad / CellRows / CellGroup(pack) / ExactFast 入口切换，
     每个 lane 计数同时累进 `g_ph_lane[g_ph]` ⇒ 直接得到"每条 lane 花在哪个阶段"。
  ② **结构计数**：进入的 cell 数、Rows 扫了多少条查询、pack 扫了多少个 slab / 压进多少点、
     ExactFast 被调几次 / nq / used、逐命中 V->S 次数 —— 用来把成本模型按公式对账。

只读 + 只在内存字符串上插桩；`ops/radius/**` 一个字节不改。产物落在 `build/v2202_suite/_out/`。

用法：
  python -X utf8 -B build/c5arm_probe.py                    # 默认 v2335-us4-fma，2 个 c5 形状
  python -X utf8 -B build/c5arm_probe.py <包名> [--all]
"""
import io
import os
import re
import subprocess
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

_argv = sys.argv[1:]
PKGS = [a for a in _argv if not a.startswith('-')] or ['v2335-us4-fma']
ALL = '--all' in _argv
sys.argv = ['c5arm_probe.py']            # 别让被导入的模块从 argv 读包名
sys.path.insert(0, HERE)
import laneprobe as LP  # noqa: E402  （只借它的 patch_shim；它自己在 import 时不动文件）

ab = RS.ab
BN = 40

# ---------------------------------------------------------------- 额外声明
DECLX = LP.DECL4 + (   # DECL4 已含 RS.DECL，别重复（namespace 作用域 static 重定义会报错）
    'static thread_local int g_ph = 0;                 // 0=前导 1=CellLoad 2=CellRows 3=CellGroup 4=ExactFast\n'
    'static long long g_ph_lane[8] = {0};\n'
    'static long long g_c_cell=0, g_c_rows_call=0, g_c_rows_len=0, g_c_grp_call=0, g_c_grp_nq=0,\n'
    '   g_c_grp_slab=0, g_c_pre=0, g_c_pack=0, g_c_pack_cnt=0, g_c_ex_call=0, g_c_ex_nq=0,\n'
    '   g_c_ex_used=0, g_c_hitget=0, g_c_pad=0, g_c_tail=0, g_c_rows_hits=0,\n'
    '   g_c_f4=0, g_c_f4ok=0;\n'
)

DUMPX = LP.DUMP4 + (
    '\nnamespace { struct C5Dump { ~C5Dump() {\n'
    '    fprintf(stderr, "PH %lld %lld %lld %lld %lld %lld %lld %lld\\n",\n'
    '        g_ph_lane[0], g_ph_lane[1], g_ph_lane[2], g_ph_lane[3],\n'
    '        g_ph_lane[4], g_ph_lane[5], g_ph_lane[6], g_ph_lane[7]);\n'
    '    fprintf(stderr, "CNT cell=%lld rowscall=%lld rowslen=%lld grpcall=%lld grpnq=%lld "\n'
    '        "grpslab=%lld pre=%lld pack=%lld packcnt=%lld excall=%lld exnq=%lld exused=%lld "\n'
    '        "hitget=%lld pad=%lld tail=%lld\\n",\n'
    '        g_c_cell, g_c_rows_call, g_c_rows_len, g_c_grp_call, g_c_grp_nq,\n'
    '        g_c_grp_slab, g_c_pre, g_c_pack, g_c_pack_cnt, g_c_ex_call, g_c_ex_nq,\n'
    '        g_c_ex_used, g_c_hitget, g_c_pad, g_c_tail, g_c_f4, g_c_f4ok);\n'
    '} } g_c5_dump; }\n'
)

_ADD = '__atomic_fetch_add'


def _cnt(var, expr='1LL'):
    return '%s(&%s, (long long)(%s), __ATOMIC_RELAXED); ' % (_ADD, var, expr)


# ---------------------------------------------------------------- 相位 + 结构插桩
INJX = [
    # (anchor, replacement, 期望命中次数)
    # 相位 0：进入 cells 臂
    ('const int nc = (a.n > 32768) ? 40 : 80;',
     'g_ph=0; const int nc = (a.n > 32768) ? 40 : 80;', 1),
    # 相位 1：反交错加载
    ('int bulk = len & ~(FP16 ? 15 : 7);',
     'g_ph=1; int bulk = len & ~(FP16 ? 15 : 7);', 1),
    # Rows 的加载之后再切相位 2
    ('RadiusCellLoad<DD,FP16>(u, a.y, epoch+st, len);',
     'RadiusCellLoad<DD,FP16>(u, a.y, epoch+st, len); g_ph=2;', 1),
    # Group 的加载之后切相位 3（Group 里有两处加载：一次常规、一次 flush 后重扫）
    ('RadiusCellLoad<DD,FP16>(u,a.x,st,len);',
     'RadiusCellLoad<DD,FP16>(u,a.x,st,len); g_ph=3;', 2),
    # 相位 4：精确复核（只认 ExactFast，Exact 的慢路同句在 L1803，不能用同一锚点）
    # 相位 4：精确复核（只认 ExactFast；v2402 起签名多一个候选基址 cbase）
    ('int first, int nq, int used, int cbase) {\n'
     '    const int al = (used+63)&~63;',
     'int first, int nq, int used, int cbase) {\n'
     '    g_ph=4; ' + _cnt('g_c_ex_call') + _cnt('g_c_ex_nq', 'nq') + _cnt('g_c_ex_used', 'used') +
     'const int al = (used+63)&~63;', 1),
    # 进入的 cell（= 本核负责的格数）
    ('int bin[3]={cell%width[0], (cell/width[0])%width[1],cell/(width[0]*width[1])};',
     _cnt('g_c_cell') + 'int bin[3]={cell%width[0], (cell/width[0])%width[1],'
     'cell/(width[0]*width[1])};', 1),
    # 每 cell 的候选行列表：扫了多少条查询
    ('int size=RadiusCellRows<DD,FP16>(a,u,epoch,length,bin,width,cuts);',
     _cnt('g_c_rows_call') + _cnt('g_c_rows_len', 'length') +
     'int size=RadiusCellRows<DD,FP16>(a,u,epoch,length,bin,width,cuts);', 1),
    # 逐命中 V->S（`hits.GetValue(j)`）
    ('for (int j=0; j<(int)count; ++j) { u.rows.SetValue(found++, st + u.hits.GetValue(j)/(4*DD)); }',
     _cnt('g_c_hitget', 'count') +
     'for (int j=0; j<(int)count; ++j) { u.rows.SetValue(found++, st + u.hits.GetValue(j)/(4*DD)); }', 1),
    # Group 入口
    ('    float lo[3]={}, hi[3]={};\n    for (int q=0; q<nq; ++q) {',
     _cnt('g_c_grp_call') + _cnt('g_c_grp_nq', 'nq') +
     '    float lo[3]={}, hi[3]={};\n    for (int q=0; q<nq; ++q) {', 1),
    # Group 的点扫描：slab 数 = 块访问次数
    ('int len = a.n-st < u.slab ? (int)(a.n-st) : u.slab;',
     _cnt('g_c_grp_slab') + 'int len = a.n-st < u.slab ? (int)(a.n-st) : u.slab;', 1),
    # capacity 预探测（`used > packet` 才跑的那次 GatherMask）
    ('            count = 0;\n            GatherMask(u.dist.template ReinterpretCast<int32_t>(),'
     'u.work.template ReinterpretCast<int32_t>(),',
     '            count = 0; ' + _cnt('g_c_pre') + '\n'
     '            GatherMask(u.dist.template ReinterpretCast<int32_t>(),'
     'u.work.template ReinterpretCast<int32_t>(),', 1),
    # 压实：次数 + 压进多少点
    ('            int end = used+(int)count;',
     _cnt('g_c_pack') + _cnt('g_c_pack_cnt', 'count') + '            int end = used+(int)count;', 1),
    # 填充 1e30 的尾巴
    ('            for (int j=end; j<used; ++j) {',
     '            for (int j=end; j<used; ++j) { __atomic_fetch_add(&g_c_pad,1LL,__ATOMIC_RELAXED);', 1),
    # [v2402] 空间四分入口 / 成功计数（f4-f4ok = 退回单表的次数）
    ('int first, int nq, int used) {\n    if (DD != 3 || nq < 12',
     'int first, int nq, int used) {\n    ' + _cnt('g_c_f4') + 'if (DD != 3 || nq < 12', 1),
    ('    return true;\n}\n\ntemplate<int DD, bool FP16>\n'
     '__aicore__ inline void RadiusCellGroup(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,',
     '    ' + _cnt('g_c_f4ok') + 'return true;\n}\n\ntemplate<int DD, bool FP16>\n'
     '__aicore__ inline void RadiusCellGroup(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,', 1),
    # （收尾填 -1 的计数放弃：那行的 `{` 由原文本提供，硬插会破坏大括号配平）
]


def _phase_patch(txt):
    """把每一处 `__atomic_fetch_add(&g_n_lane, X, __ATOMIC_RELAXED);` 同时累进相位桶。"""
    pat = re.compile(r'__atomic_fetch_add\(&g_n_lane, (.+?), __ATOMIC_RELAXED\);')
    out, n = [], 0

    def rep(m):
        nonlocal n
        n += 1
        x = m.group(1)
        return ('{ long long _vn = (long long)(%s); '
                '__atomic_fetch_add(&g_n_lane,_vn,__ATOMIC_RELAXED); '
                '__atomic_fetch_add(&g_ph_lane[g_ph],_vn,__ATOMIC_RELAXED); }' % x)
    txt2 = pat.sub(rep, txt)
    return txt2, n


def build_exe(pkg, sb, st, tag=''):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in RS.INJ:
        n = core.count(old)
        assert n == 1, 'RS.INJ 锚点 %d 次: %s' % (n, old[:70])
        core = core.replace(old, new)
    for old, new, want in INJX:
        n = core.count(old)
        assert n == want, '%s: 锚点命中 %d 次（期望 %d）: %s' % (pkg, n, want, old[:70])
        core = core.replace(old, new)
    sb2, nsb = _phase_patch(sb)
    st2, nst = _phase_patch(st)
    parts = [
        '// auto (build/c5arm_probe.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECLX, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', sb2, st2,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + DUMPX,
    ]
    tag2 = ('_' + tag) if tag else ''
    tu = os.path.join(RS.OUTD, '_tu_c5arm_%s%s.cpp' % (pkg, tag2))
    exe = os.path.join(RS.OUTD, '_c5arm_%s%s.exe' % (pkg, tag2))
    os.makedirs(RS.OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    r = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', tu, '-o', exe],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-5000:])
        raise SystemExit('compile failed: %s' % pkg)
    print('[build] %s  (%d B)  相位补丁 %d+%d 处' % (exe, os.path.getsize(exe), nsb, nst))
    return exe


# name, n, m, d, k, r, dtype, us(判题 µs 参考，只有 c5 A 有)
CASES_SMALL = [
    ('c5A-n61440-m1515-d3-k64-f16', 61440, 1515, 3, 64, 6.0, 'f16', 196.424),
    ('c5B-n61440-m5100-d3-k64-f16', 61440, 5100, 3, 64, 6.0, 'f16', 196.424),
]
CASES_ALL = CASES_SMALL + [
    ('c5C-n61440-m2652-d3-k64-f16', 61440, 2652, 3, 64, 6.0, 'f16', 196.424),
    ('c5D-n61440-m1515-d3-k64-f16-r2', 61440, 1515, 3, 64, 2.0, 'f16', 196.424),
    ('c5E-n61440-m1515-d3-k64-f16-r12', 61440, 1515, 3, 64, 12.0, 'f16', 196.424),
]


def main():
    sb, st = LP.patch_shim()
    for pkg in PKGS:
        print('\n' + '=' * 118)
        print('PKG = %s' % pkg)
        print('=' * 118)
        exe = build_exe(pkg, sb, st)
        print('%-30s %-4s %12s %8s %10s | %10s %10s %10s %10s'
              % ('case', 'ok', 'lane/核', 'vec/核', 'lane*0.156', 'Load', 'Rows', 'Group', 'Exact'))
        for (nm, n, m, d, k, r, dt, us) in (CASES_ALL if ALL else CASES_SMALL):
            c = ab.case_of(nm, n, m, d, k, r, ign=False, dtype=dt,
                           seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                           same=False, bx=1, by=1, half=400)[1]
            out = os.path.join(RS.OUTD, 'c5arm_%s.txt' % nm)
            raw, err = ab.run(exe, c, out, BN)
            if raw is None:
                print('%-30s CRASH %s' % (nm, (err or '')[-200:]))
                continue
            ok, msg, det = RS.cmp_gold(raw, c)
            lane = vec = 0
            ph = [0] * 8
            cnt = {}
            opv = None
            for ln in (err or '').split('\n'):
                if ln.startswith('LANE '):
                    for it in ln[5:].split():
                        kv = it.split('=', 1)
                        if kv[0] == 'total':
                            lane = int(kv[1])
                        elif kv[0] == 'vec':
                            vec = int(kv[1])
                elif ln.startswith('PH '):
                    ph = [int(x) for x in ln[3:].split()]
                elif ln.startswith('CNT '):
                    for it in ln[4:].split():
                        kv = it.split('=', 1)
                        cnt[kv[0]] = int(kv[1])
                elif ln.startswith('OP0 '):
                    opv = [int(x) for x in ln[4:].split()]
            pa = RS.parse_all(err)
            f = float(BN)
            print('%-30s %-4s %12.0f %8.0f %9.0f'
                  % (nm, 'PASS' if ok else 'DIFF', lane / f, vec / f, lane / f * 0.156))
            print('    [入臂] csrok=%s csrno=%s nbatch=%s poolg=%s spok=%s calib=%s | 判题参考 %.3f µs'
                  ' = %.0f cycle/核'
                  % (pa.get('csrok'), pa.get('csrno'), pa.get('nbatch'), pa.get('poolg'),
                     pa.get('spok'), pa.get('calib'), us, us * 1800.0))
            print('    [相位 lane/核] 前导=%.0f Load=%.0f Rows=%.0f Group=%.0f Exact=%.0f'
                  '  (合计 %.0f)'
                  % (ph[0] / f, ph[1] / f, ph[2] / f, ph[3] / f, ph[4] / f, sum(ph) / f))
            cyc = us * 1800.0
            print('    [相位 cycle/核 @0.156] 前导=%.0f Load=%.0f Rows=%.0f Group=%.0f Exact=%.0f'
                  '  => 向量合计 %.0f = 实测 %.0f 的 %.1f%%；未归因 %.0f (%.1f%%)'
                  % (ph[0] / f * 0.156, ph[1] / f * 0.156, ph[2] / f * 0.156,
                     ph[3] / f * 0.156, ph[4] / f * 0.156, sum(ph) / f * 0.156, cyc,
                     100.0 * sum(ph) / f * 0.156 / cyc,
                     cyc - sum(ph) / f * 0.156,
                     100.0 * (cyc - sum(ph) / f * 0.156) / cyc))
            print('    [结构/核] cell=%.2f Rows调用=%.2f 扫查询=%.1f | Group调用=%.2f nq/组=%.2f'
                  ' 点扫slab=%.2f 预探测=%.2f 压实=%.2f 压入点=%.0f'
                  % (cnt.get('cell', 0) / f, cnt.get('rowscall', 0) / f, cnt.get('rowslen', 0) / f,
                     cnt.get('grpcall', 0) / f,
                     (cnt.get('grpnq', 0) / max(1.0, cnt.get('grpcall', 0))),
                     cnt.get('grpslab', 0) / f, cnt.get('pre', 0) / f, cnt.get('pack', 0) / f,
                     cnt.get('packcnt', 0) / f))
            print('    [精确/核] 调用=%.2f nq合计=%.1f used合计=%.0f (每次 used=%.0f, 每查询点数=%.0f)'
                  ' 逐命中V->S=%.0f 填充=%.0f 尾巴=%.0f'
                  % (cnt.get('excall', 0) / f, cnt.get('exnq', 0) / f, cnt.get('exused', 0) / f,
                     cnt.get('exused', 0) / max(1.0, cnt.get('excall', 0)),
                     cnt.get('exused', 0) / max(1.0, cnt.get('exnq', 0)),
                     cnt.get('hitget', 0) / f, cnt.get('pad', 0) / f, cnt.get('tail', 0) / f))
            if not ok:
                print('    !! %s %s' % (msg, det))
            if opv and sum(opv) > 0:
                tot = float(sum(opv))
                rows = sorted(zip(LP.OPNAME, opv), key=lambda x: -x[1])
                s = ' '.join('%s=%.0f' % (a, b / f) for a, b in rows[:8] if b > 0)
                print('    [逐原语/核] 总 %.0f 条 | %s' % (tot / f, s))
            print('    [CNT] ' + ' '.join('%s=%d' % (k2, v2) for k2, v2 in cnt.items()))
            print('')


if __name__ == '__main__':
    main()

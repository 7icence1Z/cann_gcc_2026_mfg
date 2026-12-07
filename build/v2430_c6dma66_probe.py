# -*- coding: utf-8 -*-
# =====================================================================
# [v2430_c6dma66_probe] c6 判题形状下「每查询 DataCopy 条数」的逐站点插桩
#
# 目的（Step 0 对账 + Step 2 门禁 3）：
#   把 `RadiusGlobalCSR` 里**每一条** DataCopy / DataCopyPad 语句单独编号，
#   在判题形状（c6: n=5184 m=15232 k=17 D=2 f32, bn=40）下数出**实际执行次数**，
#   再除以 m 得到「每查询条数」，并按行号逐条列账（改前 / 改后）。
#
# 为什么要逐站点：shim 级的 `g_n_dcc` 只数 GM->UB 的 `DataCopy`（不含 DataCopyPad、
#   不含 UB->GM），单靠它无法回答「6.66 条是哪些」。逐站点计数是唯一能对上行号的读数。
#
# 纪律：
#   * 只读包本体（`ops/radius/<pkg>/op_kernel/radius.cpp`），不改任何冻结文件；
#   * 所有插桩都发生在**本脚本自己生成的 TU 字符串**里；
#   * 输出/exe 只写 `build/v2430_probe_out/`。
#
# 用法：
#   python -X utf8 -B build/v2430_c6dma66_probe.py [包名 ...]
#     默认 = v2429-csrilv（c6 现行基线 183.320 µs）
# =====================================================================
import io
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
SUITE = os.path.join(HERE, 'v2202_suite')
OUTD = os.path.join(HERE, 'v2430_probe_out')
sys.path.insert(0, SUITE)
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import ab2dt as ab          # noqa: E402
import run_suite as rs      # noqa: E402

if not os.path.isdir(OUTD):
    os.makedirs(OUTD)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

M_C6 = 15232

DECL = rs.DECL + (
    'static long long g_c_in = 0;    // DataCopy/DataCopyPad GM->UB 调用次数\n'
    'static long long g_c_out = 0;   // DataCopy/DataCopyPad UB->GM 调用次数\n'
    'static long long g_c_inb = 0;   // GM->UB 字节数\n'
    'static long long g_c_outb = 0;  // UB->GM 字节数\n'
    'static long long g_site[128];   // 逐语句计数（本脚本注入）\n'
    'static long long g_rget[8];     // 按阶段分的 UB 标量读\n'
    'static long long g_rset[8];     // 按阶段分的 UB 标量写\n'
    'static thread_local int g_greg = 0;  // 阶段号（由注入的 g_greg=N 推进，单调）\n'
    'static long long g_hit_sum = 0; // Σ nhx（逐命中标量路的命中总数）\n'
    'static long long g_hit_cnt = 0; // 逐命中标量路的查询数\n'
    'static inline void R2430HIT(int n) {\n'
    '    __atomic_fetch_add(&g_hit_sum, (long long)n, __ATOMIC_RELAXED);\n'
    '    __atomic_fetch_add(&g_hit_cnt, 1LL, __ATOMIC_RELAXED);\n'
    '}\n'
    'static inline void R2430SITE(int i) {\n'
    '    if ((i >= 0) && (i < 128)) { __atomic_fetch_add(&g_site[i], 1LL, __ATOMIC_RELAXED); }\n'
    '}\n')

DUMP = rs.DUMP + (
    '\nnamespace { struct V2430Dump { ~V2430Dump() {\n'
    '    fprintf(stderr, "CALL in=%lld out=%lld inb=%lld outb=%lld\\n",\n'
    '        g_c_in, g_c_out, g_c_inb, g_c_outb);\n'
    '    fprintf(stderr, "PSUM qcell=%lld qnode=%lld pools=%lld psok=%lld spok=%lld\\n",\n'
    '        g_prb_sum[11], g_prb_sum[42], g_prb_cnt[5], g_prb_sum[2], g_prb_sum[1]);\n'
    '    fprintf(stderr, "PSUM2 G=%lld C=%lld csrok=%lld spokc=%lld\\n",\n'
    '        g_prb_sum[14], g_prb_sum[15], g_v2202_csr_ok, g_v2202_spok);\n'
    '    fprintf(stderr, "SCAL get=%lld set=%lld getgm=%lld vec=%lld gath=%lld bar=%lld sf=%lld wait=%lld cmp=%lld gmsk=%lld\\n",\n'
    '        AscendC::g_n_get, AscendC::g_n_set, AscendC::g_n_get_gm, AscendC::g_n_vec, AscendC::g_n_gath,\n'
    '        AscendC::g_n_bar, AscendC::g_n_sf, AscendC::g_n_wait, AscendC::g_n_cmp, AscendC::g_n_gmsk);\n'
    '    fprintf(stderr, "HIT sum=%lld cnt=%lld qsarm=%lld poolg=%lld spok=%lld\\n",\n'
    '        g_hit_sum, g_hit_cnt, g_v2202_qsarm, g_v2202_poolg, g_v2202_spok);\n'
    '    for (int r = 0; r < 8; ++r) {\n'
    '        fprintf(stderr, "REG %d get=%lld set=%lld\\n", r, g_rget[r], g_rset[r]);\n'
    '    }\n'
    '    for (int i = 0; i < 128; ++i) {\n'
    '        if (g_site[i] != 0) { fprintf(stderr, "SITE %d %lld\\n", i, g_site[i]); }\n'
    '    }\n'
    '} } g_v2430_dump; }\n')


def patch_shim():
    """给 shim 的 4 个搬运入口加总账计数器（只加计数，不改语义）。"""
    sb = rs.SHIMBASE
    old = '    ++g_n_dcc; ++g_n_dc;'
    assert sb.count(old) == 1
    sb = sb.replace(old, old + ' __atomic_fetch_add(&g_c_in, 1LL, __ATOMIC_RELAXED);'
                              ' __atomic_fetch_add(&g_c_inb, (long long)(count * sizeof(T)), __ATOMIC_RELAXED);')
    old = ('inline void DataCopy(GlobalTensor<T> dst, const LocalTensor<T> &src, uint32_t count) {\n'
           '    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i];')
    assert sb.count(old) == 1, 'UB->GM DataCopy 锚点'
    sb = sb.replace(old, old.replace('{\n', '{\n    __atomic_fetch_add(&g_c_out, 1LL, __ATOMIC_RELAXED);'
                                          ' __atomic_fetch_add(&g_c_outb, (long long)(count * sizeof(T)), __ATOMIC_RELAXED);\n'))
    old = ('inline void DataCopyPad(GlobalTensor<T> dst, const LocalTensor<T> &src, DataCopyExtParams p) {\n'
           '    const uint32_t n = p.blockLen / (uint32_t)sizeof(T);')
    assert sb.count(old) == 1, 'DataCopyPad UB->GM 锚点'
    sb = sb.replace(old, old.replace('{\n', '{\n    __atomic_fetch_add(&g_c_out, 1LL, __ATOMIC_RELAXED);'
                                          ' __atomic_fetch_add(&g_c_outb, (long long)((uint64_t)p.blockLen *'
                                          ' (uint64_t)p.blockCount), __ATOMIC_RELAXED);\n'))
    old = ('    (void)pp;\n    ++g_n_dc;')
    assert sb.count(old) == 1, 'DataCopyPad GM->UB 锚点'
    sb = sb.replace(old, '    (void)pp;\n    ++g_n_dc;\n'
                         '    __atomic_fetch_add(&g_c_in, 1LL, __ATOMIC_RELAXED);\n'
                         '    __atomic_fetch_add(&g_c_inb, (long long)((uint64_t)p.blockLen * (uint64_t)p.blockCount),'
                         ' __ATOMIC_RELAXED);')
    # 按阶段分的 UB 标量访问（只影响计数，不影响输出）
    old = 'T GetValue(uint32_t i) const { ++g_n_get; return p[i]; }'
    assert sb.count(old) == 1, 'GetValue 锚点'
    sb = sb.replace(old, 'T GetValue(uint32_t i) const { ++g_n_get;'
                         ' __atomic_fetch_add(&g_rget[g_greg & 7], 1LL, __ATOMIC_RELAXED); return p[i]; }')
    old = 'void SetValue(uint32_t i, T v) { ++g_n_set; p[i] = v; }'
    assert sb.count(old) == 1, 'SetValue 锚点'
    sb = sb.replace(old, 'void SetValue(uint32_t i, T v) { ++g_n_set;'
                         ' __atomic_fetch_add(&g_rset[g_greg & 7], 1LL, __ATOMIC_RELAXED); p[i] = v; }')
    st = rs.SHIMTXT
    return sb, st


def collect_sites(path):
    """返回 [(file_line_no, anchor_text)]，按文件顺序（覆盖 `RadiusGlobalCSR` 全部搬运语句）。"""
    lines = io.open(path, encoding='utf-8').read().split('\n')
    out = []
    for i, raw in enumerate(lines):
        ln = i + 1
        s = raw.strip()
        if 4190 <= ln <= 5700 and (s.startswith('DataCopyPad(') or s.startswith('DataCopy(')):
            out.append((ln, s))
    # `RadiusCsrLoadPts` 内部那一条（被 5 处调用）
    for i, raw in enumerate(lines):
        ln = i + 1
        s = raw.strip()
        if s.startswith('DataCopy(rawp, gm[') or s.startswith('DataCopy(hlf, gm['):
            out.append((ln, s))
    out.sort(key=lambda z: z[0])   # 必须按文件顺序（注入用移动偏移）
    return out


def inject(core, sites):
    """按文件顺序逐条注入 `R2430SITE(id);`（同一行可能在文件里重复，故用移动偏移匹配）。"""
    off = 0
    placed = []
    for sid, (ln, anchor) in enumerate(sites):
        key = anchor[:110]
        pos = core.find(key, off)
        while pos >= 0:
            # 只接受「语句边界」：该位置之前到行首只有空白（排除注释里的同文）
            tail = core[core.rfind('\n', 0, pos) + 1:pos]
            if tail.strip() == '':
                break
            pos = core.find(key, pos + 1)
        assert pos >= 0, '锚点缺失: L%d %s' % (ln, key[:70])
        inj = 'R2430SITE(%d); ' % sid
        core = core[:pos] + inj + core[pos:]
        off = pos + len(inj) + len(key)
        placed.append((sid, ln, key))
    return core, placed


def build(pkg, tag):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    src = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    core = ab.SIM.extract_core(src)
    for old, new in rs.INJ:
        assert core.count(old) == 1, 'INJ 锚点命中 %d 次: %s' % (core.count(old), old[:60])
        core = core.replace(old, new)
    sites = collect_sites(src)
    core, placed = inject(core, sites)
    # 逐命中标量路的命中数（Σnhx / 查询数）
    hit_anchor = 'for (int32_t t = 0; t < nhx; ++t) {'
    assert core.count(hit_anchor) == 1, '逐命中循环锚点 %d' % core.count(hit_anchor)
    core = core.replace(hit_anchor, 'R2430HIT(nhx); ' + hit_anchor)
    # 阶段号（单调推进，只影响计数分桶）
    lines = core.split('\n')
    for num, reg in (('1', 1), ('2', 2), ('2b', 3), ('3', 4), ('4', 5), ('5', 6), ('6', 7)):
        pat = re.compile(r'//\s*#%s(?!\w)' % num)
        idx = [i for i, s in enumerate(lines) if 'syncAll();' in s and pat.search(s)]
        assert len(idx) == 1, '阶段锚点 #%s -> %r' % (num, idx)
        lines.insert(idx[0] + 1, '    g_greg = %d;' % reg)
    core = '\n'.join(lines)
    sb, st = patch_shim()
    parts = [
        '// 自动生成，勿手改（build/v2430_c6dma66_probe.py）  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL, '#define RADIUS_PROBE 1\n' + HOOK,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1',
        sb, st,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core,
        rs.RUNTIME,
        drv + DUMP,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (pkg, tag))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (pkg, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    dt = time.monotonic() - t0
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % pkg)
    return exe, dt, placed


HOOK = r'''
static long long g_prb_sum[64];
static long long g_prb_cnt[64];
inline void RadiusProbeHook(int id, int v) {
    if ((id < 0) || (id >= 64)) { return; }
    __atomic_fetch_add(&g_prb_sum[id], (long long)v, __ATOMIC_RELAXED);
    __atomic_fetch_add(&g_prb_cnt[id], 1, __ATOMIC_RELAXED);
}
'''


def parse(err):
    d = {'site': {}, 'call': {}, 'sum': {}, 'cnt': {}, 'reg': {}}
    for ln in (err or '').split('\n'):
        if ln.startswith('CALL '):
            for it in ln[5:].split():
                kv = it.split('=', 1)
                if len(kv) == 2:
                    d['call'][kv[0]] = int(kv[1])
        elif ln.startswith('SITE '):
            _, sid, n = ln.split()
            d['site'][int(sid)] = int(n)
        elif ln.startswith('REG '):
            t = ln.split()
            r = int(t[1])
            for it in t[2:]:
                kv = it.split('=', 1)
                if len(kv) == 2:
                    d['reg'][(r, kv[0])] = int(kv[1])
        elif ln.startswith('PSUM ') or ln.startswith('PSUM2 ') or ln.startswith('SCAL ') or ln.startswith('HIT '):
            for it in ln.split()[1:]:
                kv = it.split('=', 1)
                if len(kv) == 2:
                    try:
                        d['sum'][kv[0]] = int(kv[1])
                    except ValueError:
                        pass
    return d


def case_c6():
    return ('c6-judge', dict(n=5184, m=15232, d=2, k=17, r=6.0, dtype='f32', half=400))


def main(argv):
    pkgs = argv[1:] or ['v2429-csrilv']
    res = {}
    print('=' * 120)
    print('[v2430_c6dma66_probe] c6 判题形状（n=5184 m=15232 k=17 f32 D=2，bn=40）逐站点搬运计数')
    print('=' * 120)
    for pkg in pkgs:
        exe, dt, placed = build(pkg, 'sites')
        name, sp = case_c6()
        c = ab.case_of(name, **sp)[1]
        out = os.path.join(OUTD, '%s_%s.txt' % (name, pkg))
        raw, err = ab.run(exe, c, out, 40)
        d = parse(err)
        res[pkg] = (d, placed, raw)
        print('-' * 120)
        print('%-20s 编译 %.2f s   输出 %s' % (pkg, dt, 'OK' if raw is not None else 'CRASH'))
        if raw is None:
            print((err or '')[-800:])
            continue
        q = float(d['sum'].get('qcell', 0)) or 1.0
        ci, co = d['call'].get('in', 0), d['call'].get('out', 0)
        print('  总账: GM->UB %d 条 / UB->GM %d 条 / 合计 %.3f 条每查询（除数 Σqn=%d, m=%d）'
              % (ci, co, (ci + co) / float(M_C6), int(q), M_C6))
        print('        GM->UB %.1f KB / UB->GM %.1f KB'
              % (d['call'].get('inb', 0) / 1024.0, d['call'].get('outb', 0) / 1024.0))
        s = d['sum']
        print('  标量/向量: Get UB %.3f/查询  Set UB %.3f  Get GM %.3f  vec %.3f  Gather %.3f  barrier %.3f'
              '  SetFlag %.3f'
              % (s.get('get', 0) / float(M_C6), s.get('set', 0) / float(M_C6),
                 s.get('getgm', 0) / float(M_C6), s.get('vec', 0) / float(M_C6),
                 s.get('gath', 0) / float(M_C6), s.get('bar', 0) / float(M_C6),
                 s.get('sf', 0) / float(M_C6)))
        print('  结构: 每核 cells=%.1f  每核 G=%d C=%d  csr_ok=%d  qsarm=%d  poolg=%d  spok=%d'
              % (s.get('pools', 0) / 40.0, s.get('G', 0), s.get('C', 0),
                 s.get('csrok', 0), s.get('qsarm', 0), s.get('poolg', 0), s.get('spokc', 0)))
        hc = float(s.get('cnt', 0)) or 1.0
        print('  命中: %d 次查询进入逐命中标量路，Σnhx=%d ⇒ 平均 %.2f 命中/查询'
              % (s.get('cnt', 0), s.get('sum', 0), s.get('sum', 0) / hc))
        names = {0: '阶段1/前缀', 1: '阶段2 点直方图', 2: '阶段3 直方图归约', 3: '阶段4 建池',
                 4: '阶段5 逐格命中', 5: '阶段6 out1 行', 6: '阶段6 out0 行', 7: '阶段6 尾'}
        print('  %-4s %-18s %10s %10s %10s' % ('reg', '阶段', 'Get/查询', 'Set/查询', '合计/查询'))
        rg = d['reg']
        for r in range(8):
            g = rg.get((r, 'get'), 0) / float(M_C6)
            st2 = rg.get((r, 'set'), 0) / float(M_C6)
            if g == 0 and st2 == 0:
                continue
            print('  %-4d %-18s %10.3f %10.3f %10.3f' % (r, names.get(r, '?'), g, st2, g + st2))
        tot_r = sum(rg.get((r, 'get'), 0) + rg.get((r, 'set'), 0) for r in range(8)) / float(M_C6)
        print('  阶段合计 %.3f/查询（SCAL 总账 %.3f/查询）'
              % (tot_r, (s.get('get', 0) + s.get('set', 0)) / float(M_C6)))
        print('  %-6s %-6s %10s %10s %10s   %s' % ('site', 'L', 'count', 'per-query', 'per-core*40', '语句'))
        rows = []
        for sid, ln, key in placed:
            n = d['site'].get(sid, 0)
            if n <= 0:
                continue
            rows.append((ln, n, key))
        rows.sort()
        for ln, n, key in rows:
            print('  %-6d %-6d %10d %10.4f %10.1f   %s' % (-1, ln, n, n / float(M_C6),
                                                          n / 40.0, key[:78]))
        tot = sum(n for _, n, _ in rows)
        print('  Σ站点 = %d，shim 总账 = %d（差 %d）' % (tot, ci + co, ci + co - tot))
    if len(pkgs) >= 2:
        a, b = pkgs[0], pkgs[1]
        if a in res and b in res and res[a][2] is not None and res[b][2] is not None:
            print('=' * 120)
            print('逐字节对拍 %s vs %s : %s' % (a, b, 'OK' if res[a][2] == res[b][2] else '**DIFF**'))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))

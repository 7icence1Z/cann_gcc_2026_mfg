# -*- coding: utf-8 -*-
"""
[uslean8 · v2473 前置仪器] V->S 普查：把 `STAT get=` 拆成按调用点的桶，并把 V/S 同步按事件类型拆开。

不改任何冻结文件：所有插桩都在内存里对 `rs.DECL` / `rs.SHIMTXT` / `rs.INJ` / `rs.DRVFIX` 做字符串替换，
再调 `rs.build_exe(pkg, tag)` 拼 TU 编译。

用法：
  python -B build/uslean8/vsprobe.py --pkg v2335-us4-fma --tag vsp --bn 19 --case dense-n2048-m75-d3-k32
  python -B build/uslean8/vsprobe.py --pkg v2335-us4-fma --bn 19 --glob dense-n2048-m75-d3-*

输出（每用例）：
  VS0 bid=.. get=.. vs=.. sv=.. yy=.. bs=.. hit=.. gmsk=..      （每核一行，累计值，块首打印）
  VSV get=.. vs=.. sv=.. yy=.. bs=.. hit=.. gmsk=.. res=..      （末核之后总量，res = get-(yy+bs+hit)）
"""
import io
import os
import sys
import glob as globmod
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))

import ab2dt as ab            # noqa: E402
import run_suite as rs        # noqa: E402

CASE_DIR = os.path.join(ROOT, 'build', 'uslean2', '_case')
OUTD = os.path.join(ROOT, 'build', 'uslean8', '_out')

# ---------------------------------------------------------------- 插桩
DECL_ADD = (
    'static long long g_arm_small=0, g_arm_grid0=0, g_arm_grid1=0; '
    'static long long g_vs_vs=0, g_vs_sv=0, g_vs_yy=0, g_vs_bs=0, g_vs_hit=0, g_vs_gm=0; '
    'static long long g_vs_sf_vs=0, g_vs_wf_vs=0, g_vs_sf_sv=0, g_vs_wf_sv=0; '
    'static long long g_mte2v_set=0, g_mte2v_wf=0, g_mte2s_set=0, g_mte2s_wf=0; '
    'static long long g_vs_mte2_issue=0; static long long g_at1=-1; '
    'static long long g_ph_i64=0, g_ph_i32=0, g_ph_fma=0; '
    'static long long g_mark[8] = {0,0,0,0,0,0,0,0}; static long long g_last=0; '
    'static inline void g_mk(int kk, long long cur){ g_mark[kk] += cur - g_last; g_last = cur; } '
    'static long long g_pt_this[24]; static long long g_pt_cnt[24]; static long long g_pt_imin[24]; '
    'static long long g_pt_imax[24]; static int g_pt_n=0; '
    'static void g_note_tensor(const void* t, unsigned i) { '
    '  long long key=(long long)t; int j=0; '
    '  for (; j<g_pt_n; ++j) { if (g_pt_this[j]==key) break; } '
    '  if (j==g_pt_n) { if (g_pt_n>=24) return; g_pt_this[g_pt_n]=key; g_pt_cnt[g_pt_n]=0; '
    '    g_pt_imin[g_pt_n]=(long long)i; g_pt_imax[g_pt_n]=(long long)i; ++g_pt_n; } '
    '  ++g_pt_cnt[j]; if ((long long)i<g_pt_imin[j]) g_pt_imin[j]=(long long)i; '
    '  if ((long long)i>g_pt_imax[j]) g_pt_imax[j]=(long long)i; } '
)

# shim：GetValue 记 (tensor, i) 直方图；SetFlag/WaitFlag 按事件类型拆开（模板参数 E 是编译期常量）
SHIM_PAIRS = [
    ('    ++g_n_dcc; ++g_n_dc;',
     '    ++g_n_dcc; ++g_n_dc; ++g_vs_mte2_issue;'),
    ('    (void)pp;\n    ++g_n_dc;',
     '    (void)pp;\n    ++g_n_dc; ++g_vs_mte2_issue;'),
    ('T GetValue(uint32_t i) const { ++g_n_get; return p[i]; }',
     'T GetValue(uint32_t i) const { ++g_n_get; g_note_tensor((const void*)this, i); return p[i]; }'),
    ('template <HardEvent E> inline void SetFlag(int32_t) { ++g_n_sf; }',
     'template <HardEvent E> inline void SetFlag(int32_t) { ++g_n_sf; '
     'if (E == HardEvent::V_S) { ++g_vs_vs; ++g_vs_sf_vs; } '
     'else if (E == HardEvent::S_V) { ++g_vs_sv; ++g_vs_sf_sv; } '
 'else if (E == HardEvent::MTE2_V) { ++g_mte2v_set; if (g_at1 < 0) { g_at1 = g_vs_mte2_issue; } } '
 'else if (E == HardEvent::MTE2_MTE3) { ++g_mte2s_set; } }'),
    ('template <HardEvent E> inline void WaitFlag(int32_t) { ++g_n_wait; }',
     'template <HardEvent E> inline void WaitFlag(int32_t) { ++g_n_wait; '
     'if (E == HardEvent::V_S) { ++g_vs_wf_vs; } '
     'else if (E == HardEvent::S_V) { ++g_vs_wf_sv; } '
 'else if (E == HardEvent::MTE2_V) { ++g_mte2v_wf; } '
 'else if (E == HardEvent::MTE2_MTE3) { ++g_mte2s_wf; } }'),
]

# core：分桶计数器（每个锚点必须命中指定次数）
CORE_PAIRS = [
    # [v2475 审计] `#if defined(FPGATE_LAND)` 的本地补丁 Cast / MulAddDst：逐 lane 标量 = **幻影**
    ('for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int64_t)src.GetValue((uint32_t)k)); }',
     'for (int32_t k = 0; k < count; ++k) { ++g_ph_i64; dst.SetValue((uint32_t)k, (int64_t)src.p[k]); }'),
    ('for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int32_t)src.GetValue((uint32_t)k)); }',
     'for (int32_t k = 0; k < count; ++k) { ++g_ph_i32; dst.SetValue((uint32_t)k, (int32_t)src.p[k]); }'),
    ('        const float v = s0.GetValue(k) * s1.GetValue(k);\n'
     '        dst.SetValue(k, dst.GetValue(k) + v);',
     '        const float v = s0.p[k] * s1.p[k]; ++g_ph_fma;\n'
     '        dst.SetValue(k, dst.p[k] + v);'),
    # y 解交错（每批 rem*DD 次标量读）
    ('yy0[t] = rawYf.GetValue(yb);', '{ ++g_vs_yy; yy0[t] = rawYf.GetValue(yb); }'),
    ('yy1[t] = rawYf.GetValue(yb + 1u);', '{ ++g_vs_yy; yy1[t] = rawYf.GetValue(yb + 1u); }'),
    ('yy2[t] = (DD == 3) ? rawYf.GetValue(yb + 2u) : 0.0f;',
     '{ ++g_vs_yy; yy2[t] = (DD == 3) ? rawYf.GetValue(yb + 2u) : 0.0f; }'),
    ('yy0[t] = rawY.GetValue(yb);', '{ ++g_vs_yy; yy0[t] = rawY.GetValue(yb); }'),
    ('yy1[t] = rawY.GetValue(yb + 1u);', '{ ++g_vs_yy; yy1[t] = rawY.GetValue(yb + 1u); }'),
    ('yy2[t] = (DD == 3) ? rawY.GetValue(yb + 2u) : 0.0f;',
     '{ ++g_vs_yy; yy2[t] = (DD == 3) ? rawY.GetValue(yb + 2u) : 0.0f; }'),
    # 二分切点探测
    ('if ((int64_t)d2.GetValue(base + (uint32_t)mid) < xb) { lo2 = mid + 1; } else { hi2 = mid; }',
     '{ ++g_vs_bs; if ((int64_t)d2.GetValue(base + (uint32_t)mid) < xb) { lo2 = mid + 1; } '
     'else { hi2 = mid; } }'),
    ('if ((int64_t)d2.GetValue(base + (uint32_t)mid) < xbe) { lo2 = mid + 1; } else { hi2 = mid; }',
     '{ ++g_vs_bs; if ((int64_t)d2.GetValue(base + (uint32_t)mid) < xbe) { lo2 = mid + 1; } '
     'else { hi2 = mid; } }'),
    # 臂入口计数
    ('if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }',
     '{ ++g_arm_small; if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; } }'),
    ('if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }',
     '{ ++g_arm_grid0; if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; } }'),
    ('if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }',
     '{ ++g_arm_grid1; if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; } }'),
    # 区域标记：记录进入各区域时的 g_n_get 快照（定位 93 万次标量读落在哪段）
    ('const int64_t sLo = qs0 * kk;', 'g_mk(0, g_n_get); const int64_t sLo = qs0 * kk;'),
    ('const int32_t st = (int32_t)(DD * 4);', 'g_mk(1, g_n_get); const int32_t st = (int32_t)(DD * 4);', 2),
    ('const bool batchMask = (rem >= 2);', 'g_mk(2, g_n_get); const bool batchMask = (rem >= 2);'),
    ('PipeBarrier<PIPE_V>();                       // 预填 → GatherMask',
     'g_mk(3, g_n_get); PipeBarrier<PIPE_V>();                       // 预填 → GatherMask'),
    ('PipeBarrier<PIPE_V>();                       // GatherMask → Adds',
     'g_mk(4, g_n_get); PipeBarrier<PIPE_V>();                       // GatherMask → Adds'),
    ('PipeBarrier<PIPE_V>();                       // 读 tmpf ⇒ 下一轮 Duplicate 覆写它（WAR）',
     'g_mk(5, g_n_get); PipeBarrier<PIPE_V>();                       // 读 tmpf ⇒ 下一轮 Duplicate 覆写它（WAR）'),
    # 逐命中取出（3 处同文）
    ('cS.SetValue(rowOff + (uint32_t)nSl, d2.GetValue(base + (uint32_t)s));',
     '{ ++g_vs_hit; cS.SetValue(rowOff + (uint32_t)nSl, d2.GetValue(base + (uint32_t)s)); }', 3),
]

LOOP_ANCHOR = ('        for (int64_t bid = 0; bid < bn; ++bid) '
               '{ RadiusRunRange<DD, FP16>(av[(size_t)bid]); }')

LOOP_NEW = (
    '        for (int64_t bid = 0; bid < bn; ++bid) {\n'
    '            fprintf(stderr, "VS0 bid=%lld get=%lld vs=%lld sv=%lld yy=%lld bs=%lld hit=%lld gmsk=%lld\\n",\n'
    '                    (long long)bid, (long long)g_n_get, (long long)g_vs_vs, (long long)g_vs_sv,\n'
    '                    (long long)g_vs_yy, (long long)g_vs_bs, (long long)g_vs_hit, (long long)g_n_gmsk);\n'
    '            RadiusRunRange<DD, FP16>(av[(size_t)bid]);\n'
    '        }'
)

TOTAL_ANCHOR = 'return (g_fail == 0) ? 0 : 1;'
TOTAL_NEW = (
    'fprintf(stderr, "VSV get=%lld vs=%lld sv=%lld yy=%lld bs=%lld hit=%lld gmsk=%lld '
    'res=%lld arm=%lld/%lld/%lld sfvs=%lld wfvs=%lld sfsv=%lld wfsv=%lld\\n",\n'
    '            (long long)g_n_get, (long long)g_vs_vs, (long long)g_vs_sv, (long long)g_vs_yy,\n'
    '            (long long)g_vs_bs, (long long)g_vs_hit, (long long)g_n_gmsk,\n'
    '            (long long)(g_n_get - g_vs_yy - g_vs_bs - g_vs_hit),\n'
    '            (long long)g_arm_small, (long long)g_arm_grid0, (long long)g_arm_grid1,\n'
    '            (long long)g_vs_sf_vs, (long long)g_vs_wf_vs, (long long)g_vs_sf_sv, (long long)g_vs_wf_sv);\n'
    '    fprintf(stderr, "M2 setv=%lld wfv=%lld sets=%lld wfs=%lld at1=%lld mte2=%lld\\n",\n'
    '            g_mte2v_set, g_mte2v_wf, g_mte2s_set, g_mte2s_wf, g_at1, g_vs_mte2_issue);\n'
    '    for (int pt = 0; pt < g_pt_n; ++pt)\n'
    '        fprintf(stderr, "PT tp=%d this=%lld cnt=%lld imin=%lld imax=%lld\\n", pt,\n'
    '                g_pt_this[pt], g_pt_cnt[pt], g_pt_imin[pt], g_pt_imax[pt]);\n'
    '    fprintf(stderr, "PTN n=%d firstgv=%lld\\n", g_pt_n, g_pt_cnt[0]);\n'
    '    fprintf(stderr, "MK m0=%lld m1=%lld m2=%lld m3=%lld m4=%lld m5=%lld ph1=%lld ph2=%lld ph3=%lld\\n",\n'
    '            g_mark[0], g_mark[1], g_mark[2], g_mark[3], g_mark[4], g_mark[5], g_ph_i64, g_ph_i32, g_ph_fma);\n'
    '    return (g_fail == 0) ? 0 : 1;'
)


SMALL_OLD = 'bool SMALL_US = false, bool USE_CSR = false>'
SMALL_NEW = 'bool SMALL_US = true, bool USE_CSR = false>'
DO_SMALL = [True]     # [False] 只看厚路径


def patch():
    """所有 core 侧插桩都在 `extract_core` 的包装里做（就地、可多处、带命中计数断言）。"""
    rs.DECL = DECL_ADD + rs.DECL
    hit = 0
    for old, new in SHIM_PAIRS:
        for name in ('SHIMTXT', 'SHIMBASE'):
            txt = getattr(rs, name, '')
            if txt.count(old) == 1:
                setattr(rs, name, txt.replace(old, new))
                hit += 1
                break
        else:
            raise SystemExit('shim 锚点未命中: %s' % old[:50])
    rs.DRVFIX.append((TOTAL_ANCHOR, TOTAL_NEW))
    rs.DRVFIX.append((LOOP_ANCHOR, LOOP_NEW))

    orig = ab.SIM.extract_core
    log = []

    def patched(path):
        core = orig(path)
        if DO_SMALL[0]:
            n_small = core.count(SMALL_OLD)
            if n_small != 3:
                raise SystemExit('SMALL_US 锚点命中 %d 次（期望 3）' % n_small)
            core = core.replace(SMALL_OLD, SMALL_NEW)
            log.append(('SMALL_US=true', n_small))
        for item in CORE_PAIRS:
            old, new = item[0], item[1]
            want = item[2] if len(item) > 2 else 1
            got = core.count(old)
            if got != want:
                raise SystemExit('core 锚点 %r 命中 %d 次（期望 %d）' % (old[:60], got, want))
            core = core.replace(old, new)
            log.append((old[:40], got))
        return core

    ab.SIM.extract_core = patched
    return hit, log


def build(pkg, tag):
    exe, sec = rs.build_exe(pkg, tag)
    # 把 TU 拷出来存证（build_exe 之后可能被清理）
    import shutil
    tu = os.path.join(rs.OUTD, '_tu_%s%s.cpp' % (pkg, tag))
    keep = os.path.join(OUTD, '_tu_%s%s.cpp' % (pkg, tag))
    if os.path.isfile(tu):
        shutil.copyfile(tu, keep)
    print('   tu=%s exists=%s | exe=%s exists=%s' % (tu, os.path.isfile(tu), exe, os.path.isfile(exe)))
    return exe, sec


def run_case(exe, cpath, bn):
    opath = os.path.join(OUTD, '_o.txt')
    p = subprocess.run([exe, cpath, opath, '1', str(bn), '0', '0', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    err = p.stderr or ''
    rows = []
    tot = None
    pts = []
    for ln in err.split('\n'):
        if ln.startswith('VS0 '):
            rows.append(ln[4:])
        elif ln.startswith('VSV '):
            tot = ln[4:]
        elif ln.startswith('PT ') or ln.startswith('PTN') or ln.startswith('MK ') or ln.startswith('M2 ') or ln.startswith('PH '):
            pts.append(ln)
    base = {}
    for ln in err.split('\n'):
        for pre in ('STAT ', 'ST2 ', 'ST3 '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    kv = it.split('=', 1)
                    if len(kv) == 2:
                        try:
                            base[kv[0]] = int(kv[1])
                        except ValueError:
                            base[kv[0]] = kv[1]
    return rows, tot, base, p.returncode, pts


def per_core(rows, tot):
    """把每块块首累计值换成每块增量。"""
    vals = []
    for ln in rows:
        d = {}
        for it in ln.split():
            kv = it.split('=', 1)
            if len(kv) == 2:
                d[kv[0]] = int(kv[1])
        vals.append(d)
    out = []
    for i, d in enumerate(vals):
        nxt = vals[i + 1] if i + 1 < len(vals) else None
        delta = {}
        for k, v in d.items():
            if k == 'bid':
                continue
            if nxt is not None and k in nxt:
                delta[k] = nxt[k] - v
            elif tot is not None:
                t = dict(x.split('=', 1) for x in tot.split() if '=' in x)
                if k in t:
                    delta[k] = int(t[k]) - v
        out.append((d['bid'], delta))
    return out


def main():
    argv = sys.argv[1:]
    pkg = 'v2335-us4-fma'
    tag = 'vsp'
    bn = 19
    cases = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == '--pkg':
            pkg = argv[i + 1]
            i += 2
        elif a == '--tag':
            tag = argv[i + 1]
            i += 2
        elif a == '--bn':
            bn = int(argv[i + 1])
            i += 2
        elif a == '--case':
            cases.append(argv[i + 1])
            i += 2
        elif a == '--glob':
            cases.extend([os.path.basename(p) for p in
                          sorted(globmod.glob(os.path.join(CASE_DIR, argv[i + 1] + '.txt')))])
            i += 2
        else:
            raise SystemExit('未知参数 %s' % a)
    if not os.path.isdir(OUTD):
        os.makedirs(OUTD)

    # want>1 的锚点：register-then-fix（build_exe 的 assert 是 count==1，所以这里预先改写包文本不行）
    hit, log = patch()
    exe, sec = build(pkg, tag)

    print('pkg=%s bn=%d exe=%s (%.1fs) shim_patch=%d' % (pkg, bn, os.path.basename(exe), sec, hit))
    for ln in log:
        print('   [inj] %-42s x%d' % ln)
    for c in cases:
        cpath = os.path.join(CASE_DIR, c + '.txt') if not c.endswith('.txt') else c
        if not os.path.isfile(cpath):
            print('  [skip] %s 不存在' % c)
            continue
        rows, tot, base, rc, pts = run_case(exe, cpath, bn)
        print('\n== %s (rc=%d, blocks=%d) ==' % (os.path.basename(cpath), rc, len(rows)))
        for ln in pts:
            print('   %s' % ln)
        if base:
            print('   STAT get=%s dc=%s | ST3 cmp=%s gmsk=%s | ST2 sf=%s wait=%s bar=%s' % (
                base.get('get'), base.get('dc'), base.get('cmp'), base.get('gmsk'),
                base.get('sf'), base.get('wait'), base.get('bar')))
        if tot:
            print('   TOTAL %s' % tot)
        if rows:
            print('   %-4s %7s %6s %5s %5s %5s %6s %6s' % ('bid', 'get', 'V_S', 'S_V', 'yy', 'bs', 'hit', 'gmsk'))
            ds = per_core(rows, tot)
            for bid, d in ds:
                print('   %-4d %7s %6s %5s %5s %5s %6s %6s' % (
                    bid, d.get('get'), d.get('vs'), d.get('sv'), d.get('yy'),
                    d.get('bs'), d.get('hit'), d.get('gmsk')))
            agg = {}
            for _b, d in ds:
                for k, v in d.items():
                    agg[k] = agg.get(k, 0) + v
            print('   SUM  %s' % ' '.join('%s=%d' % (k, agg[k]) for k in sorted(agg)))


if __name__ == '__main__':
    main()

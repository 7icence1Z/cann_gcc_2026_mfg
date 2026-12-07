# -*- coding: utf-8 -*-
"""c6_arm_census.py —— 判题 c6 形状的**臂归属 + Tile4Scan 内部件执行次数**（新建脚本）。

为什么要它（lead 2026-12-04 派工）：`v2471-c6ydma` 的全部依据是「c6 走 `RadiusTile4Scan`」，
若实际走 `UbDirect` / `GridScan`，那发炮打在空气上。要量四件事：
  ① 每个 `n` 上走哪条臂（逐核计数：qc / ub / t4 / gs）；
  ② `RadiusTile4Scan` 里 `RadiusChainBatch` 的调用次数/核、落盘 `DataCopyPad` 发起次数/核（对上 c6own 的 0.063 发/查询）；
  ③ `kk = 32` 时 `UbDirect` 的 `if ((kk & 7) == 0) return false;` 是否真把它拒了；
  ④ Tile4Scan 接管时，y 平面那两条 GM 标量读（fp32 分支 `yf[0]`/`yf[1]`）每段是否真执行。

关键前提（`run_suite.py` 的门禁盲点，见 `build/c4ops/T4SCAN_FEASIBILITY.md` §2）：
  套件 `bn==40` 分支**绕过 `Process`、直接实例化 `RadiusGlobalCSR`**，且**不编译 `op_host/`**。
  本脚本因此做两件事：
    (a) 驱动补丁：按 host `csr_shaped`（`op_host/radius.cpp` L104-112）对**本用例**逐条算出的
        `USE_CSR` 分流 —— `USE_CSR=1` 照旧直接调 `RadiusGlobalCSR`；`USE_CSR=0` 改调
        `RadiusRunRange<DD,FP16,false,false>`（= `Process` 在 `USE_CSR=0` 时的真实路由）。
    (b) 五个臂入口 + 三个内部件各注入一个计数器（只打在编译期 TU 文本上，`ops/` 一字不动）。

用法：python -X utf8 -B build/c6_arm_census.py [<包名> ...]
"""
import os
import sys
import zlib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'v2202_suite'))
import run_suite as RS      # noqa: E402

EXTRA_DECL = (
    'static long long g_ca[8]   = {0, 0, 0, 0, 0, 0, 0, 0};\n'   # 各臂进入次数
    'static long long g_caq[8]  = {0, 0, 0, 0, 0, 0, 0, 0};\n'   # Σ(qs1-qs0)
    'static long long g_ca_qc = 0, g_ca_ub = 0, g_ca_t4 = 0, g_ca_gs = 0, g_ca_csr = 0;\n'
    'static long long g_cb = 0;      // RadiusChainBatch 调用次数\n'
    'static long long g_dm = 0;      // 落盘 DataCopyPad 发起次数\n'
    'static long long g_yr = 0;      // y 平面 GM 标量读（每查询一对）次数\n'
    'static long long g_csr_ok = 0, g_csr_no = 0;\n'
)

QC = '    const int64_t slots=a.m*a.k;'
UB = '    if constexpr (DD != 2 || FP16) { return false; } else {'
T4 = '        const int64_t NB = (int64_t)GrdChunk<DD>::NB;   // 2048'
GS = '    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);'
CSR = '    if (a.bid < 0 || a.bid >= 40) { return false; }'
CB = 'RadiusChainBatch<float>(d2b, ttb, c0, c1, ny0, ny1, na, al, mcnt, a.r2, mk4);'
DM0 = '                DataCopyPad(gw0[csbase + f], v0, cp);'
DM1 = '                DataCopyPad(gw1[csbase + f], v1, cp);'
YR = ('                    qy0.SetValue((uint32_t)q, yf[0]);\n'
      '                    qy1.SetValue((uint32_t)q, yf[1]);')


def _cnt(name, anchor, idx, hasq=True, times=1):
    body = '    __atomic_fetch_add(&g_ca[%d], 1, __ATOMIC_RELAXED);' % idx
    if hasq:
        body += ('\n    __atomic_fetch_add(&g_caq[%d], (long long)(qs1 - qs0), '
                 '__ATOMIC_RELAXED);' % idx)
    return (anchor, anchor + '\n' + body, times)


ARMS = [_cnt('qc', QC, 0), _cnt('ub', UB, 1), _cnt('t4', T4, 2),
        _cnt('gs', GS, 3), _cnt('csr', CSR, 4, hasq=False)]

EXTRA_DUMP = (
    '    fprintf(stderr, "SORT qc=%lld qcq=%lld ub=%lld ubq=%lld t4=%lld t4q=%lld '
    'gs=%lld gsq=%lld csr=%lld cb=%lld dm=%lld yr=%lld csrok=%lld\\n",\n'
    '        g_ca[0], g_caq[0], g_ca[1], g_caq[1], g_ca[2], g_caq[2],\n'
    '        g_ca[3], g_caq[3], g_ca[4], g_cb, g_dm, g_yr, g_csr_ok);\n'
)

# 判题 c6：n=1960 / m=15232 / D=2 / fp32 / k=32 / bn=40 / 单批 / r 稀疏档（题面 r=1.0）
# 另补 n=4096 / 8192 / 24576 —— 跨过 host `csr_shaped` 的 `n >= 4096` 分界。
EXTRA = [
    ('c6judge-n1960-m15232',  1960, 15232, 2, 32, 1.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c6judge-n4096-m15232',  4096, 15232, 2, 32, 1.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c6judge-n8192-m15232',  8192, 15232, 2, 32, 1.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c6judge-n24576-m15232', 24576, 15232, 2, 32, 1.0, 'f32', 0, False, 400, 1, 1, (40,)),
]
KEYS = ('qc', 'qcq', 'ub', 'ubq', 't4', 't4q', 'gs', 'gsq', 'csr', 'cb', 'dm', 'yr', 'csrok')


def host_use_csr(n, m, k, d, dt, bn):
    """按 `op_host/radius.cpp` L104-112 逐条算 `csr_shaped`（本用例形状）。"""
    kW_h = (k & 7) != 0
    f16d2 = (dt == 'f16') and (d == 2)
    return bool(
        bn == 40 and d in (2, 3) and not (dt == 'f32' and d == 2 and False) and
        (4096 <= n <= 16777216) and
        (m >= (1024 if kW_h else 512)) and (m <= 131072) and
        (((f16d2 and k >= 16) or (k >= 32)) and (k <= 2048) and ((k & 7) == 0) or
         (dt == 'f32' and d == 2 and n <= 8192 and 9 <= k <= 31))
    )


def patch_driver():
    out, hit = [], 0
    old = 'const bool r = RadiusGlobalCSR<DD, FP16>(av[(size_t)bid], V2202Sync{&bar});'
    new = ('const bool csrKey = (av[(size_t)bid].n >= 4096);   // [c6_census] host L106 的 n>=4096\n'
           '                    bool r;\n'
           '                    if (csrKey) {\n'
           '                        r = RadiusGlobalCSR<DD, FP16>(av[(size_t)bid], V2202Sync{&bar});\n'
           '                    } else {\n'
           '                        RadiusRunRange<DD, FP16, false, false>(av[(size_t)bid], '
           'av[(size_t)bid].q0, av[(size_t)bid].q1, 0, 0x7FFFFFFFFFFFFFFFLL, 0, '
           '0x7FFFFFFFFFFFFFFFLL);\n'
           '                        r = true;   // [c6_census] USE_CSR=0：走 RunRange 真实路由\n'
           '                    }')
    for anchor, repl in RS.DRVFIX:
        if old in repl:
            out.append((anchor, repl.replace(old, new)))
            hit += 1
        else:
            out.append((anchor, repl))
    assert hit == 1, 'driver CSR call not found (%d)' % hit
    RS.DRVFIX = out


def patch(pkg):
    src = open(os.path.join(RS.ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'),
               encoding='utf-8').read()
    inj = []
    for name, anchor, repl, times in ARMS:
        assert src.count(anchor) == 1, 'arm anchor %s count=%d' % (name, src.count(anchor))
        inj.append((anchor, repl))
    # 内部件：ChainBatch（fp32 两条调用，两条都替换）/ DataCopyPad 两发 / y 标量读
    assert src.count(CB) == 2, 'ChainBatch anchor count=%d' % src.count(CB)
    inj.append((CB, '__atomic_fetch_add(&g_cb, 1, __ATOMIC_RELAXED); ' + CB))
    for a in (DM0, DM1):
        assert src.count(a) == 1, 'DataCopyPad anchor count=%d' % src.count(a)
        inj.append((a, a + '\n                __atomic_fetch_add(&g_dm, 1, __ATOMIC_RELAXED);'))
    assert src.count(YR) == 1, 'y-read anchor count=%d' % src.count(YR)
    inj.append((YR, YR + '\n                    __atomic_fetch_add(&g_yr, 1, __ATOMIC_RELAXED);'))
    RS.DECL = RS.DECL + EXTRA_DECL
    RS.INJ = list(RS.INJ) + inj
    i = RS.DUMP.rindex('} } g_v2202_dump; }')
    RS.DUMP = RS.DUMP[:i] + EXTRA_DUMP + RS.DUMP[i:]


def main(argv):
    pkgs = [a for a in argv[1:] if not a.startswith('--')] or ['v2469-nocsr']
    os.makedirs(RS.OUTD, exist_ok=True)
    for pkg in pkgs:
        patch_driver()
        patch(pkg)
        exe, sec = RS.build_exe(pkg, '_c6arm')
        print('=' * 132)
        print('[c6_census] %s   编译 %.2f s   （qc=QueryCells ub=UbDirect t4=Tile4Scan gs=GridScan csr=GlobalCSR）' % (pkg, sec))
        print('%-22s %-6s %-4s %-5s ' % ('case', 'n', 'UC', 'res')
              + ' '.join('%-6s' % k for k in KEYS) + '  /核(cb,dm,yr)')
        for spec in EXTRA:
            name, n, m, d, k, r, dt, ign, same, hf, bx, by, bns = spec
            uc = 1 if host_use_csr(n, m, k, d, dt, 40) else 0
            case = RS.ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                                 seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                                 nohit=False, same=same, bx=bx, by=by, half=hf)
            c = case[1]
            for bn in bns:
                out = os.path.join(RS.OUTD, '%s_%s_b%d_c6arm.txt' % (pkg, name, bn))
                raw, err = RS.ab.run(exe, c, out, bn)
                if raw is None:
                    print('%-22s %-6d %-4d CRASH %s' % (name, n, uc, (err or '')[-140:]))
                    continue
                ok, msg, det = RS.cmp_gold(raw, c)
                st = RS.parse_all(err)
                gv = lambda key: int(st.get(key, 0) or 0)
                per = ' cb=%.1f dm=%.1f yr=%.1f' % (gv('cb') / 40.0, gv('dm') / 40.0, gv('yr') / 40.0)
                print('%-22s %-6d %-4d %-5s ' % (name, n, uc, 'PASS' if ok else 'FAIL')
                      + ' '.join('%-6s' % st.get(key, '-') for key in KEYS) + per)
        print()
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))

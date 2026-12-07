# -*- coding: utf-8 -*-
"""入臂普查（第 2 步：钉死 m(c3) / k(c5) 的 CSR 翻转点 + 记录 CSR 之外到底跑哪条臂）。

做法：复用 `build/v2202_suite/run_suite.py` 的「整包 core + shim + 打过补丁的驱动 → 单 TU g++」，
      再用 **模块级属性 monkeypatch**（不碰任何冻结文件）把 8 条 fallback 臂的「尝试/兑现」计数
      插进 `RadiusRunRange`（L3493–3535），从 stderr 的 `STAT arm_*=` 行读回来。

⚠️ 口径（写进 ARM_TRUTH 时必须带）：本地 g++ 仿真只证**语义与入臂**，不是性能证据。
   驱动 `RadiusRunRange<DD, FP16>(a)` 用的是**默认模板参数** `SMALL_US=false, USE_CSR=false`
   ⇒ 仿真里的 fallback 链 = 真机 `USE_CSR=0` 那一支。对 fp16 格（c3/c5/c7/c8）与真机 `USE_CSR=1`
   那一支**行为等价**（Tile4Scan 在 DD!=2 或 kk>32 时自己 `return false`；UbDirect 在
   `DD!=2 || FP16` 时编译期就 `return false`），所以最终臂名一致 —— 但这一点必须显式说明。

用法：python -X utf8 -B build/arms_probe.py
"""
import io, os, sys, zlib

sys.path.insert(0, os.path.join(os.getcwd(), 'build', 'v2202_suite'))
import run_suite as RS          # noqa: E402
ab = RS.ab

PKG = 'v2335-us4-fma'

# ---------------------------------------------------------------------------
# 1) 追加计数器（模块属性，不写文件）
# ---------------------------------------------------------------------------
ARMS = [
    # key,              尝试计数名,        兑现计数名,        锚点（源码里逐字出现 1 次）
    ('ub', 'g_arm_ub', 'g_arm_ubok',
     'if (RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'),
    ('segv', 'g_arm_segv', 'g_arm_segvok',
     'if (RadiusRunSegVec<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'),
    ('t4', 'g_arm_t4', 'g_arm_t4ok',
     'if (RadiusTile4Scan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'),
    ('grid', 'g_arm_grid', 'g_arm_gridok',
     'if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'),
    ('smd', 'g_arm_smd', 'g_arm_smdok',
     'if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'),
]
VOID_ARMS = [
    ('vg', 'g_arm_vg',
     'RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);'),
    ('blk', 'g_arm_blk',
     'RadiusRunRangeBlocked<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);'),
]

DECL_EXTRA = '// ---- [arms_probe] fallback 臂计数（本脚本注入，源文件未改）----\n'
INJ_EXTRA = []
# cells 臂的锚点在跨行 `if (a.bx == 1 && a.by == 1 && armWorth &&` 里 ⇒ 用逗号表达式包成 bool
_CALL_A = 'RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)'
_ANCH_A = _CALL_A + ') { return; }'
DECL_EXTRA += 'static long long g_arm_cell = 0;\nstatic long long g_arm_cellok = 0;\n'
INJ_EXTRA.append((_ANCH_A,
                  '((void)__atomic_fetch_add(&g_arm_cell, 1, __ATOMIC_RELAXED), ' + _CALL_A +
                  ')) { __atomic_fetch_add(&g_arm_cellok, 1, __ATOMIC_RELAXED); return; }'))
for _tag, _try, _ok, _a in ARMS:
    DECL_EXTRA += 'static long long %s = 0;\nstatic long long %s = 0;\n' % (_try, _ok)
    _call = _a[len('if ('):-len(') { return; }')]
    INJ_EXTRA.append((_a, 'if (((void)__atomic_fetch_add(&%s, 1, __ATOMIC_RELAXED), %s))'
                           ' { __atomic_fetch_add(&%s, 1, __ATOMIC_RELAXED); return; }' % (_try, _call, _ok)))
for _tag, _try, _a in VOID_ARMS:
    DECL_EXTRA += 'static long long %s = 0;\n' % _try
    INJ_EXTRA.append((_a, '{ __atomic_fetch_add(&%s, 1, __ATOMIC_RELAXED); %s }' % (_try, _a)))

RS.DECL = RS.DECL + DECL_EXTRA
RS.INJ = list(RS.INJ) + INJ_EXTRA

_fmt = ' '.join('%s=%%lld' % k for k in
                ['arm_cell', 'arm_cellok', 'arm_ub', 'arm_ubok', 'arm_segv', 'arm_segvok',
                 'arm_t4', 'arm_t4ok', 'arm_grid', 'arm_gridok', 'arm_smd', 'arm_smdok',
                 'arm_vg', 'arm_blk'])
_args = ', '.join(['g_arm_cell', 'g_arm_cellok', 'g_arm_ub', 'g_arm_ubok',
                   'g_arm_segv', 'g_arm_segvok', 'g_arm_t4', 'g_arm_t4ok',
                   'g_arm_grid', 'g_arm_gridok', 'g_arm_smd', 'g_arm_smdok',
                   'g_arm_vg', 'g_arm_blk'])
_old = 'g_v2202_csr_ok, g_v2202_csr_no);'
assert RS.DUMP.count(_old) == 1
RS.DUMP = RS.DUMP.replace(
    _old,
    _old + '\n    fprintf(stderr, "STAT ' + _fmt + '\\n",\n        ' + _args + ');')

# ---------------------------------------------------------------------------
# 2) 形状清单
# ---------------------------------------------------------------------------
CASES = []
# c3：m 翻转点（n=17515, k=64, f16, d2）
for m in (100, 200, 346, 400, 480, 500, 510, 511, 512, 520, 600, 1024, 1500):
    CASES.append(('c3 m%-5d' % m, 17515, m, 2, 64, 'f16'))
# c5：k 翻转点（m=1515, f16, d3；n 两档）
for n in (61440, 57344):
    for k in (64, 72, 96, 120, 128, 160, 192, 256, 512):
        CASES.append(('c5 n%d k%-4d' % (n, k), n, 1515, 3, k, 'f16'))
# c5：k=64 时 m 是否也影响
for m in (1515, 2000, 3000, 6000):
    CASES.append(('c5 k64 m%-5d' % m, 61440, m, 3, 64, 'f16'))
# 对照：c4 / c6（已知 csrok=40）
CASES.append(('c4 n24025 m7585', 24025, 7585, 2, 64, 'f32'))
CASES.append(('c6 n5184 m15232 ', 5184, 15232, 2, 17, 'f32'))

COLS = ['csrok', 'csrno', 'arm_cell', 'arm_cellok', 'arm_ub', 'arm_ubok',
        'arm_t4', 'arm_t4ok', 'arm_grid', 'arm_gridok', 'arm_vg', 'arm_blk',
        'spok', 'poolg', 'vec', 'gmsk', 'dc']


def main():
    exe, cdt = RS.build_exe(PKG, '_armsprobe')
    print('编译 OK %.2f s  %s' % (cdt, os.path.basename(exe)))
    hdr = ['%-18s' % 'case'] + ['%s' % c.replace('arm_', '') for c in COLS] + ['ok']
    print(' '.join('%-6s' % h for h in hdr))
    rows = []
    for (nm, n, m, d, k, dt) in CASES:
        try:
            c = ab.case_of(nm, n, m, d, k, 6.0, ign=False, dtype=dt,
                           seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                           same=False, bx=1, by=1, half=400)[1]
            out = os.path.join(RS.OUTD, '_armsprobe_%s.txt'
                               % (nm.replace(' ', '_').replace('/', '-')) )
            raw, err = ab.run(exe, c, out, 40)
            st = RS.parse_all(err)
            ok = 'CRASH' if raw is None else ('OK' if RS.cmp_gold(raw, c)[0] else 'DIFF')
            vals = [st.get(x, -1) for x in COLS]
            rows.append((nm, vals, ok))
            print('%-18s' % nm + ' '.join('%-6d' % v for v in vals) + ' ' + ok)
            sys.stdout.flush()
        except Exception as e:
            print('%-18s EXC %s' % (nm, e))
            sys.stdout.flush()
    print('\n---- 摘要：CSR 兑现核数 ----')
    for nm, vals, ok in rows:
        print('%-18s csrok=%-3d csrno=%-3d  fallback: cells=%d/%d ub=%d t4=%d/%d grid=%d/%d vg=%d blk=%d  %s'
              % (nm, vals[0], vals[1], vals[2], vals[3], vals[4], vals[6], vals[7],
                 vals[8], vals[9], vals[10], vals[11], ok))


if __name__ == '__main__':
    main()

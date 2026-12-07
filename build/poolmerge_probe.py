# -*- coding: utf-8 -*-
"""池装填「发射次数 + 可合并性」普查（v2400-poolmerge 前置取证）。

只测三件事（不测性能）：
  1) `!f16s` 池装填循环（kernel L5092-5102）**每核发射多少次 `DataCopyPad`**；
  2) 相邻 run 是否满足 **GM 连续**（`cstart[s] == cstart[s-1]+ccnt[s-1]`）；注意这是**几何恒等式**，
     预期**绝大多数为假**，因为它要求 run 覆盖整行（`xhi-xlo+1 == gx`）；
  3) 每个 run 的 `ccnt % 8` 分布（UB 侧 `wr += (ccnt+7)&~7` 只在 `ccnt%8==0` 时不产生洞）。

注入点（monkeypatch 内存字符串；`ops/radius/` 一个字节不改）：
  在 L5094 `const int32_t cstart = u.cOff.GetValue((uint32_t)sCell[s]);` 之后。该行全包**逐字唯一**
  （fp16 分支写的是 `cstart = cst[s]`，L5086）。

用法：python -X utf8 -B build/poolmerge_probe.py
"""
import io, os, sys, zlib

sys.path.insert(0, os.path.join(os.getcwd(), 'build', 'v2202_suite'))
import run_suite as RS          # noqa: E402
ab = RS.ab

PKG = 'v2335-us4-fma'

GEO = '                const int32_t cstart = u.cOff.GetValue((uint32_t)sCell[s]);'

DECL = (
    '// ---- [poolmerge_probe] 池装填几何计数（脚本注入，源文件未改）----\n'
    'static long long g_pm_grp = 0, g_pm_run = 0, g_pm_dma = 0, g_pm_mod8 = 0;\n'
    'static long long g_pm_adj = 0, g_pm_adj8 = 0;\n'
    'static long long g_pm_n1 = 0, g_pm_n3 = 0, g_pm_nge4 = 0;\n'
)

BODY = """
                { static thread_local int32_t _pm_end = -1;
                  static thread_local int32_t _pm_m8 = 0;
                  if (s == 0) {
                      __atomic_fetch_add(&g_pm_grp, 1, __ATOMIC_RELAXED);
                      _pm_end = -1;
                      if (nsl == 1) { __atomic_fetch_add(&g_pm_n1, 1, __ATOMIC_RELAXED); }
                      else if (nsl <= 3) { __atomic_fetch_add(&g_pm_n3, 1, __ATOMIC_RELAXED); }
                      else { __atomic_fetch_add(&g_pm_nge4, 1, __ATOMIC_RELAXED); }
                  }
                  __atomic_fetch_add(&g_pm_run, 1, __ATOMIC_RELAXED);
                  __atomic_fetch_add(&g_pm_dma, (long long)((DD == 3) ? 4 : 3), __ATOMIC_RELAXED);
                  if ((ccnt & 7) != 0) { __atomic_fetch_add(&g_pm_mod8, 1, __ATOMIC_RELAXED); }
                  if (s > 0 && _pm_end == cstart) {
                      __atomic_fetch_add(&g_pm_adj, 1, __ATOMIC_RELAXED);
                      if (_pm_m8 != 0) { __atomic_fetch_add(&g_pm_adj8, 1, __ATOMIC_RELAXED); }
                  }
                  _pm_end = cstart + ccnt;
                  _pm_m8 = ((ccnt & 7) == 0) ? 1 : 0; }
"""

RS.DECL = RS.DECL + DECL
RS.INJ = list(RS.INJ) + [(GEO, GEO + BODY)]

_fmt = ('pm_grp=%lld pm_run=%lld pm_dma=%lld pm_mod8=%lld pm_adj=%lld '
        'pm_adj8=%lld pm_nsl1=%lld pm_nsl3=%lld pm_nslge4=%lld')
_args = ('g_pm_grp, g_pm_run, g_pm_dma, g_pm_mod8, g_pm_adj, g_pm_adj8, '
         'g_pm_n1, g_pm_n3, g_pm_nge4')
_old = 'g_v2202_csr_ok, g_v2202_csr_no);'
assert RS.DUMP.count(_old) == 1
RS.DUMP = RS.DUMP.replace(
    _old, _old + '\n    fprintf(stderr, "STAT ' + _fmt + '\\n",\n        ' + _args + ');')

CASES = [
    ('c4 n24025 m7585 k64', 24025, 7585, 2, 64, 'f32'),
    ('c4 n24025 m1600 k64', 24025, 1600, 2, 64, 'f32'),
    ('c4 n24025 m1200 k64', 24025, 1200, 2, 64, 'f32'),
    ('c4 n24025 m2000 k64', 24025, 2000, 2, 64, 'f32'),
    ('c6 n5184 m15232 k17', 5184, 15232, 2, 17, 'f32'),
]
COLS = ['csrok', 'csrno', 'spok', 'poolg', 'vec', 'gmsk',
        'pm_grp', 'pm_run', 'pm_dma', 'pm_mod8', 'pm_adj', 'pm_adj8',
        'pm_nsl1', 'pm_nsl3', 'pm_nslge4']


def main():
    exe, cdt = RS.build_exe(PKG, '_poolmerge')
    print('编译 OK %.2f s  %s' % (cdt, os.path.basename(exe)))
    print('%-22s' % 'case' + ' '.join('%-9s' % c for c in COLS) + ' ok')
    for (nm, n, m, d, k, dt) in CASES:
        try:
            c = ab.case_of(nm, n, m, d, k, 6.0, ign=False, dtype=dt,
                           seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                           same=False, bx=1, by=1, half=400)[1]
            out = os.path.join(RS.OUTD, '_pm_%s.txt' % nm.replace(' ', '_'))
            raw, err = ab.run(exe, c, out, 40)
            st = RS.parse_all(err)
            ok = 'CRASH' if raw is None else ('OK' if RS.cmp_gold(raw, c)[0] else 'DIFF')
            vals = [st.get(x, -1) for x in COLS]
            print('%-22s' % nm + ' '.join('%-9d' % v for v in vals) + ' ' + ok)
            sys.stdout.flush()
        except Exception as e:
            import traceback
            print('%-22s EXC %s' % (nm, e))
            traceback.print_exc()
            sys.stdout.flush()


if __name__ == '__main__':
    main()

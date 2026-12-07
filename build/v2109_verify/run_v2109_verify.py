""" [v2109] 40-thread true-sync gate for ops/radius/v2109-c5-qtail-hist2

从 build/v2102_gate/_run_child.py（冻结区，只读）生成 _run_v2109_child.py，
再套用 v2104 的全部替换（PKG/OUTD/JSON/unw 对齐/pfx 允 80）加上本包两处新证据。

用法： python -X utf8 -B build\v2109_verify\run_v2109_verify.py [用例名筛选...]
"""
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'build', 'v2102_gate', '_run_child.py')
OUTD = os.path.join(ROOT, 'build', 'v2109_verify', '_out')
os.makedirs(OUTD, exist_ok=True)
GEN = os.path.join(ROOT, 'build', 'v2109_verify', '_run_v2109_child.py')


def _rep(src, old, new, tag):
    if src.count(old) != 1:
        raise SystemExit('anchor mismatch (%s): %d' % (tag, src.count(old)))
    return src.replace(old, new)


src = io.open(SRC, encoding='utf-8').read()

# ---------- 与 v2104 完全相同的换包替换 ----------
src = _rep(src, "PKG = 'v2102-c3-csr-unlock'", "PKG = 'v2109-c5-qtail-hist2'", 'pkg')
src = _rep(src, "OUTD = 'D:\\\\cann_gcc_2026_mfg\\\\build\\\\v2102_gate\\\\_out_child'",
           "OUTD = r'%s'" % OUTD, 'outd')
src = _rep(src, 'v2102_child.json', 'v2109_child.json', 'json')
src = _rep(src,
           "if (out[(size_t)t] == -999) { ++unw0; }\n        if (out[(size_t)(m * k + t)] == -999) { ++unw1; }",
           "if (o0p[(size_t)t] == -999) { ++unw0; }\n        if (o0p[(size_t)(m * k + t)] == -999) { ++unw1; }",
           'unw')
src = _rep(src, "_pfxok = (_pfx == 40) if _ht else (_pfx == 0)",
           "_pfxok = (_pfx in (40, 80)) if _ht else (_pfx == 0)", 'pfx')

# ---------- [v2109] 继承 v2104 追加的 c6 kW 用例（从父门禁生成物里整段取，避免手抄出错）----------
_PAR = os.path.join(ROOT, 'build', 'v2104_gate', '_run_v2104_child.py')
_p = io.open(_PAR, encoding='utf-8').read()
_i = _p.index('    # ---- [v2104] extra v2103 c6 kW cases')
_j = _p.index(']\n', _i)
_EXTRA = _p[_i:_j]
_anchor = "    ('c6-k31'        ,   8192,  16000, 2,   31, 0.126, 0, 0, 0, 0, 1, 32, 1024),\n"
src = _rep(src, _anchor, _anchor + _EXTRA, 'c6extra')

# ---------- [v2109] 探针表 16 -> 24 槽（pb[0] = HIST2 L1，pb[16] = QTAIL 幽灵槽）----------
src = _rep(src, 'static thread_local long long g_pb[16] = {0};',
           'static thread_local long long g_pb[24] = {0};', 'gpb')
src = _rep(src, 'if (id < 0 || id >= 16) { return; }',
           'if (id < 0 || id >= 24) { return; }', 'idrange')
src = _rep(src, 'if (id == 1) { ++g_pbu[bk]; } else if (id == 2 || id == 5) { ++g_pbs[bk]; }',
           'if (id == 1) { ++g_pbu[bk]; } else if (id == 2 || id == 5) { ++g_pbs[bk]; }\n'
           '    else if (id == 17) { ++g_pba[16 + (v & 7)]; }   // [v2109] qsArm 命中 nhx 的模 8 分布',
           'id17')
src = _rep(src, 'std::vector<long long> pbv(40 * 16, 0), pbu_v(40 * 24, 0)',
           'std::vector<long long> pbv(40 * 24, 0), pbu_v(40 * 24, 0)', 'pbv')
src = _rep(src, 'for (int i = 0; i < 16; ++i) { pbv[t * 16 + i] = g_pb[i]; }',
           'for (int i = 0; i < 24; ++i) { pbv[t * 24 + i] = g_pb[i]; }', 'copy')
src = _rep(src, 'long long pb[16] = {0}, pbu[24] = {0}',
           'long long pb[24] = {0}, pbu[24] = {0}', 'pbdecl')
src = _rep(src, 'for (int i = 0; i < 16; ++i) {\n                if (i == 11) {',
           'for (int i = 0; i < 24; ++i) {\n                if (i == 11) {', 'pbagg')
src = _rep(src,
           '                if (i == 11) { if (pbv[t * 16 + 11] > pb[11]) { pb[11] = pbv[t * 16 + 11]; } }',
           '                if (i == 11) { if (pbv[t * 24 + 11] > pb[11]) { pb[11] = pbv[t * 24 + 11]; } }', 'pbv11')
src = _rep(src, 'pb[i] += pbv[t * 16 + i];', 'pb[i] += pbv[t * 24 + i];', 'pbvi')

# ---------- [v2109] 汇总行：qbn 与 qtail_mod8 分开，加 hist2:l1 / qtail ----------
src = _rep(src,
           '        std::printf(" | batch_qbn:");\n'
           '        for (int i = 0; i < 24; ++i) { if (pba[i]) { std::printf(" %d:%lld", i, pba[i]); } }\n'
           '        std::printf("\\n");',
           '        std::printf(" | batch_qbn:");\n'
           '        for (int i = 0; i < 16; ++i) { if (pba[i]) { std::printf(" %d:%lld", i, pba[i]); } }\n'
           '        std::printf(" | qtail_mod8:");\n'
           '        for (int i = 16; i < 24; ++i) { if (pba[i]) { std::printf(" %d:%lld", i - 16, pba[i]); } }\n'
           '        std::printf(" | hist2:l1=%lld qtail=%lld\\n", pb[0], pb[16]);',
           'prbline')

# ---------- 驱动侧：解析与断言 ----------
src = _rep(src, '    PREFIX = {}; PART = {}; GS = {}; CP = {}',
           '    PREFIX = {}; PART = {}; GS = {}; CP = {}\n'
           '    H2L1 = {}; QTL = {}; QTM = {}', 'decl')
src = _rep(src, "        CSTAT[name] = (nok, nqsum, eq, PREFIX.get(name, -1), PART.get(name, -1),\n"
                "                       GS.get(name, -1), CP.get(name, -1))",
           "        CSTAT[name] = (nok, nqsum, eq, PREFIX.get(name, -1), PART.get(name, -1),\n"
           "                       GS.get(name, -1), CP.get(name, -1))\n"
           "        _mh2 = re.search(r'hist2:l1=(\\d+) qtail=(\\d+)', note[1])\n"
           "        if _mh2 is not None:\n"
           "            H2L1[name] = int(_mh2.group(1)); QTL[name] = int(_mh2.group(2))\n"
           "        _mqt = re.search(r'qtail_mod8:([^|]*)', note[1])\n"
           "        if _mqt is not None:\n"
           "            for _tok in _mqt.group(1).split():\n"
           "                _a, _b = _tok.split(':')\n"
           "                QTM[int(_a)] = QTM.get(int(_a), 0) + int(_b)", 'parse')
src = _rep(src,
           "        pxt = ' nospOK=%s tb=%s' % (_m1.group(1).strip() if _m1 else '?',\n"
           "                                   _m2.group(1).strip() if _m2 else '?')",
           "        pxt = ' nospOK=%s tb=%s h2=%s qt=%s' % (_m1.group(1).strip() if _m1 else '?',\n"
           "                                   _m2.group(1).strip() if _m2 else '?',\n"
           "                                   H2L1.get(name, -1), QTL.get(name, -1))", 'pxt')

_assert = """    print('  ================ [v2109] HIST2 / QTAIL 机制执行证据 ================')
    _h2bad = 0
    _qtcase = 0
    for (_nm, _n, _m, _d, _k, _r, _f16, _ig, _sm, _ho, _ht, _wgs, _wcp) in CASES:
        _l1 = H2L1.get(_nm, -1)
        _qt = QTL.get(_nm, -1)
        _w1 = 16 if _ht else 0
        if _l1 != _w1:
            _h2bad += 1
            print('  FAIL[HIST2] %-16s L1 tan zhen = %d, expect %d' % (_nm, _l1, _w1))
        if (not _ht) and (_qt != 0):
            _h2bad += 1
            print('  FAIL[QTAIL] %-16s fallback case still runs qsArm ghost path (qtail=%d)' % (_nm, _qt))
        if _qt > 0:
            _qtcase += 1
    print('  HIST2 L1 probe total = %d (hit cases %d x 16)'
          % (sum(H2L1.values()), sum(1 for v in H2L1.values() if v == 16)))
    print('  QTAIL ghost-slot fires = %d in %d cases' % (sum(QTL.values()), _qtcase))
    print('  QTAIL nhx&7 histogram (qsArm hits): ' + '  '.join('%d:%d' % (k, QTM[k]) for k in sorted(QTM)))
    _qtmod = sum(v for k, v in QTM.items() if k != 0)
    print('  qsArm hits with nhx not a multiple of 8 = %d (parent ran per-lane scalar SetValue here)' % _qtmod)
    if sum(QTL.values()) <= 0:
        _h2bad += 1
        print('  FAIL[QTAIL] pad8>nhx never fired in any case -> new path not executed')
    if _qtmod <= 0:
        _h2bad += 1
        print('  FAIL[QTAIL] all qsArm hits are multiples of 8 -> ghost path has no coverage')
    bad += _h2bad
"""
src = _rep(src, "    if bad == 0:\n        print('  RESULT: PASS", _assert + "    if bad == 0:\n        print('  RESULT: PASS", 'assert')

with io.open(GEN, 'w', encoding='utf-8', newline='\n') as f:
    f.write(src)

import subprocess
rc = subprocess.call([sys.executable, '-X', 'utf8', '-B', GEN] + sys.argv[1:])
sys.exit(rc)

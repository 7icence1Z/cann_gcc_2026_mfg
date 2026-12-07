#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""34-case 40-thread gate for ops/radius/v2072-t11-combo.

Reuses the frozen `build/v2071_gate/gate_v2071_csr.py` **as a module** (read-only import):
its 30 cases / assertions are taken verbatim, then three additions are applied:
  * probe array 11 -> 12 slots, new slot 11 = 每核 Stage-5 实处理查询数（驱动侧取 **max**）
  * 4 extreme skew / dominant-cell cases from `build/v2070_gate/_run_matrix.py`
    (`skew-x31` hot=2 / `qcell-dom-d2` hot=3 / `qcell-dom-d3` hot=3 / `qbimodal-d2` hot=4),
    which needs v2070's multi-mode hot generator patched into the driver
  * assertion: `AFTER max_q == ceil(m/40)` on every hit case (zero-extra-sync weighted
    equal-query-count partition => every core owns floor/ceil(m/40) queries)

Usage: python -X utf8 -B build/v2072_gate/gate_v2072_csr.py
"""
import importlib.util
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "build" / "v2072_gate"
OUT.mkdir(parents=True, exist_ok=True)
PKG = "v2072-t11-combo"
KER = ROOT / "ops" / "radius" / PKG / "op_kernel" / "radius.cpp"


def load_v2071():
    spec = importlib.util.spec_from_file_location(
        "g2071", str(ROOT / "build/v2071_gate/gate_v2071_csr.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.OUT = OUT
    m.PKG = PKG
    m.KER = KER
    m.OUTD = "os.path.join(ROOT, 'build', 'v2072_gate', '_out')"
    return m


# ---------------------------------------------------------------- probes 11 -> 12
PROBE12 = [
    ("std::vector<long long> pbv(40 * 8, 0), pbu_v(40 * 24, 0), pbs_v(40 * 24, 0), pba_v(40 * 24, 0);",
     "std::vector<long long> pbv(40 * 12, 0), pbu_v(40 * 24, 0), pbs_v(40 * 24, 0), pba_v(40 * 24, 0);"),
    ("                for (int i = 0; i < 8; ++i) { pbv[t * 8 + i] = g_pb[i]; }",
     "                for (int i = 0; i < 12; ++i) { pbv[t * 12 + i] = g_pb[i]; }"),
    ("        long long pb[8] = {0}, pbu[24] = {0}, pbs[24] = {0}, pba[24] = {0};",
     "        long long pb[12] = {0}, pbu[24] = {0}, pbs[24] = {0}, pba[24] = {0};"),
    # slot 11 = **max over cores**（分区均衡度）；其余槽沿用累加语义
    ("            for (int i = 0; i < 8; ++i) { pb[i] += pbv[t * 8 + i]; }",
     "            for (int i = 0; i < 12; ++i) {\n"
     "                if (i == 11) { if (pbv[t * 12 + 11] > pb[11]) { pb[11] = pbv[t * 12 + 11]; } }\n"
     "                else { pb[i] += pbv[t * 12 + i]; }\n"
     "            }"),
    ('        std::printf("PROBE spok=%lld nosok=%lld batch=%lld qs=%lld qsok=%lld qsfb=%lld halo=%lld used_spOK:",\n'
     '                    pb[2], pb[1], pb[3], pb[6], pb[7], pb[4], pb[5]);',
     '        std::printf("PROBE spok=%lld nosok=%lld batch=%lld qs=%lld qsok=%lld qsfb=%lld halo=%lld'
     ' cache=%lld fon=%lld pfx=%lld part=%lld used_spOK:",\n'
     '                    pb[2], pb[1], pb[3], pb[6], pb[7], pb[4], pb[5], pb[8], pb[9], pb[10], pb[11]);'),
    ("static thread_local long long g_pb[8] = {0};",
     "static thread_local long long g_pb[12] = {0};"),
    ("    if (id < 0 || id >= 8) { return; }\n    ++g_pb[id];",
     "    if (id < 0 || id >= 12) { return; }\n"
     "    if (id == 11) { g_pb[11] += v; return; }   // [v2072] 值累加 = 本核 Stage-5 实处理查询数\n"
     "    ++g_pb[id];"),
]

# ---------------------------------------------------------------- v2070 hot generator
HOT_PATCH = [
    ("""    std::vector<float> fx((size_t)(n * dd));
    for (int64_t i = 0; i < n; ++i) {
        const bool inHot = (hot != 0) && (i >= n / 8);
        for (int c = 0; c < dd; ++c) {
            fx[(size_t)(i * dd + c)] = inHot ? NextF(-0.012f, 0.012f) : NextF(-1.0f, 1.0f);
        }
    }
    std::vector<float> fy((size_t)(m * dd));
    for (int64_t i = 0; i < m; ++i) {
        const bool qHot = (hot != 0) && (i % 4 == 0);
        for (int c = 0; c < dd; ++c) {
            fy[(size_t)(i * dd + c)] = qHot ? NextF(-0.012f, 0.012f)
                                    : (same ? fx[(size_t)((i % n) * dd + c)] : NextF(-1.0f, 1.0f));
        }
    }""",
     """    // ===== [v2072] hot 档 0/1 与父包 RNG 序列逐位相同；2/3/4 来自 v2070 的偏斜档 =====
    const bool ptHot = (hot == 1) || (hot == 2);
    const int64_t nHotFrom = (hot == 2) ? (n / 32) : (n / 8);
    std::vector<float> fx((size_t)(n * dd));
    for (int64_t i = 0; i < n; ++i) {
        const bool inHot = ptHot && (i >= nHotFrom);
        for (int c = 0; c < dd; ++c) {
            fx[(size_t)(i * dd + c)] = inHot ? NextF(-0.012f, 0.012f) : NextF(-1.0f, 1.0f);
        }
    }
    std::vector<float> fy((size_t)(m * dd));
    for (int64_t i = 0; i < m; ++i) {
        bool qHot = false;
        float qcx = 0.0f, qw = 0.012f;
        if (hot == 1) { qHot = (i % 4 == 0); }
        else if (hot == 2) { qHot = (i % 16 != 0); }
        else if (hot == 3) { qHot = (i % 16 != 0); qw = 0.004f; }
        else if (hot == 4) {
            if (i % 2 == 0) { qHot = true; qw = 0.004f; }
            else if (i % 4 == 1) { qHot = true; qw = 0.004f; qcx = 0.5f; }
        }
        for (int c = 0; c < dd; ++c) {
            float v;
            if (qHot) { v = (c == 0) ? (qcx + NextF(-qw, qw)) : NextF(-qw, qw); }
            else { v = same ? fx[(size_t)((i % n) * dd + c)] : NextF(-1.0f, 1.0f); }
            fy[(size_t)(i * dd + c)] = v;
        }
    }"""),
]

# ---------------------------------------------------------------- 4 extreme cases
_A = "    ('kW-k25-nofit',         4096,  4096,  2, 25,  0.126, 0,  0,  0,  0, 0),  # staging 放不进 o0"
_NEW = _A + "\n" + (
    "    # ---- [v2070 沿用] 极端偏斜 / 单格支配（均衡分区最该赢的 4 个形态）----\n"
    "    ('skew-x31',            20480,  6144,  2, 64,  0.126, 0,  0,  0,  2, 1),"
    "  # 31/32 点 + 15/16 查询挤 ±0.012\n"
    "    ('qcell-dom-d2',        20480,  8192,  2, 64,  0.126, 0,  0,  0,  3, 1),"
    "  # 单格支配（只压查询）\n"
    "    ('qcell-dom-d3',        61440,  5120,  3, 64,  0.100, 1,  0,  0,  3, 1),"
    "  # D=3 单格支配\n"
    "    ('qbimodal-d2',         20480,  8192,  2, 64,  0.126, 0,  0,  0,  4, 1),"
    "  # 双簇查询")
EXTRA_CASES = [(_A, _NEW)]

# ---------------------------------------------------------------- AFTER max_q assertion
AFTER_PATCH = [
    ("    QSCELL = {}; QSSORT = {}; QSFB = {}; HALO = {}; CACHE = {}; FON = {}; PREFIX = {}",
     "    QSCELL = {}; QSSORT = {}; QSFB = {}; HALO = {}; CACHE = {}; FON = {}; PREFIX = {}; PART = {}"),
    ("        mhl = re.search(r'halo=(\\d+) cache=(\\d+) fon=(\\d+) pfx=(\\d+)', note[1])",
     "        mhl = re.search(r'halo=(\\d+) cache=(\\d+) fon=(\\d+) pfx=(\\d+) part=(\\d+)', note[1])"),
    ("            FON[name] = int(mhl.group(3)); PREFIX[name] = int(mhl.group(4))",
     "            FON[name] = int(mhl.group(3)); PREFIX[name] = int(mhl.group(4))\n"
     "            PART[name] = int(mhl.group(5))"),
    ("        if bad == 0:\n"
     "            print('RESULT: PASS   (%d 个用例：40 线程真同步 A/B 逐字节相同 + 全 ok'",
     "        # ---- [v2072] 均衡分区：每核 Stage-5 实处理查询数的 **max** 必须 == ceil(m/40) ----\n"
     "        _pb = 0\n"
     "        for _pc in CASES:\n"
     "            if not _pc[10]:\n"
     "                continue\n"
     "            _exp = -((-int(_pc[2])) // 40)\n"
     "            if PART.get(_pc[0], -1) != _exp:\n"
     "                _pb += 1\n"
     "                print('  FAIL：[v2072] %s 的 AFTER max_q = %r（应 ceil(m/40) = %d）'\n"
     "                      % (_pc[0], PART.get(_pc[0]), _exp))\n"
     "        if _pb:\n"
     "            bad += _pb\n"
     "        else:\n"
     "            print('  均衡分区证据：AFTER max_q == ceil(m/40) 全 %d 例成立（%s）'\n"
     "                  % (len([_c for _c in CASES if _c[10]]),\n"
     "                     ' '.join('%s=%d' % (_c[0], PART.get(_c[0], -1)) for _c in CASES if _c[10])))\n"
     "        if bad == 0:\n"
     "            print('RESULT: PASS   (%d 个用例：40 线程真同步 A/B 逐字节相同 + 全 ok'"),
]


def step_prefire():
    print("================ [1/3] prefire check (%s, parent = %s) ================" % (PKG, "v2071"),
          flush=True)
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", "build/_prefire_check.py",
                        "--parent=ops/radius/v2071-c6-c3-base", "ops/radius/%s" % PKG],
                       cwd=str(ROOT))
    if r.returncode != 0:
        raise SystemExit("prefire check FAILED (rc=%d)" % r.returncode)
    return 0


def run_case_matrix():
    g = load_v2071()
    text = g.SRC.read_text(encoding="utf-8")
    patches = ([("PKG = 'v2056-csr-halo2d'", "PKG = '%s'" % PKG),
                ("OUTD = os.path.join(HERE, '_out')", "OUTD = %s" % g.OUTD)]
               + PROBE12 + g.CASE_PATCHES + g.ASSERT_PATCHES + g.T9_HALO_PATCHES
               + HOT_PATCH + EXTRA_CASES + AFTER_PATCH)
    for old, new in patches:
        assert old in text, "anchor missing: %r" % (old[:100],)
        text = text.replace(old, new, 1)
    dst = OUT / "_run_matrix.py"
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("\n================ [2/3] 34-case 40-thread A/B matrix (%s) ================" % PKG,
          flush=True)
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", str(dst)] + sys.argv[1:],
                       cwd=str(ROOT))
    return r.returncode


def main():
    g = load_v2071()
    g.step_unit()
    step_prefire()
    rc = run_case_matrix()
    if rc != 0:
        print("\nGATE FAILED on %s (rc=%d)" % (PKG, rc), flush=True)
        return rc
    print("\nGATE PASSED ON %s!" % PKG, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

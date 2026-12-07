#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""34-case 40-thread gate for ops/radius/v2087-c4c5-o1s2.

Frozen-on-disk reuse (read-only import，绝不改写）：
  * `build/v2071_gate/gate_v2071_csr.py`  —— 30 用例 / 断言 / 驱动补丁的权威来源
  * `build/v2072_gate/gate_v2072_csr.py`  —— 上一包的 34 用例扩展（本脚本按同一形态复刻）
本包相对 v2072 只有一处改动（见包内 NOTES.md §2），门禁在 v2072 的
34 用例 + 12 槽探针之上再加第 13 槽：

  * 探针 12 = 每批 `nb - 1` 的累加 ⇒ **铺宽量** Σ(nb-1)（>0 才算 Stage-5 "查询铺进 lane" 真跑；
    AGENTS §9 ⑳ 与 `v1290-qtile8` / `v1231-idrow` 两例都死在"机制 0 次"）
  * 沿用 v2072 的 `part` 槽断言（`AFTER max_q == ceil(m/40)`）：本包没动分区，
    这条是回归保护，不是新增变量

用法： python -X utf8 -B build/v2087_gate/gate_v2087_csr.py
"""
import importlib.util
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "build" / "v2087_gate"
OUT.mkdir(parents=True, exist_ok=True)
PKG = "v2087-c4c5-o1s2"
KER = ROOT / "ops" / "radius" / PKG / "op_kernel" / "radius.cpp"
PARENT = "v2072-t11-combo"


def load_v2071():
    spec = importlib.util.spec_from_file_location(
        "g2071", str(ROOT / "build/v2071_gate/gate_v2071_csr.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.OUT = OUT
    m.PKG = PKG
    m.KER = KER
    m.OUTD = "os.path.join(ROOT, 'build', 'v2087_gate', '_out')"
    return m


# ---------------------------------------------------------------- probes 12 -> 13
PROBE13 = [
    ("std::vector<long long> pbv(40 * 8, 0), pbu_v(40 * 24, 0), pbs_v(40 * 24, 0), pba_v(40 * 24, 0);",
     "std::vector<long long> pbv(40 * 13, 0), pbu_v(40 * 24, 0), pbs_v(40 * 24, 0), pba_v(40 * 24, 0);"),
    ("                for (int i = 0; i < 8; ++i) { pbv[t * 8 + i] = g_pb[i]; }",
     "                for (int i = 0; i < 13; ++i) { pbv[t * 13 + i] = g_pb[i]; }"),
    ("        long long pb[8] = {0}, pbu[24] = {0}, pbs[24] = {0}, pba[24] = {0};",
     "        long long pb[13] = {0}, pbu[24] = {0}, pbs[24] = {0}, pba[24] = {0};"),
    # slot 11 = **max over cores**（分区均衡度）；slot 12 = 累加（批化触发次数）
    ("            for (int i = 0; i < 8; ++i) { pb[i] += pbv[t * 8 + i]; }",
     "            for (int i = 0; i < 13; ++i) {\n"
     "                if (i == 11) { if (pbv[t * 13 + 11] > pb[11]) { pb[11] = pbv[t * 13 + 11]; } }\n"
     "                else { pb[i] += pbv[t * 13 + i]; }\n"
     "            }"),
    ('        std::printf("PROBE spok=%lld nosok=%lld batch=%lld qs=%lld qsok=%lld qsfb=%lld halo=%lld used_spOK:",\n'
     '                    pb[2], pb[1], pb[3], pb[6], pb[7], pb[4], pb[5]);',
     '        std::printf("PROBE spok=%lld nosok=%lld batch=%lld qs=%lld qsok=%lld qsfb=%lld halo=%lld'
     ' cache=%lld fon=%lld pfx=%lld part=%lld nbx=%lld used_spOK:",\n'
     '                    pb[2], pb[1], pb[3], pb[6], pb[7], pb[4], pb[5], pb[8], pb[9], pb[10], pb[11], pb[12]);'),
    ("static thread_local long long g_pb[8] = {0};",
     "static thread_local long long g_pb[13] = {0};"),
    ("    if (id < 0 || id >= 8) { return; }\n    ++g_pb[id];",
     "    if (id < 0 || id >= 13) { return; }\n"
     "    if (id == 11) { g_pb[11] += v; return; }   // [v2072] 值累加 = 本核 Stage-5 实处理查询数\n"
     "    if (id == 12) { g_pb[12] += v; return; }   // [v2084] 值累加 = 本包每批省掉的 drain 数\n"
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
    "    # ---- [v2070 沿用] 极端偏斜 / 单格支配（批化 + 均衡分区最该赢的 4 个形态）----\n"
    "    ('skew-x31',            20480,  6144,  2, 64,  0.126, 0,  0,  0,  2, 1),"
    "  # 31/32 点 + 15/16 查询挤 ±0.012\n"
    "    ('qcell-dom-d2',        20480,  8192,  2, 64,  0.126, 0,  0,  0,  3, 1),"
    "  # 单格支配（只压查询）\n"
    "    ('qcell-dom-d3',        61440,  5120,  3, 64,  0.100, 1,  0,  0,  3, 1),"
    "  # D=3 单格支配\n"
    "    ('qbimodal-d2',         20480,  8192,  2, 64,  0.126, 0,  0,  0,  4, 1),"
    "  # 双簇查询")
EXTRA_CASES = [(_A, _NEW)]

# ---------------------------------------------------------------- AFTER 断言（part 回归 + nbx 触发）
AFTER_PATCH = [
    ("    QSCELL = {}; QSSORT = {}; QSFB = {}; HALO = {}; CACHE = {}; FON = {}; PREFIX = {}",
     "    QSCELL = {}; QSSORT = {}; QSFB = {}; HALO = {}; CACHE = {}; FON = {}; PREFIX = {};"
     " PART = {}; NBX = {}"),
    ("        mhl = re.search(r'halo=(\\d+) cache=(\\d+) fon=(\\d+) pfx=(\\d+)', note[1])",
     "        mhl = re.search(r'halo=(\\d+) cache=(\\d+) fon=(\\d+) pfx=(\\d+) part=(\\d+)"
     " nbx=(\\d+)', note[1])"),
    ("            FON[name] = int(mhl.group(3)); PREFIX[name] = int(mhl.group(4))",
     "            FON[name] = int(mhl.group(3)); PREFIX[name] = int(mhl.group(4))\n"
     "            PART[name] = int(mhl.group(5)); NBX[name] = int(mhl.group(6))"),
    ("        if bad == 0:\n"
     "            print('RESULT: PASS   (%d 个用例：40 线程真同步 A/B 逐字节相同 + 全 ok'",
     "        # ---- [v2072 回归] 均衡分区：每核 Stage-5 实处理查询数的 **max** 必须 == ceil(m/40) ----\n"
     "        _pb = 0\n"
     "        for _pc in CASES:\n"
     "            if not _pc[10]:\n"
     "                continue\n"
     "            _exp = -((-int(_pc[2])) // 40)\n"
     "            if PART.get(_pc[0], -1) != _exp:\n"
     "                _pb += 1\n"
     "                print('  FAIL：[v2072 回归] %s 的 AFTER max_q = %r（应 ceil(m/40) = %d）'\n"
     "                      % (_pc[0], PART.get(_pc[0]), _exp))\n"
     "        if _pb:\n"
     "            bad += _pb\n"
     "        else:\n"
     "            print('  均衡分区回归：AFTER max_q == ceil(m/40) 全 %d 例成立'\n"
     "                  % len([_c for _c in CASES if _c[10]]))\n"
     "        # ---- [v2084] 变更 1 的**触发证据**：Σ(nb-1) > 0 才算批化真跑 ----\n"
     "        _nbx = sum(NBX.get(_c[0], 0) for _c in CASES)\n"
     "        _z = [ _c[0] for _c in CASES if _c[10] and NBX.get(_c[0], 0) > 0 ]\n"
     "        print('  批化触发证据：Σ(nb-1) = %d；真跑到批化（nb>=2）的用例 %d/%d：%s'\n"
     "              % (_nbx, len(_z), len([_c for _c in CASES if _c[10]]),\n"
     "                 ' '.join('%s=%d' % (_c[0], NBX.get(_c[0], 0)) for _c in CASES\n"
     "                          if _c[10] and NBX.get(_c[0], 0) > 0)))\n"
     "        if _nbx <= 0:\n"
     "            bad += 1\n"
     "            print('  FAIL：[v2084] 批化一次没触发（Σ(nb-1) = 0）⇒ 变更 1 是死代码')\n"
     "        if bad == 0:\n"
     "            print('RESULT: PASS   (%d 个用例：40 线程真同步 A/B 逐字节相同 + 全 ok'"),
]


def step_prefire():
    print("================ [1/3] prefire check (%s, parent = %s) ================"
          % (PKG, PARENT), flush=True)
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", "build/_prefire_check.py",
                        "--parent=ops/radius/%s" % PARENT, "ops/radius/%s" % PKG],
                       cwd=str(ROOT))
    if r.returncode != 0:
        raise SystemExit("prefire check FAILED (rc=%d)" % r.returncode)
    return 0


def run_case_matrix():
    g = load_v2071()
    text = g.SRC.read_text(encoding="utf-8")
    patches = ([("PKG = 'v2056-csr-halo2d'", "PKG = '%s'" % PKG),
                ("OUTD = os.path.join(HERE, '_out')", "OUTD = %s" % g.OUTD)]
               + PROBE13 + g.CASE_PATCHES + g.ASSERT_PATCHES + g.T9_HALO_PATCHES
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

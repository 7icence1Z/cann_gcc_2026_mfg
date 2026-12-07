# -*- coding: utf-8 -*-
"""[v2091 · F1-QBT] 34 用例 40 线程真同步门禁。

以 v2072 门禁的 patch 链为唯一来源（`build/v2071_gate/gate_v2071_csr.py` 的
`CASE_PATCHES/ASSERT_PATCHES/T9_HALO_PATCHES` + v2072 的 `HOT_PATCH/EXTRA_CASES/AFTER_PATCH`），
本文件只追加两件事：

  * 探针 12 -> 14 槽：
      id 11 = 每核 Stage-5 实处理查询数（驱动取 max，v2072 语义，用来验 `max_q == ceil(m/40)`）
      id 12 = `spOK` 批中 `nb >= 8` 的批次数（本包唯一变量的**执行证据**）
      id 13 = `spOK` 批的 `nb` 上界（**每线程取 max、驱动再取 max**）
  * 断言：`nb >= 8` 真的在 `as = 256`（al <= 256）的稀疏格上触发；
    并且记录 `halo-c4-real` / `halo-c4-r012-d2` 的 `nbmax`（它们的 `al = 768/704`
    ⇒ `as = 768` ⇒ `TbB = 4096/768 = 5`，物理上到不了 8，见 NOTES）。

用法：
  python -X utf8 -B build/v2091_gate/gate_v2091_csr.py                # 34 例全跑
  python -X utf8 -B build/v2091_gate/gate_v2091_csr.py halo-c4-r005  # 调参单跑（断言会报不全，只看 PROBE）
"""
import importlib.util
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "build" / "v2091_gate"
OUT.mkdir(parents=True, exist_ok=True)
PKG = "v2091-f1-qbt-csr"
PARENT = "v2072-t11-combo"
KER = ROOT / "ops" / "radius" / PKG / "op_kernel" / "radius.cpp"


def _load(rel, name):
    spec = importlib.util.spec_from_file_location(name, str(ROOT / rel))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def load_v2072():
    m = _load("build/v2072_gate/gate_v2072_csr.py", "g2072")
    return m


def load_v2071():
    spec = importlib.util.spec_from_file_location(
        "g2071", str(ROOT / "build/v2071_gate/gate_v2071_csr.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.OUT = OUT
    m.PKG = PKG
    m.KER = KER
    m.OUTD = "os.path.join(ROOT, 'build', 'v2091_gate', '_out')"
    return m


# ---------------------------------------------------------------- probes 12 -> 14
PROBE14 = [
    ("std::vector<long long> pbv(40 * 8, 0), pbu_v(40 * 24, 0), pbs_v(40 * 24, 0), pba_v(40 * 24, 0);",
     "std::vector<long long> pbv(40 * 14, 0), pbu_v(40 * 24, 0), pbs_v(40 * 24, 0), pba_v(40 * 24, 0);"),
    ("                for (int i = 0; i < 8; ++i) { pbv[t * 8 + i] = g_pb[i]; }",
     "                for (int i = 0; i < 14; ++i) { pbv[t * 14 + i] = g_pb[i]; }"),
    ("        long long pb[8] = {0}, pbu[24] = {0}, pbs[24] = {0}, pba[24] = {0};",
     "        long long pb[14] = {0}, pbu[24] = {0}, pbs[24] = {0}, pba[24] = {0};"),
    # 11 = 每核 qn 总和（驱动取 max）；13 = 每线程 nb 上界（驱动取 max）；其余累加
    ("            for (int i = 0; i < 8; ++i) { pb[i] += pbv[t * 8 + i]; }",
     "            for (int i = 0; i < 14; ++i) {\n"
     "                if (i == 11 || i == 13) { if (pbv[t * 14 + i] > pb[i]) { pb[i] = pbv[t * 14 + i]; } }\n"
     "                else { pb[i] += pbv[t * 14 + i]; }\n"
     "            }"),
    ('        std::printf("PROBE spok=%lld nosok=%lld batch=%lld qs=%lld qsok=%lld qsfb=%lld halo=%lld used_spOK:",\n'
     '                    pb[2], pb[1], pb[3], pb[6], pb[7], pb[4], pb[5]);',
     '        std::printf("PROBE spok=%lld nosok=%lld batch=%lld qs=%lld qsok=%lld qsfb=%lld halo=%lld'
     ' cache=%lld fon=%lld pfx=%lld part=%lld nb8=%lld nbmax=%lld used_spOK:",\n'
     '                    pb[2], pb[1], pb[3], pb[6], pb[7], pb[4], pb[5], pb[8], pb[9], pb[10],'
     ' pb[11], pb[12], pb[13]);'),
    ("static thread_local long long g_pb[8] = {0};",
     "static thread_local long long g_pb[14] = {0};"),
    ("    if (id < 0 || id >= 8) { return; }\n    ++g_pb[id];",
     "    if (id < 0 || id >= 14) { return; }\n"
     "    if (id == 11) { g_pb[11] += v; return; }   // [v2072] 本核 Stage-5 实处理查询数（驱动取 max）\n"
     "    if (id == 13) { if (v > g_pb[13]) { g_pb[13] = v; } return; }   // [v2091] 本线程 nb 上界\n"
     "    ++g_pb[id];"),
]

# ---------------------------------------------------------------- nb>=8 断言（依赖 AFTER_PATCH 之后的文本）
NB8_PATCH = [
    ("    QSCELL = {}; QSSORT = {}; QSFB = {}; HALO = {}; CACHE = {}; FON = {}; PREFIX = {}; PART = {}",
     "    QSCELL = {}; QSSORT = {}; QSFB = {}; HALO = {}; CACHE = {}; FON = {}; PREFIX = {}; PART = {}"
     "; NB8 = {}; NBMAX = {}"),
    ("        mhl = re.search(r'halo=(\\d+) cache=(\\d+) fon=(\\d+) pfx=(\\d+) part=(\\d+)', note[1])",
     "        mhl = re.search(r'halo=(\\d+) cache=(\\d+) fon=(\\d+) pfx=(\\d+) part=(\\d+)"
     " nb8=(\\d+) nbmax=(\\d+)', note[1])"),
    ("            FON[name] = int(mhl.group(3)); PREFIX[name] = int(mhl.group(4))\n"
     "            PART[name] = int(mhl.group(5))",
     "            FON[name] = int(mhl.group(3)); PREFIX[name] = int(mhl.group(4))\n"
     "            PART[name] = int(mhl.group(5))\n"
     "            NB8[name] = int(mhl.group(6)); NBMAX[name] = int(mhl.group(7))"),
    ("        if bad == 0:\n"
     "            print('RESULT: PASS   (%d 个用例：40 线程真同步 A/B 逐字节相同 + 全 ok'",
     "        # ---- [v2091 · F1-QBT] `nb >= 8` 真实执行证据 ----\n"
     "        #   `TbB = pcap // as`，`as = (al+255)&~255`：`al <= 256 -> as = 256 -> TbB = 16`\n"
     "        #   （旧上限 4）。`nb` 是**逐格**量：同一用例里边界格的 `al` 小、查询多 ⇒\n"
     "        #   `nb` 可到 16，即使该用例主格 `al = 704/768`（`as = 768 => TbB = 5`）。\n"
     "        #   因此断言取 `nb >= 8` 的**批次数**，不按单个格的 `al` 推断。\n"
     "        _nb_bad = 0\n"
     "        _nb8_cases = [c for c in CASES if c[10] and c[0] in (\n"
     "            'halo-c4-real', 'halo-c4-r012-d2', 'halo-c4-r005-d2',\n"
     "            'halo-c4-gp1360', 'kW-k31-n4k-m8k',\n"
     "            'kW-k25-n4k-m16k', 'kW-k25-same', 'kW-ign-k25', 'kW-k17-n4k-m32k',\n"
     "            'kW-k31-n8k-m12k')]\n"
     "        for _c in _nb8_cases:\n"
     "            if NB8.get(_c[0], 0) <= 0:\n"
     "                _nb_bad += 1\n"
     "                print('  FAIL：[v2091] %s 的 nb>=8 批次数 = %r（应 > 0：as=256 -> TbB=16）'\n"
     "                      % (_c[0], NB8.get(_c[0])))\n"
     "        for _c in CASES:\n"
     "            if _c[10] and NBMAX.get(_c[0], 0) > 16:\n"
     "                _nb_bad += 1\n"
     "                print('  FAIL：[v2091] %s 的 nbmax = %r 超过新上限 16'\n"
     "                      % (_c[0], NBMAX.get(_c[0])))\n"
     "        if _nb_bad:\n"
     "            bad += _nb_bad\n"
     "        else:\n"
     "            print('  QBT 执行证据：[v2091] nb>=8 批次命中 %d 例；逐例 (nbmax, nb8) = %s'\n"
     "                  % (len(_nb8_cases),\n"
     "                     ' '.join('%s=(%d,%d)' % (_c[0], NBMAX.get(_c[0], -1), NB8.get(_c[0], -1))\n"
     "                              for _c in _nb8_cases)))\n"
     "        if bad == 0:\n"
     "            print('RESULT: PASS   (%d 个用例：40 线程真同步 A/B 逐字节相同 + 全 ok'"),
]


def step_unit():
    print("================ [0/3] RadiusCsrPrefixVec 单元测试 ================", flush=True)
    g = load_v2071()
    return g.step_unit()


def step_prefire():
    print("================ [1/3] prefire check (%s, parent = %s) ================" % (PKG, PARENT),
          flush=True)
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", "build/_prefire_check.py",
                        "--parent=ops/radius/%s" % PARENT, "ops/radius/%s" % PKG],
                       cwd=str(ROOT))
    if r.returncode != 0:
        raise SystemExit("prefire check FAILED (rc=%d)" % r.returncode)
    return 0


def run_case_matrix():
    g = load_v2071()
    m2072 = load_v2072()
    text = g.SRC.read_text(encoding="utf-8")
    patches = ([("PKG = 'v2056-csr-halo2d'", "PKG = '%s'" % PKG),
                ("OUTD = os.path.join(HERE, '_out')", "OUTD = %s" % g.OUTD)]
               + PROBE14 + g.CASE_PATCHES + g.ASSERT_PATCHES + g.T9_HALO_PATCHES
               + m2072.HOT_PATCH + m2072.EXTRA_CASES + m2072.AFTER_PATCH + NB8_PATCH)
    for old, new in patches:
        assert old in text, "anchor missing: %r" % (old[:120],)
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
    step_unit()
    step_prefire()
    rc = run_case_matrix()
    if rc != 0:
        print("\nGATE FAILED on %s (rc=%d)" % (PKG, rc), flush=True)
        return rc
    print("\nGATE PASSED ON %s!" % PKG, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

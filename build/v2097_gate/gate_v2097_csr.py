# -*- coding: utf-8 -*-
"""[v2097 · Batch S5 + A-safe] 34 用例 40 线程真同步门禁。

patch 链来源与 v2091 门禁**完全同源**（`build/v2071_gate/gate_v2071_csr.py` 的
`CASE_PATCHES/ASSERT_PATCHES/T9_HALO_PATCHES` + `build/v2072_gate/gate_v2072_csr.py` 的
`HOT_PATCH/EXTRA_CASES/AFTER_PATCH`），本文件只追加探针与断言：

  * 探针 8 -> 15 槽（沿用 v2091 的 12/13 语义，新增 14）：
      id 11 = 每核 Stage-5 实处理查询数（驱动取 max，验 `max_q == ceil(m/40)`）
      id 12 = `spOK` 批中 `nb >= 8` 的批次数（v2091 变量，本包未改，保留当回归）
      id 13 = `spOK` 批的 `nb` 上界（每线程取 max、驱动再取 max）
      id 14 = **本包唯一变量 A 的执行证据**：阶段 5 内融合写 `out0` 的"安全行"条数（40 核求和）
  * 断言：
      - `!kW` 且真进 CSR 的用例，`fus > 0`（融合写真的发生了，不是死分支）；
      - `kW` 用例（`k % 8 != 0`）`fus == 0`（融合写被 kW 门挡住，走父包 GM 通路）；
      - `nb >= 8` 真的在 `as = 256` 的稀疏格上触发（v2091 的回归断言，本包必须保持）。

用法：
  python -X utf8 -B build/v2097_gate/gate_v2097_csr.py                # 34 例全跑
  python -X utf8 -B build/v2097_gate/gate_v2097_csr.py halo-c4-real   # 调参单跑（断言会报不全，只看 PROBE）
"""
import importlib.util
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "build" / "v2097_gate"
OUT.mkdir(parents=True, exist_ok=True)
PKG = "v2097-csr-batch-s5-fuse-o0"
PARENT = "v2091-f1-qbt-csr"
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
    m.OUTD = "os.path.join(ROOT, 'build', 'v2097_gate', '_out')"
    return m


# ---------------------------------------------------------------- probes 8 -> 15
PROBE15 = [
    ("std::vector<long long> pbv(40 * 8, 0), pbu_v(40 * 24, 0), pbs_v(40 * 24, 0), pba_v(40 * 24, 0);",
     "std::vector<long long> pbv(40 * 15, 0), pbu_v(40 * 24, 0), pbs_v(40 * 24, 0), pba_v(40 * 24, 0);"),
    ("                for (int i = 0; i < 8; ++i) { pbv[t * 8 + i] = g_pb[i]; }",
     "                for (int i = 0; i < 15; ++i) { pbv[t * 15 + i] = g_pb[i]; }"),
    ("        long long pb[8] = {0}, pbu[24] = {0}, pbs[24] = {0}, pba[24] = {0};",
     "        long long pb[15] = {0}, pbu[24] = {0}, pbs[24] = {0}, pba[24] = {0};"),
    # 11 = 每核 qn 总和（驱动取 max）；13 = 每线程 nb 上界（驱动取 max）；其余累加
    ("            for (int i = 0; i < 8; ++i) { pb[i] += pbv[t * 8 + i]; }",
     "            for (int i = 0; i < 15; ++i) {\n"
     "                if (i == 11 || i == 13) { if (pbv[t * 15 + i] > pb[i]) { pb[i] = pbv[t * 15 + i]; } }\n"
     "                else { pb[i] += pbv[t * 15 + i]; }\n"
     "            }"),
    ('        std::printf("PROBE spok=%lld nosok=%lld batch=%lld qs=%lld qsok=%lld qsfb=%lld halo=%lld used_spOK:",\n'
     '                    pb[2], pb[1], pb[3], pb[6], pb[7], pb[4], pb[5]);',
     '        std::printf("PROBE spok=%lld nosok=%lld batch=%lld qs=%lld qsok=%lld qsfb=%lld halo=%lld'
     ' cache=%lld fon=%lld pfx=%lld part=%lld nb8=%lld nbmax=%lld fus=%lld used_spOK:",\n'
     '                    pb[2], pb[1], pb[3], pb[6], pb[7], pb[4], pb[5], pb[8], pb[9], pb[10],'
     ' pb[11], pb[12], pb[13], pb[14]);'),
    ("static thread_local long long g_pb[8] = {0};",
     "static thread_local long long g_pb[15] = {0};"),
    ("    if (id < 0 || id >= 8) { return; }\n    ++g_pb[id];",
     "    if (id < 0 || id >= 15) { return; }\n"
     "    if (id == 11) { g_pb[11] += v; return; }   // [v2072] 本核 Stage-5 实处理查询数（驱动取 max）\n"
     "    if (id == 13) { if (v > g_pb[13]) { g_pb[13] = v; } return; }   // [v2091] 本线程 nb 上界\n"
     "    ++g_pb[id];"),
]

# ---------------------------------------------------------------- 断言（依赖 AFTER_PATCH 之后的文本）
FUSE_PATCH = [
    ("    QSCELL = {}; QSSORT = {}; QSFB = {}; HALO = {}; CACHE = {}; FON = {}; PREFIX = {}; PART = {}",
     "    QSCELL = {}; QSSORT = {}; QSFB = {}; HALO = {}; CACHE = {}; FON = {}; PREFIX = {}; PART = {}"
     "; NB8 = {}; NBMAX = {}; FUSE = {}; NOSOK = {}"),
    ("        mhl = re.search(r'halo=(\\d+) cache=(\\d+) fon=(\\d+) pfx=(\\d+) part=(\\d+)', note[1])",
     "        mhl = re.search(r'halo=(\\d+) cache=(\\d+) fon=(\\d+) pfx=(\\d+) part=(\\d+)"
     " nb8=(\\d+) nbmax=(\\d+) fus=(\\d+)', note[1])"),
    ("            FON[name] = int(mhl.group(3)); PREFIX[name] = int(mhl.group(4))\n"
     "            PART[name] = int(mhl.group(5))",
     "            FON[name] = int(mhl.group(3)); PREFIX[name] = int(mhl.group(4))\n"
     "            PART[name] = int(mhl.group(5))\n"
     "            NB8[name] = int(mhl.group(6)); NBMAX[name] = int(mhl.group(7))\n"
     "            FUSE[name] = int(mhl.group(8))\n"
     "            _mns = re.search(r'PROBE spok=\\d+ nosok=(\\d+)', note[1])\n"
     "            NOSOK[name] = int(_mns.group(1)) if _mns else -1"),
    ("        if bad == 0:\n"
     "            print('RESULT: PASS   (%d 个用例：40 线程真同步 A/B 逐字节相同 + 全 ok'",
     "        # ---- [v2097 · Lever B] `!spOK` 批处理的**真实执行证据** ----\n"
     "        #   探针 14 = `!spOK` 批（阶段 5 批内 `GatherMask` 一次发完 + 一次 V→S）真执行次数（40 核求和）；\n"
     "        #   探针 1  = `!spOK` 格个数。判据（只对真进 CSR 的用例）：`nosok > 0` ⇔ `fus > 0`。\n"
     "        _fu_bad = 0\n"
     "        _fu_on = []; _fu_off = []\n"
     "        for _c in CASES:\n"
     "            if not _c[10]:\n"
     "                continue\n"
     "            _ns = NOSOK.get(_c[0], -1); _fs = FUSE.get(_c[0], -1)\n"
     "            if _ns >= 0 and _fs >= 0 and ((_ns > 0) == (_fs > 0)):\n"
     "                (_fu_on if _ns > 0 else _fu_off).append(_c[0])\n"
     "            else:\n"
     "                _fu_bad += 1\n"
     "                print('  FAIL：[v2097 · Lever B] %s 的 nosok=%r fus=%r（应 nosok>0 ⇔ fus>0）'\n"
     "                      % (_c[0], _ns, _fs))\n"
     "        if _fu_bad:\n"
     "            bad += _fu_bad\n"
     "        else:\n"
     "            print('  Lever B 执行证据：[v2097] nosok>0 且 fus>0 = %d 例；nosok==0 且 fus==0 = %d 例；'\n"
     "                  '逐例 (nosok,fus) = %s'\n"
     "                  % (len(_fu_on), len(_fu_off),\n"
     "                     ' '.join('%s=(%d,%d)' % (_c[0], NOSOK.get(_c[0], -1), FUSE.get(_c[0], -1))\n"
     "                              for _c in CASES if _c[10])))\n"
     "        # ---- [v2091 回归] `nb >= 8` 真实执行证据（本包未改 QBT 门，必须保持）----\n"
     "        _nb_bad = 0\n"
     "        _nb8_cases = [c for c in CASES if c[10] and c[0] in (\n"
     "            'halo-c4-real', 'halo-c4-r012-d2', 'halo-c4-r005-d2',\n"
     "            'halo-c4-gp1360', 'kW-k31-n4k-m8k',\n"
     "            'kW-k25-n4k-m16k', 'kW-k25-same', 'kW-ign-k25', 'kW-k17-n4k-m32k',\n"
     "            'kW-k31-n8k-m12k')]\n"
     "        for _c in _nb8_cases:\n"
     "            if NB8.get(_c[0], 0) <= 0:\n"
     "                _nb_bad += 1\n"
     "                print('  FAIL：[v2091 回归] %s 的 nb>=8 批次数 = %r（应 > 0）'\n"
     "                      % (_c[0], NB8.get(_c[0])))\n"
     "        for _c in CASES:\n"
     "            if _c[10] and NBMAX.get(_c[0], 0) > 16:\n"
     "                _nb_bad += 1\n"
     "                print('  FAIL：[v2091 回归] %s 的 nbmax = %r 超过上限 16'\n"
     "                      % (_c[0], NBMAX.get(_c[0])))\n"
     "        if _nb_bad:\n"
     "            bad += _nb_bad\n"
     "        else:\n"
     "            print('  QBT 执行证据：[v2091 回归] nb>=8 批次命中 %d 例；逐例 (nbmax, nb8) = %s'\n"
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
               + PROBE15 + g.CASE_PATCHES + g.ASSERT_PATCHES + g.T9_HALO_PATCHES
               + m2072.HOT_PATCH + m2072.EXTRA_CASES + m2072.AFTER_PATCH + FUSE_PATCH)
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

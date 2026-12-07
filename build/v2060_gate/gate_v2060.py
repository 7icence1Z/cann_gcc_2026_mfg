#!/usr/bin/env python3
"""40-thread full gate for v2060-csr-fast-s124 (阶段 1 抽样 bbox + 阶段 2/4 向量化格号 + cid 缓存).

用法：python -X utf8 -B build/v2060_gate/gate_v2060.py [用例名筛选...]

做两件事：
  ① `build/_prefire_check.py --parent=v2058-t8-halo2d-ycast`（体积 / CRLF / 新增行的 DMA 与 UB 对齐约束）
  ② 把 `build/v2056_gate/test_v2056.py`（40 线程真同步 A/B 逐字节对拍）文本改成本包的四点差异：
     · PKG 指向 v2060、输出目录 build/v2060_gate/_out
     · 探针数组 8 → 10 槽（新增 id=8 = 本核走 cid 缓存、id=9 = 本核走 fail-open 重算）
     · c5 用例改成判题形状 n=61440 m=5120，并新增两条 `npt + nq > pcap` 的 fail-open 用例
     · 断言里补「缓存必须真跑 40 核」与「fail-open 用例必须 cache=0/fon=40」
     然后运行它。A 列 = 出厂标量链，B 列 = 本包 CSR 臂；两列输出必须逐字节相同。
"""
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "build/v2060_gate"
OUT.mkdir(parents=True, exist_ok=True)
PKG = "v2060-csr-fast-s124"
OUTD = "os.path.join(ROOT, 'build', 'v2060_gate', '_out')"

SRC = ROOT / "build/v2056_gate/test_v2056.py"

# ---- ① 探针数组 8 槽 → 10 槽（内核新增 id=8/9 两路证据）----
PROBE_PATCHES = [
    ("std::vector<long long> pbv(40 * 8, 0), pbu_v(40 * 24, 0), pbs_v(40 * 24, 0), pba_v(40 * 24, 0);",
     "std::vector<long long> pbv(40 * 10, 0), pbu_v(40 * 24, 0), pbs_v(40 * 24, 0), pba_v(40 * 24, 0);"),
    ("                for (int i = 0; i < 8; ++i) { pbv[t * 8 + i] = g_pb[i]; }",
     "                for (int i = 0; i < 10; ++i) { pbv[t * 10 + i] = g_pb[i]; }"),
    ("        long long pb[8] = {0}, pbu[24] = {0}, pbs[24] = {0}, pba[24] = {0};",
     "        long long pb[10] = {0}, pbu[24] = {0}, pbs[24] = {0}, pba[24] = {0};"),
    ("            for (int i = 0; i < 8; ++i) { pb[i] += pbv[t * 8 + i]; }",
     "            for (int i = 0; i < 10; ++i) { pb[i] += pbv[t * 10 + i]; }"),
    ('        std::printf("PROBE spok=%lld nosok=%lld batch=%lld qs=%lld qsok=%lld qsfb=%lld halo=%lld used_spOK:",\n'
     '                    pb[2], pb[1], pb[3], pb[6], pb[7], pb[4], pb[5]);',
     '        std::printf("PROBE spok=%lld nosok=%lld batch=%lld qs=%lld qsok=%lld qsfb=%lld halo=%lld'
     ' cache=%lld fon=%lld used_spOK:",\n'
     '                    pb[2], pb[1], pb[3], pb[6], pb[7], pb[4], pb[5], pb[8], pb[9]);'),
    ("static thread_local long long g_pb[8] = {0};",
     "static thread_local long long g_pb[10] = {0};"),
    ("    if (id < 0 || id >= 8) { return; }",
     "    if (id < 0 || id >= 10) { return; }"),
]

# ---- ② 用例表：c5 改判题形状 + 两条 fail-open（`npt + nq > pcap`）用例 ----
CASE_PATCHES = [
    ("    ('c5-d3-f16-n57k',      57344,  5376,  3, 64,  0.10,  1,  0,  0,  0, 1),  # ★判题 c5 fp16",
     "    ('c5-d3-f16-n61k',      61440,  5120,  3, 64,  0.10,  1,  0,  0,  0, 1),  # ★判题 c5 fp16（v2060 口径 n=61440 m=5120）"),
    ("    ('c5-d3-f32-n57k',      57344,  5376,  3, 64,  0.10,  0,  0,  0,  0, 1),  # ★判题 c5 fp32",
     "    ('c5-d3-f32-n61k',      61440,  5120,  3, 64,  0.10,  0,  0,  0,  0, 1),  # ★判题 c5 fp32（同上）"),
    ("    ('k2048-d3-degrade',    16384,  4096,  3, 2048, 0.10,  1,  0,  0,  0, 0),  # k 越界门必须无损退回\n]",
     "    ('k2048-d3-degrade',    16384,  4096,  3, 2048, 0.10,  1,  0,  0,  0, 0),  # k 越界门必须无损退回\n"
     "    # ---- ⑤ [v2060] cid 缓存 fail-open：`npt + nq > pcap - cidBase` ⇒ 阶段 4 用平面重算，输出必须逐字节不变 ----\n"
     "    ('nofit-cid-d3',        81920,  5376,  3, 64,  0.10,  1,  0,  0,  0, 1),  # D=3 pcap=2048：npt=2048 + nq=135\n"
     "    ('nofit-cid-d2',       163840,  1024,  2, 512, 0.02,  0,  0,  0,  0, 1),  # D=2 pcap=4096：npt=4096 + nq=26（光环被 36n 预算关掉）\n"
     "]"),
]

# ---- ③ 断言：fail-open 用例也必须是非光环；缓存/fail-open 两路都要有 40 核证据 ----
ASSERT_PATCHES = [
    ("    QSCELL = {}; QSSORT = {}; QSFB = {}; HALO = {}",
     "    QSCELL = {}; QSSORT = {}; QSFB = {}; HALO = {}; CACHE = {}; FON = {}"),
    ("        mhl = re.search(r'halo=(\\d+)', note[1])",
     "        mhl = re.search(r'halo=(\\d+) cache=(\\d+) fon=(\\d+)', note[1])"),
    ("        if mhl is not None:\n            HALO[name] = int(mhl.group(1))",
     "        if mhl is not None:\n"
     "            HALO[name] = int(mhl.group(1)); CACHE[name] = int(mhl.group(2)); FON[name] = int(mhl.group(3))"),
    ("        for _n in ('c5-d3-f16-n57k', 'c5-d3-f32-n57k', 'nofit-n20k-m2k'):",
     "        for _n in ('c5-d3-f16-n61k', 'c5-d3-f32-n61k', 'nofit-n20k-m2k',\n"
     "                   'nofit-cid-d3', 'nofit-cid-d2'):"),
    ("        print('RESULT: PASS   (%d 个用例：40 线程真同步 A/B 逐字节相同 + 全 ok + 光环真跑)'\n"
     "              % len(CASES))\n    else:",
     "        # ---- [v2060] cid 缓存两路证据：id=8 = 本核走缓存，id=9 = 本核走 fail-open 重算 ----\n"
     "        if CACHE.get('halo-c4-real', 0) != 40 or CACHE.get('halo-c4-gp1360', 0) != 40:\n"
     "            bad += 1\n"
     "            print('  FAIL：[v2060] cid 缓存在 c4 用例上没满 40 核（real=%r gp1360=%r）'\n"
     "                  % (CACHE.get('halo-c4-real'), CACHE.get('halo-c4-gp1360')))\n"
     "        if CACHE.get('c5-d3-f16-n61k', 0) != 40:\n"
     "            bad += 1\n"
     "            print('  FAIL：[v2060] cid 缓存在 c5 fp16 判题形状上没满 40 核（cache=%r）'\n"
     "                  % (CACHE.get('c5-d3-f16-n61k'),))\n"
     "        for _n in ('nofit-cid-d3', 'nofit-cid-d2'):\n"
     "            if FON.get(_n, -1) != 40 or CACHE.get(_n, -1) != 0:\n"
     "                bad += 1\n"
     "                print('  FAIL：[v2060] %s 应走 fail-open（npt+nq > pcap）：cache=%r fon=%r'\n"
     "                      % (_n, CACHE.get(_n), FON.get(_n)))\n"
     "        print('  cid 缓存证据：id8(缓存)/id9(fail-open) = c4-real %d/%d  c4-gp1360 %d/%d  c5f16 %d/%d'\n"
     "              '  nofit-d3 %d/%d  nofit-d2 %d/%d'\n"
     "              % (CACHE.get('halo-c4-real', 0), FON.get('halo-c4-real', 0),\n"
     "                 CACHE.get('halo-c4-gp1360', 0), FON.get('halo-c4-gp1360', 0),\n"
     "                 CACHE.get('c5-d3-f16-n61k', 0), FON.get('c5-d3-f16-n61k', 0),\n"
     "                 CACHE.get('nofit-cid-d3', 0), FON.get('nofit-cid-d3', 0),\n"
     "                 CACHE.get('nofit-cid-d2', 0), FON.get('nofit-cid-d2', 0)))\n"
     "        if bad == 0:\n"
     "            print('RESULT: PASS   (%d 个用例：40 线程真同步 A/B 逐字节相同 + 全 ok + 光环真跑'\n"
     "                  ' + cid 缓存双向覆盖)' % len(CASES))\n"
     "        else:\n"
     "            print('RESULT: FAIL   (%d 项 v2060 新增断言不通过)' % bad)\n"
     "    else:"),
]


def step_prefire():
    print("================ [1/2] prefire check (%s) ================" % PKG, flush=True)
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", "build/_prefire_check.py",
                        "--parent=ops/radius/v2058-t8-halo2d-ycast",
                        "ops/radius/%s" % PKG], cwd=str(ROOT))
    if r.returncode != 0:
        raise SystemExit("prefire check FAILED (rc=%d)" % r.returncode)
    return 0


def run_case_matrix():
    text = SRC.read_text(encoding="utf-8")
    patches = ([("PKG = 'v2056-csr-halo2d'", "PKG = '%s'" % PKG),
                ("OUTD = os.path.join(HERE, '_out')", "OUTD = %s" % OUTD)]
               + PROBE_PATCHES + CASE_PATCHES + ASSERT_PATCHES)
    for old, new in patches:
        assert old in text, "锚点没找到：%r" % (old[:90],)
        text = text.replace(old, new, 1)
    dst = OUT / "_run_matrix.py"
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("\n================ [2/2] 40-thread A/B matrix (%s) ================" % PKG, flush=True)
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", str(dst)] + sys.argv[1:],
                       cwd=str(ROOT))
    return r.returncode


def main():
    step_prefire()
    rc = run_case_matrix()
    if rc != 0:
        print("\nGATE FAILED on %s (rc=%d)" % (PKG, rc), flush=True)
        return rc
    print("\nGATE PASSED ON %s!" % PKG, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

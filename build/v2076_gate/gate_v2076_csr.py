#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v2076-c4c5-design-a 全套门禁（40 线程真同步 A/B 逐字节 + 探针证据）。

与 v2074 的差别只有三件事（其余逐字复用 v2074 的单元测试与 T9 光环补丁）：
  ① PKG / OUT / OUTD 指向本包；prefire 的 `--parent` 指向血统包 `v2074-c5-slab-c4-wb`；
  ② 探针槽 11 → 16，新增 `g_pbq[24]`（阶段 5 批宽 `nb` 直方图，probe id=12 按**原值**记账）
     与 `b5` / `b8` / `tailN` 三个计数（id=13 / 14 / 15）；
  ③ 用例表 30 → 50：补 c4 判题真形（m=25757、三密度、ignSame、hot）、
     c4 的 qn 尾档（m 扫 1024…17408 让每格 qn 落在 1/2/3/5/7/15/17）、
     空命中行（r=0.02）、满命中行（k=32 稠密），以及 c5 的稀疏 / 密度 / ignSame / qn=1 档。

用法：
    python -X utf8 -B build/v2076_gate/gate_v2076_csr.py [用例名片段 ...]
"""
import importlib.util
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "build/v2076_gate"
OUT.mkdir(parents=True, exist_ok=True)
PKG = "v2076-c4c5-design-a"
KER = ROOT / "ops/radius" / PKG / "op_kernel/radius.cpp"
OUTD = "os.path.join(ROOT, 'build', 'v2076_gate', '_out')"
SRC = ROOT / "build/v2056_gate/test_v2056.py"
PARENT = "v2074-c5-slab-c4-wb"

# ---------------------------------------------------------------------------
# 探针槽 11 → 16（在 v2074 已做过的 8→11 之上继续加宽）+ 阶段 5 批宽直方图
# ---------------------------------------------------------------------------
PROBE_PATCHES = [
    ("std::vector<long long> pbv(40 * 11, 0), pbu_v(40 * 24, 0), pbs_v(40 * 24, 0), pba_v(40 * 24, 0);",
     "std::vector<long long> pbv(40 * 16, 0), pbu_v(40 * 24, 0), pbs_v(40 * 24, 0),"
     " pba_v(40 * 24, 0), pbq_v(40 * 24, 0);"),
    ("                for (int i = 0; i < 11; ++i) { pbv[t * 11 + i] = g_pb[i]; }",
     "                for (int i = 0; i < 16; ++i) { pbv[t * 16 + i] = g_pb[i]; }"),
    ("                    pba_v[t * 24 + i] = g_pba[i];",
     "                    pba_v[t * 24 + i] = g_pba[i];\n"
     "                    pbq_v[t * 24 + i] = g_pbq[i];"),
    ("        long long pb[11] = {0}, pbu[24] = {0}, pbs[24] = {0}, pba[24] = {0};",
     "        long long pb[16] = {0}, pbu[24] = {0}, pbs[24] = {0}, pba[24] = {0}, pbq[24] = {0};"),
    ("            for (int i = 0; i < 11; ++i) { pb[i] += pbv[t * 11 + i]; }",
     "            for (int i = 0; i < 16; ++i) { pb[i] += pbv[t * 16 + i]; }"),
    ("                pba[i] += pba_v[t * 24 + i];",
     "                pba[i] += pba_v[t * 24 + i];\n"
     "                pbq[i] += pbq_v[t * 24 + i];"),
    ('        std::printf("PROBE spok=%lld nosok=%lld batch=%lld qs=%lld qsok=%lld qsfb=%lld'
     ' halo=%lld cache=%lld fon=%lld pfx=%lld used_spOK:",\n'
     '                    pb[2], pb[1], pb[3], pb[6], pb[7], pb[4], pb[5], pb[8], pb[9], pb[10]);',
     '        std::printf("PROBE spok=%lld nosok=%lld batch=%lld qs=%lld qsok=%lld qsfb=%lld'
     ' halo=%lld cache=%lld fon=%lld pfx=%lld b5=%lld b8=%lld tailN=%lld used_spOK:",\n'
     '                    pb[2], pb[1], pb[3], pb[6], pb[7], pb[4], pb[5], pb[8], pb[9], pb[10],'
     ' pb[13], pb[14], pb[15]);'),
    ('        std::printf(" | batch_qbn:");\n'
     '        for (int i = 0; i < 24; ++i) { if (pba[i]) { std::printf(" %d:%lld", i, pba[i]); } }\n'
     '        std::printf("\\n");',
     '        std::printf(" | batch_qbn:");\n'
     '        for (int i = 0; i < 24; ++i) { if (pba[i]) { std::printf(" %d:%lld", i, pba[i]); } }\n'
     '        std::printf(" | stage5_nb:");\n'
     '        for (int i = 0; i < 24; ++i) { if (pbq[i]) { std::printf(" %d:%lld", i, pbq[i]); } }\n'
     '        std::printf("\\n");'),
    ("static thread_local long long g_pb[11] = {0};",
     "static thread_local long long g_pb[16] = {0};\n"
     "static thread_local long long g_pbq[24] = {0};   // [v2076] 阶段 5 批宽 nb（1..8）直方图"),
    ("    if (id < 0 || id >= 11) { return; }",
     "    if (id < 0 || id >= 16) { return; }"),
    ('    if (id == 3) {                      // id=3 是 qbn（≤ 8），直接按**原值**计数\n'
     '        int q = (v < 0) ? 0 : (v > 23 ? 23 : v);\n'
     '        ++g_pba[q];\n'
     '        return;\n'
     '    }',
     '    if (id == 3) {                      // id=3 是 qbn（≤ 8），直接按**原值**计数\n'
     '        int q = (v < 0) ? 0 : (v > 23 ? 23 : v);\n'
     '        ++g_pba[q];\n'
     '        return;\n'
     '    }\n'
     '    if (id == 12) {                     // [v2076] id=12 是阶段 5 批宽 nb（1..8），同样按原值计数\n'
     '        int q = (v < 0) ? 0 : (v > 23 ? 23 : v);\n'
     '        ++g_pbq[q];\n'
     '        return;\n'
     '    }'),
]

# ---------------------------------------------------------------------------
# 用例表：v2074 的 30 例 + 本包 20 例
#   判题三密度纪律（AGENTS §0.0）：r ∈ {0.1, 0.126, 2.0}，缺一个不算测过。
# ---------------------------------------------------------------------------
CASE_PATCHES = [
    ("""    ('kW-k25-nofit',         4096,  4096,  2, 25,  0.126, 0,  0,  0,  0, 0),  # staging 放不进 o0""",
     """    ('kW-k25-nofit',         4096,  4096,  2, 25,  0.126, 0,  0,  0,  0, 0),  # staging 放不进 o0
    # ===== [v2076] Design A 主靶形：c4 判题真形（n∈[16384,24576)、k=64、D=2、fp32、m=25757）=====
    ('A-c4-real-25757',     20480, 25757,  2, 64,  0.126, 0,  0,  0,  0, 1),  # ★主靶：qn≈25/格 ⇒ nb 顶到 8
    ('A-c4-sparse-25757',   20480, 25757,  2, 64,  0.100, 0,  0,  0,  0, 1),  # 稀疏密度 0.10
    ('A-c4-dense-25757',    20480, 25757,  2, 64,  2.000, 0,  0,  0,  0, 0),  # 稠密 2.0 ⇒ 网格退化 fail-closed
    ('A-c4-ign-25757',      20480, 25757,  2, 64,  0.126, 0,  1,  1,  0, 1),  # ignSame ⇒ 罚项链全开
    ('A-c4-hot-25757',      20480, 25757,  2, 64,  0.126, 0,  0,  0,  1, 1),  # 热簇（池偏斜 + 大量空格）
    ('A-c4-empty-r002',     20480,  6144,  2, 64,  0.020, 0,  0,  0,  0, 1),  # 空命中行 nh==0
    ('A-c4-fullhit-k32',    20480,  8192,  2, 32,  0.500, 0,  0,  0,  0, 1),  # 满命中行 nh>=k（截 K 支路）
    # ---- qn 尾档：m 扫过 1024…17408，让「每格 qn」落在 1/2/3/5/7/15/17（A1-b 的 nb 尾替换）----
    ('A-c4-m1280-qn1',      20480,  1280,  2, 64,  0.126, 0,  0,  0,  0, 1),  # qn≈1（每格 1 条）真进 CSR
    ('A-c4-m1024-nofit',    20480,  1024,  2, 64,  0.126, 0,  0,  0,  0, 0),  # m=1024 ⇒ 40 核一致 fail-closed
    ('A-c4-qn2-m2048',      20480,  2048,  2, 64,  0.126, 0,  0,  0,  0, 1),  # qn 尾 2
    ('A-c4-qn3-m3072',      20480,  3072,  2, 64,  0.126, 0,  0,  0,  0, 1),  # qn 尾 3
    ('A-c4-qn5-m5120',      20480,  5120,  2, 64,  0.126, 0,  0,  0,  0, 1),  # qn 尾 5
    ('A-c4-qn7-m7168',      20480,  7168,  2, 64,  0.126, 0,  0,  0,  0, 1),  # qn 尾 7
    ('A-c4-qn15-m15360',    20480, 15360,  2, 64,  0.126, 0,  0,  0,  0, 1),  # qn 尾 15
    ('A-c4-qn17-m17408',    20480, 17408,  2, 64,  0.126, 0,  0,  0,  0, 1),  # qn 尾 17
    # ===== [v2076] Design A 主靶形：c5 判题真形（n∈[57344,65536)、k=64、D=3、m=5148）=====
    ('A-c5-sparse-5148',    61440,  5148,  3, 64,  0.050, 1,  0,  0,  0, 1),  # 稀疏 0.05（fp16）
    ('A-c5-med-5148',       61440,  5148,  3, 64,  0.100, 1,  0,  0,  0, 1),  # 中密 0.10（fp16）
    ('A-c5-dense-5148',     61440,  5148,  3, 64,  2.000, 1,  0,  0,  0, 0),  # 稠密 2.0 ⇒ fail-closed
    ('A-c5-ign-5148',       61440,  5148,  3, 64,  0.126, 0,  1,  1,  0, 1),  # fp32 + ignSame
    ('A-c5-qn1-f16',        61440,  3072,  3, 64,  0.100, 1,  0,  0,  0, 1),  # 小 m（qn≈3，fp16，!spOK 主路）
    ('A-c5-m1024-nofit',    61440,  1024,  3, 64,  0.100, 1,  0,  0,  0, 0),  # m<2048 ⇒ 40 核一致 fail-closed"""),
]

# 断言必须在这些用例上真的出现 nb==8（否则 A1 的容量论证只是纸面）。
#   ⚠️ 这张表在下面 ASSERT 补丁注入的代码里也有一份（生成文件看不到本模块的全局），改一处要改两处。

EXTRA_ASSERT_PATCHES = [
    ("        mhl = re.search(r'halo=(\\d+) cache=(\\d+) fon=(\\d+) pfx=(\\d+)', note[1])",
     "        mhl = re.search(r'halo=(\\d+) cache=(\\d+) fon=(\\d+) pfx=(\\d+)"
     " b5=(\\d+) b8=(\\d+) tailN=(\\d+)', note[1])"),
    ("""        if mhl is not None:
            HALO[name] = int(mhl.group(1)); CACHE[name] = int(mhl.group(2))
            FON[name] = int(mhl.group(3)); PREFIX[name] = int(mhl.group(4))""",
     """        if mhl is not None:
            HALO[name] = int(mhl.group(1)); CACHE[name] = int(mhl.group(2))
            FON[name] = int(mhl.group(3)); PREFIX[name] = int(mhl.group(4))
            B5[name] = int(mhl.group(5)); B8[name] = int(mhl.group(6))
            TAILN[name] = int(mhl.group(7))
        ms5 = re.search(r'stage5_nb:([^|\\n]*)', note[1])
        S5[name] = (ms5.group(1).strip() if ms5 else '')"""),
    ("    QSCELL = {}; QSSORT = {}; QSFB = {}; HALO = {}; CACHE = {}; FON = {}; PREFIX = {}",
     "    QSCELL = {}; QSSORT = {}; QSFB = {}; HALO = {}; CACHE = {}; FON = {}; PREFIX = {}\n"
     "    B5 = {}; B8 = {}; TAILN = {}; S5 = {}"),
    ("""        if bad == 0:
            print('RESULT: PASS   (%d 个用例：40 线程真同步 A/B 逐字节相同 + 全 ok'
                  ' + 光环关闭(T9) + cid 缓存双向 + 向量前缀和 40/40)' % len(CASES))""",
     """        # ===== [v2076] Design A 机制证据：批宽真涨到 5..8、尾批真整批跑、且从不超过 8 =====
        B8_REQUIRED = ('A-c4-real-25757', 'A-c4-sparse-25757', 'A-c4-ign-25757',
                       'A-c4-qn17-m17408', 'halo-c4-real')
        _NM = [_c[0] for _c in CASES]          # CASES 的元素是整条 tuple ⇒ 名字要取 [0]
        print('  批宽证据（阶段 5 `nb`，父包上限 = 4）——')
        print('    b5 (批宽>=5 的批次)  : %s' % ', '.join(
            '%s=%d' % (n, B5.get(n, 0)) for n in _NM if B5.get(n, 0) > 0))
        print('    b8 (批宽==8 的批次)  : %s' % ', '.join(
            '%s=%d' % (n, B8.get(n, 0)) for n in _NM if B8.get(n, 0) > 0))
        print('    tailN (尾批宽>1)     : %s' % ', '.join(
            '%s=%d' % (n, TAILN.get(n, 0)) for n in _NM if TAILN.get(n, 0) > 0))
        print('    阶段 5 nb 直方图     : %s' % ' / '.join(
            '%s[%s]' % (n, S5.get(n, '')) for n in _NM if S5.get(n, '')))
        probes = []
        # ① 主靶形 c4 必须真的用上 nb=8（否则 4→8 的容量论证只是纸面）
        _b8need = [n for n in B8_REQUIRED if n in _NM]
        _b8miss = [n for n in _b8need if B8.get(n, 0) <= 0]
        if _b8miss:
            bad += len(_b8miss)
            for n in _b8miss:
                print('  FAIL probe  %-20s 阶段 5 批宽从未到 8（b8=0）⇒ A1 上限抬升未兑现' % n)
        else:
            probes.append('b8>0 在 %d 个 c4 真形' % len(_b8need))
        # ② 批宽必须真的超过父包上限 4（证明 4→8 不是纯纸面）
        nb5 = sum(1 for n in _NM if B5.get(n, 0) > 0)
        if nb5 < 5:
            bad += 1
            print('  FAIL probe  只有 %d 个用例出现批宽>=5（要 >=5 个）' % nb5)
        else:
            probes.append('b5 覆盖 %d 例' % nb5)
        # ③ A1-b 的整批尾：尾批宽 > 1 必须真出现（父包是「尾批一律拆成 nb=1」）
        ntl = sum(1 for n in _NM if TAILN.get(n, 0) > 0)
        if ntl < 5:
            bad += 1
            print('  FAIL probe  只有 %d 个用例出现「尾批宽>1」（要 >=5 个）' % ntl)
        else:
            probes.append('tailN 覆盖 %d 例' % ntl)
        # ④ 批宽永不超过 8、永不为 0（直方图键只允许 1..8；`nb>8?8` 若写漏这里就爆）
        badkey = []
        for n in _NM:
            for kv in S5.get(n, '').split():
                kk, _, vv = kv.partition(':')
                if not vv.isdigit() or int(vv) <= 0:
                    continue
                if not kk.isdigit() or int(kk) < 1 or int(kk) > 8:
                    badkey.append('%s(%s)' % (n, kv))
        if badkey:
            bad += 1
            print('  FAIL probe  阶段 5 批宽越界：%s' % ', '.join(badkey[:8]))
        else:
            probes.append('nb∈[1,8] 全域')
        if bad == 0:
            print('RESULT: PASS   (%d 个用例：40 线程真同步 A/B 逐字节相同 + 全 ok'
                  ' + 光环关闭(T9) + cid 缓存双向 + 向量前缀和 40/40 + 批宽证据 %s)'
                  % (len(CASES), ' / '.join(probes)))"""),
]


def main():
    spec = importlib.util.spec_from_file_location(
        "g2074", str(ROOT / "build/v2074_gate/gate_v2074_csr.py"))
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)

    # 复用 v2074 的门体，只把「包 / 输出目录 / 血统」与本包的补丁表换掉。
    #   ⚠️ 本包的补丁**锚在 v2074 打完之后**的文本上 ⇒ 必须串在 v2074 的补丁表后面，
    #      不能整个替换（否则 v2074 那批 8→11 槽的补丁不会执行，锚点也全不匹配）。
    g.ROOT = ROOT
    g.OUT = OUT
    g.PKG = PKG
    g.KER = KER
    g.OUTD = OUTD
    g.SRC = SRC
    g.PROBE_PATCHES = list(g.PROBE_PATCHES) + PROBE_PATCHES
    g.CASE_PATCHES = list(g.CASE_PATCHES) + CASE_PATCHES
    g.ASSERT_PATCHES = list(g.ASSERT_PATCHES) + EXTRA_ASSERT_PATCHES

    print("================ [0/3] RadiusCsrPrefixVec 单元测试（提取源 = %s）================"
          % KER.name, flush=True)
    g.step_unit()

    print("================ [1/3] prefire check (%s, --parent=%s) ================" % (PKG, PARENT),
          flush=True)
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", "build/_prefire_check.py",
                        "--parent=ops/radius/%s" % PARENT, "ops/radius/%s" % PKG],
                       cwd=str(ROOT))
    if r.returncode != 0:
        raise SystemExit("prefire check FAILED (rc=%d)" % r.returncode)

    rc = g.run_case_matrix()
    if rc != 0:
        print("\nGATE FAILED on %s (rc=%d)" % (PKG, rc), flush=True)
        return rc
    print("\nGATE PASSED ON %s!" % PKG, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

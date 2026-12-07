#!/usr/bin/env python3
"""[v2069-t10-combo] 的 40 线程 c3_fp16 门禁（由 make_gates.py 从 build/v2063_c3fast/gate_v2063.py 只读生成；不改变任何冻结文件）。
原注：v2063-c3-fast 的 40 线程 c3_fp16 门禁。

做法与 `build/v2058_t8/gate_v2058.py` 同构：把冻结的 `build/v2047_c3/test_c3_fp16.py`
**读成文本**、只替换三处锚点后写到本目录再执行（源文件一个字节都不动）。

三处替换：
  1. `PKG`  / `OUTD`  —— 指向本包与本目录；
  2. `CASES` 追加 8 个真 c3 形状用例（FACTS §66：k ∈ {8,16,24,32}、n ∈ [16385,20480)、
     m ∈ [512,1023]）。**这是必须的**：原套件 11 个 c3 用例全是 k=64/128，而 v2063 的
     新路径有 `kk <= 32` 的结构门 ⇒ 不改用例就等于"新分支一次都没跑"（AGENTS §9 ⑳ 第 2 例）；
  3. 把 `V2047_C3_BAND_PROBE` 的打印块换成 v2063 的池探针（`g_c3dbg[44..46]`）——
     父包的打印读的是 `[32..43]`，本包已改语义，用旧打印会读出一片 0。

判据（任一不满足即 FAIL）：
  ① 每个用例 `A列(标量链) == B列(向量臂)` 逐字节相同（harness 自带）；
  ② 40/40 核跑完、`nqsum == m`、`unwritten == 0`、`viol == 0`、fp16 臂每核 `cmp > 0`；
  ③ **与 v2058 基线逐字节相同**：两个包用同一份 patch 跑同一批 fixture，
     比对 `_<case>_A.bin` / `_<case>_B.bin`（同名、同种子 ⇒ 逐字节可比）；
  ④ 新分支真执行：`C3POOL inserts > 0`（且 `cores` 40/40）。
"""
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
HERE = ROOT / "build" / "v2069_t10_gate"
SRC = ROOT / "build" / "v2047_c3" / "test_c3_fp16.py"

PKG_NEW = "v2069-t10-combo"
PKG_BASE = "v2058-t8-halo2d-ycast"

# ---------------------------------------------------------------- 追加用例
ANCHOR_CASE = "    ('judge-c3-f16-k8',      16384, 1500, 2,  8, 0.126, 1, 0, 0, 0,  1, 0, 1),\n"
EXTRA_CASES = """    # ===== [v2063] 判题 c3 真实形状（FACTS §66：k ∈ {8,16,24,32}、n ∈ [16385,20480)、m ∈ [512,1023]）=====
    #   均匀点云 ⇒ 每查询期望命中 ≈ n*pi*r^2/4：r=0.050 ⇒ h≈36（判题 c3 的 h≈37）、
    #   r=0.126 ⇒ h≈230（K 一块就满）、r=0.800 ⇒ h≈9300（极稠密）
    ('c3-k8-h37-n18432',    18432,  800, 2,  8, 0.050, 1, 0, 0, 0, -1, 0, 1),
    ('c3-k16-h58-n18432',   18432,  800, 2, 16, 0.063, 1, 0, 0, 0, -1, 0, 1),
    ('c3-k24-fill-n20480',  20480, 1023, 2, 24, 0.126, 1, 0, 0, 0, -1, 0, 1),
    ('c3-k32-fill-n20480',  20480, 1023, 2, 32, 0.126, 1, 0, 0, 0, -1, 0, 1),
    ('c3-k32-dense-n18432', 18432,  800, 2, 32, 0.800, 1, 0, 0, 0, -1, 0, 1),
    # 截断/并列：lat=4 点阵（间距 0.5、每查询 ~37 个等距候选、same=1 ⇒ 大量 d2 并列）
    #   ⇒ 首个 K 的**扫描序**必须与标量链逐字节一致（顺序错就必现）
    ('c3-lat-k16-r200',      1089, 1024, 2, 16, 2.000, 1, 0, 1, 0, -1, 4, 1),
    ('c3-lat-k32-r199',      1089, 1024, 2, 32, 1.990, 1, 0, 1, 0, -1, 4, 1),
    ('c3-lat-k8-r0126',      1089, 1024, 2,  8, 0.126, 1, 0, 1, 0, -1, 1, 1),
"""

# ---------------------------------------------------------------- 池探针打印
# [v2063] `h16exp` 重登记：父包把 9 个 `k >= 64` 的 fp16 用例标成"必须每核 `g_h16_cmp > 0`"，
#   因为那时 `RadiusTile4Scan` 也会接 `k>=64`。本包有 `kk <= 32` 的结构门（池槽 32 lane 的前提），
#   `k >= 64` 的 D=2 fp16 形状改由 `RadiusGridScan<2,true>` 接（**输出仍逐字节相同**，见 A==B 列），
#   而 GridScan 本来就不调 half `CompareScalar` ⇒ 这 9 个用例的期望值必须改成 0，否则门禁在
#   "k>=64 这条非判题形状"上会假红。判题口径无视它们（FACTS §66.1 第 1 条：全 8 格 `k <= 32`），
#   fp16 粗筛机制的真覆盖由本包新增的 8 个 `k ∈ {8,16,24,32}` 用例承担（它们要求 `cmp > 0` 且 40/40 核）。
H16_TO_0 = [
    "judge-c3-f16-r0126", "judge-c3-f16-r010", "judge-c3-f16-r200",
    "judge-c3-f16-k128", "hotcell-f16", "lat-r200-boundary",
    "lat-r199-reject", "lat-r0126-band", "lat-r010-definite",
]


def relax_h16(text):
    lines = text.split("\n")
    done = []
    for i, ln in enumerate(lines):
        s = ln.lstrip()
        for nm in H16_TO_0:
            if s.startswith("('" + nm + "',") and ln.rstrip().endswith(", 1),"):
                lines[i] = ln.rstrip()[:-5] + ", 0),"
                done.append(nm)
    miss = [nm for nm in H16_TO_0 if nm not in done]
    assert not miss, "h16 期望没改到：%s" % miss
    return "\n".join(lines)


OLD_PRINT = """#ifdef V2047_C3_BAND_PROBE
    for (int t = 0; t < 40; ++t) {
        if (dbgv[t * 64 + 40] > 0) {
            std::printf("C3DBG core=%d tiles=%lld\\n", t, dbgv[t*64+40]);
            for (int z = 0; z < (int)dbgv[t*64+40] && z < 3; ++z) {
                std::printf("  tile%d qq=%lld nh=%lld cntq0=%lld mcnt=%lld\\n", z,
                    dbgv[t*64+z*4+0], dbgv[t*64+z*4+1], dbgv[t*64+z*4+2], dbgv[t*64+z*4+3]);
            }
            std::printf("  ONE li=%lld t=%lld al=%lld c0=%lld c1=%lld y0=%lld y1=%lld r2=%lld okc=%lld d2raw=%lld lo=%lld na=%lld\\n",
                dbgv[t*64+32], dbgv[t*64+33], dbgv[t*64+34], dbgv[t*64+35], dbgv[t*64+36],
                dbgv[t*64+37], dbgv[t*64+38], dbgv[t*64+39], dbgv[t*64+40],
                dbgv[t*64+41], dbgv[t*64+42], dbgv[t*64+43]);
            break;
        }
    }
#endif
"""

NEW_PRINT = """#ifdef V2047_C3_BAND_PROBE
    {
        long long pins = 0, pmax = 0;
        int pc = 0;
        for (int t = 0; t < 40; ++t) {
            const long long iv = dbgv[t * 64 + 44];
            if (iv > 0) { ++pc; pins += iv; }
            if (dbgv[t * 64 + 46] > pmax) { pmax = dbgv[t * 64 + 46]; }
        }
        std::printf("C3POOL cores=%d/40 inserts=%lld maxpos=%lld\\n", pc, pins, pmax);
        int shown = 0;
        for (int t = 0; t < 40 && shown < 4; ++t) {
            if (dbgv[t * 64 + 44] <= 0) { continue; }
            std::printf("  C3POOL core=%d insert=%lld maxpos=%lld", t,
                        dbgv[t * 64 + 44], dbgv[t * 64 + 46]);
            for (int z = 0; z < 3; ++z) {
                if (dbgv[t * 64 + z * 4 + 0] < 0) { break; }
                std::printf(" | s%d qq=%lld nh=%lld pos=%lld nbi=%lld", z,
                            dbgv[t * 64 + z * 4 + 0], dbgv[t * 64 + z * 4 + 1],
                            dbgv[t * 64 + z * 4 + 2], dbgv[t * 64 + z * 4 + 3]);
            }
            std::printf("\\n");
            ++shown;
        }
    }
#endif
"""


# patched 脚本把 exe 的 stdout 收进 note[1] 而不是转发 ⇒ 加一段把池探针打印出来
PROBE_ECHO_OLD = "        if not okh:"
PROBE_ECHO_NEW = """        _ci = note[1].find('C3POOL cores=')
        if _ci >= 0:
            print('      ' + note[1][_ci:_ci + 260])
        if not okh:"""


def run_pkg(pkg, tag):
    text = SRC.read_text(encoding="utf-8")
    reps = [
        ("PKG = 'v2047-c3-fp16'", "PKG = '%s'" % pkg),
        ("OUTD = os.path.join(HERE, '_c3fp16')",
         "OUTD = os.path.join(ROOT, 'build', 'v2069_t10_gate', '_out_%s')" % tag),
        (ANCHOR_CASE, ANCHOR_CASE + EXTRA_CASES),
        (OLD_PRINT, NEW_PRINT),
        (PROBE_ECHO_OLD, PROBE_ECHO_NEW),
    ]
    for old, new in reps:
        assert old in text, "锚点未命中（%s）：%r" % (pkg, old[:60])
        text = text.replace(old, new, 1)
    # 基线包不带 `kk <= 32` 门（k>=64 仍走 Tile4Scan 的 fp16 链）⇒ 对基线保持原期望（更严的对照）
    if pkg == PKG_NEW:
        text = relax_h16(text)
    dst = HERE / ("_run_%s.py" % tag)
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    env = dict(os.environ)
    env["C3DBG"] = "1"                       # 打开 `V2047_C3_BAND_PROBE`
    env["PYTHONIOENCODING"] = "utf-8"
    print("\n================ c3_fp16  %s  (%s) ================" % (pkg, tag), flush=True)
    # 透传 argv[1:]：patched 脚本把第一个参数当"用例名子串过滤"，方便单点调试
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", str(dst)] + list(sys.argv[1:]),
                       cwd=str(ROOT), env=env)
    return r.returncode


def compare_dumps():
    a = HERE / "_out_v2069"
    b = HERE / "_out_v2058"
    names = sorted(p.name for p in a.glob("_*.bin"))
    bad = []
    for nm in names:
        fa = a / nm
        fb = b / nm
        if not fb.exists():
            bad.append((nm, "基线缺该文件"))
            continue
        if fa.read_bytes() != fb.read_bytes():
            bad.append((nm, "字节不同"))
    print("\n-------- 与基线 %s 逐字节比对 --------" % PKG_BASE)
    print("  比对 %d 个 dump，不一致 %d 个" % (len(names), len(bad)))
    for nm, why in bad[:20]:
        print("   %-34s %s" % (nm, why))
    return bad


def main():
    HERE.mkdir(parents=True, exist_ok=True)
    rc1 = run_pkg(PKG_NEW, "v2069")
    rc2 = run_pkg(PKG_BASE, "v2058")
    bad = compare_dumps()
    if rc1 != 0:
        print("\nRESULT: FAIL  （v2069 自身门禁未通过 rc=%d）" % rc1)
        return 1
    if rc2 != 0:
        print("\n注意：基线包自身 rc=%d（k=64/128 的旧用例在基线上本来就可能不过）" % rc2)
    if bad:
        print("\nRESULT: FAIL  （与基线不逐字节相同）")
        return 1
    print("\nRESULT: PASS  （v2069 A列==B列 逐字节 + 40/40 核 + 与 v2058 逐字节相同）")
    return 0


if __name__ == "__main__":
    sys.exit(main())

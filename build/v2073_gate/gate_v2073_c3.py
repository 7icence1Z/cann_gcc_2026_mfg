#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v2073-c3-na4 的 40 线程 c3_fp16 门禁（新建脚本，不改任何冻结文件）。

与 `build/v2071_gate/gate_v2071_c3.py` 同构：把冻结的 `build/v2047_c3/test_c3_fp16.py`
**读成文本**、只替换四处锚点后写到本目录再执行（源文件一个字节都不动）。

四处替换：
  1. `PKG` / `OUTD`  —— 指向被测包与本目录；
  2. `CASES` 追加 8 个真 c3 形状用例（FACTS §66：k ∈ {8,16,24,32}、n ∈ [16385,20480)、
     m ∈ [512,1023]）。**必须**：原套件 11 个 c3 用例全是 k=64/128，而本臂有 `kk <= 32`
     的结构门 ⇒ 不改用例就等于"新分支一次都没跑"（AGENTS §9 ⑳ 第 2 例）；
  3. `V2047_C3_BAND_PROBE` 的打印块换成 **v2073 的 na 直方图探针**（`g_c3dbg[48..53]`）；
  4. 把探针打印透传给 stdout。

判据（任一不满足即 FAIL）：
  ① 每个用例 `A列(标量链) == B列(向量臂)` 逐字节相同（harness 自带）；
  ② 40/40 核跑完、`nqsum == m`、`unwritten == 0`、`viol == 0`、fp16 臂每核 `cmp > 0`；
  ③ **与 v2058 基线逐字节相同**（同一份 patch 跑同一批 fixture ⇒ 同名同种子可比）；
     另与 **v2071 血统包**逐字节相同（证明本包只改批大小、不改任何一个输出字节）；
  ④ **新机制真执行**：5 个 `kk<=32` 的 c3 用例逐个要求 `na4 > 0` 且 `cores_na4 == 40/40`；
     稀疏带那格要求 `mblk > 0`（`nbi >= 1` 的多块路径真跑）；`n=1089`（`al=1152`，掩码步长
     144 B 非 32 B 倍数）的 3 格要求 `namax <= 2`（对齐门退回，输出仍逐字节相同）；
     全程 `na1/na2/na3/na4` 四个值都必须出现过（尾批 na=1/2/3 也被 A==B 覆盖）。
"""
import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
HERE = ROOT / "build" / "v2073_gate"
SRC = ROOT / "build" / "v2047_c3" / "test_c3_fp16.py"

PKG_NEW = "v2073-c3-na4"
PKG_PAR = "v2071-c6-c3-base"          # 直接血统包：只改批大小 ⇒ 输出必须逐字节相同
PKG_BASE = "v2058-t8-halo2d-ycast"    # 题面要求的基线

# ---------------------------------------------------------------- 追加用例
ANCHOR_CASE = "    ('judge-c3-f16-k8',      16384, 1500, 2,  8, 0.126, 1, 0, 0, 0,  1, 0, 1),\n"
EXTRA_CASES = """    # ===== [v2073] 判题 c3 真实形状（FACTS §66：k ∈ {8,16,24,32}、n ∈ [16385,20480)、m ∈ [512,1023]）=====
    #   均匀点云 ⇒ 每查询期望命中 ≈ n*pi*r^2/4：r=0.050 ⇒ h≈36（判题 c3 的 h≈37）、
    #   r=0.126 ⇒ h≈230（K 一块就满）、r=0.800 ⇒ h≈9300（极稠密）
    #   m 的选取覆盖 4 种尾批：800/40=20=5*4 ⇒ 只有 na=4；920/40=23=5*4+3 ⇒ na=3；
    #   1023/40=25..26 ⇒ na=1 与 na=2 ⇒ na ∈ {1,2,3,4} 全被 A==B 逐字节覆盖。
    ('c3-k8-h37-n18432',    18432,  800, 2,  8, 0.050, 1, 0, 0, 0, -1, 0, 1),
    ('c3-k16-h58-n18432',   18432,  920, 2, 16, 0.063, 1, 0, 0, 0, -1, 0, 1),
    # h≈3.5 条/块 < k=24 ⇒ 每条查询要扫 7 块才满 K ⇒ 强制走 `nbi >= 1` 的多块路径与"部分查询已满"的短批
    ('c3-k24-thin-n20480',  20480, 1023, 2, 24, 0.015, 1, 0, 0, 0, -1, 0, 1),
    ('c3-k32-fill-n20480',  20480, 1023, 2, 32, 0.126, 1, 0, 0, 0, -1, 0, 1),
    ('c3-k32-dense-n18432', 18432,  800, 2, 32, 0.800, 1, 0, 0, 0, -1, 0, 1),
    # 护栏①：`DD == 3` 的 fp16 ⇒ `hfastRun` 恒假 ⇒ 批走 `d2b`/`ttb`(2*NBu float) ⇒ tbMax 必须仍是 2
    ('c3-k16-d3-n18432',    18432,  920, 3, 16, 0.063, 1, 0, 0, 0, -1, 0, 0),
    # 护栏②：`r = 0.001 < 0.01` ⇒ `hfastRun` 假 ⇒ 同一批查询走 float 链 ⇒ tbMax 必须仍是 2
    ('c3-k16-r0001-n18432', 18432,  800, 2, 16, 0.001, 1, 0, 0, 0, -1, 0, 0),
    # 硬顶：`n = 28673` 上本包 `wEnd` 恰好 == 192 512 B（父包在该点会 decline 到 GridScan）
    ('c3-k8-n28673-cap',    28673,  800, 2,  8, 0.050, 1, 0, 0, 0, -1, 0, 1),
    # 截断/并列：lat=4 点阵（间距 0.5、每查询 ~37 个等距候选、same=1 ⇒ 大量 d2 并列）
    #   ⇒ 首个 K 的**扫描序**必须与标量链逐字节一致（顺序错就必现）
    ('c3-lat-k16-r200',      1089, 1024, 2, 16, 2.000, 1, 0, 1, 0, -1, 4, 1),
    ('c3-lat-k32-r199',      1089, 1024, 2, 32, 1.990, 1, 0, 1, 0, -1, 4, 1),
    ('c3-lat-k8-r0126',      1089, 1024, 2,  8, 0.126, 1, 0, 1, 0, -1, 1, 1),
"""

# 这 5 个用例必须证明 `na == 4` 真跑（kk<=32 的结构门 + 满载 al=2048 块，al/8 = 256 B 对齐）
C3_CASES = [
    "c3-k8-h37-n18432", "c3-k16-h58-n18432", "c3-k24-thin-n20480", "c3-k32-fill-n20480",
    "c3-k32-dense-n18432",
]
# 必须证明多块路径（`nbi >= 1`）真跑：靠 h < k 的稀疏带
C3_MBLK = ["c3-k24-thin-n20480"]
# 这 3 个用例的 `al = 1152`（`n = 1089`）⇒ 掩码切片步长 `al/8 = 144 B` **不是** 32 B 的倍数
#   ⇒ 本包的 `al % 256 == 0` 门必须让它退回 `na <= 2`（不许用非对齐掩码基址），且输出照样逐字节相同
FALLBACK_CASES = ["c3-lat-k16-r200", "c3-lat-k32-r199", "c3-lat-k8-r0126"]

# ---------------------------------------------------------------- 探针打印
# [v2073] `h16exp` 期望同 v2071：`kk >= 64` 的 D=2 fp16 形状在本臂有 `kk <= 32` 结构门，
#   改由 `RadiusGridScan<2,true>` 接（输出仍逐字节相同），它不调 half `CompareScalar`
#   ⇒ 那 9 个用例的 h16 期望必须改成 0，否则门禁在非判题形状上假红。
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
        long long pins = 0, pmax = 0, namax = 0, mblk = 0;
        long long na1 = 0, na2 = 0, na3 = 0, na4 = 0, nbat = 0;
        int pc = 0, pc4 = 0;
        for (int t = 0; t < 40; ++t) {
            const long long iv = dbgv[t * 64 + 44];
            if (iv > 0) { ++pc; pins += iv; }
            if (dbgv[t * 64 + 46] > pmax) { pmax = dbgv[t * 64 + 46]; }
            const long long a1 = dbgv[t * 64 + 48] > 0 ? dbgv[t * 64 + 48] : 0;
            const long long a2 = dbgv[t * 64 + 49] > 0 ? dbgv[t * 64 + 49] : 0;
            const long long a3 = dbgv[t * 64 + 50] > 0 ? dbgv[t * 64 + 50] : 0;
            const long long a4 = dbgv[t * 64 + 51] > 0 ? dbgv[t * 64 + 51] : 0;
            const long long nb = dbgv[t * 64 + 52] > 0 ? dbgv[t * 64 + 52] : 0;
            na1 += a1; na2 += a2; na3 += a3; na4 += a4; nbat += nb;
            if (a4 > 0) { ++pc4; }
            if (dbgv[t * 64 + 53] > namax) { namax = dbgv[t * 64 + 53]; }
            if (dbgv[t * 64 + 54] > 0) { mblk += dbgv[t * 64 + 54]; }
        }
        std::printf("C3NA cores=%d/40 na1=%lld na2=%lld na3=%lld na4=%lld cores_na4=%d/40"
                    " batches=%lld namax=%lld mblk=%lld inserts=%lld maxpos=%lld\\n",
                    pc, na1, na2, na3, na4, pc4, nbat, namax, mblk, pins, pmax);
    }
#endif
"""

# patched 脚本把 exe 的 stdout 收进 note[1] 而不是转发 ⇒ 加一段把 na 直方图透传出来
PROBE_ECHO_OLD = "        if not okh:"
PROBE_ECHO_NEW = """        _ci = note[1].find('C3NA cores=')
        if _ci >= 0:
            print('      ' + note[1][_ci:_ci + 220])
        if not okh:"""

NA_RE = re.compile(r"C3NA cores=(\d+)/40 na1=(\d+) na2=(\d+) na3=(\d+) na4=(\d+)"
                   r" cores_na4=(\d+)/40 batches=(\d+) namax=(\d+) mblk=(\d+)")


def build_script(pkg, tag):
    text = SRC.read_text(encoding="utf-8")
    reps = [
        ("PKG = 'v2047-c3-fp16'", "PKG = '%s'" % pkg),
        ("OUTD = os.path.join(HERE, '_c3fp16')",
         "OUTD = os.path.join(ROOT, 'build', 'v2073_gate', '_out_%s')" % tag),
        (ANCHOR_CASE, ANCHOR_CASE + EXTRA_CASES),
        (OLD_PRINT, NEW_PRINT),
        (PROBE_ECHO_OLD, PROBE_ECHO_NEW),
    ]
    for old, new in reps:
        assert old in text, "锚点未命中（%s）：%r" % (pkg, old[:60])
        text = text.replace(old, new, 1)
    if pkg != PKG_BASE:      # 基线包不带 `kk <= 32` 门（k>=64 仍走 Tile4Scan 的 fp16 链）
        text = relax_h16(text)
    dst = HERE / ("_run_%s.py" % tag)
    dst.write_text(text, encoding="utf-8", newline="\n")
    return dst


def run_pkg(pkg, tag):
    dst = build_script(pkg, tag)
    env = dict(os.environ)
    env["C3DBG"] = "1"                       # 打开 `V2047_C3_BAND_PROBE`
    env["PYTHONIOENCODING"] = "utf-8"
    print("\n================ c3_fp16  %s  (%s) ================" % (pkg, tag), flush=True)
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", str(dst)] + list(sys.argv[1:]),
                       cwd=str(ROOT), env=env, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    out = (r.stdout or "") + (("\n" + r.stderr) if r.stderr else "")
    sys.stdout.write(out)
    sys.stdout.flush()
    return r.returncode, out


def check_na(out):
    """按 '  <case> ... PASS/FAIL' 行切段，逐段收 C3NA 行。"""
    per_case = {}
    cur = None
    for ln in out.split("\n"):
        s = ln.strip()
        m = re.match(r"^(\S+)\s+n=\d+", s)
        if m:
            cur = m.group(1)
            continue
        m2 = NA_RE.search(s)
        if m2 and cur:
            per_case[cur] = dict(cores=int(m2.group(1)), na1=int(m2.group(2)),
                                 na2=int(m2.group(3)), na3=int(m2.group(4)),
                                 na4=int(m2.group(5)), cores4=int(m2.group(6)),
                                 batches=int(m2.group(7)), namax=int(m2.group(8)),
                                 mblk=int(m2.group(9)))
    tot = {k: sum(v[k] for v in per_case.values()) for k in ("na1", "na2", "na3", "na4",
                                                             "batches", "mblk")}
    print("\n-------- na（每批查询数）探针 --------")
    print("  全程合计：batches=%d  na1=%d  na2=%d  na3=%d  na4=%d  mblk(nbi>=1)=%d"
          % (tot["batches"], tot["na1"], tot["na2"], tot["na3"], tot["na4"], tot["mblk"]))
    bad = []
    for nm in C3_CASES:
        v = per_case.get(nm)
        if v is None:
            bad.append((nm, "没有 C3NA 探针行（探针没编进去？）"))
            continue
        ok = (v["na4"] > 0 and v["cores4"] == 40 and v["cores"] == 40 and v["namax"] == 4)
        print("  %-22s batches=%-5d na1=%-4d na2=%-4d na3=%-4d na4=%-5d cores_na4=%d/40 namax=%d mblk=%-5d %s"
              % (nm, v["batches"], v["na1"], v["na2"], v["na3"], v["na4"], v["cores4"],
                 v["namax"], v["mblk"], "OK" if ok else "FAIL"))
        if not ok:
            bad.append((nm, "na=4 没在 40/40 核上真执行"))
    for nm in C3_MBLK:
        v = per_case.get(nm)
        if v is None or v["mblk"] <= 0:
            bad.append((nm, "多块路径（nbi>=1）没真跑（mblk=0）"))
    for nm in FALLBACK_CASES:
        v = per_case.get(nm)
        if v is None:
            bad.append((nm, "没有 C3NA 探针行"))
            continue
        ok = (v["namax"] <= 2 and v["na4"] == 0 and v["cores"] == 40)
        print("  %-22s batches=%-5d na1=%-4d na2=%-4d na3=%-4d na4=%-5d cores_na4=%d/40 namax=%d mblk=%-5d %s"
              % (nm, v["batches"], v["na1"], v["na2"], v["na3"], v["na4"], v["cores4"],
                 v["namax"], v["mblk"], "OK(al%%256!=0 ⇒ 退回 na<=2)" if ok else "FAIL"))
        if not ok:
            bad.append((nm, "al%%256!=0 的形状竟然用了 na>2（掩码基址会非 32 B 对齐）"))
    for k in ("na1", "na2", "na3"):
        if tot[k] == 0:
            bad.append(("-", "尾批 %s 一次都没出现" % k))
    if tot["mblk"] <= 0:
        bad.append(("-", "全程没有任何 nbi>=1 的批次 ⇒ 多块路径未覆盖"))
    if tot["batches"] != tot["na1"] + tot["na2"] + tot["na3"] + tot["na4"]:
        bad.append(("-", "批次总数与直方图不符"))
    return bad, tot, per_case


def compare_dumps(a_tag, b_tag, a_pkg, b_pkg):
    a = HERE / ("_out_" + a_tag)
    b = HERE / ("_out_" + b_tag)
    names = sorted(p.name for p in a.glob("_*.bin"))
    bad = []
    for nm in names:
        fa = a / nm
        fb = b / nm
        if not fb.exists():
            bad.append((nm, "%s 缺该文件" % b_pkg))
            continue
        if fa.read_bytes() != fb.read_bytes():
            bad.append((nm, "字节不同"))
    print("\n-------- %s vs %s 逐字节比对 --------" % (a_pkg, b_pkg))
    print("  比对 %d 个 dump，不一致 %d 个" % (len(names), len(bad)))
    for nm, why in bad[:20]:
        print("   %-34s %s" % (nm, why))
    return bad


def main():
    HERE.mkdir(parents=True, exist_ok=True)
    rc1, out1 = run_pkg(PKG_NEW, "v2073")
    rc2, out2 = run_pkg(PKG_PAR, "v2071")
    rc3, out3 = run_pkg(PKG_BASE, "v2058")
    nab, tot, per_case = check_na(out1)
    bad_par = compare_dumps("v2073", "v2071", PKG_NEW, PKG_PAR)
    bad_base = compare_dumps("v2073", "v2058", PKG_NEW, PKG_BASE)
    fails = []
    if rc1 != 0:
        fails.append("v2073 自身门禁未通过 rc=%d" % rc1)
    if rc2 != 0:
        fails.append("（参考）v2071 rc=%d" % rc2)
    if rc3 != 0:
        fails.append("（参考）v2058 rc=%d" % rc3)
    if nab:
        fails.extend(["na 探针：" + a for a in ["%s %s" % (x, y) for x, y in nab]])
    if bad_par:
        fails.append("与血统包 v2071 不逐字节相同")
    if bad_base:
        fails.append("与基线 v2058 不逐字节相同")
    print()
    if fails:
        print("RESULT: FAIL")
        for f in fails:
            print("   - " + f)
        return 1
    print("RESULT: PASS  （v2073 A列==B列 逐字节 + 40/40 核 + 与 v2058/v2071 逐字节相同"
          " + na=4 在 5 个 kk<=32 c3 用例 40/40 核真执行 + 多块路径 mblk>0 + na=1/2/3 尾批全覆盖）")
    return 0


if __name__ == "__main__":
    sys.exit(main())

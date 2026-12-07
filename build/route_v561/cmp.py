# -*- coding: utf-8 -*-
"""v561-bare 语义门：同一用例、同一冻结驱动，v373 列 vs v561 列，**逐字节**。

两列都是「单批自由列」（不给 RADIUS_HAVE_VEC 也行，v561 根本没有向量段）：
  A 列 = `ops/radius/v373-ntab` 的 [CORE-BEGIN]..[CORE-END] 原文
  B 列 = `ops/radius/v561-bare` 的 [CORE-BEGIN]..[CORE-END] 原文
判据：`A == B`，逐用例 × 逐 (qblk, bhead)。

**为什么可以要求"全部单批用例相等"**：v561 把老路在单批下的语义（题面 L267/L268 把
`ptr_x` 端点钉成 `[0,N]` ⇒ 窗恒 `[0,n)`、回绕段恒空）直接实现成一句循环，所以对**任意**
`m/n/k` 它都该与 v373 相同 —— 不是只在一个 fixture 上碰巧相同。

**不覆盖**（写清楚，不假装）：
  * 多批（`bx>1` / `by>1`）：v561 不实现 seg 路径 ⇒ 用例 `out-bx2` / `out-by3` 不参与。
  * 探针态（`probe=1`）：老路空槽写 `(i,-2)`，v561 恒 `(-1,-1)` ⇒ 只在 `probe=0` 上比。
负控：`--mutate=kminus|nowrite` 必须让**全部**用例变红（否则说明比对是死的）。
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
AB = os.path.join(ROOT, "build", "research", "2dtile", "ab2dt.py")
BASE = "v373-ntab"
PKG = "v561-bare"
KOLD = os.path.join(ROOT, "ops", "radius", BASE, "op_kernel", "radius.cpp")
KNEW = os.path.join(ROOT, "ops", "radius", PKG, "op_kernel", "radius.cpp")

spec = importlib.util.spec_from_file_location("ab2dt", AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
OUTD = os.path.join(HERE, "_cmp")
os.makedirs(OUTD, exist_ok=True)

MUT = "none"
for _a in sys.argv[1:]:
    if _a.startswith("--mutate="):
        MUT = _a.split("=", 1)[1]
VERBOSE = "-v" in sys.argv

# 负控锚点必须是 v561 独有的整段
_WRITE = "                        o0[c] = i;\n                        o1[c] = j;"
_FILL = "            o0[c] = -1;\n            o1[c] = -1;"
MUTS = {
    "none": [],
    "nowrite": [(_WRITE, "                        o0[c] = i;")],          # 不写 row1 ⇒ 必红
    "emptybad": [(_FILL, "            o0[c] = i;\n            o1[c] = -2;")],  # 空槽写错 ⇒ 必红
}

# (name, n, m, d, k, r, dtype, ign, same, half, bx, by, nohit)  —— 只留单批
CASES = [
    ("bare-m1-n8-k8",         8,   1, 2,  8, 6.0, "f32", False, False, 400, 1, 1, False),
    ("n1-d2-k4-m1",           1,   1, 2,  4, 6.0, "f32", False, False, 400, 1, 1, False),
    ("n63-d2-k8-m5",         63,   5, 2,  8, 6.0, "f32", False, False, 400, 1, 1, False),
    ("n64-d3-k32-m20",       64,  20, 3, 32, 6.0, "f32", False, False, 400, 1, 1, False),
    ("n255-d2-k1-m80",      255,  80, 2,  1, 6.0, "f32", False, False, 400, 1, 1, False),
    ("n256-d2-k8-m33",      256,  33, 2,  8, 6.0, "f32", False, False, 400, 1, 1, False),
    ("n256-d3-k32-m75",     256,  75, 3, 32, 6.0, "f32", False, False, 400, 1, 1, False),
    ("n320-d3-k32-m75",     320,  75, 3, 32, 6.0, "f32", False, False, 400, 1, 1, False),
    ("n320-d3-k32-m75-f16", 320,  75, 3, 32, 6.0, "f16", False, False, 400, 1, 1, False),
    ("n1024-d2-k16-m20",   1024,  20, 2, 16, 6.0, "f32", False, False, 400, 1, 1, False),
    ("n1024-d2-k16-m20-f16", 1024, 20, 2, 16, 6.0, "f16", False, False, 400, 1, 1, False),
    ("n2048-d3-k8-m33",    2048,  33, 3,  8, 6.0, "f32", False, False, 400, 1, 1, False),
    ("n4096-d2-k63-m40",   4096,  40, 2, 63, 6.0, "f32", False, False, 400, 1, 1, False),
    ("r0-n1025-d3-k8-m40", 1025,  40, 3,  8, 0.0, "f32", False, False, 400, 1, 1, False),
    ("nohit-n1024-d2-k8",  1024,  33, 2,  8, 6.0, "f32", False, False, 400, 1, 1, True),
    ("dense-n256-d2-k32-m75", 256, 75, 2, 32, 2.0, "f32", False, False, 4, 1, 1, False),
    ("dense-n320-d3-k32-m75", 320, 75, 3, 32, 2.0, "f32", False, False, 4, 1, 1, False),
    ("ign-n1024-d2-k16-m20", 1024, 20, 2, 16, 6.0, "f32", True, False, 400, 1, 1, False),
    ("ign-f16-n1024-d3-k8", 1024, 20, 3,  8, 6.0, "f16", True, False, 400, 1, 1, False),
    ("k1-dense-n320-d3-m75", 320, 75, 3,  1, 2.0, "f32", False, False, 4, 1, 1, False),
    # v552 的门外格在这里**不是**例外：v561 无门，单批一律该相同 ⇒ 保留作强对照
    ("wide-m81",           1024,  81, 2,  8, 6.0, "f32", False, False, 400, 1, 1, False),
    ("wide-n4097",         4097,  40, 2,  8, 6.0, "f32", False, False, 400, 1, 1, False),
    ("wide-k64",           1024,  40, 2, 64, 6.0, "f32", False, False, 400, 1, 1, False),
]
COMBOS = [(0, 0), (8, 0), (2, 1), (0, 1)]   # (qblk, bhead)；probe 恒 0（见 docstring）


def compose(core, tag, mutant=()):
    with io.open(ab.SHIM, encoding="utf-8") as f:
        shim = f.read()
    with io.open(ab.DRV, encoding="utf-8") as f:
        drv = f.read()
    drv = "\n".join(l for l in drv.split("\n") if "shim_fp16.h" not in l)
    body = core
    for (o, nw) in mutant:
        assert body.count(o) == 1, "负控锚点出现 %d 次: %r" % (body.count(o), o)
        body = body.replace(o, nw)
    parts = [
        "// 自动生成，勿手改（build/route_v561/cmp.py）  %s" % tag,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
        "using namespace AscendC;",
        body, drv,
    ]
    tu = os.path.join(OUTD, "_tu_%s.cpp" % tag)
    with io.open(tu, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(parts))
    exe = os.path.join(OUTD, "_%s.exe" % tag)
    p = subprocess.run([ab.GXX, "-O2", "-std=c++17", "-w", "-o", exe, tu],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        sys.stderr.write((p.stdout or "") + (p.stderr or ""))
        raise SystemExit("编译失败: %s" % tag)
    print("  编译 OK: %s" % os.path.basename(exe))
    return exe


def main():
    core_old = ab.SIM.extract_core(KOLD)
    core_new = ab.SIM.extract_core(KNEW)
    print("== v561-bare 语义门（mutate=%s）==" % MUT)
    exA = compose(core_old, "v373_A")
    exB = compose(core_new, "v561_B" + ("" if MUT == "none" else "_" + MUT), MUTS[MUT])
    bad = 0
    tot = 0
    reach = {}
    for _k in ("hit", "empty", "none_green_hit", "none_green_empty",
               "nowrite_green_hit", "nowrite_green_empty",
               "emptybad_green_hit", "emptybad_green_empty"):
        reach[_k] = 0
    for (name, n, m, d, k, r, dt, ign, same, half, bx, by, nohit) in CASES:
        seed = (zlib.crc32(name.encode("utf-8")) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half, bx=bx, by=by, nohit=nohit)
        for (qblk, bhead) in COMBOS:
            tot += 1
            tag = "%s_q%d_b%d" % (name, qblk, bhead)
            rA, eA = ab.run(exA, c, os.path.join(OUTD, "%s.A" % tag), 1, qblk, 0, bhead)
            rB, eB = ab.run(exB, c, os.path.join(OUTD, "%s.B" % tag), 1, qblk, 0, bhead)
            if rA is None or rB is None:
                print("  %-32s 运行失败 A=%s B=%s" % (tag, eA, eB))
                bad += 1
                continue
            ok = (rA == rB)
            if not ok:
                bad += 1
            # 「变异点是否可达」：row1 里有非 -1 = 有命中；row1 里有 -1 = 有空槽
            vals = [int(x) for x in rA.split()]
            e = vals[0]
            row1 = vals[1 + e:1 + 2 * e]
            reach["hit"] += 1 if any(v != -1 for v in row1) else 0
            reach["empty"] += 1 if any(v == -1 for v in row1) else 0
            if ok:
                reach[MUT + "_green_hit"] += 1 if any(v != -1 for v in row1) else 0
                reach[MUT + "_green_empty"] += 1 if any(v == -1 for v in row1) else 0
            if VERBOSE or not ok:
                print("  %-32s A==B:%-5s bytes=%d" % (tag, ok, len(rA)))
    print("")
    print("用例组合 %d；不一致 %d" % (tot, bad))
    if MUT != "none":
        # 负控的分母不是"全部组合"，而是"变异点**可达**的组合"：
        #   `nowrite` 只改已填槽的 row1 ⇒ 零命中的用例（r=0 / nohit / 稀疏）对它天然不敏感；
        #   `emptybad` 只改空槽 ⇒ 槽位被填满的用例对它天然不敏感。
        #   真正的判据 = 可达集合里**一个绿的都不许有**。
        need = reach["hit"] if MUT == "nowrite" else reach["empty"]
        green_bad = reach[MUT + "_green_hit"] if MUT == "nowrite" else reach[MUT + "_green_empty"]
        print("负控 mutate=%s ⇒ 变红 %d / %d（可达 %d 个）" % (MUT, bad, tot, need))
        print("  可达集合里仍绿 %d 个 ⇒ %s" % (green_bad, "比对是活的（不可达的不算）"
                                               if green_bad == 0 else "!!! 锚点无效"))
        return 0 if (green_bad == 0 and bad > 0) else 1
    print("RESULT: %s" % ("PASS v561-bare 与 v373 单批逐字节等价" if bad == 0 else "FAIL"))
    return 0 if bad == 0 else 1


sys.exit(main())

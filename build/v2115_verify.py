# -*- coding: utf-8 -*-
"""v2115-us4-floor-break 的定向验证（唯一机制 A：host 单批薄路径 cap 成本模型；B：Tb 4->8）。

三道检查，各补一个不同的盲点：
  A) host cap 算术真的被执行（不是 Python 复刻）：把包内 op_host/radius.cpp 的 v2115 代码块
     **原文抽出**，套一个 main() 用 g++ 编起来，逐形状扫网格 ⇒ 检查 cap 恒 ∈[1,20]、nq<=16、
     nq*k<=1024、非薄路径形状**逐位等于父包**、且 cap 只降不升。
     （_prefire_check.py 只看 op_kernel；_suite_vec.py 的驱动自己算 tiling ⇒ op_host 一条都没跑。）
  B) 薄路径语义：build/v2107_verify/harness.py 的私有驱动**直接**调
     RadiusSmallDirect<DD,FP16>(..., entryFull=true)（父驱动 RadiusRunRange 的 SMALL_US 默认 false
     ⇒ 对第 B 项改动是结构性盲区）。逐用例 cmp 与 golden 比，且**父包 v2102 同跑**做 A/B。
  C) AGENTS §9 ⑳ 的 bn>1 覆盖：每核 ok/nq 计数 + Σnq == m，并且用**判题拓扑 40 核**与
     **本包模型选出的核数 11** 各跑一遍 —— 因为 nq 涨到 7 是本包唯一新增的分支入口。

用法：python -B build/v2115_verify.py
"""
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
PKG = "v2115-us4-floor-break"
PAR = "v2102-c3-csr-unlock"
KERNEL = os.path.join(ROOT, "ops", "radius", PKG, "op_kernel", "radius.cpp")
PKERNEL = os.path.join(ROOT, "ops", "radius", PAR, "op_kernel", "radius.cpp")
HOST = os.path.join(ROOT, "ops", "radius", PKG, "op_host", "radius.cpp")
OUTD = os.path.join(ROOT, "build", "v2115_verify_out")
os.makedirs(OUTD, exist_ok=True)
GXX = r"C:\mingw64\bin\g++.exe"
FAIL = []


def fail(msg):
    FAIL.append(msg)
    print("  FAIL " + msg)


def extract_cap_block(host_path):
    """抽 v2115 标记行 到 if (cap < block_dim) 之间的原文。"""
    lines = io.open(host_path, encoding="utf-8").read().split("\n")
    i0 = None
    for i, l in enumerate(lines):
        if "v2115" in l and "A]" in l:
            i0 = i
            break
    if i0 is None:
        raise SystemExit("找不到 v2115 代码块标记")
    for j in range(i0, len(lines)):
        if "if (cap < block_dim)" in lines[j]:
            return "\n".join(lines[i0:j])
    raise SystemExit("找不到 if (cap < block_dim) 收尾行")


def parent_cap(m):
    """父包 v2093 + v2098 的同一式子（cap = min(20, ceil(m/2)) 再保持 nq 不变）。"""
    if m <= 0:
        return 1
    cap = min(20, (m + 1) // 2)
    cap = max(cap, 1)
    nq0 = (m + cap - 1) // cap
    bstar = (m + nq0 - 1) // nq0
    if 0 < bstar < cap:
        cap = bstar
    return cap


def run_hostcap(exe, items):
    buf = ["%d %d %d %d %d %d %.6f %d %d" % it for it in items]
    p = subprocess.run([exe], input="\n".join(buf) + "\n", capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    return [int(l.split()[1]) for l in p.stdout.strip().split("\n") if l.strip()]


def part_a():
    print("=== A) host cap 算术（原文抽出 + g++ 真执行）===")
    block = extract_cap_block(HOST)
    if "114 * " not in block or "103" not in block:
        fail("A0 抽出的代码块里看不到 114 / 3% 常量")
    src = "\n".join([
        "#include <cstdio>",
        "#include <cstdint>",
        "int main() {",
        "  long long _m, _n, _k, _d, _bx, _by, _su, _cap0; double _r0;",
        "  while (scanf(\"%lld %lld %lld %lld %lld %lld %lf %lld %lld\",",
        "               &_m, &_n, &_k, &_d, &_bx, &_by, &_r0, &_su, &_cap0) == 9) {",
        "    int64_t m = _m, n = _n, k = _k, d = _d, bx = _bx, by = _by;",
        "    const float r = (float)_r0;",
        "    const uint32_t SMALL_US = (uint32_t)_su;",
        "    int32_t cap = (int32_t)_cap0;",
        block,
        "    printf(\"%lld %d%c\", _m, cap, 10);",
        "  }",
        "  return 0;",
        "}",
    ])
    tu = os.path.join(OUTD, "_hostcap_v2115.cpp")
    exe = os.path.join(OUTD, "_hostcap_v2115.exe")
    with io.open(tu, "w", encoding="utf-8", newline="\n") as f:
        f.write(src)
    p = subprocess.run([GXX, "-O2", "-std=c++17", "-w", "-o", exe, tu],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        fail("A1 抽出块编译失败：" + (p.stderr or "")[-600:])
        return
    print("  抽出块编译 OK（%d B）" % len(block))

    items, meta = [], []
    for m in (1, 2, 3, 7, 15, 19, 20, 21, 28, 40, 41, 75, 100, 200, 512):
        for n in (63, 64, 192, 448, 512, 1024, 2048, 2049):
            for k in (8, 32, 64):
                for d in (2, 3):
                    for bx, by in ((1, 1), (2, 1), (1, 2)):
                        items.append((m, n, k, d, bx, by, 6.0, 1, parent_cap(m)))
                        meta.append((m, n, k, d, bx, by, 6.0, 1))
    extra = [(75, 448, 33, 3, 1, 1, 6.0, 1), (75, 448, 32, 3, 1, 1, 0.0, 1),
             (75, 448, 32, 3, 1, 1, 6.0, 0), (600, 448, 32, 3, 1, 1, 6.0, 1),
             (1, 448, 32, 3, 1, 1, 6.0, 1), (75, 448, 96, 3, 1, 1, 6.0, 1)]
    for it in extra:
        m, n, k, d, bx, by, r, su = it
        items.append((m, n, k, d, bx, by, r, su, parent_cap(m)))
        meta.append(it)
    got = run_hostcap(exe, items)
    if len(got) != len(items):
        fail("A2 输出行数 %d != 输入 %d" % (len(got), len(items)))
        return
    changes = 0
    for (m, n, k, d, bx, by, r, su), cap_new in zip(meta, got):
        cap_old = parent_cap(m)
        thin = (su == 1 and bx <= 1 and by <= 1 and 0 < m <= 511 and 64 <= n <= 2048
                and 0 < k <= 64 and (k & 7) == 0 and d in (2, 3) and r > 0.0)
        if not (1 <= cap_new <= 20):
            fail("A3 cap=%d 越界 (m=%d n=%d k=%d d=%d bx=%d by=%d)" % (cap_new, m, n, k, d, bx, by))
        if cap_new > cap_old:
            fail("A4 cap 上升 %d->%d (m=%d n=%d k=%d)" % (cap_old, cap_new, m, n, k))
        if (not thin) and cap_new != cap_old:
            fail("A5 非薄路径形状被改 %d->%d (m=%d n=%d k=%d d=%d bx=%d by=%d r=%.1f su=%d)"
                 % (cap_old, cap_new, m, n, k, d, bx, by, r, su))
        if thin and m >= cap_new:
            nq = (m + cap_new - 1) // cap_new
            if nq > 16:
                fail("A6 nq=%d > 16 (m=%d n=%d k=%d cap=%d)" % (nq, m, n, k, cap_new))
            if (nq + 1) * k > 1024:
                # kernel 的入口闸（k%8==0 支）判 maxNq*k <= 1024，maxNq = ceil(m/bn)+1 ⇒ 同式
                fail("A7 (nq+1)*k=%d > 1024 (m=%d n=%d k=%d cap=%d)"
                     % ((nq + 1) * k, m, n, k, cap_new))
        if cap_new != cap_old:
            changes += 1
    print("  网格 %d 点，cap 改变 %d 点，无 ERROR ⇒ cap 只降不升、非薄路径逐位不变"
          % (len(items), changes))
    print("  -- 关键形状的 cap 轨迹（模型：CB=114 cycle/块，CQ=14*as/64 cycle/查询）--")
    for m, n, k, d in ((75, 448, 32, 3), (75, 448, 32, 2), (28, 448, 32, 2),
                       (20, 448, 32, 3), (100, 448, 32, 3), (75, 2048, 32, 3)):
        cn = run_hostcap(exe, [(m, n, k, d, 1, 1, 6.0, 1, parent_cap(m))])[0]
        co = parent_cap(m)
        nqo, nqn = (m + co - 1) // co, (m + cn - 1) // cn
        al_h = ((n + 63) // 64) * 64
        as_h = ((al_h + 255) // 256) * 256
        cq = 14 * as_h // 64
        o, nw = 114 * co + cq * nqo, 114 * cn + cq * nqn
        print("     m=%-4d n=%-5d d=%d k=%d : cap %2d -> %2d , nq %2d -> %2d , 模型 %5d -> %5d cycle (%+d)"
              % (m, n, d, k, co, cn, nqo, nqn, o, nw, nw - o))


def part_bc():
    sys.path.insert(0, os.path.join(ROOT, "build", "v2107_verify"))
    import harness as H
    print("")
    print("=== B) 薄路径语义对拍（v2115 vs golden，父包 v2102 同跑做 A/B）===")
    h = H.H(kernel=KERNEL, tag="v2115")
    hp = H.H(kernel=PKERNEL, tag="v2102par")
    F16 = "f16"
    CASES = [
        ("c1-d3-k32-f32", dict(n=448, m=75, d=3, k=32, r=6.0), [11, 19, 7]),
        ("c7-d3-k32-f16", dict(n=448, m=75, d=3, k=32, r=6.0, dtype=F16), [11, 19, 7]),
        ("c1-sparse", dict(n=448, m=75, d=3, k=32, r=0.5), [11]),
        ("d2-k32-f32", dict(n=448, m=75, d=2, k=32, r=6.0), [11, 19]),
        ("d2-k32-f16", dict(n=448, m=75, d=2, k=32, r=6.0, dtype=F16), [11]),
        ("d3-k64-ign", dict(n=448, m=75, d=3, k=64, r=6.0, ign=True), [11]),
        ("d3-k8", dict(n=448, m=75, d=3, k=8, r=6.0), [11]),
        ("d3-same-ign", dict(n=448, m=448, d=3, k=64, r=6.0, ign=True, same=True), [28, 40]),
        ("d3-n64", dict(n=64, m=7, d=3, k=32, r=6.0), [7]),
        ("d3-n2048", dict(n=2048, m=75, d=3, k=32, r=6.0), [11]),
        ("d3-m1", dict(n=448, m=1, d=3, k=32, r=6.0), [1]),
        ("d3-m2", dict(n=448, m=2, d=3, k=32, r=6.0), [2, 1]),
        ("d3-m15", dict(n=448, m=15, d=3, k=32, r=6.0), [15, 5]),
        ("m20-d3", dict(n=448, m=20, d=3, k=32, r=6.0), [5, 10, 20]),
        ("m28-d2", dict(n=448, m=28, d=2, k=32, r=6.0), [14, 28]),
        ("m100-d3", dict(n=448, m=100, d=3, k=32, r=6.0), [11, 20]),
        ("d3-tailhit", dict(n=448, m=75, d=3, k=32, r=6.0, tailhit=True), [11]),
        ("c1-bn40", dict(n=448, m=75, d=3, k=32, r=6.0), [40]),
    ]
    nrun = 0
    for name, kw, bns in CASES:
        c = H.case_of(name, kw["n"], kw["m"], kw["d"], kw["k"],
                      **{kk: vv for kk, vv in kw.items() if kk not in ("n", "m", "d", "k")})
        g = H.golden(c)
        m = kw["m"]
        for bn in bns:
            toks, err, stat = h.run(c, bn)
            bad, first = H.cmp_tokens(toks, g)
            su = stat["sum"] or {}
            sumnq = su.get("nq", -1)
            nrun += 1
            line = "  %-16s bn=%-3d cmp=%-2d first=%-5d nq=%s ok=%s" % (
                name, bn, bad, first, sumnq, su.get("ok"))
            if bad != 0:
                line += "   ERR:" + (err.strip().splitlines()[-1][:120] if err.strip() else "?")
                fail("B1 %s bn=%d cmp=%d" % (name, bn, bad))
            if sumnq != m:
                fail("B2 %s bn=%d sum_nq=%s != m=%d" % (name, bn, sumnq, m))
            oks = [b[1] for b in stat["bids"]]
            n_ok0 = sum(1 for o in oks if o == 0)
            if n_ok0:
                line += "  WARN ok=0:%d" % n_ok0
                fail("B3 %s bn=%d 有 %d 个核回退(ok=0)" % (name, bn, n_ok0))
            toksp, errp, statp = hp.run(c, bn)
            badp, _ = H.cmp_tokens(toksp, g)
            if badp != 0:
                fail("B4 父包 v2102 %s bn=%d cmp=%d（父包自身不过 ⇒ 本用例不可比）" % (name, bn, badp))
            if toks != toksp:
                fail("B5 %s bn=%d 与父包输出不一致" % (name, bn))
            nqmax = max([b[2] for b in stat["bids"]] or [0])
            print(line + "  nq_max=%d cores=%d" % (nqmax, len(stat["bids"])))
    print("  B/C 共跑 %d 次（每次含父包 A/B 一次）" % nrun)


def main():
    part_a()
    part_bc()
    print("")
    if FAIL:
        print("RESULT: FAIL (%d)" % len(FAIL))
        for f in FAIL[:20]:
            print("   - " + f)
        return 1
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())

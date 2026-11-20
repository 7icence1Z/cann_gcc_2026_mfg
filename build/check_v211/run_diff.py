# -*- coding: utf-8 -*-
"""v211-b0probe vs v115-suffixlocal：在**同一批 519 条本地用例**上逐元素对拍。

流程（全部复用仓里现成工具，不新造框架）：
  1. mk_cases.py 用 hostsim 的 DRIVER 把 519 条用例导出成 IO 文件（rng 序完全一致）；
  2. cell_diff.build_once() 借 hostsim 的 --io-case 编译出 build/radius_io.exe；
  3. 逐条跑 exe（自己抓 rc/stderr，比 cell_diff.run_case 多一层"崩没崩"的证据）；
  4. ref_api.load_out() 读两份输出，逐元素比对并做槽位归因。

判据：
  P1a  by == 1 的用例：diff 元素必须为 0；
  P1b  by > 1 的用例：diff 只能落在 v115 的"命中槽"且该槽的查询批号 b != 0；
  P1c  补位槽（v115 输出 (-1,-1)）：v211 必须一模一样，一个都不许变。
"""
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
CASES = os.path.join(ROOT, "build", "check_v211", "cases")
OUTD = os.path.join(ROOT, "build", "check_v211", "out")
IO_EXE = os.path.join(ROOT, "build", "radius_io.exe")

import cell_diff  # noqa: E402
import ref_api  # noqa: E402
import numpy as np  # noqa: E402

KERNELS = [
    ("v115", "ops/radius/v115-suffixlocal/op_kernel/radius.cpp"),
    ("v211", "ops/radius/v211-b0probe/op_kernel/radius.cpp"),
]


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


def read_index():
    rows = []
    with open(os.path.join(CASES, "index.tsv"), encoding="utf-8") as f:
        for ln in f:
            t = ln.rstrip("\n").split("\t")
            if len(t) < 11:
                continue
            rows.append(dict(idx=int(t[0]), tag=t[1], n=int(t[2]), m=int(t[3]),
                             d=int(t[4]), k=int(t[5]), ign=int(t[6]), fp16=int(t[7]),
                             r=float.fromhex(t[8]), bx=int(t[9]), by=int(t[10])))
    return rows


def batch_of(py, i):
    """查询 i 的批号：kernel 里 while (b+1 < by && py[b+1] <= i) ++b 的同一口径。"""
    b = 0
    for q in range(1, len(py)):
        if py[q] <= i:
            b = q
    return b


def run_kernel(tag, rel, cases):
    kp = os.path.join(ROOT, rel)
    print("\n=== %s  kernel_md5=%s" % (tag, md5(kp)))
    first = os.path.join(CASES, "case%03d.txt" % cases[0]["idx"])
    if not cell_diff.build_once(kp, first):
        raise SystemExit("build_once 失败: " + tag)
    exe_md5 = md5(IO_EXE)
    print("    io_exe_md5=%s" % exe_md5)
    odir = os.path.join(OUTD, tag)
    os.makedirs(odir, exist_ok=True)
    outs, rcs, errs, skipped = [], [], [], []
    for c in cases:
        cp = os.path.join(CASES, "case%03d.txt" % c["idx"])
        op = os.path.join(odir, "out%03d.txt" % c["idx"])
        if c["m"] * c["k"] == 0:
            # hostsim 的 main() 对 K<=0 / M<=0 直接 continue，从不调 kernel；
            # IO 模式没有这层保护（K=0 时 slot=i*k=0 且 o1=o0 会写穿 canary）
            # ⇒ 这类退化用例按"kernel 未被调用、输出为空"处理，不进逐元素比对。
            rcs.append(0)
            errs.append("")
            outs.append(np.zeros((2, 0), dtype=np.int64))
            skipped.append(c["idx"])
            continue
        p = subprocess.run([IO_EXE, cp, op, "1"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        rcs.append(p.returncode)
        errs.append((p.stderr or "").strip())
        outs.append((ref_api.load_out(op) if p.returncode == 0 else None))
    print("    run: %d 条（跳过 E=0 的 %d 条: %s）, 非零 rc = %d, 有 stderr = %d"
          % (len(cases), len(skipped), skipped, sum(1 for r in rcs if r != 0),
             sum(1 for e in errs if e)))
    return outs, rcs, errs, exe_md5, skipped


def bn_invariance(cases, ref_outs):
    """P2b：探针用的批号 b 必须是"查询 i 在 ptr_y 里的真实批号"，
    不能是每个核/每块的循环计数器。判据：把同一个 kernel 按 bn ∈ {3,7,40}
    切块跑到同一批用例上，输出必须与 bn=1 逐元素相同。"""
    kp = os.path.join(ROOT, KERNELS[1][1])
    first = os.path.join(CASES, "case%03d.txt" % cases[0]["idx"])
    if not cell_diff.build_once(kp, first):
        raise SystemExit("bn 不变性: build_once 失败")
    print("\n--- P2b 切块不变性（只跑 v211，io_exe_md5=%s）---" % md5(IO_EXE))
    odir = os.path.join(OUTD, "v211_bn")
    os.makedirs(odir, exist_ok=True)
    bad = 0
    for bn in (3, 7, 40):
        nb = 0
        for pos, c in enumerate(cases):
            if c["m"] * c["k"] == 0:
                continue
            cp = os.path.join(CASES, "case%03d.txt" % c["idx"])
            op = os.path.join(odir, "b%d_%03d.txt" % (bn, c["idx"]))
            p = subprocess.run([IO_EXE, cp, op, str(bn)], capture_output=True,
                               text=True, encoding="utf-8", errors="replace")
            if p.returncode != 0:
                nb += 1
                continue
            out = ref_api.load_out(op)
            want = ref_outs[pos]
            if out.shape != want.shape or bool((out != want).any()):
                nb += 1
        print("    bn=%2d: rc 非零或与 bn=1 不同的用例 = %d" % (bn, nb))
        bad += nb
    return bad == 0


def main():
    cases = read_index()
    print("用例数 = %d（来源: build/check_v211/cases/index.tsv）" % len(cases))
    assert len(cases) == 519, len(cases)

    got = {}
    meta = {}
    empty = []
    for tag, rel in KERNELS:
        got[tag], rcs, errs, exe_md5, skipped = run_kernel(tag, rel, cases)
        meta[tag] = (rcs, errs, exe_md5)
        empty.append(skipped)
        if any(r != 0 for r in rcs):
            for c, r, e in zip(cases, rcs, errs):
                if r != 0:
                    print("  !! rc=%d case%03d %s stderr=%s"
                          % (r, c["idx"], c["tag"], e[:200]))
    if meta["v115"][2] == meta["v211"][2]:
        raise SystemExit("两个 kernel 编出同一个 exe（缓存串味）⇒ 读数作废")

    tot = dict(cases=0, by1=0, by1_diff=0, bygt1=0, bygt1_diff_elems=0,
               bygt1_diff_slots=0, gated_slots=0, hit_slots=0, hit_slots_b0=0,
               pad_slots=0, pad_changed=0, hit_b0_changed=0, bad_slot=0,
               m_hit=0, m_gated=0, m_pad=0)
    byhist = {}
    per_case = []
    elem_bad = 0

    for pos, c in enumerate(cases):
        idx, by, k = c["idx"], c["by"], c["k"]
        assert idx == pos
        byhist[by] = byhist.get(by, 0) + 1
        a, b = got["v115"][pos], got["v211"][pos]
        if a.shape != b.shape:
            raise SystemExit("shape 不一致 case%03d: %s vs %s" % (idx, a.shape, b.shape))
        tot["cases"] += 1
        E = a.shape[1]

        with open(os.path.join(CASES, "case%03d.txt" % idx), encoding="utf-8") as f:
            t = f.read().split()
        M, K = int(t[1]), int(t[3])
        bx, byv = int(t[7]), int(t[8])
        assert K == k and byv == by and E == M * K
        off = 9
        px = [int(v) for v in t[off:off + bx + 1]]
        off += bx + 1
        py = [int(v) for v in t[off:off + byv + 1]]

        if E == 0:
            per_case.append((idx, c["tag"], bx, by, k, 0, 0, 0, 0, 0, 0))
            continue

        # 槽 -> 查询号 -> 批号（与 kernel 的 while(py[b+1] <= i) ++b 同口径）
        bq = np.array([batch_of(py, i) for i in range(M)], dtype=np.int64)
        b_of = np.repeat(bq, k)
        is_hit = (a[1] != -1)                            # v115 的 row1 非 -1 ⇒ 命中槽
        is_pad = (a[0] == -1) & (a[1] == -1)             # 补位槽
        n_diff = int((a != b).sum())                     # 元素级差
        slot_diff = ((a != b).any(axis=0))
        n_slot_diff = int(slot_diff.sum())

        hit_slots = int(is_hit.sum())
        gated = is_hit & (b_of != 0)
        pad_slots = int(is_pad.sum())
        tot["hit_slots"] += hit_slots
        tot["gated_slots"] += int(gated.sum())
        tot["hit_slots_b0"] += int((is_hit & (b_of == 0)).sum())
        tot["pad_slots"] += pad_slots

        # P1c: 补位槽必须一个都不变
        if pad_slots:
            pad_changed = int((a[:, is_pad] != b[:, is_pad]).sum())
            tot["pad_changed"] += pad_changed
        # b == 0 的命中槽必须不变
        nz0 = is_hit & (b_of == 0)
        if nz0.any():
            tot["hit_b0_changed"] += int((a[:, nz0] != b[:, nz0]).sum())
        # 落在非法位置（非 gated 槽）的差异元素 = 违约
        bad = 0
        for s in np.where(slot_diff)[0]:
            if not gated[s]:
                bad += int((a[:, s] != b[:, s]).sum())
        tot["bad_slot"] += bad
        elem_bad += bad

        # 语义断言：gated 槽在 v211 里必须是 (-2,-2)
        if gated.any():
            gg = b[:, gated]
            if not (gg == -2).all():
                raise SystemExit("case%03d: gated 槽不是 (-2,-2)" % idx)

        if by == 1:
            tot["by1"] += 1
            tot["by1_diff"] += n_diff
            if n_diff != 0:
                print("  !! P1a 违约 case%03d by=1 但有 %d 个元素差" % (idx, n_diff))
        else:
            tot["bygt1"] += 1
            tot["bygt1_diff_elems"] += n_diff
            tot["bygt1_diff_slots"] += n_slot_diff
            tot["m_hit"] += hit_slots
            tot["m_gated"] += int(gated.sum())
            tot["m_pad"] += pad_slots
            if bad:
                print("  !! P1b 违约 case%03d 有 %d 个差异元素不在 (命中 & b!=0) 槽上"
                      % (idx, bad))
        per_case.append((idx, c["tag"], bx, by, k, E, n_diff, n_slot_diff,
                         hit_slots, int(gated.sum()), pad_slots))

    print("\n--- 按 by 分组 ---")
    print("用例总数           = %d" % tot["cases"])
    print("by == 1 用例数     = %d   其 diff 元素总数 = %d  (必须 0)"
          % (tot["by1"], tot["by1_diff"]))
    print("by >  1 用例数     = %d   其 diff 元素总数 = %d, 涉及槽数 = %d"
          % (tot["bygt1"], tot["bygt1_diff_elems"], tot["bygt1_diff_slots"]))
    print("补位槽总数         = %d   其中变化 = %d  (必须 0)"
          % (tot["pad_slots"], tot["pad_changed"]))
    print("b == 0 的命中槽    = %d   其中变化 = %d  (必须 0)"
          % (tot["hit_slots_b0"], tot["hit_b0_changed"]))
    print("落在非法槽的差异元素 = %d  (必须 0)" % tot["bad_slot"])
    print("\nby 直方图 =", dict(sorted(byhist.items())))
    if tot["hit_slots"]:
        print("命中槽总数（全 519 条）= %d；其中 b!=0 = %d（%.2f%%）"
              % (tot["hit_slots"], tot["gated_slots"],
                 100.0 * tot["gated_slots"] / tot["hit_slots"]))
    if tot["m_hit"]:
        print("仅 by>1 的 17 条：命中槽 = %d，其中 b!=0 = %d（%.2f%%），补位槽 = %d"
              % (tot["m_hit"], tot["m_gated"],
                 100.0 * tot["m_gated"] / tot["m_hit"], tot["m_pad"]))
    print("注：by 直方图 502 个 by==1 = 518 条 DRIVER 用例里的 501 + 题面样例 1 条"
          "（与 AGENTS.md 记的 {1:501,...} 对得上，那个数不含样例）")
    if tot["bygt1_diff_elems"]:
        print("by>1 的 gated 槽 = %d，diff 元素 = %d ⇒ 平均 %.2f 元素/槽"
              % (tot["gated_slots"], tot["bygt1_diff_elems"],
                 tot["bygt1_diff_elems"] / max(tot["gated_slots"], 1)))

    print("\n--- by>1 的每一条 ---")
    print("case  tag     bx by  k    E  diff_elems diff_slots hit_slots gated pad")
    for row in per_case:
        idx, tag, bx, by, k, E, nd, nsl, hs, gs, pds = row
        if by > 1:
            print("%04d  %-6s %2d %2d %2d %5d  %10d %10d %9d %5d %4d"
                  % (idx, tag, bx, by, k, E, nd, nsl, hs, gs, pds))

    ok = (tot["by1_diff"] == 0 and tot["pad_changed"] == 0
          and tot["hit_b0_changed"] == 0 and tot["bad_slot"] == 0
          and elem_bad == 0)
    print("\nP1 判定: %s" % ("PASS（by==1 逐位同、补位槽不动、差异全在命中&b!=0 槽）"
                             if ok else "FAIL"))

    bn_ok = bn_invariance(cases, got["v211"])
    print("P2b 判定: %s" % ("PASS（v211 输出与 bn∈{1,3,7,40} 的切块方式无关）"
                            if bn_ok else "FAIL"))
    return 0 if (ok and bn_ok) else 1


if __name__ == "__main__":
    sys.exit(main())

# -*- coding: utf-8 -*-
"""kernel 级三方逐元素对拍：v169-fullscan / v173-closedattrg / v202-faithful
在本地 B == 1 (bx==1 且 by==1) 语料上。

为什么需要它：radius_ref.golden() 的比对是"语义格 vs 语义格"（参考实现层面）；
本脚本把**真 kernel** 编成 IO exe 跑同一批用例，比对**内核输出**是否逐元素相同。

防串味（AGENTS §8.3）：每次 build_once 后立刻把 build/radius_io.exe 拷成
_exe/<tag>.exe 并记 md5，三个 exe 的 md5 必须两两不同，否则判定读数作废。
"""
import hashlib
import os
import shutil
import subprocess
import sys

ROOT = r"D:\cann_gcc_2026_mfg"
sys.path.insert(0, os.path.join(ROOT, "tools"))
import numpy as np  # noqa: E402
import cell_diff  # noqa: E402
import ref_api  # noqa: E402

CASES = os.path.join(ROOT, "build", "check_v211", "cases")
OUTD = os.path.join(ROOT, "build", "v173bug")
EXED = os.path.join(OUTD, "_exe")
IO_EXE = os.path.join(ROOT, "build", "radius_io.exe")

KERNELS = [
    ("v169", "ops/radius/v169-fullscan/op_kernel/radius.cpp"),
    ("v173", "ops/radius/v173-closedattrg/op_kernel/radius.cpp"),
    ("v202", "ops/radius/v202-faithful/op_kernel/radius.cpp"),
]


class Tee(object):
    def __init__(self, path):
        self.f = open(path, "w", encoding="utf-8", newline="\n")

    def write(self, s):
        self.f.write(s)
        try:
            sys.__stdout__.write(s)
        except UnicodeEncodeError:
            sys.__stdout__.write(s.encode("ascii", "replace").decode("ascii"))

    def flush(self):
        self.f.flush()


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
    rows.sort(key=lambda r: r["idx"])
    return rows


def main():
    os.makedirs(EXED, exist_ok=True)
    sys.stdout = Tee(os.path.join(OUTD, "kernel_cmp.log"))

    allrows = read_index()
    rows = [r for r in allrows if r["bx"] == 1 and r["by"] == 1]
    live = [r for r in rows if r["m"] * r["k"] != 0]
    dead = [r["idx"] for r in rows if r["m"] * r["k"] == 0]
    print("语料 = build/check_v211/cases/index.tsv  （%d 条）" % len(allrows))
    print("B == 1 用例 = %d 条；其中 M*K != 0（真跑 kernel）= %d 条，M*K == 0（kernel 不调用）= %d 条"
          % (len(rows), len(live), len(dead)))
    print("M*K == 0 的用例 id = %s" % dead)
    print()

    got = {}
    exemd5 = {}
    for tag, rel in KERNELS:
        kp = os.path.join(ROOT, rel)
        print("=== %s  kernel_md5=%s" % (tag, md5(kp)))
        first = os.path.join(CASES, "case%03d.txt" % live[0]["idx"])
        if not cell_diff.build_once(kp, first):
            raise SystemExit("build_once 失败: " + tag)
        dst = os.path.join(EXED, "%s.exe" % tag)
        shutil.copyfile(IO_EXE, dst)
        exemd5[tag] = md5(dst)
        print("    exe_md5 = %s" % exemd5[tag])
        outs = {}
        rcbad = []
        for c in live:
            cp = os.path.join(CASES, "case%03d.txt" % c["idx"])
            op = os.path.join(EXED, "%s_out%03d.txt" % (tag, c["idx"]))
            p = subprocess.run([dst, cp, op, "1"], capture_output=True, text=True,
                               encoding="utf-8", errors="replace")
            if p.returncode != 0:
                rcbad.append((c["idx"], p.returncode, (p.stderr or "")[-200:]))
                continue
            outs[c["idx"]] = ref_api.load_out(op)
        print("    跑完 %d 条；rc 非零 = %d %s"
              % (len(live), len(rcbad), rcbad[:5]))
        got[tag] = outs
    print()

    if len(set(exemd5.values())) != len(KERNELS):
        raise SystemExit("三个 kernel 编出重复的 exe（缓存串味）⇒ 读数作废: %s" % exemd5)
    print("防串味: 三个 exe md5 两两不同 = OK")
    print()

    pairs = [("v169", "v173"), ("v169", "v202"), ("v173", "v202")]
    verdict = {}
    for a, b in pairs:
        ndiff_cases = []
        tot = 0
        for c in live:
            idx = c["idx"]
            if idx not in got[a] or idx not in got[b]:
                continue
            A, B = got[a][idx], got[b][idx]
            if A.shape != B.shape:
                raise SystemExit("case%03d shape 不一致 %s vs %s" % (idx, A.shape, B.shape))
            tot += 1
            n = int((A != B).sum())
            if n:
                ndiff_cases.append((idx, n, int(A.shape[1])))
        verdict[(a, b)] = (tot, ndiff_cases)
        print("%s  vs  %s : 比对 %d 条，逐元素不同 %d 条"
              % (a, b, tot, len(ndiff_cases)))
        for idx, n, e in ndiff_cases[:10]:
            print("     !! case%03d 差 %d 个元素（E=%d）" % (idx, n, e))
    print()
    ok = all(len(v[1]) == 0 for v in verdict.values())
    print("判读: %s" % ("三个 kernel 在全部 %d 条 B==1 用例上逐元素完全相同"
                        % verdict[("v169", "v173")][0] if ok else "存在差异，见上"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

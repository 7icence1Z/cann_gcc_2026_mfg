# -*- coding: utf-8 -*-
"""逐槽诊断：把某一臂的 OUTBIN 与冻结 oracle 的 ref.bin 按查询逐槽对照。

用法： python -X utf8 -B build\\v572_verify\\diag.py F1 p572f [nq]
"""
import sys, os, json
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)


def load_meta(fx):
    p = os.path.join(HERE, "fx", fx, "meta.txt")
    f = open(p).read().split()
    d = dict(m=int(f[0]), K=int(f[1]), n=int(f[2]), D=int(f[3]), bx=int(f[4]),
             by=int(f[5]), r=float(f[6]), dt=f[7], ign=int(f[8]) if len(f) > 8 else 0)
    return d


def main():
    fx = sys.argv[1]
    arm = sys.argv[2]
    nq = int(sys.argv[3]) if len(sys.argv) > 3 else 6
    md = load_meta(fx)
    m, K = md["m"], md["K"]
    ref = np.fromfile(os.path.join(HERE, "fx", fx, "ref.bin"), dtype="<i8")
    got = np.fromfile(os.path.join(HERE, "out", "%s_%s.bin" % (arm, fx)), dtype="<i8")
    print("fx=%s arm=%s meta=%s  ref=%d got=%d" % (fx, arm, json.dumps(md), ref.size, got.size))
    R0 = ref[:m * K].reshape(m, K)
    R1 = ref[m * K:2 * m * K].reshape(m, K)
    G0 = got[:m * K].reshape(m, K)
    G1 = got[m * K:2 * m * K].reshape(m, K)
    bad_q = [q for q in range(m) if not (np.array_equal(R0[q], G0[q]) and np.array_equal(R1[q], G1[q]))]
    print("mismatch queries = %d/%d  -> %s" % (len(bad_q), m, bad_q[:20]))
    for q in bad_q[:nq]:
        print("--- q=%d ---" % q)
        print("  ref0 %s" % list(R0[q]))
        print("  got0 %s" % list(G0[q]))
        print("  ref1 %s" % list(R1[q]))
        print("  got1 %s" % list(G1[q]))
        s_r = set(R0[q][R0[q] >= 0].tolist())
        s_g = set(G0[q][G0[q] >= 0].tolist())
        print("  only_ref=%s only_got=%s" % (sorted(s_r - s_g), sorted(s_g - s_r)))
    # 统计：ref 有几槽、got 有几槽
    cr = (R0 >= 0).sum(axis=1)
    cg = (G0 >= 0).sum(axis=1)
    print("hits/query  ref: min=%d max=%d sum=%d | got: min=%d max=%d sum=%d"
          % (cr.min(), cr.max(), cr.sum(), cg.min(), cg.max(), cg.sum()))
    # row1 与 row0 是否自洽（row1 应是该点的坐标维? 打印看一眼）
    print("sample q0 ref0=%s ref1=%s" % (list(R0[0][:4]), list(R1[0][:4])))


if __name__ == "__main__":
    main()

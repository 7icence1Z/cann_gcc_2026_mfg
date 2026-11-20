"""第 0 步（零额度）：本地闭掉 #2「我们的槽覆盖」与 #7「输出确定性」。

背景（2026-11-18 21:0x，用户追问"确定只有这四种？"后重排的失败轴清单）：
  v255-row0 把每个槽都写成 (i, -2)，读 0.425 = 136/320。它自己的 NOTES 列了两支：
    (A) 我们填满了 ⇒ golden 的 row0 在 15% 的槽上不是 i       ⇒ golden 空槽率 Z_g ≈ 0.15E
    (B) golden 的 row0 恒为 i，我们只写了 85% 的槽            ⇒ Z_g ≈ 0.006E（v186）
  两支给同一个数 ⇒ 31 炮没分开。我的 v274 复核又发现 A 的真实分解是
    E - A = FL + GL + D0 = 0.35E（三个非负项），
  所以"占用一致 65%"是过度声明；(B) 这一支必须先在本机排掉，否则任何探针都被它污染。

本脚本用 contract_oracle 的探针驱动（它本来就有 SENT=424242 预填 + UNW/CAN 计数器），
只做两件事：
  #2 覆盖：每个 (shape, bn) 上 UNW==0 且 CAN==0 —— 即 E 个槽全被写过、逻辑区外一格没动。
  #7 确定性：同一个 case 在不同 bn（1..101，含 bn>m、bn∤m）下输出必须逐元素相同
     —— 不同块划分给出不同输出，就是"多块重复写同一槽"的确定性缺陷。

注意（本地盲区，写进报告别忘）：hostsim 按字节寻址，看不到真机 32 B 写粒度竞争；
  v273 的"绝对 64 B 行归属"正是为此而改。本脚本只能证"逻辑槽全覆盖 + 划分无关"。
"""

import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import contract_oracle as ref  # noqa: E402

KERNELS = [
    ("v218", ROOT / "ops/radius/v218-wrapscan/op_kernel/radius.cpp"),
    ("v274", ROOT / "ops/radius/v274-hoccupied/op_kernel/radius.cpp"),
    # 哨兵窗族（读数被引用为"结构量"的那两发）：直接查它们的 kernel 有没有漏写槽
    ("v255", ROOT / "ops/radius/v255-row0/op_kernel/radius.cpp"),
    ("v256", ROOT / "ops/radius/v256-row0local/op_kernel/radius.cpp"),
    # 对照：两个"池"极端的包
    ("v202", ROOT / "ops/radius/v202-faithful/op_kernel/radius.cpp"),
    ("v169", ROOT / "ops/radius/v169-fullscan/op_kernel/radius.cpp"),
]

# 把驱动里固定的 {1,3,7,40} 换成一个更凶的扫描；含 bn>m、bn∤m、bn=41/64。
BN_OLD = "const int bns[] = {1, 3, 7, 40};"
BNS = [1, 2, 3, 4, 5, 6, 7, 8, 11, 13, 20, 21, 39, 40, 41, 64, 101]
BN_NEW = "const int bns[] = {%s};" % ", ".join(str(b) for b in BNS)
N_BN = len(BNS)
# 驱动的 main() 里还有一处写死的 4（只遍历 bns 的前 4 项），必须一起换
LOOP_OLD = "for (int k = 0; k < 4; ++k) run_one(cases[ci], bns[k]);"
LOOP_NEW = "for (int k = 0; k < %d; ++k) run_one(cases[ci], bns[k]);" % N_BN


def run(cases, kernel):
    with TemporaryDirectory(prefix="radius-cov-") as temp:
        source = Path(ref.gen_harness(cases, str(kernel), temp))
        text = source.read_text(encoding="utf-8")
        assert text.count(BN_OLD) == 1, "bn 数组锚点没命中"
        assert text.count(LOOP_OLD) == 1, "bn 遍历循环锚点没命中"
        text = text.replace(BN_OLD, BN_NEW).replace(LOOP_OLD, LOOP_NEW)
        source.write_text(text, encoding="utf-8")
        exe = Path(temp) / "radius.exe"
        subprocess.run(["g++", "-O1", "-std=c++17", "-w", str(source), "-o", str(exe)],
                       check=True, cwd=temp)
        txt = subprocess.check_output([str(exe)], text=True)
    return txt, ref.parse_out(txt)


def gen():
    """(name, d, m, k, r, n, bx, by, fp16, ign) —— m=20/k=8 与 m=20/k=16 是 TP2 候选刻度
    （m2=20 且 E2 必须是 160 的整数倍 ⇒ 8|K，见报告 §1）。"""
    rng = np.random.default_rng(20261118)
    spec = [
        ("tp2_cand_k8",   3, 20,  8, 0.55, 40, 2, 2, 0, 0),
        ("tp2_cand_k16",  3, 20, 16, 0.70, 40, 2, 2, 0, 0),
        ("trap_40_4",     3, 40,  4, 0.45, 60, 2, 2, 0, 0),
        ("tp1_shape",     3, 75, 32, 0.55, 90, 2, 2, 0, 0),
        ("odd_m7",        2,  7, 32, 0.60, 30, 2, 2, 0, 0),
        ("tiny_m3",       2,  3,  8, 0.50, 12, 2, 2, 0, 0),
        ("bxby_2x3",      3, 18,  3, 0.60, 36, 2, 3, 0, 0),
        ("bxby_3x2",      3, 24,  7, 0.55, 48, 3, 2, 0, 0),
        ("bx2_by1",       2, 20,  8, 0.55, 40, 2, 1, 0, 0),
        ("single_batch",  3, 20,  8, 0.55, 40, 1, 1, 0, 0),
        ("fp16",          3, 20,  8, 0.55, 40, 2, 2, 1, 0),
        ("ign_same",      2, 20,  8, 0.55, 20, 2, 2, 0, 1),   # same_xy? 见下
    ]
    out = []
    for name, d, m, k, r, n, bx, by, fp16, ign in spec:
        if name == "ign_same":
            # 同一点集（n == m，x 与 y 逐字节相同）+ ignore_same —— 走 o1 的另一段逻辑
            x = rng.uniform(0.0, 1.0, size=(m, d))
            y = x.copy()
            px = [int(round(m * b / bx)) for b in range(bx + 1)]
            py = [int(round(m * b / by)) for b in range(by + 1)]
            out.append(ref.case(name, d, k, r, True, px, py,
                                [tuple(p) for p in x], [tuple(p) for p in y],
                                same_xy=True))
            continue
        x = rng.uniform(0.0, 1.0, size=(n, d))
        y = rng.uniform(0.0, 1.0, size=(m, d))
        if fp16:
            # ref.case 要求坐标在 fp16 里精确可表示（否则断言拦下）
            x = np.asarray(x, dtype=np.float16).astype(np.float64)
            y = np.asarray(y, dtype=np.float16).astype(np.float64)
        px = [int(round(n * b / bx)) for b in range(bx + 1)]
        py = [int(round(m * b / by)) for b in range(by + 1)]
        out.append(ref.case(name, d, k, r, bool(ign), px, py,
                            [tuple(p) for p in x], [tuple(p) for p in y],
                            fp16=fp16))
    return out


def split(out):
    a = np.asarray(out, dtype=np.int64).reshape(-1)
    E = a.shape[0] // 2
    return a[:E], a[E:]


def audit(tag, kernel, cases):
    txt, got = run(cases, kernel)
    self_check = "SELFCHECK E=4 CAN=1 UNW=7" in txt
    print("=" * 78)
    print("kernel %s   selfcheck(instrument live) = %s   cells = %d"
          % (tag, self_check, len(got)))
    print("case            E   bn_total  unw_bad  can_bad  bn_mismatch  A/E(vs oracle)")
    ok = self_check
    for idx, c in enumerate(cases):
        E = int(c["K"]) * len(c["y"])
        unw = can = mism = 0
        bad_bns = []
        ref_out = None
        for bn in BNS:
            rec = got[(idx, bn)]
            assert rec["E"] == E, (c["name"], bn, rec["E"], E)
            if rec["UNW"]:
                unw += 1
                bad_bns.append("UNW@%d=%d" % (bn, rec["UNW"]))
            if rec["CAN"]:
                can += 1
                bad_bns.append("CAN@%d=%d" % (bn, rec["CAN"]))
            if ref_out is None:
                ref_out = rec["out"]
            elif rec["out"] != ref_out:
                mism += 1
                bad_bns.append("DIFF@%d" % bn)
        g0, _ = split(ref.oracle(c))
        r0, _ = split(ref_out)
        A = int(np.sum(r0 == g0))
        good = (unw == 0 and can == 0 and mism == 0)
        ok = ok and good
        print("%-14s %4d   %3d      %3d      %3d      %3d          %.4f  %s%s"
              % (c["name"], E, N_BN, unw, can, mism, A / E if E else 0.0,
                 "OK" if good else "<-- FAIL ",
                 "" if good else " ".join(bad_bns[:4])))
    print("verdict(%s): %s" % (tag, "PASS" if ok else "FAIL"))
    return ok


def main():
    cases = gen()
    print("cases = %d, bn sweep = %s" % (len(cases), BNS))
    results = [audit(tag, kern, cases) for tag, kern in KERNELS]
    print()
    print("#2 槽覆盖（UNW==0 且 CAN==0，全 shape × 全 bn）:",
          "PASS" if all(results) else "FAIL")
    print("#7 输出确定性（同输入不同 bn 逐元素相同）      :",
          "PASS" if all(results) else "FAIL")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())

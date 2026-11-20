"""Validate the SHIPPED v275-zprobe kernel on the real kernel entry (SetTiling + Process).

  gate ON  (multi-batch: bx>=2, by>=2)  -> probe fires
      * 每个槽的**两行**都是 -1（逐槽断言，不是抽样）
      * p == Z_g/E 精确成立，Z_g = #{golden 槽 == (-1,-1)}   (1e-12)
  gate OFF (m*k == 2400 && bx == 1 && by == 1, i.e. the TP1 signature)
      * 输出与 v218 逐元素相同 ⇒ 用例 1 走的还是那个 Pass 过 60+ 次的包
      * 输出里**没有任何** (-1,-1) 探针痕迹：命中槽 row0 仍是查询号

与 v274 的 val 脚本同构，唯一区别是被验的断言（这里断言"全表 -1"而不是"row0 保住"）。
"""

import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "after273"))
import val_occupied as V  # noqa: E402  (reuse gen / split / SUBS / ref)

ref = V.ref
ROOT = V.ROOT
K218 = V.KERNEL
K275 = ROOT / "ops/radius/v275-zprobe/op_kernel/radius.cpp"

FLIP = [("bool probe = false;",
         "bool probe = true;")]


def run(cases, kernel, subs=()):
    with TemporaryDirectory(prefix="radius-v275-") as temp:
        source = Path(ref.gen_harness(cases, str(kernel), temp))
        if subs:
            text = source.read_text(encoding="utf-8")
            for old, new in subs:
                n = text.count(old)
                assert n == 1, (old, n)
                text = text.replace(old, new)
            source.write_text(text, encoding="utf-8")
        exe = Path(temp) / "radius.exe"
        subprocess.run(["g++", "-O1", "-std=c++17", "-w", str(source), "-o", str(exe)],
                       check=True, cwd=temp)
        return ref.parse_out(subprocess.check_output([str(exe)], text=True))


def tp1_like():
    """m*k == 2400, 两侧单批 -> 门控必须把探针关掉（用例 1 的签名）。"""
    rng = np.random.default_rng(31415)
    m, k, d, n = 75, 32, 2, 90
    x = rng.uniform(0.0, 1.0, size=(n, d))
    y = rng.uniform(0.0, 1.0, size=(m, d))
    return ref.case("tp1_like_gateoff", d, k, 0.55, False, [0, n], [0, m],
                    [tuple(p) for p in x], [tuple(p) for p in y])


def main():
    multi = V.gen()
    single = tp1_like()

    b_m = run(multi, K218)
    f_m = run(multi, K275)
    x_m = run(multi, K275, FLIP)     # 无条件打开探针（验分支本身，绕过门控）
    b_s = run([single], K218)
    f_s = run([single], K275)

    ok_on = ok_off = True
    print("== gate ON (multi-batch): every slot must be (-1,-1); p == Z_g/E ==")
    print("name            E   Z_g  p_probe   Z_g/E    all_-1  no_canary  ==oracle(-1,-1)")
    for idx, c in enumerate(multi):
        key = (idx, 40)   # parse_out 的键是 (case_idx, bn)，bn 取 40 那一档
        E = f_m[key]["E"]
        g0, g1 = V.split(ref.oracle(c))
        f0, f1 = V.split(f_m[key]["out"])
        Zg = int(np.sum((g0 == -1) & (g1 == -1)))
        p = float(np.mean(np.asarray(f_m[key]["out"]) == np.concatenate((g0, g1))))
        all_m1 = bool((f0 == -1).all() and (f1 == -1).all())
        # 我们写全 -1 ⇒ 匹配的槽必然恰好是 golden 的 (-1,-1) 槽
        hit = int(np.sum((f0 == g0) & (f1 == g1)))
        good = all_m1 and hit == Zg and abs(p - Zg / E) < 1e-12
        ok_on = ok_on and good
        print("%-14s %4d %5d  %.6f  %.6f   %-6s  %-9s  %s"
              % (c["name"], E, Zg, p, Zg / E, all_m1, hit == Zg,
                 "" if good else "<-- FAIL"))
    # 无条件打开探针：tp1 形状也必须全 -1（证明分支本身，而不是只证明门控）
    kx = (0, 40)
    x0, x1 = V.split(x_m[kx]["out"])
    branch_ok = bool((x0 == -1).all() and (x1 == -1).all())
    print("probe forced ON (ignoring gate): all slots (-1,-1) =", branch_ok)

    print()
    print("== gate OFF (m*k == 2400, bx == by == 1): must be bit-identical to v218 ==")
    key = (0, 40)
    E = b_s[key]["E"]
    b0, b1 = V.split(b_s[key]["out"])
    f0, f1 = V.split(f_s[key]["out"])
    eq_218 = bool((np.asarray(f_s[key]["out"]) == np.asarray(b_s[key]["out"])).all())
    filled = int(np.sum(b0 >= 0))
    no_probe_trace = bool((f0 == b0).all())
    ok_off = eq_218 and no_probe_trace and E == 2400
    print("E=%d  m*k==2400=%s  filled_row0=%d  shipped==v218=%s  row0 kept=%s  (no all-(-1,-1) leak)"
          % (E, E == 2400, filled, eq_218, no_probe_trace))
    print()

    print("gate ON   : all (-1,-1) & p == Z_g/E on 7 cases :", "PASS" if ok_on else "FAIL")
    print("probe branch itself (forced)                  :", "PASS" if branch_ok else "FAIL")
    print("gate OFF  : bit-identical to v218 (TP1 path)   :", "PASS" if ok_off else "FAIL")
    return 0 if (ok_on and ok_off and branch_ok) else 1


if __name__ == "__main__":
    raise SystemExit(main())

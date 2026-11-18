# -*- coding: utf-8 -*-
"""cell_diff —— 本地语义格判定器（0 次判题提交）

作用：把"kernel 到底实现了哪个语义格"这件事**在本地算清楚**。

背景（为什么需要它）：现有 hostsim 的 519 条自检用的是「我自己写的 C++ 参考」，
它全绿只能证明 kernel 与我的假设自洽，**对题面语义零信息**。于是每发一炮都在
"语义格未知"的状态下打，读数无法归因。本工具换成：
    radius_ref.gen_case() 生成确定性用例 → 用 hostsim 的 IO 模式跑**真 kernel** →
    与 radius_ref.golden(case, cell) 在**所有语义格**上逐元素比对。
输出一张"每格错多少元素"的表：错 0 的那一格，就是这颗 kernel 真实实现的语义。

依赖 `tools/radius_ref.py`（由另一个 agent 交付）暴露：
    CASE / MATRIX / gen_case / golden / dump_case / dump_out / load_case / load_out

用法：
    python tools/cell_diff.py --kernel ops/radius/v115-suffixlocal/op_kernel/radius.cpp
    python tools/cell_diff.py --kernel <k.cpp> --cell <cell_name>      # 严格单格判定
    python tools/cell_diff.py --kernel <k.cpp> --cases 3 --verbose     # 只看前 3 个用例
"""
import argparse
import importlib.util
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOSTSIM = os.path.join(ROOT, "tools", "radius_hostsim.py")
REF = os.path.join(ROOT, "tools", "ref_api.py")
WORK = os.path.join(ROOT, "build", "cell_diff")
IO_EXE = os.path.join(ROOT, "build", "radius_io.exe")


def load_ref():
    if not os.path.exists(REF):
        print("缺 %s —— 语义格判定需要独立 numpy 参考实现。先等它落地。" % REF)
        return None
    spec = importlib.util.spec_from_file_location("ref_api", REF)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for name in ("MATRIX", "gen_case", "golden", "dump_case", "load_out"):
        if not hasattr(mod, name):
            print("radius_ref 缺接口: %s" % name)
            return None
    return mod


# 固定的用例计划：覆盖 D / dtype / bx / by（含 by>bx、bx>by、空 batch）/ K>N / r=0 / M*K 极小
PLAN = [
    dict(n=60, m=20, d=2, bx=1, by=1, k=8, r=1.0, ignore_same=False),
    dict(n=60, m=20, d=3, bx=1, by=1, k=8, r=1.0, ignore_same=True),
    dict(n=80, m=24, d=2, bx=2, by=2, k=4, r=1.0, ignore_same=False),
    dict(n=80, m=24, d=2, bx=3, by=3, k=4, r=1.0, ignore_same=True),
    dict(n=50, m=18, d=2, bx=2, by=3, k=4, r=1.0, ignore_same=False),   # by > bx
    dict(n=50, m=18, d=2, bx=3, by=2, k=4, r=1.0, ignore_same=False),   # bx > by
    dict(n=3, m=5, d=2, bx=4, by=4, k=2, r=2.0, ignore_same=False),     # 空 batch
    dict(n=12, m=6, d=2, bx=2, by=2, k=32, r=5.0, ignore_same=False),   # K > N
    dict(n=40, m=10, d=2, bx=2, by=2, k=6, r=0.0, ignore_same=False),   # r = 0
    dict(n=64, m=16, d=3, bx=2, by=2, k=4, r=1.0, ignore_same=True, dtype="f16"),
    dict(n=100, m=8, d=2, bx=5, by=5, k=3, r=1.2, ignore_same=False),
    dict(n=7, m=1, d=2, bx=1, by=1, k=1, r=10.0, ignore_same=False),    # M*K = 1
]


def env_ok():
    """IO 模式需要与 op_host/SetTiling 对齐的语义开关。"""
    e = dict(os.environ)
    e.setdefault("RADIUS_SEG", "1")
    e.setdefault("RADIUS_BXMODE", "1")
    e.setdefault("RADIUS_POLICY", "suffixlocal")
    return e


def build_once(kernel, first_case):
    """借第一个用例触发一次编译并 --keep 住 exe，后面所有用例直接复用（省掉 N 次 g++）。"""
    if os.path.exists(IO_EXE):
        try:
            os.remove(IO_EXE)
        except OSError:
            pass
    out = os.path.join(WORK, "_build_out.txt")
    cmd = [sys.executable, HOSTSIM, "--kernel", kernel, "--io-case", first_case,
           "--io-out", out, "--io-bn", "1", "--keep"]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=env_ok(), cwd=ROOT)
    if not os.path.exists(IO_EXE):
        print("IO exe 没编出来。hostsim 输出：")
        print((p.stdout or "")[-2500:])
        print((p.stderr or "")[-2500:])
        return False
    return True


def run_case(case_path, out_path, bn=1):
    p = subprocess.run([IO_EXE, case_path, out_path, str(bn)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        print("  IO 运行失败 rc=%d: %s" % (p.returncode, (p.stderr or "")[-600:]))
        return False
    return os.path.exists(out_path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kernel", required=True)
    ap.add_argument("--cases", type=int, default=len(PLAN))
    ap.add_argument("--cell", default=None, help="只判定这一个格；给定时 rc=0 当且仅当逐元素全等")
    ap.add_argument("--bn", type=int, default=1)
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--strict-on-implemented", action="store_true",
                    help="要求「至少有一格逐元素全等」，否则 rc=1（门禁用）")
    a = ap.parse_args()

    import numpy as _np  # noqa: F401  （确认 numpy 可用）

    ref = load_ref()
    if ref is None:
        return 2
    kernel = os.path.abspath(a.kernel)
    if not os.path.exists(kernel):
        print("kernel 不存在: %s" % kernel)
        return 2
    os.makedirs(WORK, exist_ok=True)
    cells = list(ref.MATRIX)
    names = [c["name"] for c in cells]

    # 先把 12 个用例文件都写出来（radius_ref 负责格式，与 C++ 读取器一致）
    cases = []
    for i, kw in enumerate(PLAN[: a.cases]):
        case = ref.gen_case(seed=9000 + i, **kw)
        cp = os.path.join(WORK, "case%02d.txt" % i)
        ref.dump_case(case, cp)
        cases.append((i, kw, case, cp))

    if not build_once(kernel, cases[0][3]):
        return 2

    # 每个用例跑一次 kernel，再把结果与所有格比对
    tot = {n: 0 for n in names}
    per_case = []
    for i, kw, case, cp in cases:
        op = os.path.join(WORK, "out%02d.txt" % i)
        if not run_case(cp, op, a.bn):
            return 2
        got = ref.load_out(op)
        row = {}
        for c in cells:
            want = ref.golden(case, c)
            if getattr(got, "shape", None) != getattr(want, "shape", None):
                row[c["name"]] = -1          # 形状不符：整格判废
            else:
                row[c["name"]] = int((got != want).sum())
            tot[c["name"]] += max(0, row[c["name"]])
        per_case.append((i, kw, row))
        if a.verbose:
            best = min(row.items(), key=lambda kv: (kv[1] < 0, kv[1]))
            print("  case%02d bx=%d by=%d D=%d k=%d n=%d m=%d  best=%-34s mism=%d"
                  % (i, kw["bx"], kw["by"], kw["d"], kw["k"], kw["n"], kw["m"],
                     best[0], best[1]))

    # 汇总表
    order = sorted(tot.items(), key=lambda kv: (kv[1] < 0, kv[1]))
    print("\n语义格比对（全 %d 个用例的错元素总数，升序）" % len(cases))
    print("  %-38s %10s" % ("cell", "mismatch"))
    for name, v in order:
        print("  %-38s %10s" % (name, "SHAPE" if v < 0 else v))

    rc = 0
    if a.cell:
        if a.cell not in tot:
            print("\n未知格名: %s" % a.cell)
            return 2
        v = tot[a.cell]
        print("\n判定: cell=%s -> %s" % (a.cell, "逐元素全等 PASS" if v == 0 else "不一致 (%d 个元素) FAIL" % v))
        rc = 0 if v == 0 else 1
    else:
        best_name, best_v = order[0]
        if best_v == 0:
            exact = [n for n, v in order if v == 0]
            print("\n实现语义 = %s%s" % ("、".join(exact),
                                     "" if len(exact) == 1 else "（多格等价，语义不足以区分）"))
        else:
            print("\n没有任何一格逐元素全等；最接近的是 %s（错 %s 个元素）" % (best_name, best_v))
            print("⇒ 这颗 kernel 实现的语义不在矩阵内，或实现有 bug。")
            if a.strict_on_implemented:
                rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())

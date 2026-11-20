# -*- coding: utf-8 -*-
"""v223-closedequal 的两条亲测（A 单批等价 / B 分支真的跑到）。

用**私有** BUILD 目录（RADIUS_PRIVATE_BUILD）分别编译 v202 与 v223 的 IO 驱动，
避免共享 build/radius_io.exe 并发串味。输出一律 LF。
"""
import hashlib
import io
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOSTSIM = os.path.join(ROOT, "build", "_v223_hostsim.py")
WORK = os.path.join(ROOT, "build", "_v223_ab")
KERNELS = {
    "v202": os.path.join(ROOT, "ops/radius/v202-faithful/op_kernel/radius.cpp"),
    "v223": os.path.join(ROOT, "ops/radius/v223-closedequal/op_kernel/radius.cpp"),
}

sys.path.insert(0, os.path.join(ROOT, "tools"))
import ref_api as R  # noqa: E402


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build(tag):
    """用私有目录编译该 kernel 的 IO exe（借一个落盘用例触发编译）。"""
    bdir = os.path.join(WORK, "build_" + tag)
    if os.path.isdir(bdir):
        shutil.rmtree(bdir)
    os.makedirs(bdir)
    env = dict(os.environ)
    env["RADIUS_PRIVATE_BUILD"] = bdir
    env["RADIUS_SEG"] = "1"          # 与 cell_diff env_ok 一致
    env["RADIUS_BXMODE"] = "1"
    env["RADIUS_POLICY"] = "suffixlocal"
    env["PYTHONIOENCODING"] = "utf-8"
    c0 = os.path.join(WORK, "cases", "A1.txt")
    p = subprocess.run([sys.executable, HOSTSIM, "--kernel", KERNELS[tag],
                        "--io-case", c0, "--io-out", os.path.join(bdir, "out_A1.txt"),
                        "--io-bn", "1", "--keep"],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=env, cwd=ROOT)
    exe = os.path.join(bdir, "radius_io.exe")
    if not os.path.exists(exe):
        print(p.stdout[-3000:])
        print(p.stderr[-3000:])
        raise SystemExit("IO exe 未生成: " + tag)
    return exe, env


def run(exe, case, out, bn, env):
    p = subprocess.run([exe, case, out, str(bn)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env)
    if p.returncode != 0:
        raise SystemExit("IO 运行失败 rc=%d\n%s" % (p.returncode, p.stderr[-2000:]))
    return out


def load_out(path):
    with io.open(path, "r", encoding="ascii", newline="") as f:
        lines = f.read().splitlines()
    E = int(lines[0])
    r0 = [int(x) for x in lines[1].split()]
    r1 = [int(x) for x in lines[2].split()]
    assert len(r0) == E and len(r1) == E
    return E, r0, r1


def main():
    if os.path.isdir(WORK):
        shutil.rmtree(WORK)
    os.makedirs(os.path.join(WORK, "cases"))

    log = []

    def say(s=""):
        print(s)
        log.append(s)

    # ---------- 用例 ----------
    A = [
        ("A1", dict(seed=7011, n=60, m=20, d=2, bx=1, by=1, k=8, r=1.0,
                    ignore_same=False)),
        ("A2", dict(seed=7012, n=60, m=20, d=3, bx=1, by=1, k=8, r=1.0,
                    ignore_same=True)),
        ("A3", dict(seed=7013, n=37, m=13, d=2, bx=1, by=1, k=4, r=2.5,
                    ignore_same=True)),
        ("A4", dict(seed=7014, n=100, m=7, d=3, bx=1, by=1, k=32, r=0.5,
                    ignore_same=False)),
        ("A5", dict(seed=7015, n=5, m=1, d=2, bx=1, by=1, k=1, r=10.0,
                    ignore_same=False)),
        ("A6", dict(seed=7016, n=12, m=6, d=2, bx=1, by=1, k=32, r=5.0,
                    ignore_same=False)),
    ]
    B = [("B1", dict(seed=7101, n=10, m=10, d=2, bx=2, by=2, k=3, r=1.0,
                     ignore_same=False, counts_x=[5, 5], counts_y=[1, 9]))]

    cases = A + B
    for name, kw in cases:
        case = R.gen_case(**kw)
        path = os.path.join(WORK, "cases", name + ".txt")
        R.dump_case(case, path)
        # 单批约束 & 等分 vs ptr_y 的差异断言（写进日志，便于复现）
        c = R.Case(case) if not isinstance(case, R.Case) else case
        bx, by = c.bx, c.by
        if name.startswith("A"):
            assert (bx, by) == (1, 1), (name, bx, by)
            assert list(c.px) == [0, c.n] and list(c.py) == [0, c.m], (name, list(c.px), list(c.py))
        else:
            assert bx >= 2 and by >= 2, (name, bx, by)
            eq = [i * by // c.m for i in range(c.m)]
            py = list(c.py)
            pyb = []
            for i in range(c.m):
                b = 0
                while b + 1 < by and py[b + 1] <= i:
                    b += 1
                pyb.append(b)
            say("[%s] bx=%d by=%d px=%s py=%s" % (name, bx, by, list(c.px), py))
            say("      等分 b = i*by//m : %s" % eq)
            say("      ptr_y  b = last   : %s" % pyb)
            diff = [i for i in range(c.m) if eq[i] != pyb[i]]
            say("      两种映射不一致的查询: %s" % diff)
            assert diff, "B1 必须能分岔"

    say("=" * 78)
    say("A 组（bx=by=1 单批）：v202 与 v223 必须逐字节相同")
    exes, envs = {}, {}
    for tag in ("v202", "v223"):
        exes[tag], envs[tag] = build(tag)
        say("  %s exe md5=%s kernel md5=%s" % (tag, md5(exes[tag]), md5(KERNELS[tag])))

    oks = 0
    for name, kw in A:
        p = os.path.join(WORK, "cases", name + ".txt")
        for bn in (1, 3):
            outs = {}
            for tag in ("v202", "v223"):
                o = os.path.join(WORK, "out_%s_%s_bn%d.txt" % (name, tag, bn))
                run(exes[tag], p, o, bn, envs[tag])
                with open(o, "rb") as f:
                    outs[tag] = f.read()
            same = outs["v202"] == outs["v223"]
            oks += 1 if same else 0
            say("  %-3s bn=%d n=%-3d m=%-2d k=%-2d r=%-4s same=%s  (%d B)"
                % (name, bn, kw["n"], kw["m"], kw["k"], kw["r"], same,
                   len(outs["v202"])))
            assert same, "%s bn=%d 输出不同" % (name, bn)
    say("  => A 组 %d/%d 次逐字节相同" % (oks, 2 * len(A)))

    say("=" * 78)
    say("B 组（bx=2 by=2，ptr_y 划分 != 等分）：两包输出必须不同")
    p = os.path.join(WORK, "cases", "B1.txt")
    got = {}
    for tag in ("v202", "v223"):
        o = os.path.join(WORK, "out_B1_%s.txt" % tag)
        run(exes[tag], p, o, 1, envs[tag])
        got[tag] = load_out(o)
    sameB = open(os.path.join(WORK, "out_B1_v202.txt"), "rb").read() == \
        open(os.path.join(WORK, "out_B1_v223.txt"), "rb").read()
    E, r0a, r1a = got["v202"]
    _, r0b, r1b = got["v223"]
    nd = sum(1 for a, b in zip(r0a + r1a, r0b + r1b) if a != b)
    say("  E=%d  逐元素不同的个数=%d  same=%s" % (E, nd, sameB))
    assert not sameB, "B1 两包输出相同 ⇒ 改动是死代码"

    # 逐槽样例：查询 i=2（ptr_y 归批 1，等分归批 0）
    i = 2
    k = 3
    sl = slice(i * k, (i + 1) * k)
    say("  逐槽样例 查询 i=%d  k=%d：" % (i, k))
    say("    v202 (b=1, 窗=[px[1],px[2])=[5,10)): row0=%s row1=%s"
        % (r0a[sl], r1a[sl]))
    say("    v223 (b=0, 窗=[px[0],px[1])=[0,5)) : row0=%s row1=%s"
        % (r0b[sl], r1b[sl]))
    say("    row0 相同（都是全局查询号 i）: %s" % (r0a[sl] == r0b[sl]))
    say("    row1 完全不同、且分别落在各自窗内: v202⊂[5,10)=%s  v223⊂[0,5)=%s"
        % (all(5 <= j < 10 for j in r1a[sl]), all(0 <= j < 5 for j in r1b[sl])))

    # 全量逐查询分岔表
    say("  各查询首个 row1（-1 表示未命中）v202 / v223：")
    for q in range(10):
        s = slice(q * k, (q + 1) * k)
        say("    i=%d  v202 row1=%s   v223 row1=%s"
            % (q, r1a[s], r1b[s]))

    os.makedirs(os.path.join(ROOT, "build", "logs"), exist_ok=True)
    with io.open(os.path.join(ROOT, "build", "logs", "_v223_ab.log"),
                 "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(log) + "\n")

    data = open(os.path.join(ROOT, "build", "logs", "_v223_ab.log"), "rb").read()
    assert b"\r\n" not in data
    print("\nAB PASS")


if __name__ == "__main__":
    main()

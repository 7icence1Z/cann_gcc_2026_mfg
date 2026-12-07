# -*- coding: utf-8 -*-
"""msbulk 私有构建/对拍驱动（唯一变量 = v604 内核；两臂 host 恒为 v592-bdknob 的 RADIUS_RDIM 版）。

    python -X utf8 -B build/msbulk/_priv.py setup
    python -X utf8 -B build/msbulk/_priv.py stage <本地包目录> <name>
    python -X utf8 -B build/msbulk/_priv.py launch <name>
    python -X utf8 -B build/msbulk/_priv.py poll <name>
    python -X utf8 -B build/msbulk/_priv.py run <pk> <fx> <name> [reps] [rdim]
    python -X utf8 -B build/msbulk/_priv.py instinfo
    python -X utf8 -B build/msbulk/_priv.py fixtures
"""
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
sys.path.insert(0, str(ROOT / "build" / "_v549ab"))
import _devlab  # noqa: E402
import ub  # noqa: E402  (冻结文件，只 import 复用 put/sh)

REM = ub.REM
P = REM + "/proj_ms"
HERE = pathlib.Path(__file__).resolve().parent


def main(argv):
    op = argv[0] if argv else "instinfo"
    if op == "setup":
        ub.sh("mkdir -p %s/up %s/logs_ms %s/pinstall" % (REM, REM, REM), 60)
        ub.sh("test -d %s/op_kernel || cp -a /workspace/dsh/wr/diag/proj %s" % (P, P), 240)
        ub.sh("rm -rf %s/build %s/build_out" % (P, P), 120)
        ub.sh("ls %s" % P, 60)
        g = ub.put(HERE / "build_ms.sh", "ms_build.sh")
        key = g.replace("/", "_")
        ub.sh("cat %s/up/%s.p* > %s/y.gz && gunzip -f %s/y.gz && mv %s/y %s/build_ms.sh"
              % (REM, key, REM, REM, REM, REM), 60)
        ub.sh("md5sum %s/build_ms.sh" % REM, 60)
        return 0
    if op == "stage":
        import hashlib
        pkg, name = pathlib.Path(argv[1]), argv[2]
        ub.sh("mkdir -p %s/op_kernel %s/op_host %s/up" % (P, P, REM), 60)
        for rel in ub.STAGE:
            want = hashlib.md5((pkg / rel).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            g = ub.put(pkg / rel, "ms_%s_%s" % (name, rel))
            key = g.replace("/", "_")
            ub.sh("cat %s/up/%s.p* > %s/x.gz && gunzip -f %s/x.gz && mkdir -p $(dirname %s/%s) && mv %s/x %s/%s"
                  % (REM, key, REM, REM, P, rel, REM, P, rel), 60)
            r = ub.sh("md5sum %s/%s" % (P, rel), 60)
            got = (r.get("out", "").split() or ["?"])[0]
            if got != want:
                print("!!! STAGE MISMATCH %s remote=%s local=%s" % (rel, got, want))
                return 3
        ub.sh("md5sum %s/op_kernel/radius.cpp %s/op_host/radius.cpp" % (P, P), 60)
        return 0
    if op == "launch":
        ub.sh("bash %s/build_ms.sh %s" % (REM, argv[1]), 120)
        return 0
    if op == "poll":
        name = argv[1]
        for i in range(90):
            r = ub.sh("tail -40 %s/logs_ms/%s.log" % (REM, name), 60)
            o = r.get("out", "")
            print(o[-1500:])
            if "BUILD DONE %s" % name in o:
                print("---- %s done ----" % name)
                return 0
            time.sleep(20)
        return 1
    if op == "run":
        pk, fx, name = argv[1], argv[2], argv[3]
        reps = argv[4] if len(argv) > 4 else "20"
        rdim = argv[5] if len(argv) > 5 else ""
        env = "" if not rdim else "RADIUS_RDIM=%s " % rdim
        ub.sh("bash %s/ab2.sh run5 %s %s %s %s" % (REM, pk, fx, name, reps), 900) if not rdim else \
            ub.sh("%s bash %s/ab2.sh run5 %s %s %s %s" % (env, REM, pk, fx, name, reps), 900)
        return 0
    if op == "instinfo":
        ub.sh("ls %s/pinstall" % REM, 60)
        return 0
    if op == "fixtures":
        ub.sh("ls %s" % REM, 120)
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))

# -*- coding: utf-8 -*-
"""本包专用的私有构建树（ab/proj_qq），**不碰** ab/proj_ub（机器上多个代理共用，19:14 被踩过一次）。

    python -X utf8 -B build/qgrid_csr/_priv.py setup
    python -X utf8 -B build/qgrid_csr/_priv.py stage <包目录> <name>
    python -X utf8 -B build/qgrid_csr/_priv.py launch <name>
    python -X utf8 -B build/qgrid_csr/_priv.py poll <name>
    python -X utf8 -B build/qgrid_csr/_priv.py show <name>

复用 build/_v549ab/ub.py 的 put/sh（冻结文件不动，只 import）。
"""
import importlib.util
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("ubmod", ROOT / "build" / "_v549ab" / "ub.py")
ub = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ub)

REM = ub.REM
P = REM + "/proj_qq"
HERE = pathlib.Path(__file__).resolve().parent
STAGE = ub.STAGE


def main(argv):
    op = argv[0]
    if op == "setup":
        ub.sh("mkdir -p %s/up %s/logs_ub %s/pinstall" % (REM, REM, REM), 60)
        ub.sh("rm -rf %s/op_kernel %s/op_host" % (REM, REM), 60)   # 19:2x 一次路径写错留下的残骸
        ub.sh("test -d %s/op_kernel || cp -a /workspace/dsh/wr/diag/proj %s" % (P, P), 180)
        ub.sh("rm -rf %s/build %s/build_out" % (P, P), 120)
        ub.sh("ls %s" % P, 60)
        g = ub.put(HERE / "_build_priv.sh", "build_priv.sh")
        key = g.replace("/", "_")
        ub.sh("cat %s/up/%s.p* > %s/y.gz && gunzip -f %s/y.gz && mv %s/y %s/build_priv.sh"
              % (REM, key, REM, REM, REM, REM), 60)
        ub.sh("md5sum %s/build_priv.sh" % REM, 60)
    elif op == "stage":
        import hashlib
        pkg, name = pathlib.Path(argv[1]), argv[2]
        ub.sh("mkdir -p %s/op_kernel %s/op_host %s/up" % (P, P, REM), 60)
        for rel in STAGE:
            want = hashlib.md5((pkg / rel).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            g = ub.put(pkg / rel, "qq_%s_%s" % (name, rel))
            key = g.replace("/", "_")
            ub.sh("cat %s/up/%s.p* > %s/x.gz && gunzip -f %s/x.gz && mkdir -p $(dirname %s/%s) && mv %s/x %s/%s"
                  % (REM, key, REM, REM, P, rel, REM, P, rel), 60)
            r = ub.sh("md5sum %s/%s" % (P, rel), 60)
            got = (r.get("out", "").split() or ["?"])[0]
            if got != want:
                print("!!! STAGE MISMATCH %s  远端=%s  本地=%s" % (rel, got, want))
                return 3
        ub.sh("md5sum %s/op_kernel/radius.cpp %s/op_host/radius.cpp" % (P, P), 60)
    elif op == "launch":
        ub.sh("bash %s/build_priv.sh %s" % (REM, argv[1]), 120)
    elif op == "show":
        ub.sh("tail -40 %s/logs_ub/%sp.log" % (REM, argv[1]), 120)
    elif op == "poll":
        name = argv[1]
        for i in range(90):
            r = ub.sh("tail -40 %s/logs_ub/%sp.log" % (REM, name), 60)
            o = r.get("out", "")
            if "BUILD DONE %s" % name in o:
                print("---- %s 完成 ----" % name)
                return 0
            print("… %s 还在编（第 %d 次）" % (name, i + 1))
            time.sleep(20)
        return 1
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))

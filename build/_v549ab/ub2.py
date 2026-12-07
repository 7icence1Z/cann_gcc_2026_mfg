# -*- coding: utf-8 -*-
"""`ub.py` 的**全私有**版：构建树在 `ab_ubdeep/`（只有我用），安装树仍写共享的 `ab/pinstall/<name>`。

    python -X utf8 -B build/_v549ab/ub2.py setup
    python -X utf8 -B build/_v549ab/ub2.py stage <包目录> <name>
    python -X utf8 -B build/_v549ab/ub2.py launch <name>
    python -X utf8 -B build/_v549ab/ub2.py poll <name>
    python -X utf8 -B build/_v549ab/ub2.py run <pk> <fx> <name> [reps]

为什么要有 ub2：`ab/proj_ub` 被 `c3-hunt` 共用，2026-11-22 19:1x 两次踩踏（构建目录被 rm -rf、
内核被别人换掉）。本文件里 `REM2` 指向私有根，`REM` 仍指共享根（只用于 pinstall / logs / fx）。
"""
import gzip
import hashlib
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
REM = "/workspace/dsh/wr/ab"            # 共享：pinstall / logs_ub / fx_*
REM2 = "/workspace/dsh/wr/ab_ubdeep"    # 私有：proj_ub / up
CHUNK = 10000
STAGE = ["op_kernel/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h",
         "op_kernel/CMakeLists.txt", "op_host/radius.cpp", "op_host/CMakeLists.txt"]


def put(local, rel):
    raw = pathlib.Path(local).read_bytes().replace(b"\r\n", b"\n")
    gz = gzip.compress(raw, 9)
    key = (rel + ".gz").replace("/", "_")
    n = 0
    for off in range(0, len(gz), CHUNK):
        r = _devlab.put_bytes(gz[off:off + CHUNK], "%s/up/%s.p%03d" % (REM2, key, n))
        if "err" in r:
            raise RuntimeError("put %s failed: %s" % (rel, r["err"]))
        n += 1
    print("  %-34s %7d B -> gz %6d B / %d chunk(s)  md5=%s"
          % (rel, len(raw), len(gz), n, hashlib.md5(raw).hexdigest()))
    return rel + ".gz"


def sh(cmd, timeout=300):
    r = _devlab.sh(cmd, timeout=timeout)
    out = r.get("out", "").strip()
    if out:
        print(out)
    if r.get("err"):
        print("--stderr--", r["err"][:300])
    return r


def main(argv):
    op = argv[0]
    if op == "setup":
        sh("mkdir -p %s/up %s/logs_ub %s/pinstall %s" % (REM, REM, REM, REM2), 60)
        sh("test -d %s/proj_ub/op_kernel || cp -a /workspace/dsh/wr/diag/proj %s/proj_ub" % (REM2, REM2), 180)
        sh("rm -rf %s/proj_ub/build %s/proj_ub/build_out" % (REM2, REM2), 120)
        sh("ls %s/proj_ub" % REM2, 60)
        put(HERE / "build_ub2.sh", "build_ub2.sh")
        sh("cat %s/up/build_ub2.sh.gz.p000 > %s/build_ub2.sh.gz" % (REM2, REM2), 60)
        sh("gunzip -f %s/build_ub2.sh.gz" % REM2, 60)
        sh("md5sum %s/build_ub2.sh" % REM2, 60)
    elif op == "stage":
        pkg, name = pathlib.Path(argv[1]), argv[2]
        sh("mkdir -p %s/proj_ub/op_kernel %s/proj_ub/op_host %s/up" % (REM2, REM2, REM2), 60)
        for rel in STAGE:
            g = put(pkg / rel, "ub_%s_%s" % (name, rel))
            key = g.replace("/", "_")
            sh("cat %s/up/%s.p* > %s/x.gz && gunzip -f %s/x.gz && mkdir -p $(dirname %s/proj_ub/%s) && mv %s/x %s/proj_ub/%s"
               % (REM2, key, REM2, REM2, REM2, rel, REM2, REM2, rel), 60)
        sh("md5sum %s/proj_ub/op_kernel/radius.cpp %s/proj_ub/op_host/radius.cpp" % (REM2, REM2), 60)
    elif op == "launch":
        sh("bash %s/build_ub2.sh %s" % (REM2, argv[1]), 120)
    elif op == "poll":
        name = argv[1]
        for i in range(90):
            r = sh("tail -30 %s/logs_ub/%s.log" % (REM, name), 60)
            o = r.get("out", "")
            if "BUILD DONE %s" % name in o:
                print("---- %s 完成 ----" % name)
                return 0
            print("… %s 还在编（第 %d 次）" % (name, i + 1))
            time.sleep(20)
        return 1
    elif op == "run":
        pk, fx, name = argv[1], argv[2], argv[3]
        reps = argv[4] if len(argv) > 4 else "20"
        sh("bash %s/ab2.sh run5 %s %s %s %s" % (REM, pk, fx, name, reps), 900)
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))

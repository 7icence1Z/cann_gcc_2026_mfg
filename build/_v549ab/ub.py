# -*- coding: utf-8 -*-
"""私有构建树 + 交替 A/B（机器被四个代理共用时唯一可靠的做法）。

    python -X utf8 -B build/_v549ab/ub.py setup                 # 一次性：ab/proj_ub ← diag/proj（共享的只读）
    python -X utf8 -B build/_v549ab/ub.py stage <包目录> <name>   # 只传 op_kernel/radius.cpp + op_host/radius.cpp
    python -X utf8 -B build/_v549ab/ub.py launch <name>         # 起私有构建（不碰 diag/install）
    python -X utf8 -B build/_v549ab/ub.py poll <name>           # 等 BUILD DONE
    python -X utf8 -B build/_v549ab/ub.py run <pk> <fx> <name> [reps]   # 用 ab/pinstall/<name> 那套跑
    python -X utf8 -B build/_v549ab/ub.py instinfo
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
REM = "/workspace/dsh/wr/ab"
CHUNK = 10000
STAGE = ["op_kernel/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h",
         "op_kernel/CMakeLists.txt", "op_host/radius.cpp", "op_host/CMakeLists.txt"]


def put(local, rel):
    raw = pathlib.Path(local).read_bytes().replace(b"\r\n", b"\n")
    gz = gzip.compress(raw, 9)
    key = (rel + ".gz").replace("/", "_")
    n = 0
    for off in range(0, len(gz), CHUNK):
        r = _devlab.put_bytes(gz[off:off + CHUNK], "%s/up/%s.p%03d" % (REM, key, n))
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
        sh("mkdir -p %s/up %s/logs_ub %s/pinstall" % (REM, REM, REM), 60)
        sh("test -d %s/proj_ub/op_kernel || cp -a /workspace/dsh/wr/diag/proj %s/proj_ub" % (REM, REM), 120)
        sh("rm -rf %s/proj_ub/build %s/proj_ub/build_out" % (REM, REM), 120)
        sh("ls %s/proj_ub" % REM, 60)
        rel = put(HERE / "build_ub.sh", "build_ub.sh")
        sh("cat %s/up/%s.p000 > %s/build_ub.sh.gz" % (REM, rel.replace("/", "_"), REM), 60)
        sh("gunzip -f %s/build_ub.sh.gz" % REM, 60)
        sh("md5sum %s/build_ub.sh" % REM, 60)
    elif op == "stage":
        pkg, name = pathlib.Path(argv[1]), argv[2]
        sh("mkdir -p %s/proj_ub/op_kernel %s/proj_ub/op_host %s/up" % (REM, REM, REM), 60)
        for rel in STAGE:
            g = put(pkg / rel, "ub_%s_%s" % (name, rel))
            key = g.replace("/", "_")
            sh("cat %s/up/%s.p* > %s/x.gz && gunzip -f %s/x.gz && mkdir -p $(dirname %s/proj_ub/%s) && mv %s/x %s/proj_ub/%s"
               % (REM, key, REM, REM, REM, rel, REM, REM, rel), 60)
        sh("md5sum %s/proj_ub/op_kernel/radius.cpp %s/proj_ub/op_host/radius.cpp" % (REM, REM), 60)
    elif op == "launch":
        sh("bash %s/build_ub.sh %s" % (REM, argv[1]), 120)
    elif op == "poll":
        name = argv[1]
        for i in range(80):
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
    elif op == "instinfo":
        sh("ls %s/pinstall" % REM, 60)
        sh("for d in %s/pinstall/*/; do printf '%%-10s %%s\\n' $(basename $d) $(md5sum $d/vendors/custom/op_api/lib/*.so 2>/dev/null | head -1); done" % REM, 120)
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))

# -*- coding: utf-8 -*-
"""c3_hunt 远端操作入口（所有 shell 命令集中在这里，避免 PowerShell 引号/操作符破坏参数）。

    python -X utf8 -B build/c3_hunt/run.py <sub> [args]

sub:
  probe                看远端环境（python3/numpy/g++、pinstall 列表）
  updata               本机生成 sweep 数据并上传到远端 ab/c3data
  mkshp <grid>         本机生成 shapes.txt 并上传到远端 ab/c3shapes/<grid>.txt
  comp                 远端编译 sweep.cpp（用当前 install 的头/库）
  sweep <install> <grid> [reps]
                       用 ab/pinstall/<install>（或 'diag'）那套内核跑一次形状表
  sh "<cmd>"           透传一条命令（少用）
"""
import gzip
import hashlib
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
REM = "/workspace/dsh/wr/ab"
CHUNK = 10000


def sh(cmd, timeout=300, quiet=False):
    r = _devlab.sh(cmd, timeout=timeout)
    out = r.get("out", "").strip()
    if out and not quiet:
        print(out)
    if r.get("err") and not quiet:
        print("--stderr-- " + r["err"][:500])
    return r.get("out", "")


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
    print("  %-30s %8d B -> gz %7d B / %d chunk  md5=%s"
          % (rel, len(raw), len(gz), n, hashlib.md5(raw).hexdigest()))
    return rel + ".gz"


def main(argv):
    sub = argv[0]
    if sub == "probe":
        sh("mkdir -p %s/up %s/c3data %s/c3shapes" % (REM, REM, REM))
        sh("python3 -c 'import numpy;print(numpy.__version__)'")
        sh("nproc")
        sh("g++ --version | head -1")
        sh("ls %s/pinstall" % REM)
        sh("ls %s/vendors/custom/op_api/lib 2>/dev/null | head -3" % (REM + "/pinstall/v550"))
    elif sub == "updata":
        for f in ["x2f32.bin", "x2f16.bin", "x3f32.bin", "x3f16.bin",
                  "y2f32.bin", "y2f16.bin", "y3f32.bin", "y3f16.bin"]:
            g = put(HERE / "data" / f, "c3data_%s" % f)
            key = g.replace("/", "_")
            sh("cat %s/up/%s.p* > %s/x.gz && gunzip -f %s/x.gz && mv %s/x %s/c3data/%s"
               % (REM, key, REM, REM, REM, REM, f), 120, quiet=True)
        sh("ls -l %s/c3data; md5sum %s/c3data/*.bin" % (REM, REM))
    elif sub == "mkshp":
        grid = argv[1]
        g = put(HERE / "shapes" / ("%s.txt" % grid), "c3shp_%s.txt" % grid)
        key = g.replace("/", "_")
        sh("cat %s/up/%s.p* > %s/x.gz && gunzip -f %s/x.gz && mv %s/x %s/c3shapes/%s.txt && cat %s/c3shapes/%s.txt"
           % (REM, key, REM, REM, REM, REM, grid, REM, grid), 120)
    elif sub == "dataremote":
        g = put(HERE / "gendata.py", "c3bin_gendata.py")
        key = g.replace("/", "_")
        sh("cat %s/up/%s.p* > %s/x.gz && gunzip -f %s/x.gz && mv %s/x %s/c3bin/gendata.py"
           % (REM, key, REM, REM, REM, REM), 120, quiet=True)
        sh("cd %s && python3 c3bin/gendata.py %s/c3data && ls -l %s/c3data" % (REM, REM, REM), 300)
    elif sub == "tools":
        sh("mkdir -p %s/c3bin %s/c3shapes" % (REM, REM))
        for f in ["mk_sweep.sh", "run_sweep.sh"]:
            g = put(HERE / f, "c3bin_%s" % f)
            key = g.replace("/", "_")
            sh("cat %s/up/%s.p* > %s/x.gz && gunzip -f %s/x.gz && mv %s/x %s/c3bin/%s"
               % (REM, key, REM, REM, REM, REM, f), 120, quiet=True)
        sh("chmod +x %s/c3bin/*.sh; md5sum %s/c3bin/*.sh" % (REM, REM))
    elif sub == "comp":
        sh("mkdir -p %s/c3bin" % REM)
        g = put(HERE / "sweep.cpp", "c3_sweep.cpp")
        key = g.replace("/", "_")
        sh("cat %s/up/%s.p* > %s/x.gz && gunzip -f %s/x.gz && mv %s/x %s/c3bin/sweep.cpp"
           % (REM, key, REM, REM, REM, REM), 120)
        sh("bash %s/c3bin/mk_sweep.sh" % REM, 600)
    elif sub == "sweep":
        inst, grid = argv[1], argv[2]
        reps = argv[3] if len(argv) > 3 else "30"
        sh("bash %s/c3bin/run_sweep.sh %s %s %s" % (REM, inst, grid, reps), 1200)
    elif sub == "sh":
        sh(argv[1], 300)
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))

# -*- coding: utf-8 -*-
"""c3 间歇 WA 定性的驱动：上传 c3 夹具 + `rep.sh`，在真机上跑 N 次重复。

    python -X utf8 -B build/_v549ab/_rep.py ship <fx...>      # 上传夹具 + rep.sh + driver3.cpp
    python -X utf8 -B build/_v549ab/_rep.py up                # 把 rep.sh / driver3.cpp 从分块拼回来
    python -X utf8 -B build/_v549ab/_rep.py pack <fx...>      # 拼夹具
    python -X utf8 -B build/_v549ab/_rep.py go <fx> <priv> [N] # 连跑 N 次（默认 50）
    python -X utf8 -B build/_v549ab/_rep.py one <fx> <priv>   # 只跑 1 次（先用它核语义格/耗时）
"""
import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("ab2", HERE / "ab2.py")
ab2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab2)

REM = ab2.REM


def main(argv):
    op = argv[0]
    if op == "ship":
        fxs = argv[1:]
        ab2.sh("mkdir -p %s/up %s" % (REM, REM), 60)
        for rel, local in [("rep.sh", HERE / "rep.sh"), ("driver3.cpp", HERE / "driver3.cpp"),
                           ("ab2.sh", HERE / "ab2.sh")]:
            ab2.put(local, rel)
        for fx in fxs:
            ab2.sh("mkdir -p %s/fx_%s" % (REM, fx), 60)
            for f in ab2.FILES:
                ab2.put(HERE / "fx" / fx / f, "fx_%s/%s" % (fx, f))
        print("uploaded; 接着 up + pack")
    elif op == "up":
        for rel in ["rep.sh", "driver3.cpp", "ab2.sh"]:
            ab2.sh("test -f %s/%s || bash %s/ab.sh pack %s.gz" % (REM, rel, REM, rel), 120)
        ab2.sh("chmod +x %s/rep.sh; md5sum %s/rep.sh %s/driver3.cpp | cut -c1-32,34-"
               % (REM, REM, REM), 120)
    elif op == "pack":
        for fx in argv[1:]:
            for f in ab2.FILES:
                ab2.sh("bash %s/ab.sh pack fx_%s/%s.gz" % (REM, fx, f), 120)
            ab2.sh("cat %s/fx_%s/meta.txt; du -sh %s/fx_%s | cut -f1" % (REM, fx, REM, fx), 120)
    elif op == "go":
        fx, pn = argv[1], argv[2]
        n = argv[3] if len(argv) > 3 else "50"
        ab2.sh("bash %s/rep.sh %s %s %s %s" % (REM, fx, fx, pn, n), 60 * 60 * 2)
    elif op == "one":
        fx, pn = argv[1], argv[2]
        ab2.sh("bash %s/rep.sh %s %s %s 1" % (REM, fx, fx, pn), 900)
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))

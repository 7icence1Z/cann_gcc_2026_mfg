# -*- coding: utf-8 -*-
"""把本包自造的 fixture 传到 devlab 并解包（不碰 build/_v549ab 的冻结夹具目录）。

    python -X utf8 -B build/qgrid_csr/_ship_fx.py qgOpen

只做三件事：put 6 个文件 → `ab.sh pack` 解包 → ls/cat 校验。driver3 已在远端编好（gate 2 用过），不复编。
"""
import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("ab2mod", ROOT / "build" / "_v549ab" / "ab2.py")
ab2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab2)

REM = ab2.REM
FILES = ab2.FILES
HERE = pathlib.Path(__file__).resolve().parent


def main(argv):
    fx = argv[0]
    src = HERE / "fx" / fx
    if not (src / "meta.txt").is_file():
        print("缺夹具：%s" % src)
        return 2
    ab2.sh("mkdir -p %s/up %s/fx_%s" % (REM, REM, fx), 60)
    for f in FILES:
        ab2.put(src / f, "fx_%s/%s" % (fx, f))
    for f in FILES:
        ab2.sh("bash %s/ab.sh pack fx_%s/%s.gz" % (REM, fx, f), 120)
    ab2.sh("ls -l %s/fx_%s && cat %s/fx_%s/meta.txt" % (REM, fx, REM, fx), 120)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))

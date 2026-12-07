# -*- coding: utf-8 -*-
"""诊断臂驱动器：在 build/tabslim/stage.py 的两臂之外，临时加一个 scratch 臂（不进 ops/，不进台账）。

    python -X utf8 -B build/tabslim/stage3.py up p593c
    python -X utf8 -B build/tabslim/stage3.py build p593c
    python -X utf8 -B build/tabslim/stage3.py run p593c F3 2 t9

scratch 臂的源码在 build/tabslim/pkg593c/**（从 ops/radius/v593-tabvec 复制后只改被诊断的那一处）。
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import stage  # noqa: E402

stage.PKG["p593c"] = HERE / "pkg593c"
stage.FILES["p593c"] = stage.PKG_FILES
stage.PKG["p593d"] = HERE / "pkg593d"
stage.FILES["p593d"] = stage.PKG_FILES
stage.PKG["p593e"] = HERE / "pkg593e"
stage.FILES["p593e"] = stage.PKG_FILES

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(stage.main(sys.argv[1:]))

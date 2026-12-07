# -*- coding: utf-8 -*-
"""c3_hunt 远端命令小工具（避免 PowerShell 把 $() 吃掉）。

    python -X utf8 -B build/c3_hunt/sh.py "cmd1" "cmd2" ...
"""
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402


def main(argv):
    for c in argv:
        r = _devlab.sh(c, timeout=300)
        print("## " + c)
        out = r.get("out", "").strip()
        if out:
            print(out)
        if r.get("err"):
            print("--stderr-- " + r["err"][:600])
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))

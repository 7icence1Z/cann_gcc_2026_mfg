# -*- coding: utf-8 -*-
"""找 install 树里**真正随内核变**的产物（`kernel_md5.txt` 只是构建脚本写的文本，不算证据）。"""
import sys
import importlib.util

sys.stdout.reconfigure(encoding="utf-8")
spec = importlib.util.spec_from_file_location("ub", r"build/_v549ab/ub.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def sh(cmd, t=180):
    r = m._devlab.sh(cmd, timeout=t)
    return (r.get("out") or "").strip()


for name in ["v550", "v585"]:
    base = "/workspace/dsh/wr/ab/pinstall/%s" % name
    print("==", name, sh("find %s -type f | wc -l" % base))
    out = sh("cd %s && find . -type f -size +200k -printf '%%10s %%p\\n' | sort -rn | head -8" % base)
    print(out)

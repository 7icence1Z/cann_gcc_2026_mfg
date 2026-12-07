# -*- coding: utf-8 -*-
"""各 install 树里**编译后内核 `.o`** 的字节数与 md5 —— 这是"装的是哪颗内核"唯一硬证据。"""
import sys
import importlib.util

sys.stdout.reconfigure(encoding="utf-8")
spec = importlib.util.spec_from_file_location("ub", r"build/_v549ab/ub.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def sh(cmd, t=240):
    r = m._devlab.sh(cmd, timeout=t)
    return (r.get("out") or "").strip()


print(sh("ls /workspace/dsh/wr/ab/pinstall"))
for name in ["v550", "v574", "v583", "v585", "v568", "v536", "v392"]:
    base = "/workspace/dsh/wr/ab/pinstall/%s" % name
    km = sh("cat %s/kernel_md5.txt" % base)
    o = sh("cd %s 2>/dev/null && md5sum vendors/custom/op_impl/ai_core/tbe/kernel/ascend910b/radius/Radius_815ed7957b416541c22117a9ed885284.o 2>/dev/null; "
           "stat -c %%s vendors/custom/op_impl/ai_core/tbe/kernel/ascend910b/radius/Radius_815ed7957b416541c22117a9ed885284.o 2>/dev/null" % base)
    print("%-6s src=%s  obj=%s" % (name, km[:12] or "NONE", o.replace("\n", "  ")))

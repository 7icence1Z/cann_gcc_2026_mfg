# 自证：v122 的输出 == (v84 的输出 逐查询变换：row0 全 i，row1 前 8 个命中后填 -2)
import io, sys, subprocess, re
sys.path.insert(0, "tools")
pairs = subprocess.run([sys.executable, "tools/radius_hostsim.py", "--all", "--dump",
                        "--kernel", "ops/radius/v84-suffixwin/op_kernel/radius.cpp"],
                       capture_output=True, text=True, encoding="utf-8", env={**__import__("os").environ})
print("dump 支持:", pairs.returncode, (pairs.stdout or "")[:200])

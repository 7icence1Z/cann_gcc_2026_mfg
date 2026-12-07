# -*- coding: utf-8 -*-
"""v561 编译错误原文（build.log 里 clang 的 error 段落，带源码上下文）。"""
import sys

sys.path.insert(0, r"build\route_v552")
import lock

Q = r"""
set +e
V=/workspace/dsh/variants/v561-bare
L=$V/logs/build.log
echo "== find generated glue =="
find $V/proj -name '*_kernel.cpp' 2>/dev/null | head -5
echo
echo "== error 上下文（build.log 125..155 行）=="
sed -n '125,158p' $L
echo
echo "== 所有 *_kernel.cpp 同名函数签名 =="
for f in $(find $V/proj -name '*_kernel.cpp' 2>/dev/null | head -2) ; do
  echo "--- $f"
  sed -n '20,40p' $f
done
"""

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    with lock.held("v561-glue2"):
        lock.run_script_text(Q, "v561_glue2.sh", timeout=300)

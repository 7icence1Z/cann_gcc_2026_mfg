# -*- coding: utf-8 -*-
"""解包 A/B 并打印校验信息。"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

BOOT = r"""#!/bin/bash
set +e
R=/workspace/dsh/ab
mkdir -p $R/A $R/B
tar -xf $R/A.tar -C $R/A
tar -xf $R/B.tar -C $R/B
echo "=== A ==="
md5sum $R/A/op_kernel/radius.cpp $R/A/op_host/radius.cpp $R/A/op_kernel/tiling_key_radius.h
echo "=== B ==="
md5sum $R/B/op_kernel/radius.cpp $R/B/op_host/radius.cpp $R/B/op_kernel/tiling_key_radius.h
echo "=== B SEL ==="
grep -n "SEL(DT_X" $R/B/op_kernel/tiling_key_radius.h
echo "=== B host key ==="
grep -n "DT_X = static" $R/B/op_host/radius.cpp
echo "=== sizes ==="
du -sk $R/A $R/B
echo "=== END ==="
"""

_devlab.put_bytes(BOOT.encode(), "/workspace/dsh/ab/boot2.sh")
r = _devlab.sh("bash /workspace/dsh/ab/boot2.sh", timeout=300)
print(r.get("out", ""))
print("rc", r.get("rc"))
if r.get("err"):
    print(r["err"][:800])

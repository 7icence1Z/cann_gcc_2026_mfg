# -*- coding: utf-8 -*-
"""定位 LD_LIBRARY_PATH 为何没生效（不碰 NPU，纯读文件）。"""
import sys

sys.path.insert(0, r"build\route_v552")
import lock

Q = r"""
set +e
I=/workspace/dsh/variants/v561-bare/install
DRV=/workspace/dsh/a2/driver2w
echo "-- file --"
ls -lL $I/op_api/lib/ | head
echo "-- file type --"
file $I/op_api/lib/libcust_opapi.so
echo "-- direct ldd --"
LD_LIBRARY_PATH=$I/op_api/lib ldd $DRV 2>&1 | head -4
echo "-- set_env prints --"
cat $I/vendors/customize/bin/set_env.bash
echo "-- v373 install lib --"
ls -l /workspace/dsh/variants/v373-ntab/install/vendors/customize/op_api/lib | head -4
"""

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    with lock.held("v561-ld"):
        lock.run_script_text(Q, "v561_ld.sh", timeout=300)

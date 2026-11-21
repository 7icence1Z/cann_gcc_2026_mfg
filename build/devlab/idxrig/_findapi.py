import sys
sys.path.insert(0, "build")
import _devlab

A = "/usr/local/Ascend/cann-9.2.1/aarch64-linux/asc/include/basic_api/kernel_operator_sys_var_intf.h"
B = "/usr/local/Ascend/cann-9.2.1/aarch64-linux/asc/impl/basic_api/dav_c220/kernel_operator_sys_var_impl.h"
CMDS = [
    "hostname",
    "ls /workspace/dsh/harness/idxrig",
    "grep -n -B3 -A8 'SystemCycle' " + A,
    "grep -n -B3 -A10 'SystemCycle' " + B,
]
for c in CMDS:
    try:
        r = _devlab.sh(c, timeout=120)
        print("==", c[:70])
        print((r.get("out") or "")[:1600])
        e = (r.get("err") or "")
        if e:
            print("ERR", e[:300])
    except Exception as exc:  # noqa: BLE001
        print("==", c[:70], "FAIL", str(exc)[:300])

# -*- coding: utf-8 -*-
"""手工跑一条 v561-bare 的 driver2w，原样打印（不过 grep），定位为什么 sweep 里零输出。"""
import sys

sys.path.insert(0, r"build\route_v552")
import lock

Q = r"""
set +e
D=/workspace/dsh/route_v561
DRV=/workspace/dsh/a2/driver2w
I=/workspace/dsh/variants/v561-bare/install
TK=/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64
source /usr/local/Ascend/ascend-toolkit/set_env.sh > /dev/null 2>&1
source /workspace/dsh/bin/npu.sh > /dev/null 2>&1
npu_acquire v561probe || { echo NPU_TIMEOUT ; exit 9 ; }
trap 'npu_release' EXIT
echo "-- which driver --"
ls -l $DRV
echo "-- ldd --"
ldd $DRV | head -8
echo "-- run RAWs --"
env VAR_NAME=B VAR_MD5=x OUTBIN=$D/probe.bin \
  LD_LIBRARY_PATH=$I/op_api/lib:$TK:$LD_LIBRARY_PATH \
  ASCEND_CUSTOM_OPP_PATH=$I/vendors/customize \
  $DRV 1 8 8 2 100.0 20 $D/fx1 fp32
echo "rc=$?"
echo "-- outbin --"
ls -l $D/probe.bin
"""

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    with lock.held("v561-probe"):
        lock.run_script_text(Q, "v561_probe.sh", timeout=600)

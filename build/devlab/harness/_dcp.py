import sys, pathlib
sys.path.insert(0, str(pathlib.Path("build").resolve()))
import _devlab

cmd = (
    "A=/usr/local/Ascend/cann-9.2.1/aarch64-linux\n"
    "H=$A/asc/impl/basic_api/kernel_operator_data_copy_intf_impl.h\n"
    "ls -l $H\n"
    "grep -n 'void DataCopyPad' $H | head -20\n"
    "echo ---\n"
    "sed -n '1440,1460p;1640,1660p' $H\n"
)
r = _devlab.sh(cmd, timeout=120)
print(r.get("out", ""))
print("ERR", str(r.get("err", ""))[:300])

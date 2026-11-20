# -*- coding: utf-8 -*-
"""上传 coldab.cpp，编译 A/B 两个二进制，打印内核产物，然后做派发冒烟。"""
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

SRC = ROOT / "build" / "devlab" / "ab" / "coldab.cpp"
R = "/workspace/dsh/ab"

PREP = r"""#!/bin/bash
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
R=/workspace/dsh/ab
for T in A B ; do
  I=$R/install$T/vendors/custom
  g++ -O2 -std=c++17 -ffp-contract=off $R/coldab.cpp -o $R/coldab_$T \
      -I$AH/include -I$I/op_api/include \
      -L$I/op_api/lib -L$AH/lib64 \
      -lcust_opapi -lnnopbase -lascendcl \
      -Wl,-rpath,$I/op_api/lib -Wl,-rpath,$AH/lib64 2>&1 | head -25
  echo "$T bin=$(stat -c %s $R/coldab_$T 2>/dev/null || echo NONE) B"
done
echo "===== kernel artifacts ====="
for T in A B ; do
  echo "----- $T -----"
  find $R/install$T -name "*.o" | head -10
  find $R/install$T -name "*.json" -path "*kernel*" | head -10
  du -sk $R/install$T/vendors/custom
done
echo "===== PREP DONE ====="
"""

SMOKE = r"""#!/bin/bash
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
R=/workspace/dsh/ab
MD5=$1
for T in A B ; do
  I=$R/install$T/vendors/custom
  for F in 0 1 ; do
    echo "===== $T fp16=$F ====="
    LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH \
    ASCEND_CUSTOM_OPP_PATH=$I:$ASCEND_CUSTOM_OPP_PATH \
      timeout 300 $R/coldab_$T $T $MD5 $F 75 32 1024 40
    echo "rc=$?"
  done
done
echo "===== SMOKE DONE ====="
"""


def up(local, remote, tries=4):
    raw = pathlib.Path(local).read_bytes()
    for i in range(tries):
        try:
            _devlab.put_bytes(raw, remote)
            return True
        except Exception as e:
            print("  put retry %d: %s" % (i, type(e).__name__))
            time.sleep(4)
    raise SystemExit("upload failed: " + remote)


def run_sh(script_text, remote, timeout, args=""):
    up_text = pathlib.Path(str(ROOT / "build" / "_tmp_last.sh"))
    up_text.write_text(script_text, encoding="utf-8", newline="\n")
    for i in range(4):
        try:
            _devlab.put_bytes(script_text.encode(), remote)
            r = _devlab.sh("bash %s %s" % (remote, args), timeout=timeout)
            return r
        except Exception as e:
            print("  sh retry %d: %s" % (i, type(e).__name__))
            time.sleep(5)
    raise SystemExit("run failed: " + remote)


print("upload coldab.cpp ...", len(SRC.read_bytes()), "B")
up(SRC, R + "/coldab.cpp")
r = run_sh(PREP, R + "/prep.sh", 900)
print(r.get("out", ""))
if r.get("err"):
    print("--- stderr ---")
    print(r["err"][:1500])

# -*- coding: utf-8 -*-
"""在千域云上**脱离 SSH 会话**跑一个包：安装 + 指定 fixture 的 driver27 对拍。
用法: python -X utf8 -B build\\cloud24_devrun.py v774-api32 "6000 64 20000 2 c4_fp32_20000_6000_64_0.126 fp32"
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path("build").resolve()))
import cloud24_ssh as ssh  # noqa: E402

ver = sys.argv[1]
shape = sys.argv[2]
m, k, n, d, bench, dt = shape.split()

script = f"""set -eo pipefail
V=/root/rb/inst/{ver}
mkdir -p "$V/logs"
export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:/usr/local/Ascend/driver/lib64/driver
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
echo "[1/3] install"
if ! test -f "$V/install/vendors/customize/op_api/lib/libcust_opapi.so"; then
    run=$(find "$V/proj/build_out" -maxdepth 1 -name '*.run' -print -quit)
    flock /root/rb/ab24-device.lock bash "$run" --quiet --nox11 --install-path="$V/install" >"$V/logs/install.log" 2>&1
fi
I=$V/install/vendors/customize
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$LD_LIBRARY_PATH
B=/root/rb/bins/{bench}
echo "[2/3] r=$(cat $B/r.txt 2>/dev/null)"
echo "[3/3] driver27 {m} {k} {n} {d} $(cat $B/r.txt) 3 $B {dt}"
flock /root/rb/ab24-device.lock timeout 300 /root/rb/bin/driver27 {m} {k} {n} {d} $(cat $B/r.txt) 3 "$B" {dt}
echo "DEV_RC=$?"
"""

Path("build/_devrun.sh").write_text(script, encoding="utf-8", newline="\n")
remote = f"/root/rb/inst/{ver}/devrun.sh"
rc, out, err = ssh.run(f"cat > {remote} <<'EOS'\n{script}\nEOS\necho uploaded", 120)
print(rc, out.strip()[:200], err.strip()[:200])
launch = (f"cd /root/rb/inst/{ver} && setsid nohup bash devrun.sh > run.out 2>&1 </dev/null & "
          f"sleep 1; echo launched")
rc, out, err = ssh.run(launch, 120)
print(rc, out.strip()[:200])

for i in range(40):
    time.sleep(20)
    rc, out, err = ssh.run(f"tail -c 1500 /root/rb/inst/{ver}/run.out 2>/dev/null; echo; "
                           f"grep -c DEV_RC /root/rb/inst/{ver}/run.out 2>/dev/null || true", 120)
    txt = out
    print(f"--- poll {i} ---")
    print(txt[-1200:])
    if "DEV_RC=" in txt:
        break

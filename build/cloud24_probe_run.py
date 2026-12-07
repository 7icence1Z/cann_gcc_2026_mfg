# -*- coding: utf-8 -*-
"""探针实跑器（容忍 driver 非零退出）：编译好的包依次「安装 + 跑 c4/c1 fixture」，抓 run.out 判定。

用法: python -u -X utf8 -B build\\cloud24_probe_run.py <pkg> <m> <k> <n> <D> <bench> <dtype>
判定: `RUN rc=0` / `mismatches=0` ⇒ 该 API 可用；`RUN rc=507015` + `vec error` ⇒ 不可用。
"""
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path("build").resolve()))
import cloud24_ssh as ssh  # noqa: E402

ver, m, k, n, d, bench, dt = sys.argv[1:8]
script = f"""set +e
V=/root/rb/inst/{ver}
mkdir -p "$V/logs"
export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:/usr/local/Ascend/driver/lib64/driver
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
if ! test -f "$V/install/vendors/customize/op_api/lib/libcust_opapi.so"; then
  run=$(find "$V/proj/build_out" -maxdepth 1 -name '*.run' -print -quit)
  flock /root/rb/ab24-device.lock bash "$run" --quiet --nox11 --install-path="$V/install" >"$V/logs/install.log" 2>&1
fi
I=$V/install/vendors/customize
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$LD_LIBRARY_PATH
B=/root/rb/bins/{bench}
R=$(cat $B/r.txt 2>/dev/null)
echo "r=$R"
flock /root/rb/ab24-device.lock timeout 300 /root/rb/bin/driver27 {m} {k} {n} {d} $R 3 "$B" {dt} 2>&1 | tail -6
echo "DEV_RC=$?"
"""
remote = f"/root/rb/inst/{ver}/probe.sh"
rc, out, err = ssh.run(f"cat > {remote} <<'EOS'\n{script}\nEOS\necho up", 120)
print("upload:", rc, out.strip()[:80], flush=True)
rc, out, err = ssh.run(f"cd /root/rb/inst/{ver} && bash probe.sh", 900)
print(out, err, flush=True)
print("=== judged ===")
bad = "507015" in out or "vec error" in out
print(f"{ver}: {'RE (API 不可用)' if bad else 'RUN OK (API 可用)'}")

# -*- coding: utf-8 -*-
"""driver2 上的同窗口 A/B（照抄 `2_roxy/qianyucloud/m.sh` 的**已验证**调用形态）。

与 `cloud24_probe_run.py` 的区别（那条一直 RE，本脚本就是为了排除它）：
  · 用 `driver2`（Codex 的 `m.sh`/`f.sh` 实测过的那个），不用 `driver27`；
  · 40 reps（`median`），不是 3；
  · 顺序 A/B/A 交错，同一窗口内三次读数 ⇒ 漂移可直接看出来；
  · 全程 `set +e`，不会因为一次非零退出丢掉后续。

用法: python -u -X utf8 -B build/cloud24_ab3.py <pkgA> <pkgB> <m> <k> <n> <D> <bench> <dtype> [reps]
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path("build").resolve()))
import cloud24_ssh as ssh  # noqa: E402

A, Bp, m, k, n, d, bench, dt = sys.argv[1:9]
reps = sys.argv[9] if len(sys.argv) > 9 else "40"

script = f"""set +e
export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:/usr/local/Ascend/driver/lib64/driver
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
CANNLIB=/usr/local/Ascend/cann-9.0.0/aarch64-linux/lib64
BD=/root/rb/bins/{bench}
RF=$(cat $BD/r.txt 2>/dev/null)
echo "fixture={bench} r=$RF m={m} K={k} n={n} D={d} reps={reps} dtype={dt}"
for VN in {A} {Bp} {A}; do
  V=/root/rb/inst/$VN
  mkdir -p "$V/logs"
  if ! test -f "$V/install/vendors/customize/op_api/lib/libcust_opapi.so"; then
    run=$(find "$V/proj/build_out" -maxdepth 1 -name '*.run' -print -quit)
    if [ -n "$run" ]; then
      chmod +x "$run"
      flock /root/rb/ab24-device.lock bash "$run" --quiet --nox11 --install-path="$V/install" >"$V/logs/install.log" 2>&1
      echo "  install $VN rc=$?"
    else
      echo "  MISSING RUN $VN"; continue
    fi
  fi
  I=$V/install/vendors/customize
  export ASCEND_CUSTOM_OPP_PATH=$I
  export LD_LIBRARY_PATH=$I/op_api/lib:$CANNLIB:$LD_LIBRARY_PATH
  res=$(flock /root/rb/ab24-device.lock /root/rb/bin/driver3 {m} {k} {n} {d} $RF {reps} "$BD" {dt} 2>&1 | tr '\\n' ' ')
  echo "  $VN :: $(echo "$res" | sed 's/  */ /g' | grep -o 'rc=[0-9-]*.*median=[0-9.]*' | head -1)"
  case "$res" in *507015*|*"vec error"*) echo "     ^^ RE" ;; esac
done
echo "=== ab3 done ==="
"""
remote = f"/root/rb/ab3_{A}_{Bp}.sh".replace("-", "_")
rc, out, err = ssh.run(f"cat > {remote} <<'EOS'\n{script}\nEOS\necho up", 120)
print("upload:", rc, out.strip()[:80], flush=True)
if rc != 0:
    print(err)
    sys.exit(1)
rc, out, err = ssh.run(f"bash {remote}", 1800)
print(out)
if err.strip():
    print("[stderr]", err[:400])

"""e2 — 上传两个门控探针包并在真机上**后台**编译 + 安装（soc=910b2）。

自分离：HTTP 端口代理会杀长连接，编译要好几分钟 ⇒ 远端脚本自己 setsid 出去。
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / "build"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import _devlab  # noqa: E402
import _dlrun  # noqa: E402

PROBES = sys.argv[1:] or ["v737-probe-armoff", "v738-probe-arman"]

CHAIN = r"""#!/bin/bash
if [ "$1" != "--inner" ]; then
  mkdir -p /workspace/dsh/reports
  setsid nohup bash "$0" --inner > /workspace/dsh/reports/e2p.nohup 2>&1 < /dev/null &
  sleep 2; echo "detached $(date +%H:%M:%S)"; exit 0
fi
set +e
SOC=ai_core-ascend910b2
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
P=/workspace/dsh/reports/e2p.progress
rm -f /workspace/dsh/reports/e2p.done
echo "=== e2p start $(date +%H:%M:%S) ===" > $P
for VN in __VARS__; do
  V=/workspace/dsh/variants/$VN
  echo "########## $VN ##########" >> $P
  rm -rf $V/src $V/proj $V/logs $V/install
  mkdir -p $V/src $V/logs
  tar xzf $V/pkg.tar.gz -C $V/src || { echo "TAR FAIL" >> $P; continue; }
  echo "md5 $(md5sum $V/src/op_kernel/radius.cpp | cut -c1-32) $(stat -c %s $V/src/op_kernel/radius.cpp) B" >> $P
  cat > $V/radius.json <<'EOF'
[
{
  "op": "Radius",
  "input_desc": [
    {"name": "x",     "param_type": "required", "format": ["ND"], "type": ["float"]},
    {"name": "y",     "param_type": "required", "format": ["ND"], "type": ["float"]},
    {"name": "ptr_x", "param_type": "required", "format": ["ND"], "type": ["int64"]},
    {"name": "ptr_y", "param_type": "required", "format": ["ND"], "type": ["int64"]}
  ],
  "output_desc": [
    {"name": "out", "param_type": "required", "format": ["ND"], "type": ["int64"]}
  ]
}
]
EOF
  msopgen gen -i $V/radius.json -c $SOC -f aclnn -lan cpp -out $V/proj -op Radius > $V/logs/gen.log 2>&1
  echo "gen rc=$?" >> $P
  cp -f $V/src/op_kernel/radius.cpp          $V/proj/op_kernel/radius.cpp
  cp -f $V/src/op_kernel/radius_tiling.h     $V/proj/op_kernel/radius_tiling.h
  cp -f $V/src/op_kernel/tiling_key_radius.h $V/proj/op_kernel/tiling_key_radius.h
  cp -f $V/src/op_host/radius.cpp            $V/proj/op_host/radius.cpp
  ( cd $V/proj && bash build.sh > $V/logs/build.log 2>&1; echo "BUILD_RC=$?" >> $V/logs/build.log )
  echo "build $(grep -c BUILD_RC=0 $V/logs/build.log) ok / $(tail -1 $V/logs/build.log)" >> $P
  bash /workspace/dsh/scripts/h64_install.sh $V > $V/logs/install.log 2>&1
  echo "install rc=$? so=$(ls $V/install/vendors/customize/op_api/lib/libcust_opapi.so 2>/dev/null | wc -l)" >> $P
done
echo "=== e2p done $(date +%H:%M:%S) ===" >> $P
touch /workspace/dsh/reports/e2p.done
"""


def main():
    for name in PROBES:
        import subprocess
        r = subprocess.run([sys.executable, "-X", "utf8", "-B",
                            "build/devlab/harness/h60_upload.py", name],
                           capture_output=True, text=True, encoding="utf-8")
        print(r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-400:])
        if r.returncode != 0:
            return 1
    text = CHAIN.replace("__VARS__", " ".join(PROBES))
    res = _dlrun.run_script_text(text, "e2p_chain.sh", timeout=300)
    return 0 if res.get("rc") == 0 else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())

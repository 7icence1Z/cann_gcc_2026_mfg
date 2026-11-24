"""把云机（910B2, CANN 9.0.0）搭成第二个测量台：
   1) 上传 h70 的 driver2.cpp/oracle3.py 生成脚本（路径改到 /root/rb）
   2) 上传一个变体包（4 个文件）
   3) 拉起自分离的 boot.sh：msopgen gen → build.sh → 安装到私有 opp 目录
   用法：python -X utf8 -B 2_roxy/qianyucloud/setup.py v735-qcells-ncby-n
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path("2_roxy/qianyucloud").resolve()))
import np  # noqa: E402

ROOT = "/root/rb"
AH = "/usr/local/Ascend/cann-9.0.0/aarch64-linux"


def patched_mkdriver(first_variant):
    src = pathlib.Path("build/devlab/harness/h70_shared_driver.sh").read_text(encoding="utf-8")
    src = src.replace("S=/workspace/dsh/bin", "S=%s/bin" % ROOT)
    src = src.replace("AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux", "AH=%s" % AH)
    src = src.replace("LINKLIB=/workspace/dsh/variants/v373-ntab/install/vendors/customize/op_api/lib",
                      "LINKLIB=%s/inst/%s/install/vendors/customize/op_api/lib" % (ROOT, first_variant))
    assert "/workspace/dsh" not in src, "还有残留的 devlab 路径"
    return src


BOOT = r"""#!/bin/bash
if [ "$1" != "--inner" ]; then
  mkdir -p __ROOT__/reports __ROOT__/bins
  setsid nohup bash "$0" --inner > __ROOT__/reports/boot.nohup 2>&1 < /dev/null &
  sleep 2; echo "detached boot"; exit 0
fi
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
AH=__AH__
P=__ROOT__/reports/boot.progress
mkdir -p __ROOT__/reports __ROOT__/bins
echo "=== boot start $(date +%H:%M:%S) ===" > $P
VN=__VN__
V=__ROOT__/inst/$VN
rm -rf $V/proj $V/logs $V/install
mkdir -p $V/logs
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
echo "msopgen: $($AH/bin/msopgen gen -i $V/radius.json -c ai_core-ascend910b2 -f aclnn -lan cpp -out $V/proj -op Radius 2>&1 | tail -2)"
echo "gen rc=$? (proj=$(ls -d $V/proj 2>/dev/null))" >> $P
cp -f $V/src/op_kernel/radius.cpp          $V/proj/op_kernel/radius.cpp
cp -f $V/src/op_kernel/radius_tiling.h     $V/proj/op_kernel/radius_tiling.h
cp -f $V/src/op_kernel/tiling_key_radius.h $V/proj/op_kernel/tiling_key_radius.h
cp -f $V/src/op_host/radius.cpp            $V/proj/op_host/radius.cpp
( cd $V/proj && bash build.sh > $V/logs/build.log 2>&1; echo "BUILD_RC=$?" >> $V/logs/build.log )
echo "build $(grep -c 'BUILD_RC=0' $V/logs/build.log) ok / $(tail -1 $V/logs/build.log)" >> $P
RUN=$(ls $V/proj/build_out/custom_opp_openEuler_aarch64.run 2>/dev/null)
if [ -n "$RUN" ]; then
  chmod +x "$RUN"
  "$RUN" --quiet --nox11 --install-path=$V/install > $V/logs/install.log 2>&1
  echo "install rc=$? so=$(ls $V/install/vendors/customize/op_api/lib/libcust_opapi.so 2>/dev/null | wc -l)" >> $P
else
  echo "NO RUN PACKAGE" >> $P
fi
echo "=== boot done $(date +%H:%M:%S) ===" >> $P
touch __ROOT__/reports/boot.done
"""


def main():
    pkg = sys.argv[1]
    src = pathlib.Path("ops/radius") / pkg
    files = ["op_kernel/radius.cpp", "op_kernel/radius_tiling.h",
             "op_kernel/tiling_key_radius.h", "op_host/radius.cpp"]
    cli = np.open_ssh()
    sftp = cli.open_sftp()

    def put_bytes(data, remote):
        import io
        sftp.putfo(io.BytesIO(data), remote)

    # 远端目录
    for d in ("reports", "bin", "bins", "inst"):
        try:
            sftp.mkdir("%s/%s" % (ROOT, d))
        except IOError:
            pass
    vdir = "%s/inst/%s/src" % (ROOT, pkg)
    for sub in ("op_kernel", "op_host"):
        p = "%s/%s" % (vdir, sub)
        parts = p.split("/")
        acc = ""
        for part in parts[1:]:
            acc += "/" + part
            try:
                sftp.mkdir(acc)
            except IOError:
                pass
    for f in files:
        data = (src / f).read_bytes()
        assert b"\r\n" not in data, f
        put_bytes(data, "%s/%s" % (vdir, f))
        print("  put %s %d B" % (f, len(data)))

    put_bytes(patched_mkdriver(pkg).encode("utf-8"), "%s/mkdriver.sh" % ROOT)
    boot = (BOOT.replace("__ROOT__", ROOT).replace("__AH__", AH).replace("__VN__", pkg))
    put_bytes(boot.encode("utf-8"), "%s/boot.sh" % ROOT)
    print("  put boot.sh + mkdriver.sh")
    sftp.close()
    cli.close()

    rc, out, err = np.run("bash %s/boot.sh" % ROOT, 120)
    print(out.strip(), err.strip()[:200], "rc=%d" % rc)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()

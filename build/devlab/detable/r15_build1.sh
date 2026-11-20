#!/bin/bash
# r15 — 单包/多包 build + 私有安装（自脱离）。用法：VS="v380-cvixed" bash r15_build1.sh
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
VS=${VS:-v380-cvixed}
TAG=r15

for v in $VS; do
  V=/workspace/dsh/variants/$v
  echo "===== [$v] unpack ====="
  rm -rf $V/src $V/proj $V/logs
  mkdir -p $V/src $V/logs
  if [ ! -s $V/pkg.tar.gz ]; then echo "MISSING pkg.tar.gz for $v"; continue; fi
  tar xzf $V/pkg.tar.gz -C $V/src
  echo "  files:"; find $V/src -type f | sed 's/^/    /'
  md5sum $V/src/op_kernel/radius.cpp $V/src/op_host/radius.cpp | tee $V/MD5.txt
  echo "  CR count (must be 0): $(grep -c $'\r' $V/src/op_kernel/radius.cpp)"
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
  msopgen gen -i $V/radius.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out $V/proj -op Radius > $V/logs/gen.log 2>&1
  echo "  gen rc=$? :: $(tail -1 $V/logs/gen.log)"
  cp -f $V/src/op_kernel/radius.cpp          $V/proj/op_kernel/radius.cpp
  cp -f $V/src/op_kernel/radius_tiling.h     $V/proj/op_kernel/radius_tiling.h
  cp -f $V/src/op_kernel/tiling_key_radius.h $V/proj/op_kernel/tiling_key_radius.h
  cp -f $V/src/op_host/radius.cpp            $V/proj/op_host/radius.cpp
  stat -c '  %n %s B' $V/proj/op_kernel/radius.cpp $V/proj/op_host/radius.cpp
done

cat > /workspace/dsh/variants/${TAG}_chain.sh <<EOS
#!/bin/bash
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
for v in $VS; do
  V=/workspace/dsh/variants/\$v
  [ -d \$V/proj ] || continue
  ( cd \$V/proj && bash build.sh > \$V/logs/build.log 2>&1 )
  echo "BUILD_RC=\$?" >> \$V/logs/build.log
  echo "\$v build \$(grep -o 'BUILD_RC=[0-9]*' \$V/logs/build.log | tail -1)" >> /workspace/dsh/variants/${TAG}.stamps
  if [ -f \$V/proj/build_out/custom_opp_openEuler_aarch64.run ]; then
    rm -rf \$V/install; mkdir -p \$V/install
    ( cd \$V && ./proj/build_out/custom_opp_openEuler_aarch64.run --quiet --nox11 --install-path=\$V/install > \$V/logs/install.log 2>&1 )
    echo "INSTALL_RC=\$?" >> \$V/logs/install.log
    echo "\$v install \$(grep -o 'INSTALL_RC=[0-9]*' \$V/logs/install.log | tail -1)" >> /workspace/dsh/variants/${TAG}.stamps
    md5sum \$V/install/vendors/customize/op_api/lib/libcust_opapi.so 2>/dev/null | cut -c1-8 >> /workspace/dsh/variants/${TAG}.stamps
  fi
  echo "\$v ALLDONE" >> /workspace/dsh/variants/${TAG}.stamps
done
touch /workspace/dsh/variants/${TAG}.done
EOS
chmod +x /workspace/dsh/variants/${TAG}_chain.sh
rm -f /workspace/dsh/variants/${TAG}.stamps /workspace/dsh/variants/${TAG}.done
setsid nohup bash /workspace/dsh/variants/${TAG}_chain.sh > /workspace/dsh/variants/${TAG}.nohup 2>&1 < /dev/null &
sleep 2
echo "launched chain: /workspace/dsh/variants/${TAG}_chain.sh"

#!/bin/bash
# e2 — E2 真机 median A/B 第一步：解包 + msopgen gen + 铺我们 4 个文件 + 后台编译。
# 与 h61_build_real.sh 的唯一差别：soc 用 **910b2**（本机 npu-smi 报 910B2），h61 写死 910b3。
set +e
V=/workspace/dsh/variants/v735-qcells-ncby-n
SOC=ai_core-ascend910b2
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null

echo "===== 1. unpack ====="
rm -rf $V/src $V/proj $V/logs $V/install $V/run $V/MD5.txt
mkdir -p $V/src $V/logs
tar xzf $V/pkg.tar.gz -C $V/src
echo "tar rc=$?"
find $V/src -type f | sort
md5sum $V/src/op_kernel/radius.cpp | tee $V/MD5.txt

echo
echo "===== 2. IR json + msopgen gen (soc=$SOC) ====="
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
echo "gen rc=$?"
tail -6 $V/logs/gen.log
find $V/proj -maxdepth 2 -type f 2>/dev/null | sort | head -12

echo
echo "===== 3. install repo sources over scaffold ====="
cp -f $V/src/op_kernel/radius.cpp           $V/proj/op_kernel/radius.cpp
cp -f $V/src/op_kernel/radius_tiling.h      $V/proj/op_kernel/radius_tiling.h
cp -f $V/src/op_kernel/tiling_key_radius.h  $V/proj/op_kernel/tiling_key_radius.h
cp -f $V/src/op_host/radius.cpp             $V/proj/op_host/radius.cpp
for f in op_kernel/radius.cpp op_kernel/radius_tiling.h op_kernel/tiling_key_radius.h op_host/radius.cpp; do
  echo "  $f  $(stat -c %s $V/proj/$f 2>/dev/null) B"
done
ls $V/proj/build.sh 2>/dev/null || echo "!! no build.sh in proj"

echo
echo "===== 4. launch build detached ====="
rm -f $V/logs/build.log $V/logs/build.done
cat > $V/launch_build.sh <<EOS
#!/bin/bash
V=$V
cd \$V/proj || exit 2
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
bash build.sh > \$V/logs/build.log 2>&1
echo "BUILD_RC=\$?" >> \$V/logs/build.log
find \$V/proj -name 'custom_opp_*.run' >> \$V/logs/build.log 2>&1
touch \$V/logs/build.done
EOS
chmod +x $V/launch_build.sh
setsid nohup bash $V/launch_build.sh > $V/logs/nohup.log 2>&1 < /dev/null &
sleep 4
echo "launched"
ls -l $V/logs/

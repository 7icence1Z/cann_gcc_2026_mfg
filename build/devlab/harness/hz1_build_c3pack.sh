#!/bin/bash
# hz1 — build v379-c3pack: unpack -> msopgen gen -> drop in the 4 repo files -> launch build.sh detached.
set +e
V=/workspace/dsh/variants/v379-c3pack
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null

echo "===== 1. unpack ====="
rm -rf $V/src $V/proj $V/logs
mkdir -p $V/src $V/logs
tar xzf $V/pkg.tar.gz -C $V/src
echo "tar rc=$?"
find $V/src -type f | sort
echo "--- md5 of op_kernel/radius.cpp (must match local BFB6090961B74AD286FBCF5FCD1D82A7) ---"
md5sum $V/src/op_kernel/radius.cpp | tee $V/MD5.txt
echo "--- cr check (must be 0) ---"
grep -c $'\r' $V/src/op_kernel/radius.cpp

echo
echo "===== 2. IR json + msopgen gen ====="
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
echo "gen rc=$?"
tail -3 $V/logs/gen.log

echo
echo "===== 3. copy the repo's 4 files over the scaffold ====="
cp -f $V/src/op_kernel/radius.cpp          $V/proj/op_kernel/radius.cpp
cp -f $V/src/op_kernel/radius_tiling.h     $V/proj/op_kernel/radius_tiling.h
cp -f $V/src/op_kernel/tiling_key_radius.h $V/proj/op_kernel/tiling_key_radius.h
cp -f $V/src/op_host/radius.cpp            $V/proj/op_host/radius.cpp
for f in op_kernel/radius.cpp op_kernel/radius_tiling.h op_kernel/tiling_key_radius.h op_host/radius.cpp; do
  echo "  $f  $(stat -c %s $V/proj/$f) B"
done

echo
echo "===== 4. launch build.sh detached ====="
rm -f $V/logs/build.log $V/logs/build.done
cat > $V/launch_build.sh <<'EOS'
#!/bin/bash
V=/workspace/dsh/variants/v379-c3pack
cd $V/proj || exit 2
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
bash build.sh > $V/logs/build.log 2>&1
echo "BUILD_RC=$?" >> $V/logs/build.log
find $V/proj -name 'custom_opp_*.run' >> $V/logs/build.log 2>&1
touch $V/logs/build.done
EOS
chmod +x $V/launch_build.sh
setsid nohup bash $V/launch_build.sh > $V/logs/nohup.log 2>&1 < /dev/null &
sleep 3
echo "launched"

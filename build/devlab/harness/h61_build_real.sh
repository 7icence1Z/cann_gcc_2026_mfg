#!/bin/bash
# h61 — build the REAL kernel package (v373-ntab) into /workspace/dsh/variants/<name>.
# Stage 1 of 2: unpack + msopgen gen + drop in the repo's 4 files + launch build.sh detached.
# The build takes minutes and the port proxy kills long HTTP calls, so it runs under setsid.
set +e
V=${VAR_ROOT:-/workspace/dsh/variants/v373-ntab}
NAME=$(basename "$V")
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux

echo "===== 1. unpack ====="
rm -rf $V/src $V/proj $V/logs
mkdir -p $V/src $V/logs
tar xzf $V/pkg.tar.gz -C $V/src
echo "tar rc=$?"
find $V/src -type f | sort
echo "--- md5 of op_kernel/radius.cpp ---"
md5sum $V/src/op_kernel/radius.cpp | tee $V/MD5.txt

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
tail -5 $V/logs/gen.log
echo "--- generated layout ---"
find $V/proj -maxdepth 2 -type f | sort

echo
echo "===== 3. install the repo's sources over the scaffold ====="
cp -f $V/src/op_kernel/radius.cpp        $V/proj/op_kernel/radius.cpp
cp -f $V/src/op_kernel/radius_tiling.h   $V/proj/op_kernel/radius_tiling.h
cp -f $V/src/op_kernel/tiling_key_radius.h $V/proj/op_kernel/tiling_key_radius.h
cp -f $V/src/op_host/radius.cpp          $V/proj/op_host/radius.cpp
for f in op_kernel/radius.cpp op_kernel/radius_tiling.h op_kernel/tiling_key_radius.h op_host/radius.cpp; do
  echo "  $f  $(stat -c %s $V/proj/$f) B  $(md5sum $V/proj/$f | cut -c1-32)"
done

echo
echo "===== 4. launch build.sh detached ====="
rm -f $V/logs/build.log $V/logs/build.done
cat > $V/launch_build.sh <<'EOS'
#!/bin/bash
V=__V__
cd $V/proj || exit 2
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
bash build.sh > $V/logs/build.log 2>&1
echo "BUILD_RC=$?" >> $V/logs/build.log
find $V/proj -name 'custom_opp_*.run' >> $V/logs/build.log 2>&1
touch $V/logs/build.done
EOS
sed -i "s|__V__|$V|" $V/launch_build.sh
chmod +x $V/launch_build.sh
setsid nohup bash $V/launch_build.sh > $V/logs/nohup.log 2>&1 < /dev/null &
sleep 3
echo "launched pid=$!"
ls -l $V/logs/

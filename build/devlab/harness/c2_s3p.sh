#!/bin/bash
# c2 — build + install the S2 package (v378-s3p) as variant "s3p".  Detached-friendly.
# The tarball must already sit at /workspace/dsh/variants/s3p/pkg.tar.gz.
set +e
S=/workspace/dsh/c2
V=/workspace/dsh/variants/s3p
mkdir -p $S/logs
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
: > $S/logs/s3p.progress
echo "===== s3p build start $(date +%H:%M:%S) =====" >> $S/logs/s3p.progress
rm -rf $V/src $V/proj; mkdir -p $V/src
tar xzf $V/pkg.tar.gz -C $V/src || { echo "UNTAR FAIL" >> $S/logs/s3p.progress; touch $S/s3p.build.done; exit 1; }
md5sum $V/src/op_kernel/radius.cpp | tee $V/MD5.txt >> $S/logs/s3p.progress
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
msopgen gen -i $V/radius.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out $V/proj -op Radius > $V/gen.log 2>&1
echo "gen rc=$?" >> $S/logs/s3p.progress
cp -f $V/src/op_kernel/radius.cpp          $V/proj/op_kernel/radius.cpp
cp -f $V/src/op_kernel/radius_tiling.h     $V/proj/op_kernel/radius_tiling.h
cp -f $V/src/op_kernel/tiling_key_radius.h $V/proj/op_kernel/tiling_key_radius.h
cp -f $V/src/op_host/radius.cpp            $V/proj/op_host/radius.cpp
echo "kernel $(stat -c %s $V/proj/op_kernel/radius.cpp) B" >> $S/logs/s3p.progress
( cd $V/proj && bash build.sh ) > $S/logs/build_s3p.log 2>&1
echo "BUILD_RC=$?" >> $S/logs/s3p.progress
RUN=$V/proj/build_out/custom_opp_openEuler_aarch64.run
if [ -f "$RUN" ]; then
  rm -rf $V/install; mkdir -p $V/install
  ( cd $V && "$RUN" --quiet --nox11 --install-path=$V/install ) > $S/logs/install_s3p.log 2>&1
  echo "install rc=$? lib=$(ls -l $V/install/vendors/customize/op_api/lib/libcust_opapi.so 2>/dev/null | awk '{print $5}')" >> $S/logs/s3p.progress
else
  echo "NO RUN FILE" >> $S/logs/s3p.progress
fi
echo "===== s3p end $(date +%H:%M:%S) =====" >> $S/logs/s3p.progress
touch $S/s3p.build.done

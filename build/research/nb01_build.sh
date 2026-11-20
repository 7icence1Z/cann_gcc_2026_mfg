#!/bin/bash
# nb01 — build v381-nb1024 and v381-nb512 from the v373-ntab source tarball with a
#        single-character edit of the NB enum, then launch both build.sh detached.
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
BASE=/workspace/dsh/variants/v373-ntab
echo "== base pkg =="; ls -l $BASE/pkg.tar.gz
echo "== base src md5 expectation: 7cb9b829557423c8f0d011d845853aca =="

for pair in "v381-nb1024 1024 2bebf353e9ca5da33700c8fd2ec67be9" "v381-nb512 512 61d42327b3543aa73ba31a1335378e12"; do
  set -- $pair
  NAME=$1; NBV=$2; WANT=$3
  V=/workspace/dsh/variants/$NAME
  echo
  echo "########## $NAME (NB=$NBV) ##########"
  rm -rf $V/src $V/proj $V/logs
  mkdir -p $V/src $V/logs
  tar xzf $BASE/pkg.tar.gz -C $V/src
  echo "untar rc=$?"
  find $V/src -type f | sort
  echo "-- md5 BEFORE edit:"
  md5sum $V/src/op_kernel/radius.cpp
  sed -i "s/enum { NB = 2048 };/enum { NB = $NBV };/" $V/src/op_kernel/radius.cpp
  echo "-- the edited line:"; grep -n "enum { NB =" $V/src/op_kernel/radius.cpp
  md5sum $V/src/op_kernel/radius.cpp | tee $V/MD5.txt
  M=$(cut -d' ' -f1 $V/MD5.txt)
  if [ "$M" != "$WANT" ]; then echo "!!! MD5 MISMATCH want=$WANT got=$M -> ABORT"; exit 3; fi
  echo "MD5 OK ($M)"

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
  echo "gen rc=$?"; tail -2 $V/logs/gen.log
  cp -f $V/src/op_kernel/radius.cpp          $V/proj/op_kernel/radius.cpp
  cp -f $V/src/op_kernel/radius_tiling.h     $V/proj/op_kernel/radius_tiling.h
  cp -f $V/src/op_kernel/tiling_key_radius.h $V/proj/op_kernel/tiling_key_radius.h
  cp -f $V/src/op_host/radius.cpp            $V/proj/op_host/radius.cpp
  echo "-- proj copies:"; md5sum $V/proj/op_kernel/radius.cpp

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
  echo "launched $NAME at $(date +%H:%M:%S)"
done
sleep 5
echo "== procs =="; ps -eo pid,etime,args | grep -E 'build\.sh|bisheng|make' | grep -v grep | head -8
echo "== load =="; cat /proc/loadavg

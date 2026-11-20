#!/bin/bash
# hzf — 补两刀：① 框架 prologue 之前就 return（切出 launch-only）；
#               ② reps=300 找设备侧地板（min-of-min），确认 15 µs 里的"排队/launch"成分。
set +e
if [ -z "$HZ_INSIDE" ]; then
  setsid nohup env HZ_INSIDE=1 bash /workspace/dsh/scripts/hzf_entry_split.sh \
      > /workspace/dsh/reports/entry_split.nohup 2>&1 < /dev/null &
  sleep 4
  echo "kicked (detached)"
  exit 0
fi
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
S=/workspace/dsh/bin
REP=/workspace/dsh/reports
PY=/usr/local/python3.12.16/bin/python3
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
: > $REP/entry_split.log
exec >> $REP/entry_split.log 2>&1
echo "=== hzf $(date -u +%H:%M:%S) === build p00entry"
BASE=/workspace/dsh/variants/v373-ntab
V=/workspace/dsh/variants/p00entry
rm -rf $V; mkdir -p $V/src $V/logs
cp -r $BASE/src/op_kernel $V/src/op_kernel
cp -r $BASE/src/op_host  $V/src/op_host
$PY - $V/src/op_kernel/radius.cpp <<'EOP'
import io, sys
p = sys.argv[1]
t = io.open(p, encoding='utf-8', newline='').read()
a = '    REGISTER_TILING_DEFAULT(RadiusTilingData);'
assert t.count(a) == 1, t.count(a)
t = t.replace(a, '    return;   // [PROBE p00entry] launch only: before GET_TILING_DATA\n' + a)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('injected p00entry ok')
EOP
cat > $V/radius.json <<'EOF'
[
{ "op": "Radius",
  "input_desc": [
    {"name": "x", "param_type": "required", "format": ["ND"], "type": ["float"]},
    {"name": "y", "param_type": "required", "format": ["ND"], "type": ["float"]},
    {"name": "ptr_x", "param_type": "required", "format": ["ND"], "type": ["int64"]},
    {"name": "ptr_y", "param_type": "required", "format": ["ND"], "type": ["int64"]} ],
  "output_desc": [
    {"name": "out", "param_type": "required", "format": ["ND"], "type": ["int64"]} ] }
]
EOF
md5sum $V/src/op_kernel/radius.cpp | tee $V/MD5.txt
msopgen gen -i $V/radius.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out $V/proj -op Radius > $V/logs/gen.log 2>&1
cp -f $V/src/op_kernel/radius.cpp          $V/proj/op_kernel/radius.cpp
cp -f $V/src/op_kernel/radius_tiling.h     $V/proj/op_kernel/radius_tiling.h
cp -f $V/src/op_kernel/tiling_key_radius.h $V/proj/op_kernel/tiling_key_radius.h
cp -f $V/src/op_host/radius.cpp            $V/proj/op_host/radius.cpp
( cd $V/proj && timeout 900 bash build.sh > $V/logs/build.log 2>&1 ); echo "BUILD_RC=$?"
grep -nE 'error:' $V/logs/build.log | head -3
rm -rf $V/install; mkdir -p $V/install
( cd $V && ./proj/build_out/custom_opp_openEuler_aarch64.run --quiet --nox11 --install-path=$V/install > $V/logs/install.log 2>&1 ); echo "install rc=$?"
o=$(ls $V/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o 2>/dev/null | head -1)
[ -n "$o" ] && echo "obj size=$(stat -c%s $o)"

source $S/npu.sh
npu_acquire probe3b < /dev/null
npu_fp
DT=fp32; DD=3; KK=64; M=33
TSV=$REP/entry_split.tsv; : > $TSV
B=$S/bins/P3_Q2_m33; R=$(cat $B/r.txt)
execu() {  # arm reps tag
  local arm=$1 rp=$2 tag=$3 V=/workspace/dsh/variants/$1
  local I=$V/install/vendors/customize MD=$(cut -d' ' -f1 $V/MD5.txt | head -1)
  local o
  o=$(VAR_NAME=$arm VAR_MD5=$MD ASCEND_CUSTOM_OPP_PATH=$I LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
      timeout 900 $S/driver2 $M $KK 1024 $DD $R $rp $B $DT 2>&1)
  echo "  $tag $arm reps=$rp $(echo "$o" | grep -o 'TIMING.*')"
  echo -e "$tag\t$arm\t$rp\t$(echo "$o"|sed -n 's/.*median=\([0-9.]*\).*/\1/p')\t$(echo "$o"|sed -n 's/.*median=[0-9.]* min=\([0-9.]*\).*/\1/p')\t$(echo "$o"|sed -n 's/.*max=\([0-9.]*\).*/\1/p')" >> $TSV
  echo "$o" | grep -iE '507035|EZ9999|aivec' | head -1
  npu_fp
}
echo; echo "### A: 三刀并列（reps=30，5 轮）"
for rd in 1 2 3 4 5; do for a in p00entry p0proc ret0; do execu $a 30 A; done; done
echo; echo "### B: 长抽（reps=300）找地板"
for a in p00entry ret0; do execu $a 300 B; done
npu_release
echo "=== 汇总 ==="
awk -F'\t' '{k=$1" "$2; s[k]+=$4; n[k]++; m[k]+=$5} END{for(k in s) printf "%-28s med=%.3f min=%.3f (n=%d)\n",k,s[k]/n[k],m[k]/n[k],n[k]}' $TSV | sort
echo "=== hzf done $(date -u +%H:%M:%S) ==="
touch $REP/entry_split.done

#!/bin/bash
# hzh — 建 5 个新探针臂（只为 Q2 五刀）：ptil / ptiny / pgath / pgmask / pwrite
set +e
if [ -z "$HZ_INSIDE" ]; then
  setsid nohup env HZ_INSIDE=1 bash /workspace/dsh/scripts/hzh_build5.sh \
      > /workspace/dsh/reports/build5.nohup 2>&1 < /dev/null &
  sleep 3; echo "kicked (detached)"; exit 0
fi
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
REP=/workspace/dsh/reports
PY=/usr/local/python3.12.16/bin/python3
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
: > $REP/build5.log; exec >> $REP/build5.log 2>&1
BASE=/workspace/dsh/variants/v373-ntab
echo "=== hzh build5 $(date -u +%H:%M:%S) ==="

# 通用：拷基线源码
prep() {
  V=/workspace/dsh/variants/$1; rm -rf $V; mkdir -p $V/src $V/logs
  cp -r $BASE/src/op_kernel $V/src/op_kernel; cp -r $BASE/src/op_host $V/src/op_host
}
# 通用：注入 + 构建 + 安装
finish() {
  V=/workspace/dsh/variants/$1
  md5sum $V/src/op_kernel/radius.cpp | tee $V/MD5.txt
  msopgen gen -i $V/radius.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out $V/proj -op Radius > $V/logs/gen.log 2>&1
  cp -f $V/src/op_kernel/radius.cpp          $V/proj/op_kernel/radius.cpp
  cp -f $V/src/op_kernel/radius_tiling.h     $V/proj/op_kernel/radius_tiling.h
  cp -f $V/src/op_kernel/tiling_key_radius.h $V/proj/op_kernel/tiling_key_radius.h
  cp -f $V/src/op_host/radius.cpp            $V/proj/op_host/radius.cpp
  ( cd $V/proj && timeout 900 bash build.sh > $V/logs/build.log 2>&1 ); echo "  BUILD_RC=$?"
  grep -nE 'error:' $V/logs/build.log | head -3
  rm -rf $V/install; mkdir -p $V/install
  ( cd $V && ./proj/build_out/custom_opp_openEuler_aarch64.run --quiet --nox11 --install-path=$V/install > $V/logs/install.log 2>&1 ); echo "  install rc=$?"
  local o=$(ls $V/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o 2>/dev/null | head -1)
  [ -n "$o" ] && echo "  obj=$(stat -c%s $o)"
}
JSON='[
{ "op": "Radius",
  "input_desc": [
    {"name": "x", "param_type": "required", "format": ["ND"], "type": ["float"]},
    {"name": "y", "param_type": "required", "format": ["ND"], "type": ["float"]},
    {"name": "ptr_x", "param_type": "required", "format": ["ND"], "type": ["int64"]},
    {"name": "ptr_y", "param_type": "required", "format": ["ND"], "type": ["int64"]} ],
  "output_desc": [
    {"name": "out", "param_type": "required", "format": ["ND"], "type": ["int64"]} ] }
]'

# ---- ptil: tiling DMA 之后、Init 之前 return ----
prep ptil; echo "$JSON" > /workspace/dsh/variants/ptil/radius.json
echo "################## ptil ##################"
$PY - /workspace/dsh/variants/ptil/src/op_kernel/radius.cpp ptil '    KernelRadius<DT_X> op;' <<'EOP'
import io,sys,re
p,tag,anchor=sys.argv[1],sys.argv[2],sys.argv[3]
t=io.open(p,encoding='utf-8',newline='').read()
pat=re.compile(r'^([ \t]*)'+re.escape(anchor)+r'$',re.M)
n=len(pat.findall(t)); assert n==1,(tag,n)
t=pat.sub(lambda m:'%sreturn;   // [PROBE %s]\n%s%s'%(m.group(1),tag,m.group(1),anchor),t)
io.open(p,'w',encoding='utf-8',newline='\n').write(t); print('  injected',tag,'ok')
EOP
finish ptil

# ---- ptiny: 8 B 哑 tiling 结构 + return ----
prep ptiny; echo "$JSON" > /workspace/dsh/variants/ptiny/radius.json
echo "################## ptiny ##################"
$PY - /workspace/dsh/variants/ptiny/src/op_kernel/radius.cpp <<'EOP'
import io,sys
p=sys.argv[1]
t=io.open(p,encoding='utf-8',newline='').read()
sig='template <typename DT_X>\n__global__ __aicore__ void radius('
assert t.count(sig)==1, t.count(sig)
t=t.replace(sig,'struct RadiusTilingTiny { uint64_t a; uint64_t b; };   // [PROBE ptiny] 8 B\n\n'+sig)
a='    REGISTER_TILING_DEFAULT(RadiusTilingData);\n    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);'
assert t.count(a)==1, t.count(a)
t=t.replace(a,'''    REGISTER_TILING_DEFAULT(RadiusTilingTiny);
    GET_TILING_DATA_WITH_STRUCT(RadiusTilingTiny, tiling_tiny, tiling);   // 16 B，不是 200 B
    if (tiling_tiny.a == 0xDEADBEEFCAFEull) { (void)x; }
    return;   // [PROBE ptiny] 8 B tiling 之后 return''')
io.open(p,'w',encoding='utf-8',newline='\n').write(t); print('  injected ptiny ok')
EOP
finish ptiny

# ---- pgath / pgmask / pwrite（都在 RadiusGridScan 的向量臂里）----
mkarm() {  # name anchor
  prep $1; echo "$JSON" > /workspace/dsh/variants/$1/radius.json
  echo "################## $1 ##################"
  $PY - /workspace/dsh/variants/$1/src/op_kernel/radius.cpp "$1" "$2" <<'EOP'
import io,sys,re
p,tag,anchor=sys.argv[1],sys.argv[2],sys.argv[3]
t=io.open(p,encoding='utf-8',newline='').read()
pat=re.compile(r'^([ \t]*)'+re.escape(anchor)+r'$',re.M)
n=len(pat.findall(t)); assert n==1,(tag,n)
t=pat.sub(lambda m:'%sreturn true;   // [PROBE %s]\n%s%s'%(m.group(1),tag,m.group(1),anchor),t)
io.open(p,'w',encoding='utf-8',newline='\n').write(t); print('  injected',tag,'ok')
EOP
  finish $1
}
mkarm pgath  'Gather(c0, raw, ix, 0u, nvu);'
mkarm pgmask 'GatherMask(sel, ixs, mk8.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, selv);'
mkarm pwrite 'for (int64_t r = 0; r < nh && cntq < kk; ++r) {'

echo "=== 符号字节 ==="
for v in ptil ptiny pgath pgmask pwrite; do
  o=$(ls /workspace/dsh/variants/$v/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o 2>/dev/null|head -1)
  echo "  $v obj=$([ -n "$o" ] && stat -c%s $o || echo MISSING)"
done
echo "=== hzh done $(date -u +%H:%M:%S) ==="
touch $REP/build5.done

#!/bin/bash
# entry_arms.sh -- 在 910B 上把「≈9 µs 常数发射税」拆成一张表（0 判题额度）
#
# 臂（每个都只改一件事，见 build/research/entry/PARADOX.md §5 / NIGHT_PLAN.md §2.2）：
#   A0 = 现网内核 + 现网 host（基线）
#   A1 = 读 tiling 即 return            （= 判题机 v471，9.163 µs 的那一臂）
#   A2 = 一进核第一行 return            （连 tiling DMA 都不做）
#   A3 = A1 + host block_dim=1          （头是否 ∝ 核数）
#   A4 = A1 + 删掉 KERNEL_TASK_TYPE_DEFAULT(...)  （MIX 任务包壳是否更贵）
#   A5 = A4 + host block_dim=1
#   A6 = 现网内核 + host SetScheduleMode(1)     （上届 eigh 的 host 在宽形状上就是这么写的，我们从没用过）
#   A7 = 空核 + KERNEL_TYPE_AIV_ONLY + block_dim=20  ← **复刻上届 eigh 早退那发（判题机 3.6~4.1 µs）的全部配置**
#        A7 是这轮唯一能把「9.16 vs 3.9」直接对上的臂：若 A7≈A1，则核数/任务类型都不是税；
#        若 A7 明显更小，税就在这两项里（且立刻能搬到全核上）。
#
# 用法（在机器上）：
#   bash /workspace/dsh/dsh/entry_arms.sh [每臂重复次数，默认 15]
# 可选环境变量：K/H 覆盖源码路径，REPS 覆盖重复次数，SHAPE_ARGS 传给 r6_17（若存在）
#
# 读数：优先用 r6_17_run.sh（带 reps 形状扫描）；没有它就用 r6_13_run.sh 连跑 REPS 次，
#       从日志里抓所有 "<数字> us/µs" 取中位数。抓不到就把原始行打出来（今晚现场对齐用）。
set +e
K=${K:-/workspace/dsh/c6/proj/op_kernel/radius.cpp}
H=${H:-/workspace/dsh/c6/proj/op_host/radius.cpp}
S=${S:-/workspace/dsh/scripts}
REPS=${1:-${REPS:-15}}
OUT=/tmp/entry_arms.tsv
: > $OUT

cp -f "$K" /tmp/radius_base.cpp || { echo "NO KERNEL at $K"; exit 9; }
cp -f "$H" /tmp/radius_base_host.cpp || { echo "NO HOST at $H"; exit 9; }
echo "base kernel md5 $(md5sum "$K" | cut -d' ' -f1)  host md5 $(md5sum "$H" | cut -d' ' -f1)"
echo "reps=$REPS  kernel=$K  host=$H"

patch_kernel () {  # $1 = A0|A1|A2|A3|A4|A5
python3 - "$K" "$1" <<'PY'
import io, re, sys
src, arm = sys.argv[1], sys.argv[2]
s = io.open(src, encoding='utf-8').read()
base = io.open('/tmp/radius_base.cpp', encoding='utf-8').read()
s = base
m = re.search(r'GET_TILING_DATA_WITH_STRUCT\s*\(\s*\w+\s*,\s*(\w+)\s*,\s*\w+\s*\)\s*;', s)
if not m:
    sys.exit('NO_TILING_MACRO')
var = m.group(1)
early = arm in ('A1', 'A3', 'A4', 'A5', 'A7')
at_first = arm == 'A2'
if early:
    s = s[:m.end()] + '\n    if (%s.m == 0u) { return; }\n    return;\n' % var + s[m.end():]
elif at_first:
    j = s.rindex('\n', 0, m.start()) + 1
    s = s[:j] + '    return;\n' + s[j:]
if arm in ('A4', 'A5'):
    before = s.count('KERNEL_TASK_TYPE_DEFAULT')
    s = re.sub(r'[ \t]*KERNEL_TASK_TYPE_DEFAULT\s*\([^;]*\)\s*;[ \t]*\n', '', s)
    print('removed KERNEL_TASK_TYPE_DEFAULT x%d' % before)
if arm == 'A7':
    n = s.count('KERNEL_TYPE_MIX_AIV_1_0')
    s = s.replace('KERNEL_TYPE_MIX_AIV_1_0', 'KERNEL_TYPE_AIV_ONLY')
    print('MIX_AIV_1_0 -> AIV_ONLY x%d' % n)
    if n == 0:
        sys.exit('NO_TASK_TYPE_TOKEN')
io.open(src, 'w', encoding='utf-8').write(s)
print('armed %s len %d' % (arm, len(s)))
PY
}

patch_host () {  # $1 = 0(原样) | 1(block_dim=1) | sched(SetScheduleMode(1))
python3 - "$H" "$1" <<'PY'
import io, re, sys
hp, mode = sys.argv[1], sys.argv[2]
h = io.open('/tmp/radius_base_host.cpp', encoding='utf-8').read()
if mode == '1':
    h, n = re.subn(r'context->SetBlockDim\(block_dim\);',
                   'block_dim = 1;\n        context->SetBlockDim(block_dim);', h, count=1)
    if n != 1:
        sys.exit('NO_SETBLOCKDIM')
    print('host armed block_dim=1')
elif mode == '20':
    h, n = re.subn(r'context->SetBlockDim\(block_dim\);',
                   'block_dim = 20;\n        context->SetBlockDim(block_dim);', h, count=1)
    if n != 1:
        sys.exit('NO_SETBLOCKDIM')
    print('host armed block_dim=20 (eigh 配置)')
elif mode == 'sched':
    h, n = re.subn(r'context->SetBlockDim\(block_dim\);',
                   'context->SetBlockDim(block_dim);\n        context->SetScheduleMode(1);', h, count=1)
    if n != 1:
        sys.exit('NO_SETBLOCKDIM')
    print('host armed SetScheduleMode(1)')
io.open(hp, 'w', encoding='utf-8').write(h)
PY
}

median () {  # 从 stdin 的数字里取中位数
python3 -c "
import sys,re
v=[float(x) for x in sys.stdin.read().split()]
v.sort()
if not v: print('NA'); raise SystemExit
n=len(v); print('%.3f' % (v[n//2] if n%2 else 0.5*(v[n//2-1]+v[n//2])))
"
}

run_arm () {  # $1 = arm name
  local arm=$1
  echo "########## ARM $arm  kernel md5=$(md5sum "$K" | cut -d' ' -f1)"
  bash $S/r6_11_build.sh > /tmp/eb_$arm.log 2>&1
  local rb=$?
  echo "build rc=$rb errors=$(grep -cE '\berror\b' /tmp/eb_$arm.log)"
  if ! grep -q 'custom_opp_openEuler_aarch64.run generated' /tmp/eb_$arm.log; then
    tail -12 /tmp/eb_$arm.log; echo "$arm	BUILDFAIL	NA" >> $OUT; return
  fi
  bash $S/r6_12_install.sh > /tmp/ei_$arm.log 2>&1
  echo "install rc=$?"
  if [ -x $S/r6_17_run.sh ] && [ -n "$SHAPE_ARGS" ]; then
    bash $S/r6_17_run.sh $REPS $SHAPE_ARGS > /tmp/er_$arm.log 2>&1
  else
    : > /tmp/er_$arm.log
    for i in $(seq 1 $REPS); do bash $S/r6_13_run.sh >> /tmp/er_$arm.log 2>&1; done
  fi
  echo "run rc=$?"
  grep -E 'SHAPE|MISMATCH|errcode|errorStr|FAIL aclrt' /tmp/er_$arm.log | head -6
  # 抓时间：形如 12.345 us / 12.345 µs / time_us: 12.345 / 12.345us
  local nums med
  nums=$(grep -oE '[0-9]+\.[0-9]+[[:space:]]*(us|µs|usec)|time_us[^0-9]*[0-9]+\.[0-9]+' /tmp/er_$arm.log \
         | grep -oE '[0-9]+\.[0-9]+' )
  med=$(printf '%s\n' "$nums" | median)
  echo "median_us=$med  (n=$(printf '%s\n' "$nums" | grep -c . ))"
  if [ "$med" = "NA" ]; then
    echo "--- 抓不到时间，原始尾部（今晚现场对齐格式）---"; tail -15 /tmp/er_$arm.log
  fi
  echo "$arm	OK	$med" >> $OUT
  echo
}

apply_arm () {
  case $1 in
    A0) patch_kernel A0; patch_host 0 ;;
    A1) patch_kernel A1; patch_host 0 ;;
    A2) patch_kernel A2; patch_host 0 ;;
    A3) patch_kernel A1; patch_host 1 ;;
    A4) patch_kernel A4; patch_host 0 ;;
    A5) patch_kernel A4; patch_host 1 ;;
    A6) patch_kernel A0; patch_host sched ;;
    A7) patch_kernel A7; patch_host 20 ;;
  esac
}

for arm in A0 A1 A2 A3 A4 A5 A6 A7; do
  apply_arm $arm || { echo "PATCH FAIL $arm"; continue; }
  run_arm $arm
done

cp -f /tmp/radius_base.cpp  "$K"
cp -f /tmp/radius_base_host.cpp "$H"
echo "===== RESTORED kernel md5=$(md5sum "$K" | cut -d' ' -f1) host md5=$(md5sum "$H" | cut -d' ' -f1) ====="
echo "===== TABLE ($OUT) ====="
cat $OUT
echo
echo "读法：A1-A2 = tiling 读的价；A3 vs A1 = 核数的价；A4 vs A1 = MIX 包壳的价；"
echo "      A0-A1   = 我们代码真活的价（判题机上已知 ≈9.0 µs）；A6 vs A0 = SetScheduleMode(1) 的价；"
echo "      A7 vs A1 = 核数 40->20 + AIV_ONLY 的价（= 上届早退那发读到 3.6~4.1 µs 的配置）。"

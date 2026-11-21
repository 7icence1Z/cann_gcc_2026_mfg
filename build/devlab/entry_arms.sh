#!/bin/bash
# entry_arms.sh -- 在 910B 上把「≈9 µs 常数发射税」拆成一张表（0 判题额度）
#
# 依据：build/research/entry/PARADOX.md §3/§6/§7/§8（含官方口径原文与**预登记预期**）
#
# 臂（每臂只改一件事）：
#   A0 = 现网内核 + 现网 host                          （基线）
#   A1 = 读 tiling 即 return                          （= 判题机 v471，9.163 µs 的那一臂）
#   A2 = 一进核第一行 return                          （连 tiling DMA 都不做）
#   A3 = A1 + host block_dim=1                        （头是否 ∝ 核数）
#   A4 = A1 + 删掉 KERNEL_TASK_TYPE_DEFAULT(...)      （交给自动识别；官方说默认 1:2 ⇒ 预登记"变慢"）
#   A5 = A4 + host block_dim=1
#   A6 = 现网内核 + host SetScheduleMode(1)            （上届 eigh 的 host 在宽形状上就这么写，我们从没用过）
#   A7 = A1 + KERNEL_TYPE_AIV_ONLY + block_dim=20     （**复刻上届 eigh 早退那发 = 判题机 3.6~4.1 µs 的配置**）
#   A9 = A1 + workspace=33817600  （**复刻上届 3.90 µs 那发"带大 workspace"的形态**；我们历来强制 0）
#   A10= A1 + workspace=4096     （小非零：区分"只要 >0 就行"还是"要很大"）
#   A8 = A0 + GetSystemCycle() 打点（out[0]=进核, out[m*k]=出核，仅 block 0）
#        ⇒ 把 18 µs 拆成「核内体」与「核外（派发/收尾）」；driver 的 R0 i0 / R1 i0 行会把两个戳打出来。
#
# 判读（预登记见 PARADOX.md §8）：
#   A1-A2 = tiling 读的价 | A3 vs A1 = 核数的价 | A4 vs A1 = 自动识别的价
#   A7 vs A1 = AIV_ONLY + 减核的价（若 ≈0 ⇒ 9.16 vs 3.9 的差额不在核数/任务类型里）
#   A0-A1 = 我们代码真活的价（标尺；判题机 c1 上 ≈9.0 µs）
#
# 用法（机器上，先看清单再跑）：
#   bash entry_arms.sh            # 跑全部 8 臂
#   bash entry_arms.sh check      # 只打印脚本/路径清单，不碰文件
#   bash entry_arms.sh A1 A3 A7   # 只跑指定臂
# 环境变量：K/H 源码路径，S 脚本目录，REPS 每臂每轮 driver 内 reps（默认 10），
#           RUNS 每臂调几次 driver（默认 3，取 med 的中位数），
#           SH_K/SH_N/SH_M/SH_H 形状（默认 K=20 n=2048 m=120 hits=3 ⇒ m=120 让 block_dim=40，同 c1）
set +e
K=${K:-/workspace/dsh/c6/proj/op_kernel/radius.cpp}
H=${H:-/workspace/dsh/c6/proj/op_host/radius.cpp}
S=${S:-/workspace/dsh/scripts}
REPS=${REPS:-10}
RUNS=${RUNS:-3}
SH_K=${SH_K:-20}; SH_N=${SH_N:-2048}; SH_M=${SH_M:-120}; SH_H=${SH_H:-3}
pick_py () {
  local c
  for c in python3 python; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c "import sys" >/dev/null 2>&1; then
      echo "$c"; return 0
    fi
  done
  return 1
}
PYBIN=${PYBIN:-$(pick_py)}
[ -n "$PYBIN" ] || { echo "ABORT: no working python3/python"; exit 9; }
OUT=/tmp/entry_arms.tsv
BUILD_SH=${BUILD_SH:-$S/r6_11_build.sh}
INSTALL_SH=${INSTALL_SH:-$S/r6_12_install.sh}
RUN_SH=${RUN_SH:-$S/r6_17_run.sh}
BOOT_SH=${BOOT_SH:-$S/r6_13_run.sh}   # r6_17 依赖 r6_13 生成的 driver.cpp，先跑一次

check_list () {
  echo "=== 清单 ==="
  echo "kernel $K  $([ -f "$K" ] && echo OK || echo MISSING)"
  echo "host   $H  $([ -f "$H" ] && echo OK || echo MISSING)"
  for f in "$BUILD_SH" "$INSTALL_SH" "$RUN_SH" "$BOOT_SH"; do
    echo "script $f  $([ -f "$f" ] && echo OK || echo MISSING)"
  done
  ls $S 2>/dev/null | head -40
  echo "形状: K=$SH_K n=$SH_N m=$SH_M hits=$SH_H   REPS=$REPS RUNS=$RUNS"
  echo "============"
}
check_list
[ "$1" = "check" ] && exit 0
[ -f "$K" ] || { echo "ABORT: no kernel"; exit 9; }
[ -f "$H" ] || { echo "ABORT: no host"; exit 9; }

cp -f "$K" /tmp/radius_base.cpp || exit 9
cp -f "$H" /tmp/radius_base_host.cpp || exit 9
echo "base kernel md5 $(md5sum "$K" | cut -d' ' -f1)  host md5 $(md5sum "$H" | cut -d' ' -f1)"
: > $OUT

patch_kernel () {  # $1 = A0|A1|A2|A3|A4|A5|A6|A7
$PYBIN - "$K" "$1" <<'PY'
import io, re, sys
src, arm = sys.argv[1], sys.argv[2]
s = io.open('/tmp/radius_base.cpp', encoding='utf-8').read()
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
if arm in ('A4', 'A5', 'A13'):
    n = s.count('KERNEL_TASK_TYPE_DEFAULT')
    s = re.sub(r'[ \t]*KERNEL_TASK_TYPE_DEFAULT\s*\([^;]*\)\s*;[ \t]*\n', '', s)
    if n == 0:
        sys.exit('NO_TASK_TYPE_TOKEN')
    print('removed KERNEL_TASK_TYPE_DEFAULT x%d' % n)
if arm in ('A7', 'A12'):
    n = s.count('KERNEL_TYPE_MIX_AIV_1_0')
    if n == 0:
        sys.exit('NO_MIX_AIV_TOKEN')
    s = s.replace('KERNEL_TYPE_MIX_AIV_1_0', 'KERNEL_TYPE_AIV_ONLY')
    print('MIX_AIV_1_0 -> AIV_ONLY x%d' % n)
if arm == 'A8':
    # entry stamp right after the tiling macro
    s = s[:m.end()] + '\n    const int64_t __cyc_in = GetSystemCycle();\n' + s[m.end():]
    # exit stamp right after op.Process();  (last line of the kernel entry function)
    pos = s.index('op.Process();')
    pos = s.index('\n', pos) + 1
    s = s[:pos] + (
        '    if (GetBlockIdx() == 0) {\n'
        '        __gm__ int64_t* __st = reinterpret_cast<__gm__ int64_t*>(out);\n'
        '        __st[0] = __cyc_in;\n'
        '        __st[(int64_t)tiling_data.m * (int64_t)tiling_data.k] = GetSystemCycle();\n'
        '    }\n') + s[pos:]
    print('armed cycle stamps (entry after tiling, exit after op.Process())')
io.open(src, 'w', encoding='utf-8').write(s)
print('armed %s len %d' % (arm, len(s)))
PY
}

patch_host () {  # $1 = 0(原样) | 1(block_dim=1) | 20(block_dim=20) | sched(SetScheduleMode(1)) | ws16m/ws4k(workspace)
$PYBIN - "$H" "$1" <<'PY'
import io, re, sys
hp, mode = sys.argv[1], sys.argv[2]
h = io.open('/tmp/radius_base_host.cpp', encoding='utf-8').read()
pat = r'context->SetBlockDim\(block_dim\);'
table = {'1': 'block_dim = 1;\n        ', '20': 'block_dim = 20;\n        '}
if mode in table:
    h, n = re.subn(pat, table[mode] + 'context->SetBlockDim(block_dim);', h, count=1)
    if n != 1:
        sys.exit('NO_SETBLOCKDIM')
    print('host armed block_dim=%s' % mode)
elif mode == 'sched':
    h, n = re.subn(pat, 'context->SetBlockDim(block_dim);\n        context->SetScheduleMode(1);', h, count=1)
    if n != 1:
        sys.exit('NO_SETBLOCKDIM')
    print('host armed SetScheduleMode(1)')
elif mode in ('ws16m', 'ws4k'):
    val = '33817600' if mode == 'ws16m' else '4096'
    if h.count('currentWorkspace[0] = 0;') != 1:
        sys.exit('NO_WS_ZERO_LINE')
    h = h.replace('currentWorkspace[0] = 0;', 'currentWorkspace[0] = %s;' % val)
    print('host armed workspace=%s' % val)
io.open(hp, 'w', encoding='utf-8').write(h)
PY
}

median () {  # 从 stdin 的数字里取中位数
$PYBIN -c "
import sys
v=[float(x) for x in sys.stdin.read().split()]
v.sort()
if not v: print('NA'); raise SystemExit
n=len(v); print('%.3f' % (v[n//2] if n%2 else 0.5*(v[n//2-1]+v[n//2])))
"
}

# r6_13 的 driver 打印：SHAPE n=.. m=.. k=.. hits~.. ws=..  med=%9.3f us  min=%9.3f  cyc/pair=.. mis=..
grab () {  # $1=log  $2=med|min  -> 最后一次出现
  grep -oE "$2=[[:space:]]*[0-9]+\.[0-9]+" "$1" | tail -1 | grep -oE '[0-9]+\.[0-9]+'
}

run_arm () {  # $1 = arm name
  local arm=$1
  echo "########## ARM $arm  kernel md5=$(md5sum "$K" | cut -d' ' -f1)"
  bash "$BUILD_SH" > /tmp/eb_$arm.log 2>&1
  echo "build rc=$? errors=$(grep -cE '\berror\b' /tmp/eb_$arm.log)"
  if ! grep -q 'custom_opp_openEuler_aarch64.run generated' /tmp/eb_$arm.log; then
    tail -12 /tmp/eb_$arm.log; printf '%s\tBUILDFAIL\tNA\n' "$arm" >> $OUT; echo; return
  fi
  bash "$INSTALL_SH" > /tmp/ei_$arm.log 2>&1
  echo "install rc=$?"
  : > /tmp/er_$arm.log
  local i
  for i in $(seq 1 $RUNS); do
    if [ -n "$HBK" ] && [ -x /workspace/dsh/c6/harness/driver_bl ]; then
      # [backlog mode] 用 entry_backlog.sh 编出来的 driver_bl：e0 之前先塞 HBK 个占位核，
      #   让 [e0,e1] 只量设备时间（判题等价尺，见 PARADOX.md §14.9）。
      HBK=$HBK \
      LD_LIBRARY_PATH=/workspace/dsh/c6/install/vendors/custom/op_api/lib:/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64:$LD_LIBRARY_PATH \
      ASCEND_CUSTOM_OPP_PATH=/workspace/dsh/c6/install/vendors/custom \
        /workspace/dsh/c6/harness/driver_bl $REPS $SH_K $SH_N $SH_M $SH_H >> /tmp/er_$arm.log 2>&1 || echo "driver rc=$?" >> /tmp/er_$arm.log
    else
      bash "$RUN_SH" $REPS $SH_K $SH_N $SH_M $SH_H >> /tmp/er_$arm.log 2>&1
    fi
  done
  local meds med mins mis
  meds=$(grep -oE 'med=[[:space:]]*[0-9]+\.[0-9]+' /tmp/er_$arm.log | grep -oE '[0-9]+\.[0-9]+')
  med=$(printf '%s\n' "$meds" | median)
  mins=$(grep -oE 'min=[[:space:]]*[0-9]+\.[0-9]+' /tmp/er_$arm.log | grep -oE '[0-9]+\.[0-9]+')
  mis=$(grep -oE 'mis=[0-9]+' /tmp/er_$arm.log | tail -1)
  echo "med_us=$med  (n=$(printf '%s\n' "$meds" | grep -c .))  首轮 $(grab /tmp/er_$arm.log med)  末轮 $(printf '%s' "$meds" | tr '\n' ' ')"
  echo "  mins: $(printf '%s' "$mins" | tr '\n' ' ')   $mis"
  if [ "$med" = "NA" ]; then
    echo "--- 抓不到 med=，原始尾部（现场对齐格式）---"; tail -18 /tmp/er_$arm.log
  fi
  grep -E 'SHAPE|MISMATCH|errcode|errorStr|FAIL ' /tmp/er_$arm.log | head -4
  printf '%s\tOK\t%s\n' "$arm" "$med" >> $OUT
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
    A12) patch_kernel A12; patch_host 0 ;;
    A13) patch_kernel A13; patch_host 0 ;;
    A8) patch_kernel A8; patch_host 0 ;;
    A9) patch_kernel A1; patch_host ws16m ;;
    A10) patch_kernel A1; patch_host ws4k ;;
  esac
}

# r6_17 依赖 r6_13 写出的 $H/driver.cpp；跑一次 boot（顺带验装成功）
echo "===== boot (creating driver.cpp via $BOOT_SH) ====="
bash "$BOOT_SH" > /tmp/eboot.log 2>&1
echo "boot rc=$?  $(grep -cE 'SHAPE' /tmp/eboot.log) SHAPE lines; $(grep -oE 'med=[[:space:]]*[0-9]+\.[0-9]+' /tmp/eboot.log | tail -1)"
grep -E 'g\+\+ rc|FAIL ' /tmp/eboot.log | head -3

ARMS=${*:-A0 A1 A2 A3 A4 A5 A6 A7 A8 A9 A10}
for arm in $ARMS; do
  apply_arm $arm || { echo "PATCH FAIL $arm"; continue; }
  run_arm $arm
done

cp -f /tmp/radius_base.cpp  "$K"
cp -f /tmp/radius_base_host.cpp "$H"
echo "===== RESTORED kernel md5=$(md5sum "$K" | cut -d' ' -f1) host md5=$(md5sum "$H" | cut -d' ' -f1) ====="
echo "===== TABLE ($OUT) ====="
cat $OUT
echo
echo "读法：A1-A2 = tiling 读的价；A3 vs A1 = 核数的价；A4 vs A1 = 自动识别的价；"
echo "      A7 vs A1 = AIV_ONLY + 20 核的价；A0-A1 = 我们代码真活的价；A6 vs A0 = SetScheduleMode(1) 的价；"
echo "      A8: 看 driver 的 R0 i0 / R1 i0 首元素 = (进核 cycle, 出核 cycle)，除以 1.803e9 得核内体时间。"

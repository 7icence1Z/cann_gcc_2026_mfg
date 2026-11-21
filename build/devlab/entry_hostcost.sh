#!/bin/bash
# entry_hostcost.sh -- 把「µs 格的常数发射税」拆成 host / 设备两半（0 判题额度）
#
# 动机（build/research/entry/PARADOX.md §12）：上届同平台早退 3.90 µs（全 AIV 核 + AIV_ONLY + ws>0），
# 我们空核 9.16 µs。核数/任务类型/体积/workspace 都已被排除，剩下的最大嫌疑是 **op 包自己的 host 路径**
# （我们 5 张量 + 2 attr；上届 1 张量 + 1 attr）。判题机上没人能量 host —— 这里能。
#
# 三个新读数：
#   1) HOSTTILING  = aclnnRadiusGetWorkspaceSize 的单次 host 成本（纯 host：tiling + executor 构造，零设备）
#   2) HOSTONLY    = aclnnRadius 连续入队的单次 host 成本（不含 sync；队列满时会计入设备时间，仅供参考）
#   3) FULL        = 把 GetWorkspaceSize 塞进事件窗口后 med 的增量（若 ≈ HOSTTILING ⇒ 窗口确实吃 host 时间）
#
# 用法：bash entry_hostcost.sh [REPS] [K n m hits]      默认 10 20 2048 120 3
set +e
S=${S:-/workspace/dsh/scripts}
H=${H:-/workspace/dsh/c6/harness}
I=${I:-/workspace/dsh/c6/install/vendors/custom}
AH=${AH:-/usr/local/Ascend/cann-9.2.1/aarch64-linux}
REPS=${1:-10}
SH_K=${2:-20}; SH_N=${3:-2048}; SH_M=${4:-120}; SH_H=${5:-3}
RUNS=${RUNS:-3}
pick_py () {
  local c
  for c in python3 python; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c "import sys" >/dev/null 2>&1; then echo "$c"; return 0; fi
  done
  return 1
}
PYBIN=${PYBIN:-$(pick_py)}
[ -n "$PYBIN" ] || { echo "ABORT: no python"; exit 9; }

echo "===== boot: r6_13 生成 driver.cpp ====="
bash $S/r6_13_run.sh > /tmp/hc_boot.log 2>&1
echo "boot rc=$?  $(grep -cE 'SHAPE' /tmp/hc_boot.log) SHAPE lines"
[ -f $H/driver.cpp ] || { echo "ABORT: no $H/driver.cpp"; exit 9; }
cp -f $H/driver.cpp $H/driver.cpp.hcbak

echo "===== patch: HOSTTILING / HOSTONLY 探针 ====="
$PYBIN - "$H/driver.cpp" <<'PY'
import io, sys
p = sys.argv[1]
s = io.open(p, encoding='utf-8').read()
if 'HOSTTILING' in s:
    print('already patched')
    raise SystemExit
anchor = 'std::sort(tv.begin(), tv.end());'
assert s.count(anchor) == 1, 'anchor not unique'
probe = r'''// [entry_hostcost] host 侧成本探针（纯 host，不碰设备时间轴）
        {
            const int TN = 200;
            struct timespec q0, q1;
            uint64_t w2 = 0; aclOpExecutor* e2 = nullptr;
            (void)aclnnRadiusGetWorkspaceSize(tx, ty, tpx, tpy, (double)r, (int64_t)K, false, to, &w2, &e2);
            clock_gettime(CLOCK_MONOTONIC, &q0);
            for (int z = 0; z < TN; ++z) {
                (void)aclnnRadiusGetWorkspaceSize(tx, ty, tpx, tpy, (double)r, (int64_t)K, false, to, &w2, &e2);
            }
            clock_gettime(CLOCK_MONOTONIC, &q1);
            double til_us = ((q1.tv_sec - q0.tv_sec) * 1e6 + (q1.tv_nsec - q0.tv_nsec) / 1e3) / (double)TN;
            const int EN = 20;
            clock_gettime(CLOCK_MONOTONIC, &q0);
            for (int z = 0; z < EN; ++z) { (void)aclnnRadius(ws, wsSize, exec, stream); }
            clock_gettime(CLOCK_MONOTONIC, &q1);
            double enq_us = ((q1.tv_sec - q0.tv_sec) * 1e6 + (q1.tv_nsec - q0.tv_nsec) / 1e3) / (double)EN;
            CK(aclrtSynchronizeStream(stream));
            printf("  HOSTTILING per_call=%7.3f us   HOSTONLY per_call=%7.3f us  (x%d enqueued)\n",
                   til_us, enq_us, EN);
        }
        '''
s = s.replace(anchor, probe + anchor, 1)
if '#include <ctime>' not in s:
    s = s.replace('#include <cmath>', '#include <cmath>\n#include <ctime>', 1)
io.open(p, 'w', encoding='utf-8').write(s)
print('patched (+%d B probe)' % len(probe))
PY

echo "===== compile ====="
g++ -O2 -std=c++17 -ffp-contract=off $H/driver.cpp -o $H/driver_hc \
    -I$AH/include -I$I/op_api/include \
    -L$I/op_api/lib -L$AH/lib64 \
    -lcust_opapi -lnnopbase -lascendcl \
    -Wl,-rpath,$I/op_api/lib -Wl,-rpath,$AH/lib64 2>&1 | head -20
echo "g++ rc=$? bin=$(stat -c %s $H/driver_hc 2>/dev/null || echo NONE) B"

run_and_med () {  # $1 = log, $2.. = argv
  local log=$1; shift
  : > $log
  local r
  for r in $(seq 1 $RUNS); do
    LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH ASCEND_CUSTOM_OPP_PATH=$I \
      $H/driver_hc "$@" >> $log 2>&1
  done
  local med
  med=$(grep -oE 'med=[[:space:]]*[0-9]+\.[0-9]+' $log | grep -oE '[0-9]+\.[0-9]+' | $PYBIN -c "
import sys
v=[float(x) for x in sys.stdin.read().split()]; v.sort()
if not v: print('NA'); raise SystemExit
n=len(v); print('%.3f' % (v[n//2] if n%2 else 0.5*(v[n//2-1]+v[n//2])))
")
  echo "$med"
}

MED_N=$(run_and_med /tmp/hc_norm.log $REPS $SH_K $SH_N $SH_M $SH_H)
MED_F=$(run_and_med /tmp/hc_full.log full $REPS $SH_K $SH_N $SH_M $SH_H)
HT=$(grep -oE 'HOSTTILING per_call=[[:space:]]*[0-9.]+' /tmp/hc_norm.log | tail -1 | grep -oE '[0-9.]+$')
HQ=$(grep -oE 'HOSTONLY per_call=[[:space:]]*[0-9.]+' /tmp/hc_norm.log | tail -1 | grep -oE '[0-9.]+$')
WS=$(grep -oE 'ws=[0-9]+' /tmp/hc_norm.log | tail -1)

echo
echo "===== RESULT ====="
echo "  med(normal)      = $MED_N us      [窗口：e0 -> aclnnRadius -> e1，executor 已缓存]"
echo "  med(full)        = $MED_F us      [同一窗口，但 GetWorkspaceSize 也在窗口里]"
echo "  => 窗口吃到的 tiling 时间 = $(echo "$MED_F $MED_N" | awk '{ if ($2=="NA"||$1=="NA") print "NA"; else printf "%.3f", $1-$2 }') us"
echo "  HOSTTILING/call  = ${HT:-NA} us    [纯 host：tiling + executor 构造]"
echo "  HOSTONLY/call    = ${HQ:-NA} us    [纯 host：入队（可能被队列深度抬高）]"
echo "  $WS"
echo
echo "判读："
echo "  · HOSTTILING 若与 (full-normal) 同量级 ⇒ 判题机每次调用都要重算 tiling 的话，这笔钱真实存在；"
echo "  · HOSTTILING/HOSTONLY 若 ≥3 µs ⇒ 「9 µs 发射税」里有一大块来自 op 包自己的 host 路径（与核内无关）；"
echo "  · 若两者都 ≪1 µs 而同 shape 的 med 仍是 µs 级 ⇒ 税在设备侧/框架侧，不在我们也改不动的地方之外。"

cp -f $H/driver.cpp.hcbak $H/driver.cpp
echo "===== RESTORED $H/driver.cpp ====="

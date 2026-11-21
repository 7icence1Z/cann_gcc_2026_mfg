#!/bin/bash
# entry_hostspin.sh -- 判定题机/devlab 的计时窗口是否把「host 入队时间」算进去（0 判题额度）
#
# 背景（build/research/entry/PARADOX.md §10.1）：
#   devlab driver 的窗口 = 设备时间轴 [e0, e1]，e0 先记录、随后 host 调 aclnnRadius。
#   如果设备在 e0 之后空等 host 把任务递下去，那 host 侧时间就计入了读数
#   ⇒ 「9 µs 常数发射税」可能是 host 入队，而不是设备派发 —— 两者的修法完全不同。
#
# 做法：在 driver 的 e0 与 aclnnRadius 之间插一段 host 自旋（默认 0），
#   打印每轮真实自旋耗时，再看 med 是否随自旋线性上升。
#   线性 ⇒ host 时间在窗口内；不随 ⇒ 窗口是纯设备侧。
#
# 用法：bash entry_hostspin.sh [REPS] [K n m hits]     （默认 10 20 2048 120 3）
#   环境变量：SPINS="0 2000 20000 200000"（自旋迭代数），RUNS=3 每档重复次数
set +e
S=${S:-/workspace/dsh/scripts}
H=${H:-/workspace/dsh/c6/harness}
I=${I:-/workspace/dsh/c6/install/vendors/custom}
AH=${AH:-/usr/local/Ascend/cann-9.2.1/aarch64-linux}
REPS=${1:-10}
SH_K=${2:-20}; SH_N=${3:-2048}; SH_M=${4:-120}; SH_H=${5:-3}
SPINS=${SPINS:-"0 2000 20000 200000"}
RUNS=${RUNS:-3}
OUT=/tmp/entry_hostspin.tsv
pick_py () {
  local c
  for c in python3 python; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c "import sys" >/dev/null 2>&1; then echo "$c"; return 0; fi
  done
  return 1
}
PYBIN=${PYBIN:-$(pick_py)}
[ -n "$PYBIN" ] || { echo "ABORT: no python"; exit 9; }

echo "===== boot: 让 r6_13 生成 driver.cpp（顺带验装）====="
bash $S/r6_13_run.sh > /tmp/hs_boot.log 2>&1
echo "boot rc=$?  $(grep -cE 'SHAPE' /tmp/hs_boot.log) SHAPE lines"
[ -f $H/driver.cpp ] || { echo "ABORT: no $H/driver.cpp (r6_13 没生成)"; exit 9; }
cp -f $H/driver.cpp $H/driver.cpp.spinbak

echo "===== patch: 在 e0 之后插 host 自旋（读 HSPIN）====="
$PYBIN - "$H/driver.cpp" <<'PY'
import io, sys
p = sys.argv[1]
s = io.open(p, encoding='utf-8').read()
if 'HSPIN' in s:
    print('already patched')
    raise SystemExit
marker = 'CK(aclrtRecordEvent(e0, stream));'
i = s.index(marker) + len(marker)
block = r'''
            // [entry_hostspin] host 侧自旋：量「host 时间是否落在计时窗口内」
            {
                static int _hspin = -1;
                if (_hspin < 0) { const char* e = getenv("HSPIN"); _hspin = e ? atoi(e) : 0; }
                if (_hspin > 0) {
                    struct timespec _t0, _t1;
                    clock_gettime(CLOCK_MONOTONIC, &_t0);
                    volatile unsigned long long _s = 0x9e3779b97f4a7c15ULL;
                    for (int _z = 0; _z < _hspin; ++_z) { _s = _s * 6364136223846793005ULL + 1442695040888963407ULL; }
                    clock_gettime(CLOCK_MONOTONIC, &_t1);
                    static int _printed = 0;
                    if (!_printed) {
                        _printed = 1;
                        printf("  HSPIN=%d  host_spin=%.3f us\n", _hspin,
                               (_t1.tv_sec - _t0.tv_sec) * 1e6 + (_t1.tv_nsec - _t0.tv_nsec) / 1e3);
                    }
                }
            }
'''
s = s[:i] + block + s[i:]
if '#include <ctime>' not in s:
    s = s.replace('#include <cmath>', '#include <cmath>\n#include <ctime>', 1)
io.open(p, 'w', encoding='utf-8').write(s)
print('patched driver.cpp (+%d B region)' % len(block))
PY

echo "===== compile ====="
g++ -O2 -std=c++17 -ffp-contract=off $H/driver.cpp -o $H/driver_spin \
    -I$AH/include -I$I/op_api/include \
    -L$I/op_api/lib -L$AH/lib64 \
    -lcust_opapi -lnnopbase -lascendcl \
    -Wl,-rpath,$I/op_api/lib -Wl,-rpath,$AH/lib64 2>&1 | head -20
echo "g++ rc=$? bin=$(stat -c %s $H/driver_spin 2>/dev/null || echo NONE) B"

: > $OUT
for sp in $SPINS; do
  : > /tmp/hs_$sp.log
  for r in $(seq 1 $RUNS); do
    HSPIN=$sp LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH \
      ASCEND_CUSTOM_OPP_PATH=$I $H/driver_spin $REPS $SH_K $SH_N $SH_M $SH_H >> /tmp/hs_$sp.log 2>&1
  done
  spin_us=$(grep -oE 'host_spin=[0-9.]+ us' /tmp/hs_$sp.log | tail -1 | grep -oE '[0-9.]+')
  med=$(grep -oE 'med=[[:space:]]*[0-9]+\.[0-9]+' /tmp/hs_$sp.log | grep -oE '[0-9]+\.[0-9]+' \
        | $PYBIN -c "
import sys
v=[float(x) for x in sys.stdin.read().split()]; v.sort()
if not v: print('NA'); raise SystemExit
n=len(v); print('%.3f' % (v[n//2] if n%2 else 0.5*(v[n//2-1]+v[n//2])))
")
  echo "HSPIN=$sp  host_spin_us=${spin_us:-0}  med_us=$med"
  printf '%s\t%s\t%s\n' "$sp" "${spin_us:-0}" "$med" >> $OUT
done

cp -f $H/driver.cpp.spinbak $H/driver.cpp
echo "===== RESTORED $H/driver.cpp ====="
echo "===== TABLE（sp / 真实 host 自旋 µs / med µs）====="
cat $OUT
echo
echo "读法：med 随 host_spin 近似 1:1 升高 ⇒ **host 时间在窗口内**（发射税是 host 入队，修法在 host/调用侧）；"
echo "      med 不随 host_spin 变 ⇒ 窗口是纯设备侧（发射税是设备派发，修法在核/任务配置侧）。"

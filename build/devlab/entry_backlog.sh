#!/bin/bash
# entry_backlog.sh -- 判定题同款窗口在「设备有积压」时还看不看得见 host 空档（0 判题额度）
#
# 为什么要有这一发（PARADOX.md §14.7b，远端 d61480fa 的订正）：
#   entry_hostspin.sh 证明「空流」模式下 host 自旋 1:1 计入 [e0,e1]。
#   但若 e0 之前已经排着一批设备活，同一段 host 空档会被队列吸收 ⇒ 读数不变。
#   ⇒ 必须先知道「积压多少会把斜率拉平」，才谈得上「台上 18.163 里有没有 host 钱」。
#
# 做法：在 driver 的 e0 **之前**强塞 HBK 次 aclnnRadius（同一 executor ⇒ 纯设备积压），
#   然后在 e0 之后插 host 自旋（HSPIN）。两维网格：
#     HBK = 0 / 4 / 8   （本机单发设备时间 ≈ 27 µs ⇒ 积压 ≈ 0 / 108 / 216 µs）
#     HSPIN = 0 / 20000 （host 自旋 ≈ 0 / 67 µs）
#   判读：HBK=0 时 med 随 HSPIN 1:1 升（已证）；HBK 越大斜率越小 ⇒ 积压吃掉 host 空档。
#         若 HBK=8 时斜率≈0 ⇒ 「连发模式」下 host 时间完全不可见。
#
# 用法：bash entry_backlog.sh [REPS] [K n m hits]     默认 10 20 2048 120 3
#   环境变量：HBKS="0 4 8"  SPINS="0 20000"  RUNS=3
set +e
S=${S:-/workspace/dsh/scripts}
H=${H:-/workspace/dsh/c6/harness}
I=${I:-/workspace/dsh/c6/install/vendors/custom}
AH=${AH:-/usr/local/Ascend/cann-9.2.1/aarch64-linux}
REPS=${1:-10}
SH_K=${2:-20}; SH_N=${3:-2048}; SH_M=${4:-120}; SH_H=${5:-3}
HBKS=${HBKS:-"0 4 8"}
SPINS=${SPINS:-"0 20000"}
RUNS=${RUNS:-3}
OUT=/tmp/entry_backlog.tsv
pick_py () {
  local c
  for c in python3 python; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c "import sys" >/dev/null 2>&1; then echo "$c"; return 0; fi
  done
  return 1
}
PYBIN=${PYBIN:-$(pick_py)}
[ -n "$PYBIN" ] || { echo "ABORT: no python"; exit 9; }

echo "===== boot: 让 r6_13 重新生成 driver.cpp（顺带验装）====="
bash $S/r6_13_run.sh > /tmp/bl_boot.log 2>&1
echo "boot rc=$?  $(grep -cE 'SHAPE' /tmp/bl_boot.log) SHAPE lines"
[ -f $H/driver.cpp ] || { echo "ABORT: no $H/driver.cpp"; exit 9; }
cp -f $H/driver.cpp $H/driver.cpp.blbak

echo "===== patch: e0 前塞 HBK 次积压 + e0 后插 HSPIN 自旋 ====="
$PYBIN - "$H/driver.cpp" <<'PY'
import io, sys
p = sys.argv[1]
s = io.open(p, encoding='utf-8').read()
if 'HBACKLOG' in s:
    print('already patched')
    raise SystemExit
marker = 'CK(aclrtRecordEvent(e0, stream));'
if marker not in s:
    raise SystemExit('NO_E0_MARKER')
backlog = r'''
            // [HBACKLOG] 在 e0 之前制造设备积压：同一 executor 连发 HBK 次
            {
                static int _hbk = -1;
                if (_hbk < 0) { const char* e = getenv("HBK"); _hbk = e ? atoi(e) : 0; }
                for (int _b = 0; _b < _hbk; ++_b) { CK(aclnnRadius(ws, wsSize, exec, stream)); }
            }
'''
spin = r'''
            // [HSPIN] e0 之后插 host 自旋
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
i = s.index(marker) + len(marker)
s = s[:i] + spin + s[i:]
j = s.index(marker)
s = s[:j] + backlog + s[j:]
if '#include <ctime>' not in s:
    s = s.replace('#include <cmath>', '#include <cmath>\n#include <ctime>', 1)
io.open(p, 'w', encoding='utf-8').write(s)
print('patched driver.cpp  backlog=%d B  spin=%d B' % (len(backlog), len(spin)))
PY
[ $? -eq 0 ] || { echo "ABORT: patch failed"; cp -f $H/driver.cpp.blbak $H/driver.cpp; exit 9; }

echo "===== compile ====="
g++ -O2 -std=c++17 -ffp-contract=off $H/driver.cpp -o $H/driver_bl \
    -I$AH/include -I$I/op_api/include \
    -L$I/op_api/lib -L$AH/lib64 \
    -lcust_opapi -lnnopbase -lascendcl \
    -Wl,-rpath,$I/op_api/lib -Wl,-rpath,$AH/lib64 2>&1 | head -20
echo "g++ done  bin=$(stat -c %s $H/driver_bl 2>/dev/null || echo NONE) B"
[ -x $H/driver_bl ] || { echo "ABORT: no binary"; cp -f $H/driver.cpp.blbak $H/driver.cpp; exit 9; }

: > $OUT
for bk in $HBKS; do
  for sp in $SPINS; do
    LOG=/tmp/bl_${bk}_${sp}.log
    : > $LOG
    for r in $(seq 1 $RUNS); do
      HBK=$bk HSPIN=$sp LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH \
        ASCEND_CUSTOM_OPP_PATH=$I $H/driver_bl $REPS $SH_K $SH_N $SH_M $SH_H >> $LOG 2>&1
    done
    spin_us=$(grep -oE 'host_spin=[0-9.]+ us' $LOG | tail -1 | grep -oE '[0-9.]+')
    med=$(grep -oE 'med=[[:space:]]*[0-9]+\.[0-9]+' $LOG | grep -oE '[0-9]+\.[0-9]+' \
          | $PYBIN -c "
import sys
v=[float(x) for x in sys.stdin.read().split()]; v.sort()
if not v: print('NA'); raise SystemExit
n=len(v); print('%.3f' % (v[n//2] if n%2 else 0.5*(v[n//2-1]+v[n//2])))
")
    nm=$(grep -c 'med=' $LOG)
    echo "HBK=$bk  HSPIN=$sp  spin_us=${spin_us:-0}  samples=$nm  med_us=$med"
    printf '%s\t%s\t%s\t%s\n' "$bk" "$sp" "${spin_us:-0}" "$med" >> $OUT
  done
done

cp -f $H/driver.cpp.blbak $H/driver.cpp
echo "===== RESTORED $H/driver.cpp ====="
echo "===== TABLE（HBK 积压次数 / HSPIN / 真实自旋 µs / med µs）====="
cat $OUT
echo
echo "读法：HBK=0 那一列 med 应随 HSPIN 1:1 升（已证）；HBK=8 那一列若 Δmed≈0 ⇒ 连发模式吃掉 host 时间。"

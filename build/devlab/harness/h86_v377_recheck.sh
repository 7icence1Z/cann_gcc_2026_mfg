#!/bin/bash
# h86 — stop the contended A/B, install the NPU lock, and re-run the ONE cell that
#       decided v377-x0cut, capturing the full error text.
set +e
echo '===== 1. stop my A/B (contended: load 11+, another agent sweeping c2) ====='
pkill -f h84_ab4.sh
pkill -f 'driver2 75 32'
sleep 1
ps -ef | grep -E 'h84_ab4|driver2 75' | grep -v grep | head -3
echo '--- what it got before being stopped ---'
grep -E 'G=[A-D]|rc=' /workspace/dsh/reports/ab377.progress | head -20

echo
echo '===== 2. NPU lock ====='
ls -l /workspace/dsh/bin/npu.sh
source /workspace/dsh/bin/npu.sh
npu_release > /dev/null 2>&1 || true
npu_acquire h86-v377-recheck || exit 1
npu_fp

echo
echo '===== 3. v377-x0cut, the failing cell, full output ====='
S=/workspace/dsh/bin
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
VN=v377-x0cut
V=/workspace/dsh/variants/$VN
I=$V/install/vendors/customize
MD5=$(cut -d' ' -f1 $V/MD5.txt)
B=$S/bins/ab377_fp32_3_75_32_256
R=$(cat $B/r.txt 2>/dev/null || echo 1.4)
echo "cell fp32 D=3 m=75 K=32 n=256 r=$R md5=$MD5"
VAR_NAME=$VN VAR_MD5=$MD5 ASCEND_CUSTOM_OPP_PATH=$I \
  LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
  timeout 300 $S/driver2 75 32 256 3 $R 5 $B fp32 2>&1 | tail -25

echo
echo '===== 4. n=1024 (same variant) ====='
B2=$S/bins/ab377_fp32_3_75_32_1024
R2=$(cat $B2/r.txt 2>/dev/null || echo 1.1)
VAR_NAME=$VN VAR_MD5=$MD5 ASCEND_CUSTOM_OPP_PATH=$I \
  LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
  timeout 300 $S/driver2 75 32 1024 3 $R2 5 $B2 fp32 2>&1 | tail -12

echo
echo '===== 5. control: D=2 must be identical to v373 ====='
B3=$S/bins/ab377_fp32_2_40_64_4096
if [ ! -s $B3/ref.bin ]; then
  /usr/local/python3.12.16/bin/python3 $S/oracle3.py 40 64 4096 2 2.0 $B3 fp32 > $B3/oracle.log 2>&1
fi
R3=$(cat $B3/r.txt 2>/dev/null || echo 2.0)
echo "cell fp32 D=2 m=40 K=64 n=4096 r=$R3"
VAR_NAME=$VN VAR_MD5=$MD5 ASCEND_CUSTOM_OPP_PATH=$I \
  LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
  timeout 300 $S/driver2 40 64 4096 2 $R3 30 $B3 fp32 2>&1 | tail -8
echo
npu_release

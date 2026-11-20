#!/bin/bash
# h75 — install v376-tailfill (new, 32 B-aligned tail fill) and run the two RE cells.
#       m=75 K=32 D=3 n=2048  fp32 + fp16   (c1-like: 87.9% empty slots)
set +e
S=/workspace/dsh/bin
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
VN=v376-tailfill
V=/workspace/dsh/variants/$VN
I=$V/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null

echo "===== install ====="
bash /workspace/dsh/scripts/h64_install.sh $V 2>&1 | grep -E 'install rc|md5|\.o$|MISSING|SUCCESS'
MD5=$(cut -d' ' -f1 $V/MD5.txt)
KM=$(md5sum $I/op_impl/ai_core/tbe/op_tiling/lib/linux/aarch64/libcust_opmaster_rt2.0.so 2>/dev/null | cut -d' ' -f1)
KO=$(md5sum $I/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o 2>/dev/null | cut -c1-32 | tr '\n' ' ')
echo "IDENTITY md5=$MD5 opmaster=$KM kernel_o=$KO"
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I

echo
echo "===== RE cell: m=75 K=32 D=3 n=2048 ====="
for dt in fp32 fp16; do
  B=$S/bins/re_${VN}_${dt}
  mkdir -p $B
  o=$(/usr/local/python3.12.16/bin/python3 $S/oracle3.py 75 32 2048 3 2.0 $B $dt 2>&1 | tail -1)
  R=$(cat $B/r.txt 2>/dev/null || echo 2.0)
  echo "--- $dt  $o  r=$R"
  VAR_NAME=$VN VAR_MD5=$MD5 ASCEND_CUSTOM_OPP_PATH=$I \
    LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
    timeout 200 $S/driver2 75 32 2048 3 $R 30 $B $dt 2>&1 | grep -E '^(VARIANT|LIB|shape|RUN|TIMING|MSG)' | head -8
done

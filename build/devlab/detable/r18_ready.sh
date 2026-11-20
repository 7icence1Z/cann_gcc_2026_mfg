#!/bin/bash
set +e
S=/workspace/dsh/bin
echo "=== bins 就绪检查 ==="
for b in R8_d2n2048 R12_d2n4097 R8_d2n16385 R12_d3n2048 R12_d2n1025 R12_f16d2n2048; do
  if [ -s $S/bins/$b/ref.bin ]; then
    echo "  $b OK ref=$(stat -c%s $S/bins/$b/ref.bin) B r=$(cat $S/bins/$b/r.txt 2>/dev/null) :: $(tail -1 $S/bins/$b/oracle.log 2>/dev/null | cut -c1-90)"
  else echo "  $b MISSING"; fi
done
echo "=== dt0a (A 臂) install ==="
ls -d /workspace/dsh/variants/dt0a/install/vendors/customize 2>/dev/null && md5sum /workspace/dsh/variants/dt0a/install/vendors/customize/op_api/lib/libcust_opapi.so | cut -c1-8
echo "=== lock ==="; cat /workspace/dsh/npu.lock/owner 2>/dev/null || echo "lock free"
echo "=== 包 ==="; ls -l /workspace/dsh/variants/v380-cvixed/pkg.tar.gz 2>/dev/null || echo "  pkg not uploaded"
echo "=== 时间 ==="; date +%H:%M:%S

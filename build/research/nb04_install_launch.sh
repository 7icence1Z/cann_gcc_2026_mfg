#!/bin/bash
# nb04 — install both new arms privately, then kick nb02 (the sweep) detached.
set +e
for N in v381-nb512 v381-nb1024; do
  V=/workspace/dsh/variants/$N
  INS=$V/install
  rm -rf $INS; mkdir -p $INS
  echo "########## install $N ##########"
  bash $V/proj/build_out/custom_opp_openEuler_aarch64.run --quiet --nox11 --install-path=$INS > $V/logs/install.log 2>&1
  echo "install rc=$?"
  tail -3 $V/logs/install.log
  ls -l $INS/vendors/customize/op_api/lib/libcust_opapi.so 2>&1
  md5sum $INS/vendors/customize/op_api/lib/libcust_opapi.so 2>/dev/null
  md5sum $INS/vendors/customize/op_api/include/aclnn_radius.h 2>/dev/null
  ls -l $INS/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/ 2>/dev/null | head -6
done
echo "== baseline for reference =="
md5sum /workspace/dsh/variants/v373-ntab/install/vendors/customize/op_api/lib/libcust_opapi.so
echo
echo "== launching the sweep detached =="
bash /workspace/dsh/scripts/nb02_measure.sh
sleep 6
ps -eo pid,etime,args | grep -E 'nb02_measure|driver2' | grep -v grep | head -3
tail -6 /workspace/dsh/reports/nb_sweep.log 2>/dev/null

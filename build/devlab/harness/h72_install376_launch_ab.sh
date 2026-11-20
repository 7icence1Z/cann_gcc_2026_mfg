#!/bin/bash
# h72 — install v376-tailfill, then launch the A/B matrix detached.
set +e
echo "########## v376 build state ##########"
grep -E 'BUILD_RC=' /workspace/dsh/variants/v376-tailfill/logs/build.log | tail -2
ls /workspace/dsh/variants/v376-tailfill/proj/build_out/custom_opp_openEuler_aarch64.run 2>/dev/null || { echo "NO .run YET"; exit 1; }
echo
echo "########## install ##########"
bash /workspace/dsh/scripts/h64_install.sh /workspace/dsh/variants/v376-tailfill
echo
echo "########## launch AB ##########"
mkdir -p /workspace/dsh/reports
rm -f /workspace/dsh/reports/ab.done /workspace/dsh/reports/ab.tsv
setsid nohup bash /workspace/dsh/scripts/h71_ab.sh > /workspace/dsh/reports/ab.nohup 2>&1 < /dev/null &
sleep 3
ps -ef | grep h71_ab | grep -v grep | head -3

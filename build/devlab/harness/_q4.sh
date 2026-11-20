echo '--- r3 progress (3 arms + n=8192) ---'
grep -E 'G=|rc=' /workspace/dsh/reports/ab377r3.progress 2>/dev/null | tail -40
echo '--- r3 tsv ---'
cat /workspace/dsh/reports/ab377r3.tsv 2>/dev/null
echo '--- r3 state ---'
ls /workspace/dsh/reports/ab377r3.done 2>/dev/null || echo RUNNING
echo '--- v378 build ---'
grep -E 'BUILD_RC=' /workspace/dsh/variants/v378-p6tail/logs/build.log 2>/dev/null | tail -1
grep -nE 'error:' /workspace/dsh/variants/v378-p6tail/logs/build.log 2>/dev/null | head -5
ls -l /workspace/dsh/variants/v378-p6tail/proj/build_out/custom_opp_openEuler_aarch64.run 2>/dev/null

set -e
export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:/usr/local/Ascend/driver/lib64/driver
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
python3 /root/rb/bin/contract24.py --pages v755-axispages > /root/rb/reports/pages24.log 2>&1 || rc=$?
cat /root/rb/reports/pages24.log
echo RESULT=${rc:-0}

export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:/usr/local/Ascend/driver/lib64/driver:$LD_LIBRARY_PATH
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
VN=v735-qcells-ncby-n
V=/root/rb/inst/$VN
echo "== install =="
RUN=$(ls $V/proj/build_out/*.run 2>/dev/null | head -1)
echo "run pkg: $RUN"
chmod +x "$RUN"
rm -rf $V/install
"$RUN" --quiet --nox11 --install-path=$V/install > $V/logs/install.log 2>&1
echo "install rc=$?"
ls $V/install/vendors/customize/op_api/lib/libcust_opapi.so 2>/dev/null && echo "SO OK"
echo "== build driver2 =="
bash /root/rb/mkdriver.sh 2>&1 | tail -8
echo "== bins/oracle =="
ls -l /root/rb/bin/ | head

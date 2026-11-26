set +e
export AH=/usr/local/Ascend/cann-9.0.0/aarch64-linux
export LINKLIB=/root/rb/inst/v744-celltail/install/vendors/customize/op_api/lib
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
g++ -O2 -std=c++17 /root/rb/bin/driver3.cpp -o /root/rb/bin/driver3 \
    -I$AH/include -I$LINKLIB/../include \
    -L$LINKLIB -L$AH/lib64 \
    -lcust_opapi -lnnopbase -lascendcl -ldl 2>&1 | head -20
echo BUILD_RC=$?
ls -la /root/rb/bin/driver3


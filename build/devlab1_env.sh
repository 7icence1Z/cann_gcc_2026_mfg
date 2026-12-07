export AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
export I=/workspace/run_9502/inst/dev1p0/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh
source /workspace/run_9502/inst/dev1p0/install/vendors/customize/bin/set_env.bash
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH

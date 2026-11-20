#!/bin/bash
# 24 — exact prototypes for kernel-direct-launch + aclnn driver prerequisites
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
echo "===== 1. acl_rt.h prototypes ====="
grep -n -E 'aclError aclrt(BinaryLoad|BinaryLoadFromFile|BinaryGetFunction|LaunchKernel|LaunchKernelWithHostArgs|LaunchKernelWithConfig|BinaryUnload|GetFunctionAddr|CreateEvent|RecordEvent|SynchronizeEvent|EventElapsedTime|SynchronizeStream|Malloc|Memcpy|CreateStream|SetDevice|CreateContext)\(' \
     $AH/include/acl/acl_rt.h | head -40

echo
echo "===== 2. python acl launch_kernel binding ====="
PA=$(python3 -c 'import acl,os;print(os.path.dirname(acl.__file__))')
echo "py acl pkg = $PA"
ls $PA
grep -rn -A12 'def launch_kernel' $PA/*.py 2>/dev/null | head -30
grep -rn -A8 'def binary_load_from_file\|def binary_get_function' $PA/*.py 2>/dev/null | head -30

echo
echo "===== 3. installed package: op_api lib + set_env ====="
I=/workspace/dsh/builds/harness-addcustom/install/vendors/customize
ls -la $I/op_api/lib $I/op_api/include 2>/dev/null
echo "--- set_env.bash ---"
cat $I/bin/set_env.bash 2>/dev/null

echo
echo "===== 4. kernel .o that the op package ships ====="
find /workspace/dsh/builds/harness-addcustom/install -name '*.o' -o -name '*.json' | sort | head -20

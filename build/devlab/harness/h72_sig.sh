#!/bin/bash
set +e
H=/workspace/dsh/variants/v373-ntab/install/vendors/customize/op_api/include/aclnn_radius.h
echo "=== sig ==="
sed -n '1,200p' $H | grep -v '^ \*' | grep -v '^/\*' | grep -v '^$'
echo "=== ls op_api ==="
ls -1 /workspace/dsh/variants/v373-ntab/install/vendors/customize/op_api/lib
echo "=== driver.cpp in v373 run (head) ==="
grep -n 'aclnnRadius\|ACL_FLOAT\|aclCreateTensor' /workspace/dsh/variants/v373-ntab/run/driver.cpp | head -20

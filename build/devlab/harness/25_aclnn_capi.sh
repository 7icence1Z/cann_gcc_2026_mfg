#!/bin/bash
# 25 — locate the aclnn tensor API implementation + check repeatable executor
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux

echo "===== 1. aclnn/acl_meta.h key decls ====="
grep -n -E 'aclCreateTensor|aclDestroyTensor|aclSetAclOpExecutorRepeatable|aclGetTensor|ACL_FLOAT|aclSetAclOpExecutorDisableCheck' \
     $AH/include/aclnn/acl_meta.h 2>/dev/null | head -30

echo
echo "===== 2. which .so exports aclCreateTensor / aclSetAclOpExecutorRepeatable ====="
for so in $AH/lib64/libascendcl.so $AH/lib64/libnnopbase.so $AH/lib64/libopapi.so $AH/lib64/libacl_op_compiler.so; do
  [ -f "$so" ] || continue
  n1=$(nm -D --defined-only "$so" 2>/dev/null | grep -c ' aclCreateTensor$')
  n2=$(nm -D --defined-only "$so" 2>/dev/null | grep -c ' aclSetAclOpExecutorRepeatable$')
  printf '  %-60s aclCreateTensor=%s repeatable=%s\n' "$(basename $so)" "$n1" "$n2"
done

echo
echo "===== 3. search every lib64 .so for aclCreateTensor ====="
for so in $AH/lib64/*.so; do
  if nm -D --defined-only "$so" 2>/dev/null | grep -q ' aclCreateTensor$'; then echo "  FOUND in $(basename $so)"; fi
done

echo
echo "===== 4. python side: does acl expose tensor create? (acl.so) ====="
PA=$(python3 -c 'import acl,os;print(os.path.dirname(acl.__file__))')
ls $PA/acl
grep -rn -E 'aclCreateTensor|create_tensor|SetAclOpExecutor' $PA/acl 2>/dev/null | head -10

echo
echo "===== 5. acl_meta.h includes ====="
head -40 $AH/include/aclnn/acl_meta.h

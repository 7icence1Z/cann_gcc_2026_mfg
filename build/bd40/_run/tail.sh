set +e
K=/workspace/dsh/wr/ab_ubdeep/proj_ub/op_kernel/radius.cpp
echo "=== staged kernel md5 ==="
md5sum $K /workspace/dsh/wr/ab_ubdeep/proj_ub/op_host/radius.cpp
echo "=== tail (entry) ==="
sed -n '2200,2252p' $K

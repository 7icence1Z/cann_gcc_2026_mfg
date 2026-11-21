#!/bin/bash
SDK=/usr/local/Ascend/cann-9.2.1
C=$SDK/asc/impl/basic_api/dav_c220
echo "=== c220 cc_to_ub: which funcs exist ==="
grep -n "copy_matrix_cc_to" $C/kernel_operator_fixpipe_impl.h
echo "--- v2 ---"
grep -n "copy_matrix_cc_to" $C/kernel_operator_fixpipe_v2_impl.h
echo "--- cube_others ---"
grep -n "copy_matrix_cc_to\|cc_to_ub\|__ubuf__" $C/kernel_operator_cube_others_impl.h
echo "=== c220 fixpipe_impl.h : line count ==="
wc -l $C/kernel_operator_fixpipe_impl.h $C/kernel_operator_fixpipe_v2_impl.h
echo "=== c220 fixpipe_impl.h : signatures (non-body) ==="
grep -n "__aicore__ inline\|LocalTensor<\|GlobalTensor<\|template" $C/kernel_operator_fixpipe_impl.h
echo "=== public interface header: Fixpipe decls ==="
grep -n "__aicore__ inline void Fixpipe\|__aicore__ inline*.*Fixpipe\|FixpipeV2\|void Fixpipe" $SDK/asc/include/basic_api/kernel_operator_fixpipe_intf.h
echo "=== intf impl ==="
grep -n "Fixpipe\|cc_to" $SDK/asc/impl/basic_api/kernel_operator_fixpipe_intf_impl.h
echo "=== struct_fixpipe.h tokens ==="
grep -n "TO_UB\|UB\|ub" $SDK/asc/include/basic_api/kernel_struct_fixpipe.h

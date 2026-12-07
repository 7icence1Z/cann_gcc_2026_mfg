#!/bin/bash
F=/usr/local/Ascend/cann-9.2.1/aarch64-linux/asc/include/basic_api/kernel_operator_vec_gather_mask_intf.h
echo "===== GatherMaskParams in intf ====="
grep -n "GatherMaskParams" -A12 $F | head -40
echo "===== GatherMask decls ====="
grep -n "GatherMask(" -B6 $F | head -120
echo "===== DONE ====="

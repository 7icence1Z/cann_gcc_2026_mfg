#!/bin/bash
set +e
SDK=/usr/local/Ascend/cann-9.2.1
C=$SDK/asc/impl/basic_api/dav_c220
echo "=== [1] QuantMode_t definition ==="
grep -rn "QuantMode_t" $SDK/asc/include/basic_api/kernel_struct_fixpipe.h | head -5
grep -rn "enum.*QuantMode_t" $SDK/asc/include | head -5
F=$(grep -rl "QF322B8_PRE" $SDK/asc/include | head -1)
echo "enum-ish file=$F"
grep -rn "QF322B8_PRE\|REQ8\|F322F16\|DEQ_SCALAR\|VDEQF16\|NoQuant" $SDK/asc/include/basic_api/kernel_struct_fixpipe.h | head -20
echo "--- find the real enum ---"
for g in $(grep -rl "QF322B8_PRE" $SDK/asc/include); do echo "## $g"; sed -n '/QuantMode_t/,/};/p' $g | head -40; done
echo
echo "=== [2] deqScalar / quantPre doc in the public intf header ==="
grep -n -B3 -A10 "deqScalar\|quantPre" $SDK/asc/include/basic_api/kernel_operator_fixpipe_intf.h | head -60
echo
echo "=== [3] c220 FixpipeL0C2GMImpl switch: which QuantMode cases ==="
sed -n '255,300p' $C/kernel_operator_fixpipe_impl.h
echo "--- v2 impl GM dispatch cases ---"
sed -n '430,495p' $C/kernel_operator_fixpipe_v2_impl.h
echo
echo "=== [4] SetFixpipePreQuantFlag impl (c220) ==="
sed -n '75,100p' $C/kernel_operator_fixpipe_impl.h

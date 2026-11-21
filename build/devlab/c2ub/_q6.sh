#!/bin/bash
set +e
SDK=/usr/local/Ascend/cann-9.2.1
S=$SDK/asc/include/basic_api/kernel_struct_fixpipe.h
C=$SDK/asc/impl/basic_api/dav_c220/kernel_operator_fixpipe_impl.h
V=$SDK/asc/impl/basic_api/dav_c220/kernel_operator_fixpipe_v2_impl.h
echo "### A. FixpipeParamsV220 fields (exact lines)"
grep -n "struct FixpipeParamsV220\|QuantMode_t quantPre\|uint64_t deqScalar\|bool reluEn\|uint8_t unitFlag\|bool isChannelSplit\|uint32_t dstStride" $S | head -20
echo
echo "### B. the deq-power-of-two bit-layout comment (exact line)"
grep -n "deq factor of uint64 bits" $C $V
sed -n "$(grep -n 'deq factor of uint64 bits' $C | head -1 | cut -d: -f1),+4p" $C
echo
echo "### C. scalar-quant dispatch lines (L0C->GM) in c220 v1"
grep -n "SetQuantPreImpl(fixpipeInfo.deqScalar)\|quantPre == QuantMode_t::DEQF16\|quantPre == QuantMode_t::VDEQF16" $C
echo
echo "### D. c220 v2 GM dispatch: QF322B8_PRE / REQ8 cases"
grep -n "case QuantMode_t::" $V
echo
echo "### E. public Fixpipe intf: int8 GM overload?"
grep -n "int8_t" $SDK/asc/include/basic_api/kernel_operator_fixpipe_intf.h | head -20
echo "--- the CFG_ROW_MAJOR overload set ---"
grep -n "Fixpipe(" $SDK/asc/include/basic_api/kernel_operator_fixpipe_intf.h | head -20
echo
echo "### F. the UB stub, for contrast (empty body)"
sed -n '186,206p' $V

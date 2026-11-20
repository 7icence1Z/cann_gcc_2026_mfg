#!/bin/bash
set +e
R=/workspace/dsh/ab
mkdir -p $R/A $R/B
cat $R/up/A.tgz.p* > $R/A.tgz && gunzip -f $R/A.tgz
cat $R/up/B.tgz.p* > $R/B.tgz && gunzip -f $R/B.tgz
tar -xf $R/A.tgz -C $R/A && tar -xf $R/B.tgz -C $R/B
echo "=== A ===" && md5sum $R/A/op_kernel/radius.cpp $R/A/op_host/radius.cpp $R/A/op_kernel/tiling_key_radius.h
echo "=== B ===" && md5sum $R/B/op_kernel/radius.cpp $R/B/op_host/radius.cpp $R/B/op_kernel/tiling_key_radius.h
echo "=== B SEL ===" && grep -n "SEL(DT_X" $R/B/op_kernel/tiling_key_radius.h
echo "=== B host key ===" && grep -n "DT_X = static" $R/B/op_host/radius.cpp

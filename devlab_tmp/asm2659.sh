#!/bin/bash
set +e
R=/workspace/run_9502
cd $R/up2659 || exit 1
cat p0.bin p1.bin p2.bin p3.bin p4.bin p5.bin > x.tgz
rm -rf $R/src2659
mkdir -p $R/src2659
tar xzf x.tgz -C $R/src2659
echo "== files"
ls -l $R/src2659/op_kernel $R/src2659/op_host
echo "== md5"
md5sum $R/src2659/op_kernel/radius.cpp

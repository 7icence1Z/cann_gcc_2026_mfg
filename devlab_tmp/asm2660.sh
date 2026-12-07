#!/bin/bash
set +e
R=/workspace/run_9502
cd $R/up2660 || exit 1
cat p0.bin p1.bin p2.bin p3.bin p4.bin p5.bin > x.tgz
rm -rf $R/src2660
mkdir -p $R/src2660
tar xzf x.tgz -C $R/src2660
echo "== files"
ls -l $R/src2660/op_kernel $R/src2660/op_host
echo "== md5"
md5sum $R/src2660/op_kernel/radius.cpp

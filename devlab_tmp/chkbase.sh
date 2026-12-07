#!/bin/bash
R=/workspace/run_9502
md5sum $R/src2646f16/op_kernel/radius.cpp
wc -c $R/src2646f16/op_kernel/radius.cpp
python3 -c "print(open('$R/src2646f16/op_kernel/radius.cpp','rb').read().count(b'\r\n'))"

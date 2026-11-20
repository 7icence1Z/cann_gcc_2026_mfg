#!/bin/bash
for v in v373-ntab v374-vecidx v376-tailfill v376tf3 v377-x0cut; do
  d=/workspace/dsh/variants/$v
  echo "########## $v ##########"
  echo "--- MD5.txt ---"
  cat $d/MD5.txt 2>/dev/null
  echo "--- src md5 ---"
  md5sum $d/src/op_kernel/radius.cpp 2>/dev/null
  echo "--- logs/ ---"
  ls -la $d/logs 2>/dev/null
  echo "--- 最后一次 build 日志尾部 ---"
  last=$(ls -t $d/logs/*.log 2>/dev/null | head -1)
  echo "lastlog=$last"
  if [ -n "$last" ] ; then
    tail -25 "$last"
  fi
  echo "--- install 里的 .so ---"
  find $d/install -name '*.so' 2>/dev/null
  echo "--- install 里内核 .o / json ---"
  find $d/install -name '*.o' -o -name 'kernel_bin_config*.json' 2>/dev/null | head -10
  echo
done
echo "########## 总结 ##########"
echo "期望 v377-x0cut kernel md5 : 708c2cc809a30765deebcf189f8040c2"
echo "期望 v376-tailfill 新 md5  : 见本地报告（旧 00309d4ef6aade018952f8e34e082c2f 是坏版，需重推）"

#!/bin/bash
# v593 真机：编译/安装的判定要素（kernel md5 staged vs end、rc、内核 .o 体积）
R=/workspace/dsh/wr/tabslim
for A in p574 p593; do
  echo "##### $A #####"
  echo "-- logs --"
  ls -l $R/$A/logs
  echo "-- staged/end kernel md5 --"
  grep -h -E "kernel md5" $R/$A/logs/*.log | tail -6
  echo "-- end marker / rc --"
  grep -h -E "\(end\)|BUILD_RC|install rc" $R/$A/logs/*.log | tail -6
  echo "-- kernel .o --"
  find $R/$A/proj/build -name "*.o" -printf "%s %p\n" 2>/dev/null | sort -n | tail -4
  echo "-- install opapi lib --"
  ls -l $R/$A/install/vendors/custom/op_api/lib 2>/dev/null | head -4
done
echo "##### kernel_md5.txt #####"
cat $R/p574/kernel_md5.txt; echo
cat $R/p593/kernel_md5.txt; echo

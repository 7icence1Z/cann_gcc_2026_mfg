#!/bin/bash
set +e
R=/workspace/run_9502
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
rm -rf $R/src_dbgP3 $R/src_dbgP4 $R/src_dbgP5
for T in P3 P4 P5; do cp -r $R/src_v2325_b4 $R/src_dbg$T; done
A='    Cast(offT, E, RoundMode::CAST_ROUND, C);'
# P3: return BEFORE the first Cast
sed -i "s|^$A\$|    if (C > 0) { return; }\n$A|" $R/src_dbgP3/op_kernel/radius.cpp
# P4: return AFTER the first Cast
sed -i "s|^$A\$|$A\n    if (C > 0) { return; }|" $R/src_dbgP4/op_kernel/radius.cpp
# P5: return just before the final scalar SetValue
B='    offT.SetValue((uint32_t)C, (int32_t)A.GetValue((uint32_t)(C - 1)));'
sed -i "s|^$B\$|    if (C > 0) { return; }\n$B|" $R/src_dbgP5/op_kernel/radius.cpp
grep -c "if (C > 0) { return; }" $R/src_dbgP3/op_kernel/radius.cpp $R/src_dbgP4/op_kernel/radius.cpp $R/src_dbgP5/op_kernel/radius.cpp
for T in P3 P4 P5; do
  bash $R/build.sh $R/src_dbg$T dbg$T > /tmp/b$T.log 2>&1
  echo "$T build rc=$? $(tail -1 /tmp/b$T.log)"
done

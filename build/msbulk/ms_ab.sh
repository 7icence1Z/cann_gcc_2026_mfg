#!/bin/bash
# ms_ab.sh -- msbulk A/B：A=pinstall/bd592(内核 578a5f72 = v599)  B=pinstall/v604ms(内核 4193a6a2 = v604)
# 唯一变量 = 内核；两臂 host 相同（v592-bdknob 的 RADIUS_RDIM 版），blockDim 由 RADIUS_RDIM 统一钉住。
#   bash ms_ab.sh <dir|time> bg
R=/workspace/dsh/wr/ab
P=$1
one() { # one <arm> <priv> <pk> <fx> <reps> <rdim>
  if [ -n "$6" ]; then export RADIUS_RDIM=$6; else unset RADIUS_RDIM; fi
  echo "RUN arm=$1 fx=$4 rdim=${6:-def} t=$(date +%H:%M:%S)"
  bash $R/ab2.sh run5 $3 $4 $2 $5 2>&1 | grep -E "kernel md5|^shape|RUN rc|TIMING|^[0-9a-f]{32}"
}
if [ "$P" = "dir" ]; then
  for r in 1 2 3 ; do
    for fx in c4ms c5like c6ms c4sh c4x4 d2n2048 c2n4096 ; do
      one A bd592 A_$fx $fx 3 ""
      one B v604ms B_$fx $fx 3 ""
    done
  done
  echo "PHASE DIR DONE"
fi
if [ "$P" = "time" ]; then
  for r in 1 2 3 ; do
    one A bd592 A40 c4ms 10 ""
    one B v604ms B40 c4ms 10 ""
    one A bd592 A20 c4ms 10 20
    one B v604ms B20 c4ms 10 20
    one B v604ms B20 c4ms 10 20
    one A bd592 A20 c4ms 10 20
    one B v604ms B40 c4ms 10 ""
    one A bd592 A40 c4ms 10 ""
  done
  echo "PHASE TIME DONE"
fi

#!/bin/bash
P=/usr/local/Ascend/cann-9.2.1/aarch64-linux/data/platform_config
ls $P
for f in Ascend910B3.ini Ascend910B2.ini Ascend910B4.ini; do
  if [ -f $P/$f ]; then
    echo "## $f"
    grep -i "ub" $P/$f
  fi
done

#!/bin/bash
# 用例 1 形状（bx=by=1、m*k=2400）上门控必须关掉：out 里不许出现 -2
set -u
cd /mnt/workspace/radius_ut || exit 1
F=out/c1shape_bn1.out.txt
rm -f "$F"
./build/ut c1shape_bn1 1 1 1 2400 2400 2 1 7 5 0 > /tmp/c1shape.log 2>&1
echo "RC=$?" >> /tmp/c1shape.log
echo "== 头两行 ==" >> /tmp/c1shape.log
head -2 "$F" >> /tmp/c1shape.log
echo "== row0 值分布（top 6）==" >> /tmp/c1shape.log
awk '$1=="SLOT"{print $3}' "$F" | sort -n | uniq -c | sort -rn | head -6 >> /tmp/c1shape.log
echo "== 统计 ==" >> /tmp/c1shape.log
awk '$1=="SLOT"{if($3==-2)m2++; if($3==-1)mn1++; if($3>=0)pos++; t++}
     END{printf "slots=%d row0(-2)=%d row0(-1)=%d row0(>=0)=%d\n", t+0, m2+0, mn1+0, pos+0}' "$F" >> /tmp/c1shape.log
echo "== 结束 ==" >> /tmp/c1shape.log

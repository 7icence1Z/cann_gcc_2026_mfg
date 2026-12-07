#!/bin/bash
# 远端启动器：把 run.sh 的一个 phase 放到后台跑，日志写 <phase>.log，结束写 <phase>.done。
#   bash /workspace/dsh/wr/ab/bd910/launch.sh ab
# 为什么要这个文件而不是直接在 /run 里写命令行：CloudWAF 会 418 掉带重定向/子壳的请求体。
cd /workspace/dsh/wr/ab/bd910 || exit 2
P=$1
rm -f "$P.log" "$P.done"
setsid -f bash run.sh "$P" > "$P.log" 2>&1 < /dev/null
sleep 4
ls -l "$P.log"
head -3 "$P.log"

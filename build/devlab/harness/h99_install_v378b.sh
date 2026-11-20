#!/bin/bash
# h99 — 安装 lead 改过的 v378b，然后跑"体积税"专格：
#   fp32 D=3 m=75 K=32 n=1024  dense(fill=1.0) ⇒ 全槽满 ⇒ p6need=0 ⇒ 两臂走同一条标量路径
#   同一把锁内 A/B 交替 10 轮，每轮 30 reps，取 min，报 10 个 min 的中位数
set +e
REP=/workspace/dsh/reports
S=/workspace/dsh/bin
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
mkdir -p $REP
echo '===== 0. 前置：此刻有没有别人在碰设备 ====='
ps -eo pid,etime,args | grep -E 'c2_ab|c2_waitagg|driver[0-9]|driver2|driver ' | grep -v grep | head -10
echo '--- 空则继续 ---'
echo
echo '===== 1. install v378b ====='
bash /workspace/dsh/scripts/h64_install.sh /workspace/dsh/variants/v378b-p6tail 2>&1 | tail -12

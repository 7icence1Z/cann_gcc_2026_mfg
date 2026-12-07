#!/bin/bash
# bd910 —— 第 2 步（五格 A/B）与第 3 步（同进程 c7→c8 三组）的远端执行体。
#   bash <R>/bd910/run.sh probe     # 仪器自检：c2 在 RDIM=20 与 RDIM=8 各跑一次
#   bash <R>/bd910/run.sh ab        # 第 2 步：3 轮 × 5 格 × 两臂（A=原规则, B=逐格最优 B）
#   bash <R>/bd910/run.sh combo     # 第 3 步：3 轮 × 3 组，同一进程先 c7 后 c8
# 包：pinstall/bd592（内核 md5 578a5f72…，血统 v574-reblood536）
set +e
P=$1
R=/workspace/dsh/wr/ab
PN=bd592
I2=$R/pinstall/$PN/vendors/custom
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
source /workspace/dsh/bin/npu.sh
export LD_LIBRARY_PATH=$I2/op_api/lib:/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64:$LD_LIBRARY_PATH
export ASCEND_CUSTOM_OPP_PATH=$I2:$ASCEND_CUSTOM_OPP_PATH
export VAR_NAME=$PN
export VAR_MD5=$(cat $R/pinstall/$PN/kernel_md5.txt)
echo "=== BD910 phase=$P start $(date +%H:%M:%S) host=$(hostname)"
echo "=== install tree=$I2 kernel_md5=$VAR_MD5"
npu_acquire bd910-$P || exit 1
trap 'npu_release' EXIT
npu_fp

if [ "$P" = "probe" ] ; then
  echo "=== PROBE c2 @ default vs @ 8"
  unset RADIUS_RDIM
  $R/driver3 $R/fx_c2x2fp32 20
  RADIUS_RDIM=8 $R/driver3 $R/fx_c2x2fp32 20
  npu_fp
fi

if [ "$P" = "ab" ] ; then
  # 5 轮；奇偶轮交换臂顺序（ABBA）⇒ 抵消「越跑越热/越跑越静」的单向漂移
  for r in 1 2 3 4 5 ; do
    for spec in c1:c1n1024:0 c7:c7n1024:48 c2:c2x2fp32:8 c8:c8y2fp16:8 c3:c3f16:16 ; do
      sh=${spec%%:*}
      rest=${spec#*:}
      fx=${rest%%:*}
      bb=${rest#*:}
      even=$((r % 2))
      if [ "$even" = "0" ] ; then
        echo "=== AB r=$r shape=$sh order=BA t=$(date +%H:%M:%S)"
      else
        echo "=== AB r=$r shape=$sh order=AB t=$(date +%H:%M:%S)"
      fi
      # 真·交错：按 order 逐臂跑
      if [ "$even" = "0" ] ; then seq="B A" ; else seq="A B" ; fi
      for arm in $seq ; do
        if [ "$arm" = "A" ] ; then
          echo "--- AB r=$r shape=$sh arm=A rdim=default t=$(date +%H:%M:%S)"
          unset RADIUS_RDIM
          OUTBIN=$R/bd910_${sh}_A_r${r}.bin timeout 600 $R/driver3 $R/fx_$fx 30
          echo "  outbin A $(md5sum $R/bd910_${sh}_A_r${r}.bin | cut -c1-32)"
        else
          echo "--- AB r=$r shape=$sh arm=B rdim=$bb t=$(date +%H:%M:%S)"
          RADIUS_RDIM=$bb OUTBIN=$R/bd910_${sh}_B_r${r}.bin timeout 600 $R/driver3 $R/fx_$fx 30
          echo "  outbin B $(md5sum $R/bd910_${sh}_B_r${r}.bin | cut -c1-32)"
        fi
      done
      npu_fp
    done
  done
fi

if [ "$P" = "combo" ] ; then
  for r in 1 2 3 ; do
    for g in 1 2 3 ; do
      if [ "$g" = "1" ] ; then ba=32 ; bb=8 ; fi
      if [ "$g" = "2" ] ; then ba=48 ; bb=8 ; fi
      if [ "$g" = "3" ] ; then ba=48 ; bb=20 ; fi
      echo "=== COMBO r=$r g=$g c7_rdim=$ba c8_rdim=$bb t=$(date +%H:%M:%S)"
      timeout 600 $R/driver4 $R/fx_c7n1024 $ba $R/fx_c8y2fp16 $bb 20 \
        $R/bd910_c7_g${g}_r${r}.bin $R/bd910_c8_g${g}_r${r}.bin
      echo "  outbin c7 $(md5sum $R/bd910_c7_g${g}_r${r}.bin | cut -c1-32) c8 $(md5sum $R/bd910_c8_g${g}_r${r}.bin | cut -c1-32)"
    done
    npu_fp
  done
fi

echo "=== BD910 DONE phase=$P $(date +%H:%M:%S)"
touch $R/bd910/$P.done

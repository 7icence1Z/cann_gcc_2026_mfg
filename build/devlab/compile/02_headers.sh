#!/bin/bash
# 02 —— 头文件普查：c220(910B3) 上到底有哪些原语、各支持什么 dtype
CANNDIR=/usr/local/Ascend/cann-9.2.1
VER=$(ls -d $CANNDIR/*-linux 2>/dev/null | head -1)
echo "toolkit root = $VER"

echo
echo "===== 1. asc 树在哪 ====="
find $CANNDIR -maxdepth 4 -type d -name asc 2>/dev/null | head
ASCINC=$(find $CANNDIR -maxdepth 5 -type d -name asc 2>/dev/null | head -1)
echo "ASCINC=$ASCINC"
ls $ASCINC 2>/dev/null | head -20

echo
echo "===== 2. basic_api 里的 arch 目录（哪些架构有独立实现）====="
ls -d $ASCINC/impl/basic_api/*/ 2>/dev/null | sed 's#.*/basic_api/##'
echo "--- some dirs ---"
ls $ASCINC/impl/basic_api/ 2>/dev/null | head -30

echo
echo "===== 3. ArithProgression 在哪（第 160 炮 RE 的那个）====="
find $CANNDIR -iname '*arithprogression*' 2>/dev/null | sed "s#$CANNDIR/##" | head -20
echo "--- 16777(3510) vs c220 ---"
find $CANNDIR -iname '*arithprogression*' 2>/dev/null | grep -c '3510' || true

echo
echo "===== 4. Muls 的 dtype 支持 ====="
for f in $(find $ASCINC -iname '*muls*' 2>/dev/null | head -10); do
  echo "--- ${f#$ASCINC/}"
  grep -nE 'SupportType|IsSameType|int32_t|float.*half' "$f" 2>/dev/null | head -8
done

echo
echo "===== 5. Cast 的 dtype 支持 ====="
for f in $(find $ASCINC -iname '*vec_cast*' 2>/dev/null | head -6); do
  echo "--- ${f#$ASCINC/}"
  grep -nE 'SupportType|__in_pipe__' "$f" 2>/dev/null | head -8
done

echo
echo "===== 6. CreateVecIndex / GatherMask 签名 ====="
find $ASCINC -iname '*createvecindex*' 2>/dev/null | sed "s#$ASCINC/##" | head
find $ASCINC -iname '*gathermask*' 2>/dev/null | sed "s#$ASCINC/##" | head

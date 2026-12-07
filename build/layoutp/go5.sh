set +e
S=/workspace/dsh/scripts/lay_ab.sh
# 1) 尺子零点：两份**逐字节相同**的内核（.o md5 都是 8f1d7452/395dd9c2）
bash $S long2 3 20 v511-f2cast v557-lay-swap
# 2) 唯一改了字节的扰动：noinline 再确认一遍（更大分母）
bash $S long2 3 20 v511-f2cast v558-lay-nigrid
# 3) fp32 的 c7 双胞胎（c1 形）会不会被 noinline 拖慢
bash $S c1n1024 6 30 v511-f2cast v558-lay-nigrid
echo BATCHDONE

import io

p = 'build/devlab/harness/wr_diag_runs.log'
s = io.open(p, encoding='utf-8', newline='').read()

# 1) 把误改的小标题还原
bad = '## 运行 4 · bit5（空槽尾段改 DataCopyPad UB->GM））'
assert s.count(bad) == 1, s.count(bad)
s = s.replace(bad, '## 复现')

# 2) 插入运行 4（bit5）
block = u"""## 运行 4 · bit5（空槽尾段从逐槽标量改 UB->GM DataCopyPad）· reps=6 × 5 = 30 配对样本/格 · md5 a6fd25a1
# 目的：一个坑同时问三件事 —— ① 这条原语链在真机上能不能编过；② 语义是不是逐字节相同；③ 有没有提速。
# 形态：每查询 csu=(cs+3)&~3 向上 32 B，[cs,csu) 仍标量（≤3 槽），[csu,kk) 两条 DataCopyPad（行 0/行 1 各一次），
#       源 = sel(oTT) 的 int64 视图（Duplicate 0xFFFFFFFF 2*kk 次），前后 PipeBarrier<PIPE_ALL>，函数尾 PipeBarrier<PIPE_MTE3>。
VARIANT=wr-diag MD5=a6fd25a15e039d827de3f0f21494027f D=3 reps=6 dmask=4294967297
CELL fp16=1 n=1024  m=75  K=32   fills=269   | d0: 27.600 d32: 33.220 | d32-d0 med +1.060 p10 +0.140 p90 +2.200 +28/30
HASH d0:055018a61258a3ce/z2131 d32:055018a61258a3ce/z2131=d0
CELL fp16=1 n=1024  m=40  K=60   fills=258   | d0: 27.360 d32: 35.600 | d32-d0 med +1.700 p10 +0.560 p90 +2.360 +29/30
HASH d0:012bec659e3aa8f2/z2142 d32:012bec659e3aa8f2/z2142=d0
CELL fp16=1 n=1024  m=60  K=40   fills=258   | d0: 27.940 d32: 34.740 | d32-d0 med +1.300 p10 +0.360 p90 +2.060 +27/30
HASH d0:65e7c4ba9ccdcc81/z2142 d32:65e7c4ba9ccdcc81/z2142=d0
CELL fp16=1 n=1792  m=20  K=120  fills=211   | d0: 34.980 d32: 38.820 | d32-d0 med +2.500 p10 +0.620 p90 +3.180 +29/30
HASH d0:fab66a26c49d55ef/z2189 d32:fab66a26c49d55ef/z2189=d0
CELL fp16=1 n=1792  m=75  K=32   fills=281   | d0: 35.440 d32: 41.840 | d32-d0 med +1.100 p10 +0.180 p90 +2.800 +27/30
HASH d0:0fb424c5b5840a44/z2119 d32:0fb424c5b5840a44/z2119=d0
CELL fp16=1 n=1792  m=40  K=60   fills=275   | d0: 35.000 d32: 42.420 | d32-d0 med +1.440 p10 +0.800 p90 +2.520 +29/30
HASH d0:51a0811af2e2f4fa/z2125 d32:51a0811af2e2f4fa/z2125=d0
CELL fp16=1 n=1792  m=60  K=40   fills=252   | d0: 35.660 d32: 41.860 | d32-d0 med +1.880 p10 +0.760 p90 +3.020 +29/30
HASH d0:cb398567a7451a9a/z2148 d32:cb398567a7451a9a/z2148=d0
CELL fp16=1 n=256   m=20  K=120  fills=231   | d0: 19.280 d32: 24.180 | d32-d0 med +2.040 p10 +0.620 p90 +3.220 +29/30
HASH d0:ad4d4c96aa956a0a/z2169 d32:ad4d4c96aa956a0a/z2169=d0
CELL fp16=1 n=256   m=75  K=32   fills=274   | d0: 19.820 d32: 26.940 | d32-d0 med +1.100 p10 +0.240 p90 +2.700 +28/30
HASH d0:598c54f943fcab79/z2126 d32:598c54f943fcab79/z2126=d0
CELL fp16=1 n=256   m=40  K=60   fills=233   | d0: 21.240 d32: 26.280 | d32-d0 med +1.340 p10 -0.740 p90 +2.900 +20/30
HASH d0:5f139fed0e9aaa63/z2167 d32:5f139fed0e9aaa63/z2167=d0
CELL fp16=1 n=256   m=60  K=40   fills=232   | d0: 21.940 d32: 26.600 | d32-d0 med +1.340 p10 +0.080 p90 +2.780 +27/30
HASH d0:af9a9ef4b7a834e0/z2168 d32:af9a9ef4b7a834e0/z2168=d0
# 裁决（三条）：
# ① 编译：LocalTensor<int64_t> + GlobalTensor<int64_t>::SetGlobalBuffer(__gm__ int64_t*) + UB->GM DataCopyPad
#    在 bisheng 15.0.5 / CANN 9.2.1 / 910B3 上**编译通过、运行不 RE** ⇒ 这条原语链从"三处未验证"降为"已验证"。
# ② 语义：全部 32 格 HASH 与空槽计数 z 与 d0 **逐字节相同** ⇒ 32 B 对齐/越界覆盖的担心不成立。
# ③ 速度：d32-d0 中位数**全正**（+1.06 … +2.50 µs，20–29/30 同号）⇒ 逐查询 pad **比逐槽标量慢**。
#    开销来源：每核 40 次 pad 调用（20 查询 × 2 行）+ 每查询一次 Duplicate(2*kk) + 每查询一次 PipeBarrier<PIPE_ALL>。
#    ⇒ 单次 pad 的固定开销 ≈ 40–60 ns，正好吃掉"212 次标量写"省下来的钱（标量单价 ≈ 10–16 ns/次，且可流水）。
#    ⇒ **逐查询 pad 形态判死（实测负）**；写端要赢必须做成"每核 1–2 次大 pad"（S2 先铺后打洞），
#       而 S2 要求把命中写挪到 pad 之后 ⇒ 需要重排查询循环，本轮未做。

## 复现"""
s = s.replace('## 复现', block, 1)
io.open(p, 'w', encoding='utf-8', newline='').write(s)
print('OK log bytes', len(s))

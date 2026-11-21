# v523-pp —— 每块的 DMA 延迟从来没被藏起来

血统：`v511-f2cast`（纪录包，均分 **24.867**）。**只动 fp32 臂**。

## 1. 唯一变量

`RadiusGridScan`（真正在跑的那条稠密臂，见 `ops/radius/v522-vslock/NOTES.md` §0 的死臂自查）
的块循环原来是：

```cpp
for (nbase += NB) {
    DataCopy(raw, gx[nbase*DD], nf8);
    SetFlag<MTE2_V>(0); WaitFlag<MTE2_V>(0);   // ← 立刻等，延迟裸露
    Duplicate/Gather ; for q { ... } ; SetFlag<V_MTE2>(1); WaitFlag<V_MTE2>(1);
}
```

改成 ping-pong（唯一变量 = **多一份 `rawB` + 每个缓冲各自一对旗**）：

```cpp
// 循环前：发第 0 块
DataCopy(raw, gx[0], nf00); SetFlag<MTE2_V>(0);
for (nbase += NB, ++itc) {
    WaitFlag<MTE2_V>(itc&1);                       // 只等本块（上一轮已发）
    if (nbase + NB < n) {                          // 立刻发下一块到另一个缓冲
        if (itc >= 1) WaitFlag<V_MTE2>(2 + ((itc+1)&1));   // WAR：该缓冲的 Gather 已结束
        DataCopy(itc&1 ? raw : rawB, ...); SetFlag<MTE2_V>((itc+1)&1);
    }
    src = (itc&1) ? rawB : raw;
    Duplicate/Gather(src) ; for q { ... }
    SetFlag<V_MTE2>(2 + (itc&1));                  // 只 Set，等的位置已挪到下一轮
}
// 循环外把 pendM/pendV 记账的残留消费掉
```

## 2. 为什么值得试

1. **v520（03:46，真读数）**：一次每核建表（1024 次 64 位 SetValue）在 c6 上值 **+34.92 µs**、c4 +11.59、
   c5 +8.15 ⇒ 这条臂上"每核固定/串行项"是真钱，量级远超噪声。
2. 结构上，块循环**套在**"每 QM 条查询"的外层 ⇒ 每核的串行 DMA 延迟次数 = `查询块数 × 块数`；
   而每块的向量+标量活（nq 条查询 × 稠密扫）是 µs 量级 ⇒ 预取能把这段延迟几乎完全遮住。
3. fp16 半边**一个字都没动**（UB 预算不够：fp16 要 36 KB 额外，ubEnd 会到 201472 B 越过 188 KB 静态闸，
   整条稠密臂会 `return false` 退化成死路 ⇒ 本包只做 fp32；fp16 待 fp32 读数成立后再想办法）。

## 3. UB 账

fp32 DD=3：`oRAW`(24576) 之后再要一份 24576 ⇒ ubEnd **164608 → 189184 B** < 188*1024 = 192512 ✓（余量 3.3 KB）。
FP16 实体化里 `oRAWB` 增量 0、`rawB` 长度 1 ⇒ 那半边布局逐字节不变。
（`wOK`（攒批闸，`wEnd <= 188 KB`）在基线里本来就是 false ⇒ 本包不改变攒批开关。）

## 4. 判据（发炮前登记）

- **c4 ≤ 1240 µs（−8%）或 c6 ≤ 425 µs（−7%）** ⇒ 块 DMA 延迟裸露是真的；下一发把 fp16 半边也做
  （做法：把 fp16 的 `rawH` 缩成 `NB*DD` 的一半宽度双缓冲，或让 fp16 复用 `rawB` 当 Cast 落点以省 12 KB）。
- **三格 ms 全在 ±0.5% 内** ⇒ 延迟已被"每块 nq 条查询"遮住 ⇒ 本条关闭。
- 任何 WA / 内核 hang（TLE）⇒ 旗记账有洞，立刻回滚。

## 5. 读数

sid `未发`。内核 md5 `0E9FE26BA8463CB2CD6F34BC04B821DD`。

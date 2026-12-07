# v2648wb — batched hit-row write-back (cells arm)

**血统**: `devlab_tmp/v2646-fp16cells`（kernel md5 `98991d126591463ca9fc5c5b0bf14457`, 289 936 B；
本包 kernel `8add955a92aeef215b271f2382213eaf`, 290 932 B, CRLF=0）
**唯一变量**: `RadiusCellUB2D` 的逐查询落盘 → 批量落盘。
- 旧 `RadiusCubRow()`（L1952–1980）每查询：2×`Duplicate` + 2×`Cast` + 2×`DataCopyPad` +
  `SetFlag/WaitFlag<MTE3_V>` + 2×`PipeBarrier<PIPE_ALL>` ⇒ **每查询一次 MTE3 等待**。
- 新 `RadiusCubRowStage()`：只做 2×`Duplicate` + 2×`Cast`，把 int64 行写进 UB 槽
  `u.r64[slot*kk]` / `u.r64b[slot*kk]`（复用原有 2 个 256×int64 缓冲，**UB 零增长**）。
- 新 `RadiusCubRowFlush()`：一次 `PipeBarrier<PIPE_ALL>` 后把整批 `2*nq` 条 `DataCopyPad`
  背靠背发出，**一次** `SetFlag/WaitFlag<MTE3_V>` 收尾。
- 批大小 `bmax = clamp(256/kk, 1, 8)`（kk=32 → 8，kk=64 → 4，kk=256 → 1）；
  每个 `ci` 块末尾补一次 flush，所以批不会跨块。

## 为什么不是已封方向
「写端攒批」这条杆（`v372` burst sink / `v604-msbulk` / `v606-kk512`）闭的是**换一种 bulk
`DataCopy` / 收窄窗口 / 空槽预填**；这里没有改写出形态、没有预填、没有改窗口，
只把**每查询一次 MTE3 同步**摊成**每批一次**，UB 分配与写序列都不变。
写端总字节数、写入地址序列、`-1` 语义全部逐字节相同 ⇒ 语义零风险。

## 预期与判据（预登记）
- 依据：`p1v2647nr`（norow 探针）实测 c6 `126.48 → 91.66 µs` ⇒ 旧 `RadiusCubRow` 总价
  ≈35 µs（85 查询/核 ⇒ 741 cycle/查询），其中 MTE3 等待占大头。
- 预期 c6 −12…−19 µs（126.5 → ~108…114），c4 −5…−9 µs（109.8 → ~101…105）。
- **判据**：c6 或 c4 中位数下降 ≥5 µs 且 0 mismatch ⇒ 采纳；否则回滚。
- 反证条件：若 c6 仅降 <3 µs，说明 MTE3 等待不是 Row 的主项，改攻 `QVec` 的 V→S。

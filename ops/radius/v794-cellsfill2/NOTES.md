# v794-cellsfill2

- 血统：`v735-qcells-ncby-n`（kernel md5 `1E4C94B33E72944ED468D35C0991F6EA` → 本包 `591E74B94CAA0F113EAF7E7A896F0043`，+3125 B），host / tiling 一字未动。
- **唯一变量**：`Process` 顶层（早于 fast/slow 分路）在 cells 档门内**全体协作整段预填**整张输出 `[0,m·k)` 两平面为 `(-1,-1)`（512 槽 int32 `Duplicate` 图案 + `DataCopyPad`，每核 1/bn 连续段），一次 `SyncAll`，并删掉 `RadiusCellGroup` 的逐槽尾写。
- v793 的教训（真机）：把范围写成 `[qs0,qs1)` ⇒ **384.8 → 212.8 µs（−44.7%）但 34990/768000 错**，因为写属主是「格子 ticket ∈ [qs0,qs1)」而不是查询区间。收益方向已证，本包只改“范围”。
- 门（逐核同值，防死锁）：`bx==1 && by==1 && m∈[512,65536] && k%8==0 && n∈[1024,1<<24] && r>0 && r2 有限 && o0 64B 对齐 && armWorth` ⇒ c1/c2/c7/c8 构造性不进；c3（m≈1500）被 `armWorth` 踢出（v725 已证）。
- 预登记判据：① `_suite_vec` 29/29；② 真机 `ab24_c4_*` `verify=PASS 0/768000` 且 **< 260 µs**；③ `ab24_c5_*`/`ab24_c6b_*` 同样 PASS 且下降；④ 判题 8/8 Pass、precision 全 1、c4/c5/c6 同降 ≥20%。
- 未发（等发炮）。

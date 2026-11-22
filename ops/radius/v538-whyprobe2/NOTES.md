# v538-whyprobe2 —— **纯 host 的 (bx,by) 尺**（v537 的修正版）

- 血统：`ops/radius/v511-f2cast`（内核 md5 578A5F72D1078AB46483E2DB7076E1DA，本包内核 578A5F72D1078AB46483E2DB7076E1DA => SAME）
- 本包 host md5：19F2FE5C02CF3E774B3B8D44D19B3B96
- 唯一变量：`op_host/radius.cpp` 的 `tiling->spin` 从 `0` 改成 `1 + (bx-1) + 4*(by-1)`（钳 24）。
- **为什么有这一发**：v537 在同一处补丁里把 `tiling->spin = spin;` **误删了** => tiling 里的 spin 仍是 0
  => v537 是**逐字节 no-op**（它的读数因此变成同字节噪声锚：c7 +6.96、c8 +5.71、其余 <=0.71）。
- 判据（预登记）：8 格都必须出现约 **+70 us** 的底噪（base 1 接线正控）；若连它都没有 => 尺子没接线；
  档 = round(Delta/70) = 1+b+4c => bx = 1+b、by = 1+c。
  这一步决定 c4/c5/c6（13x/12.7x/7.2x）**是否根本没走稠密臂**（`bx>1` => `a.seg=1` => 逐查询标量链）。
- 风险：纯 host，内核逐字节不动 => 无 WA/RE。
- 发炮：排队中

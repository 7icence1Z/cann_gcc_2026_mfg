# v2116-t29-combo

## 血统与校验
- 父包：`v2102-c3-csr-unlock`（T26 最佳 `39.060`，sid `6b0d5fa985ad43bbe099d529`）
- 父包 md5：
  - `op_host/radius.cpp`: `e1073e93b2aeab2757612cb6dce7ff76`
  - `op_kernel/radius.cpp`: `a4dc87618d64d969b7c6a545c047415e`
  - `op_kernel/radius_tiling.h`: `1036a15004028cf2b3069319c56a7618`
  - `op_kernel/tiling_key_radius.h`: `afada4ae46bf3485043760dd0bd40bde`
- 本包 md5：
  - `op_host/radius.cpp`: `0fecb0d80f030b3da24c74daea503df4`
  - `op_kernel/radius.cpp`: `f215457a977a5f2d7104b04cf551a31f`
- 本包发炮状态：待发（T29）

## 合并的 5 个正交已验证改动（按用户要求「多候选正交即合成一发」）
1. **v2111（c2 multiB segRot）**：`op_kernel/radius.cpp` `RadiusSmallDirect`，仅 `segB = bx>1 && d==2 && !fp16 && by>=1`（c2）走批级环序旋转表，c8 保持薄路不变。
2. **v2112（c5 D=3 QTAIL + G=12）**：`op_kernel/radius.cpp` `RadiusGlobalCSR<3>`，32 B 对齐 QTAIL 预填去标量尾 + 2 道 V_S，3D 网格 `G=10->12 (C=1000->1728)`（含 4 行分批 DMA 避免 `hblk` 越界与 `ccap=1736`）。
3. **v2113（c4 QCID-VEC + MYFOLD）**：`op_kernel/radius.cpp` `RadiusGlobalCSR<2>`（`!FP16 && !kW`），查询侧格号复用向量平面计算，非 halo 写游标折叠 `cMy/qMy`（含 `PipeBarrier<PIPE_ALL>()`）。
4. **v2114（c6 真 CSR 解锁）**：`op_host/radius.cpp` + `op_kernel/radius.cpp`，新增 `kAny = D==2 && !FP16 && 3<=k<=63 && 256<=n<=8192 && m<=163840` 并列入口，拆 `kW=(k&7)!=0` 与 `kAln=(k&3)!=0`，支持 `Gs{32,24,16,12,8} x hInO1 x stg` 三态搜索及 `kScal` 标量直写回退（省 Stage 6 与第 6 次 SyncAll）。
5. **v2115（c1/c7 薄路地板突破）**：`op_host/radius.cpp` 单批薄路 `B` 成本模型（c1/c7 `cap 19->11`）+ `op_kernel/radius.cpp` `RadiusSmallDirect` `Tb 4->8`（不动 D=3 `GatherMask`，不动 UB 布局）。

## 为什么不是已封方向
- 全部 5 项均避开 T28 退化因子（无 D=3 `GatherMask`、无 `runmerge/firstk`、无无保护的大块修改）与 §0.5 已闭方向。

## 预期增益与预登记反证判据（`[UNVERIFIED]`）
- 预期 c6 解锁 CSR（218.9 -> 40..70 us，+2.5..5 均分），c1/c7 -0.41 us（+0.8..1.3），c5 -15..20%（+0.4..0.6），c2 -0.10..0.20 us（+0.12..0.25），c4 小幅正收益（+0.02..0.13）；总均分预期 **43..47+**（相对 v2102 `39.060`）。
- 反证判据：若 c1 >= 7.00 us 或 c7 >= 7.38 us，下轮回退 v2115；若 c6 仍 > 200 us，进一步检查 c6 真实 k/n/m 落点。

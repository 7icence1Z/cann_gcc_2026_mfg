# v241-bf16 私有证据（build/_v241_io/run_evidence.py）

- v218 kernel md5 `B2B1D4F8AA337BFDFD45E0F6627F824A`
- v241 kernel md5 `71FCB5DB39EA69874378685F5E4F60A1`
- 参照语义格：`wrap-attrlocal-global-scan`（= v218，`tools/radius_ref.py` md5 `7451A646E7C85C8993F1444273626FF2`）

## A 组：f32/f16 无回归（v218 与 v241 逐字节相同）

| 用例 | dtype | E | bn | v218==v241 | v241==参照 |
|---|---|---|---|---|---|
| A01_f32_single | f32 | 256 | 1 | yes | yes |
| A01_f32_single | f32 | 256 | 3 | yes | yes |
| A01_f32_single | f32 | 256 | 7 | yes | yes |
| A02_f16_single | f16 | 256 | 1 | yes | yes |
| A02_f16_single | f16 | 256 | 3 | yes | yes |
| A02_f16_single | f16 | 256 | 7 | yes | yes |
| A03_f32_bx3by3 | f32 | 256 | 1 | yes | yes |
| A03_f32_bx3by3 | f32 | 256 | 3 | yes | yes |
| A03_f32_bx3by3 | f32 | 256 | 7 | yes | yes |
| A04_f16_bx3by3 | f16 | 256 | 1 | yes | yes |
| A04_f16_bx3by3 | f16 | 256 | 3 | yes | yes |
| A04_f16_bx3by3 | f16 | 256 | 7 | yes | yes |
| A05_f32_k_gt_n | f32 | 112 | 1 | yes | yes |
| A05_f32_k_gt_n | f32 | 112 | 3 | yes | yes |
| A05_f32_k_gt_n | f32 | 112 | 7 | yes | yes |
| A06_f16_k_gt_n_d3 | f16 | 112 | 1 | yes | yes |
| A06_f16_k_gt_n_d3 | f16 | 112 | 3 | yes | yes |
| A06_f16_k_gt_n_d3 | f16 | 112 | 7 | yes | yes |
| A07_f32_m_gt_n | f32 | 800 | 1 | yes | yes |
| A07_f32_m_gt_n | f32 | 800 | 3 | yes | yes |
| A07_f32_m_gt_n | f32 | 800 | 7 | yes | yes |
| A08_f16_n_gt_m | f16 | 96 | 1 | yes | yes |
| A08_f16_n_gt_m | f16 | 96 | 3 | yes | yes |
| A08_f16_n_gt_m | f16 | 96 | 7 | yes | yes |
| A09_f32_emptybatch | f32 | 80 | 1 | yes | yes |
| A09_f32_emptybatch | f32 | 80 | 3 | yes | yes |
| A09_f32_emptybatch | f32 | 80 | 7 | yes | yes |
| A10_f32_r0 | f32 | 40 | 1 | yes | skip(r=0) |
| A10_f32_r0 | f32 | 40 | 3 | yes | skip(r=0) |
| A10_f32_r0 | f32 | 40 | 7 | yes | skip(r=0) |
| A11_f16_k128 | f16 | 6400 | 1 | yes | yes |
| A11_f16_k128 | f16 | 6400 | 3 | yes | yes |
| A11_f16_k128 | f16 | 6400 | 7 | yes | yes |
| A12_f32_n1m1 | f32 | 1 | 1 | yes | yes |
| A12_f32_n1m1 | f32 | 1 | 3 | yes | yes |
| A12_f32_n1m1 | f32 | 1 | 7 | yes | yes |
| A13_f16_ignsame | f16 | 300 | 1 | yes | yes |
| A13_f16_ignsame | f16 | 300 | 3 | yes | yes |
| A13_f16_ignsame | f16 | 300 | 7 | yes | yes |

A 组合计 39/39 逐字节相同（且与参照一致或 r=0 跳过）

## B 组：bf16 真实分岔（与 numpy fp32 精确参照比，并量 v218 的命中率）

| 用例 | E | golden 命中槽 | v241(bf16) 命中率 | v241(f32 孪生) 命中率 | v218 误解码命中率 |
|---|---|---|---|---|---|
| B1_bf16_single_d2 | 24 | 11 | 1.000000 | 1.000000 | 0.375000 |
| B2_bf16_by2_d3 | 64 | 28 | 1.000000 | 1.000000 | 0.335938 |
| B3_bf16_bx3by3_d3 | 60 | 2 | 1.000000 | 1.000000 | 0.466667 |
| B4_bf16_single_d2_k6 | 60 | 38 | 1.000000 | 1.000000 | 0.575000 |
| B5_bf16_by2_d3_k8 | 160 | 39 | 1.000000 | 1.000000 | 0.418750 |
| B6_bf16_single_d2_k4 | 24 | 12 | 1.000000 | 1.000000 | 0.437500 |

B 组：6/6 例 `v241(bf16)` 与 `v241(f32 孪生)` 都**逐元素 = numpy 精确参照**（命中率 1.0）

## C 组：退化输入（rc / 哨兵 / 777 残留；v241 与 v218 逐字节对比）

| 用例 | dtype | bn | v241 rc | canary | 777 残留 | v241==v218 |
|---|---|---|---|---|---|---|
| C1_bx0 | f32 | 1 | 0 | 0 | 0 | yes |
| C1_bx0 | f32 | 3 | 0 | 0 | 0 | yes |
| C1_bx0 | f16 | 1 | 0 | 0 | 0 | yes |
| C1_bx0 | f16 | 3 | 0 | 0 | 0 | yes |
| C1_bx0 | bf16 | 1 | 0 | 0 | 0 | yes |
| C1_bx0 | bf16 | 3 | 0 | 0 | 0 | yes |
| C2_by0 | f32 | 1 | 0 | 0 | 0 | yes |
| C2_by0 | f32 | 3 | 0 | 0 | 0 | yes |
| C2_by0 | f16 | 1 | 0 | 0 | 0 | yes |
| C2_by0 | f16 | 3 | 0 | 0 | 0 | yes |
| C2_by0 | bf16 | 1 | 0 | 0 | 0 | yes |
| C2_by0 | bf16 | 3 | 0 | 0 | 0 | yes |
| C3_n0 | f32 | 1 | 0 | 0 | 0 | yes |
| C3_n0 | f32 | 3 | 0 | 0 | 0 | yes |
| C3_n0 | f16 | 1 | 0 | 0 | 0 | yes |
| C3_n0 | f16 | 3 | 0 | 0 | 0 | yes |
| C3_n0 | bf16 | 1 | 0 | 0 | 0 | yes |
| C3_n0 | bf16 | 3 | 0 | 0 | 0 | yes |
| C4_m0 | f32 | 1 | 0 | 0 | 0 | yes |
| C4_m0 | f32 | 3 | 0 | 0 | 0 | yes |
| C4_m0 | f16 | 1 | 0 | 0 | 0 | yes |
| C4_m0 | f16 | 3 | 0 | 0 | 0 | yes |
| C4_m0 | bf16 | 1 | 0 | 0 | 0 | yes |
| C4_m0 | bf16 | 3 | 0 | 0 | 0 | yes |
| C5_k0 | f32 | 1 | 0 | 0 | 0 | yes |
| C5_k0 | f32 | 3 | 0 | 0 | 0 | yes |
| C5_k0 | f16 | 1 | 0 | 0 | 0 | yes |
| C5_k0 | f16 | 3 | 0 | 0 | 0 | yes |
| C5_k0 | bf16 | 1 | 0 | 0 | 0 | yes |
| C5_k0 | bf16 | 3 | 0 | 0 | 0 | yes |
| C6_r0 | f32 | 1 | 0 | 0 | 0 | yes |
| C6_r0 | f32 | 3 | 0 | 0 | 0 | yes |
| C6_r0 | f16 | 1 | 0 | 0 | 0 | yes |
| C6_r0 | f16 | 3 | 0 | 0 | 0 | yes |
| C6_r0 | bf16 | 1 | 0 | 0 | 0 | yes |
| C6_r0 | bf16 | 3 | 0 | 0 | 0 | yes |
| C7_nm0 | f32 | 1 | 0 | 0 | 0 | yes |
| C7_nm0 | f32 | 3 | 0 | 0 | 0 | yes |
| C7_nm0 | f16 | 1 | 0 | 0 | 0 | yes |
| C7_nm0 | f16 | 3 | 0 | 0 | 0 | yes |
| C7_nm0 | bf16 | 1 | 0 | 0 | 0 | yes |
| C7_nm0 | bf16 | 3 | 0 | 0 | 0 | yes |

C 组：42/42 组 rc=0、哨兵完好、无 777 残留、且与 v218 逐字节相同


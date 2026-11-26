# v793-cellsfill

- 血统：`v735-qcells-ncby-n`（kernel md5 `1E4C94B33E72944ED468D35C0991F6EA` → 本包 `F305B90E8951B9173A2538B22DC6A791`，+1584 B），host / tiling 一字未动。
- **唯一变量**：`RadiusQueryCells` 入口整段向量预填本核 `[qs0,qs1)×k` 两平面为 `(-1,-1)`（512 槽 int32 `Duplicate` 图案 + `DataCopyPad`），并删掉 `RadiusCellGroup` 的逐槽尾写。
- 依据：`[机]` 同 run A/B/A v735 **383.5 µs** vs v743-probe-nostore **171.4 µs** ⇒ 写回 55.3%；`[码]` cells 臂写回是纯标量 GM 存（稀疏档 40 命中存 + 88 尾槽存/查询）；`v649/v650` 的预填负结果是 grid 臂（有 `sk.burst` 攒批）时代，不覆盖 cells 臂。
- 预登记判据：① `_suite_vec` 29/29；② 真机 `ab24_c4_*` `verify=PASS 0/768000` 且 383.5 → **< 290 µs**；③ `ab24_c5_*`/`ab24_c6b_*` 同样 PASS 且下降；④ 判题 8/8 Pass、precision 全 1，c4/c5/c6 同时 −20% 以上。
- 未发（等发炮）。

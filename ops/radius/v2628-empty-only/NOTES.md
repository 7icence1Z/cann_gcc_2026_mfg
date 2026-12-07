# v2628-empty-only — 只修已有空 x 批借点

父包：v2622-p0-dynd（已绑定sid 6b15495785ad43bbe041ff86，公开8/8、总WA）。
本包未提交；sid：未发。

## 唯一差异
在RadiusRunRange的DD==0分支前新增7行：a.seg && b<a.bx && a.px[b]==a.px[b+1]时，经RadiusPut把本查询两面K槽写-1，然后continue。
不改gate/probe/bhead、missing、host、浮点、输出Process。其余3上传文件逐字节同父包。唯一diff见build/v2628_checks/unique.diff。

## 预登记
- 公开保持8/8且顶层Pass：空批修复是充分修复。
- c2掉：公开参考与空批合同冲突；本发不作隐藏判负。
- 公开8/8且顶层WA：只排除该修复的充分性，不排除空批存在。

## CPU检查
1920例PASS；bn1/40，fp16/fp32，D2/D3，K1/3/8/17/64，单批/非空多批/空批/By>Bx，r0/.75/2，ignore两档，随机与全重合点。
使用v2622真实SetTiling规则注入seg/closedWin/probe/bhead/d。精确oracle：空批目标查询两面全-1，非空与未触发输入逐位同父；不要求父包本就违反的全域闭窗规则通过。
累计机制条件满足查询=2400；候选新增分支实际执行=2400；父原非全-1而被修正的目标查询=381。
计数插桩仅在临时CPU TU内，提交源码不含插桩。完整数据build/v2628_checks/results.json。仅一对input.txt/output.txt循环复用。
这是CPU core验证，不是目标设备性能/入口缓存行验证。

## 与v2613的c2语义覆盖审查（lead已要求最少提交，本包不提交）
- v2613 kernel398把合法空x批(xbe==xb)清零，405–409两面全-1并continue；v2628 kernel420–425对同一已有空批直接两面全-1并continue。二者在合法px且b<bx的空批查询输出完全相同。
- c2的fp32/D2/K8使v2613 gate322=false、DD==0分支不可达；给定By<=Bx，查询批号b<=By-1<Bx，missing修改不可达。因此v2613在c2的空批早退提供已有覆盖，不能把其整单失败当隐藏结果。
- v2628继承v2615/v2620的last_t去重和第三pass；v2613非空v313尾没有这两项。因此不声称两个完整c2实例逐字节等同，只认空批分支同输出。
- lead已报告v2627：c1 Pass、c2严格窗prec=.18125首败。该平台结果由lead记录，本包没有借用其sid。

## 文件MD5
- op_host/radius.cpp: 4a9ae0fa8e62ba3b0fb54e9d276ae3b4, 7898 B
- op_kernel/radius.cpp: a27fc284839e319a5277bfa1864d05c3, 40409 B
- op_kernel/radius_tiling.h: 691356ffb330a6858152dbf15fc76356, 1181 B
- op_kernel/tiling_key_radius.h: 617ecda0a215f355f7493123eb2fefc3, 322 B

# 全仓文档审计（2026-11-19 00:2x，只读扫描）

> **⏳ 时效（2026-11-19 19:4x 加）**：本文件是 **2026-11-19 00:2x 的只读扫描快照**（体量/重复/死链），只做发现、不改文件，
> **不随目录更新**。现状正本 = [`../overnight/BREAKTHROUGH_1119.md`](../overnight/BREAKTHROUGH_1119.md)；
> 文档死活表 = [`../DOCS_INDEX.md`](../DOCS_INDEX.md)。

> 生成脚本：`build/audit/docs_audit_1119.py`。只做**发现**，不改文件。


## 1. 体量最大的 30 个文档

| 字节 | 行 | 修改时间 | 路径 |
|---|---|---|---|
| 13018599 | 50052 | 2026-11-17 23:58 | `build\refs_jsonl\entries.tsv` |
| 2218473 | 9477 | 2026-11-18 00:00 | `build\refs_jsonl\kw_hits2.tsv` |
| 917504 | 65537 | 2026-11-18 07:21 | `build\_halffuzz\half_out.txt` |
| 883691 | 3533 | 2026-11-18 00:03 | `build\refs_jsonl\kw_hits3.tsv` |
| 584359 | 2426 | 2026-11-18 01:14 | `build\why325\tmp\dump_v115.txt` |
| 584359 | 2426 | 2026-11-18 01:14 | `build\why325\tmp\dump_v195.txt` |
| 507580 | 3413 | 2026-11-18 00:43 | `build\prepv202j\elem_base.dump.txt` |
| 507444 | 3413 | 2026-11-18 00:43 | `build\prepv202j\elem_new.dump.txt` |
| 321311 | 1444 | 2026-11-17 23:58 | `build\refs_jsonl\path_cands.txt` |
| 282068 | 8 | 2026-11-17 22:57 | `build\genaudit\cases\I_mk4e6.txt` |
| 223399 | 2440 | 2026-11-18 22:10 | `build\overnight\FIRE_1118.md` |
| 220169 | 1966 | 2026-11-18 00:01 | `build\prep192\dump_v115.txt` |
| 220169 | 1966 | 2026-11-18 00:01 | `build\prep192\dump_v192.txt` |
| 196088 | 1801 | 2026-11-17 21:58 | `build\covermatrix\cases_full\index.tsv` |
| 196068 | 4 | 2026-11-18 03:46 | `build\harden218\cases\H1-K4096.bn1.out.txt` |
| 196068 | 4 | 2026-11-18 03:46 | `build\harden218\cases\H1-K4096.bn3.out.txt` |
| 196068 | 4 | 2026-11-18 03:46 | `build\harden218\cases\H1-K4096.bn40.out.txt` |
| 196068 | 4 | 2026-11-18 03:46 | `build\harden218\cases\H1-K4096.bn7.out.txt` |
| 196068 | 4 | 2026-11-18 03:46 | `build\harden218\cases\H1-K4096.pad0.out.txt` |
| 196068 | 4 | 2026-11-18 03:46 | `build\harden218\cases\H1-K4096.pad1.out.txt` |
| 146810 | 4 | 2026-11-18 03:47 | `build\harden218\cases\P2-v222-K4096.bn1.out.txt` |
| 146810 | 4 | 2026-11-18 03:47 | `build\harden218\cases\P2-v222-K4096.bn3.out.txt` |
| 146810 | 4 | 2026-11-18 03:47 | `build\harden218\cases\P2-v222-K4096.bn40.out.txt` |
| 146810 | 4 | 2026-11-18 03:47 | `build\harden218\cases\P2-v222-K4096.bn7.out.txt` |
| 140269 | 1802 | 2026-11-17 21:58 | `build\covermatrix\cases_full\matrix.tsv` |
| 110362 | 495 | 2026-11-18 22:32 | `build\cov277\matrix_v218.txt` |
| 104557 | 8 | 2026-11-17 21:58 | `build\covermatrix\cases_full\case0667.txt` |
| 104557 | 8 | 2026-11-17 21:58 | `build\covermatrix\cases_full\case1114.txt` |
| 104556 | 8 | 2026-11-17 21:58 | `build\covermatrix\cases_full\case0828.txt` |
| 104551 | 8 | 2026-11-17 21:58 | `build\covermatrix\cases_full\case1209.txt` |

## 2. 体检不合格（CRLF / 裸 CR / BOM）

| 路径 | crlf | cr | bom |
|---|---|---|---|
| `build\refs_jsonl\path_cands.txt` | 1443 | 1443 | True |
| `build\cov277\matrix_v218.txt` | 0 | 494 | False |
| `data\statements.md` | 989 | 1915 | False |
| `build\_local_case_table.txt` | 0 | 524 | False |
| `build\_sim_v115_cases.txt` | 0 | 525 | False |
| `build\_sim_v195_cases.txt` | 0 | 525 | False |
| `build\goldenhunt\REPORT.md` | 551 | 551 | False |
| `build\audit46\REPORT.md` | 473 | 473 | False |
| `build\_acc_v273b_out.txt` | 0 | 194 | False |
| `build\audit46\REPORT_template.md` | 430 | 430 | False |
| `build\_wrapaudit\run.stdout.txt` | 0 | 197 | False |
| `build\_sim_v115_cases.u8.txt` | 525 | 525 | True |
| `build\_sim_v195_cases.u8.txt` | 525 | 525 | True |
| `build\shape\SHAPE.md` | 419 | 419 | False |
| `build\gate_all.txt` | 170 | 170 | False |
| `build\_lead_cells.txt` | 0 | 40 | False |
| `build\hs_reg24.txt` | 0 | 109 | False |
| `build\hs_v137.txt` | 0 | 109 | False |
| `build\hostsim_v17b.txt` | 0 | 109 | False |
| `build\v13_sim.txt` | 0 | 109 | False |
| `build\v14_sim.txt` | 0 | 109 | False |
| `build\hostsim_v17c.txt` | 0 | 108 | False |
| `build\w0_v14_nk.txt` | 0 | 108 | False |
| `build\v07_sim.txt` | 0 | 106 | False |
| `build\_tmp\diff_out.txt` | 0 | 203 | False |
| `build\drawaudit\audit_stdout.txt` | 0 | 163 | False |
| `build\hs_v141.txt` | 0 | 102 | False |
| `build\hs_v141_bxmode1.txt` | 0 | 102 | False |
| `build\hs_v142.txt` | 0 | 102 | False |
| `build\hs_v142_bxmode1.txt` | 0 | 102 | False |
| `build\harden218\_stdout.txt` | 0 | 140 | False |
| `build\audit46\grid.txt` | 178 | 178 | False |
| `build\prepv202j_base_s4_out.txt` | 0 | 96 | False |
| `build\_hs_v115.txt` | 0 | 96 | False |
| `build\_hostsim_v115_keep.txt` | 0 | 99 | False |
| `build\_hostsim_v195_all.txt` | 0 | 99 | False |
| `build\_hostsim_v195_keep.txt` | 0 | 99 | False |
| `build\h_v12_auth.txt` | 0 | 97 | False |
| `build\h_v21b.txt` | 0 | 97 | False |
| `build\h_v22.txt` | 0 | 97 | False |
| `build\h_v23.txt` | 0 | 97 | False |
| `build\v11_sim.txt` | 0 | 97 | False |
| `build\v12_sim.txt` | 0 | 97 | False |
| `docs\02-入队与提交流程-20261019.md` | 263 | 263 | False |
| `docs\00-赛题研判-16题画像与选题-20261116.md` | 152 | 152 | False |
| `build\check_v211\log_v211_all.txt` | 0 | 90 | False |
| `build\_v226_abc.stdout.txt` | 190 | 190 | True |
| `build\_sim_v115_stdout.txt` | 0 | 68 | False |
| `build\_sim_v195_stdout.txt` | 0 | 68 | False |
| `build\stmtfresh\lines.txt` | 45 | 45 | True |
| `build\g2.txt` | 0 | 80 | False |
| `build\v09_sim.txt` | 0 | 81 | False |
| `build\v10_sim.txt` | 0 | 81 | False |
| `data\hist\动态.md` | 149 | 149 | False |
| `build\_lead_v210_hostdiff.txt` | 258 | 258 | False |
| `build\_hist_report.txt` | 0 | 94 | False |
| `build\_lead_v210_view.txt` | 299 | 299 | True |
| `build\v07_sim2.txt` | 0 | 77 | False |
| `build\v08_sim.txt` | 0 | 77 | False |
| `build\_lead_v210_kernel.txt` | 0 | 149 | False |
| `build\selftest_v17a.txt` | 0 | 45 | False |
| `build\selftest_v17c.txt` | 0 | 45 | False |
| `build\selftest_v17b.txt` | 0 | 45 | False |
| `build\selftest_v15.txt` | 0 | 45 | False |
| `data\summary.md` | 165 | 165 | False |
| `build\shapemeter\_oracle_rulers.txt` | 120 | 120 | False |
| `build\shapemeter\_diff_v115_v202.txt` | 0 | 103 | False |
| `build\refsdeep\_radius_paths.txt` | 0 | 22 | False |
| `build\hs_v134.txt` | 0 | 70 | False |
| `build\hs_v134_re.txt` | 0 | 70 | False |
| `build\hs_v125_re.txt` | 0 | 70 | False |
| `build\selftest_v14b.txt` | 0 | 45 | False |
| `build\selftest_v14a.txt` | 0 | 45 | False |
| `build\selftest_v12.txt` | 0 | 45 | False |
| `build\selftest_v14c.txt` | 0 | 46 | False |
| `build\g1.txt` | 0 | 68 | False |
| `build\shapemeter\_decode_stdout.txt` | 0 | 106 | False |
| `build\shapemeter\_preflight_rulers.txt` | 144 | 144 | False |
| `data\研判.md` | 87 | 87 | False |
| `build\analysis\a4_rank_pkg.txt` | 24 | 24 | False |
| `build\cex273\sweep.txt` | 0 | 84 | False |
| `build\harden218\_probe2.txt` | 0 | 56 | False |
| `build\evidence.txt` | 122 | 122 | False |
| `build\shapemeter\_lead_preflight_all.txt` | 144 | 144 | False |
| `build\check_v215b\encode_check_out.txt` | 63 | 63 | False |
| `build\_hostsim_v195_all.u8.txt` | 96 | 192 | True |
| `build\shapemeter\_lead_diff_v209.txt` | 0 | 74 | False |
| `build\shapemeter\_hs_v115.txt` | 100 | 100 | False |
| `build\prep192\_lit_v115.txt` | 96 | 96 | False |
| `build\prep192\_lit_v192.txt` | 96 | 96 | False |
| `build\prepv202j\base_s4.out.txt` | 96 | 96 | False |
| `build\prepv202j\hostsim_all_base.out.txt` | 96 | 96 | False |
| `build\prepv202j\hostsim_all_new.out.txt` | 96 | 96 | False |
| `build\shapemeter\_casediff_v2xx_rulers.txt` | 86 | 86 | False |
| `build\_stmt_tmp.txt` | 78 | 78 | True |
| `build\audit195\diff_v115_v195.txt` | 0 | 90 | False |
| `build\_lead_radius_stmt.txt` | 0 | 147 | False |
| `build\hs_v115b.txt` | 92 | 92 | False |
| `build\hs_v157.txt` | 92 | 92 | False |
| `build\_lead_shots.txt` | 0 | 42 | False |
| `build\hs_v115.txt` | 92 | 92 | False |
| `build\after273\bound_ledger_out.txt` | 0 | 45 | False |
| `build\_v195_matrix.txt` | 0 | 67 | False |
| `build\shapemeter\_preflight_final.txt` | 108 | 108 | False |
| `build\shapemeter\_preflight_new.txt` | 108 | 108 | False |
| `build\gate_selftest.txt` | 109 | 109 | False |
| `build\cov277\_k218.txt` | 0 | 84 | False |
| `build\detail_v141.txt` | 74 | 74 | False |
| `build\detail_v142.txt` | 74 | 74 | False |
| `build\cex273\table.txt` | 0 | 65 | False |
| `build\_preflight_v202.txt` | 0 | 68 | False |
| `build\_v227_kernel.diff.txt` | 111 | 111 | True |
| `build\_hist_report_u8.txt` | 70 | 70 | False |
| `build\_sim_v115_stdout.u8.txt` | 67 | 67 | True |
| `build\_sim_v195_stdout.u8.txt` | 67 | 67 | True |
| `ops\radius\v22\NOTES.md` | 108 | 108 | False |
| `ops\radius\v23\NOTES.md` | 108 | 108 | False |
| `ops\radius\v52-globalskip\NOTES.md` | 108 | 108 | False |
| `ops\radius\v53-tailwin\NOTES.md` | 108 | 108 | False |
| `ops\radius\v54-tailwin-skip\NOTES.md` | 108 | 108 | False |
| `ops\radius\v61-fullwin-noskip\NOTES.md` | 108 | 108 | False |
| `ops\radius\v73-probeX\NOTES.md` | 108 | 108 | False |
| `build\_lead_d173.txt` | 136 | 136 | False |
| `build\edge_dbg.txt` | 85 | 85 | False |
| `build\radius_spec.txt` | 0 | 131 | False |
| `build\cov276\val_276_out.txt` | 0 | 51 | False |
| `build\cellrank\_h.txt` | 128 | 128 | False |
| `build\cov278\_vo.txt` | 0 | 82 | False |
| `build\check_v215\encode_check_out.txt` | 43 | 43 | True |
| `build\edge_results.txt` | 77 | 77 | False |
| `data\metrics.md` | 102 | 102 | False |
| `build\prepv202j\snapshot.out.txt` | 86 | 86 | False |
| `data\gapmap.md` | 86 | 86 | False |
| `build\stmtfresh\kerneldiff.txt` | 114 | 114 | True |
| `docs\03-平台账号与FAQ-20261019.md` | 91 | 91 | False |
| `ops\radius\v21\NOTES.md` | 89 | 89 | False |
| `build\check_v211\log_diff.txt` | 0 | 57 | False |
| `build\stmtfresh\shotlog_all.txt` | 49 | 49 | True |
| `build\shapemeter\_verify_rulers.txt` | 68 | 68 | False |
| `build\shapemeter\_s6_v200_default.txt` | 0 | 55 | False |
| `build\_cd_seg0_v169-fullscan.txt` | 0 | 56 | False |
| `build\_cd_seg0_v191-localj.txt` | 0 | 56 | False |
| `build\_cd_v183-fullwinlocal.txt` | 0 | 56 | False |
| `data\fit2.md` | 86 | 86 | False |
| `ops\radius\v20\NOTES.md` | 28 | 28 | False |
| `build\_cd_v169-fullscan.txt` | 0 | 54 | False |
| `build\cov277\val_277_out.txt` | 0 | 48 | False |
| `build\_v226_celldiff_rerun.stdout.txt` | 95 | 95 | True |
| `build\v91_gate.txt` | 0 | 44 | False |
| `build\h_v21.txt` | 0 | 45 | False |
| `docs\04-评分与榜单反推方法-20261019.md` | 95 | 95 | False |
| `build\check_v215\kernel_diff.txt` | 0 | 56 | False |
| `build\_d193.txt` | 84 | 84 | False |
| `build\radius_desc.txt` | 135 | 135 | True |
| `build\check_v210\attr_audit.out.txt` | 44 | 44 | True |
| `build\check_v215b\rebuild_decode_out.txt` | 40 | 40 | False |
| `build\shapemeter\_preflight.txt` | 0 | 44 | False |
| `build\_lead_stmt.txt` | 0 | 92 | False |
| `build\desc_radius.txt` | 67 | 67 | False |
| `build\shapemeter\_verify_v204.txt` | 74 | 74 | False |
| `data\fit.md` | 68 | 68 | False |
| `build\_v115_gate_local.txt` | 0 | 50 | False |
| `build\_gate_v195_dist.txt` | 0 | 50 | False |
| `build\_gate_v195_scan.txt` | 0 | 50 | False |
| `build\shapemeter\_gate_v199_raw.txt` | 0 | 51 | False |
| `build\shapemeter\_gate_v200_raw.txt` | 0 | 51 | False |
| `build\_v212_pre_submit.txt` | 0 | 51 | False |
| `build\v173bug\_cls.txt` | 62 | 62 | False |
| `build\stmtfresh\win.txt` | 81 | 81 | True |
| `build\shapemeter\_verify_v196b.txt` | 0 | 46 | False |
| `build\_casediff_v202.txt` | 0 | 34 | False |
| `build\logs\_v223_cell_diff.txt` | 75 | 75 | False |
| `build\shapemeter\_casediff_v200.txt` | 0 | 34 | False |
| `build\shapemeter\_casediff_v200_v115_new.txt` | 0 | 34 | False |
| `build\shapemeter\_casediff_v198_v200.txt` | 0 | 34 | False |
| `build\shapemeter\_casediff_v196b_v115.txt` | 0 | 28 | False |
| `build\shapemeter\_casediff_v198_v199.txt` | 0 | 34 | False |
| `build\_v226_health.out.txt` | 64 | 64 | True |
| `build\genaudit\oracle_v115.md` | 39 | 39 | False |
| `build\shapemeter\_cell_after_v200-pystart.txt` | 68 | 68 | True |
| `build\_v195_matrix.u8.txt` | 66 | 132 | True |
| `data\rows_detail.txt` | 24 | 24 | True |
| `build\remote\b64.tmp.txt` | 20 | 20 | False |
| `build\stmtfresh\hostsim_gen.txt` | 83 | 83 | True |
| `build\shapemeter\_cell_after_v115-suffixlocal.txt` | 67 | 67 | True |
| `build\shapemeter\_cell_after_v169-fullscan.txt` | 67 | 67 | True |
| `build\shapemeter\_cell_after_v192-equalbatch.txt` | 67 | 67 | True |
| `data\hist\真值gap.md` | 48 | 48 | False |
| `ops\radius\v137-closedlocalfull\NOTES.md` | 0 | 0 | True |
| `build\shapemeter\_verify_v205_v206.txt` | 44 | 44 | False |
| `build\goldenheist\probesp1_.tsv` | 0 | 14 | False |
| `build\_lead_d151.txt` | 69 | 69 | False |
| `build\gate_v01_v07.txt` | 27 | 27 | False |
| `build\goldenheist\probesq_.tsv` | 0 | 7 | False |
| `build\shapemeter\_oracle_v115.txt` | 40 | 40 | False |
| `build\shapemeter\_oracle_v204.txt` | 40 | 40 | False |
| `build\shapemeter\_oracle_v204_or.txt` | 40 | 40 | False |
| `build\shapemeter\_oracle_v203.txt` | 40 | 40 | False |
| `build\shapemeter\_oracle_v202.txt` | 40 | 40 | False |
| `build\shapemeter\_oracle_v205.txt` | 40 | 40 | False |
| `build\shapemeter\_oracle_v206.txt` | 40 | 40 | False |
| `build\check_v215b\e2e_out.txt` | 43 | 43 | False |
| `build\_v226_04_numstat_diff_u0.txt` | 61 | 61 | True |
| `build\v96_gate.txt` | 0 | 31 | False |
| `build\shapemeter\_oracle_red_v203.txt` | 47 | 47 | False |
| `build\shapemeter\_v199_243_attrib.txt` | 0 | 17 | False |
| `build\shapemeter\_verify_rulers_corpus.txt` | 46 | 46 | False |
| `build\v115_pre.txt` | 0 | 32 | False |
| `build\_st_now.txt` | 0 | 42 | False |
| `data\verdict.md` | 41 | 41 | False |
| `build\shapemeter\_verify_eruler.txt` | 46 | 46 | False |
| `build\prepv202j_base_gate_raw.txt` | 0 | 32 | False |
| `build\_cd_seg0_v169-fullscan.u8.txt` | 55 | 110 | True |
| `build\_cd_seg0_v191-localj.u8.txt` | 55 | 110 | True |
| `build\_cd_v183-fullwinlocal.u8.txt` | 55 | 110 | True |
| `docs\repo-distillation.md` | 41 | 41 | False |
| `build\check_v215\s6_full_table_instr_on.txt` | 56 | 56 | True |
| `build\shapemeter\_casediff_v202_v204_or.txt` | 34 | 34 | False |
| `build\shots_table.txt` | 26 | 26 | True |
| `build\shapemeter\_lead_probe_sites.txt` | 51 | 51 | False |
| `build\_cd_v169-fullscan.u8.txt` | 54 | 108 | True |
| `build\shapemeter\_cell_after_ar_v115-suffixlocal.txt` | 55 | 55 | False |
| `build\shapemeter\_cell_before_ar_v115-suffixlocal.txt` | 55 | 55 | False |
| `build\shapemeter\_cell_after_ar_v202-faithful.txt` | 55 | 55 | False |
| `build\shapemeter\_cell_before_ar_v202-faithful.txt` | 55 | 55 | False |
| `build\shapemeter\_casediff.txt` | 32 | 32 | False |
| `build\shapemeter\_casediff_v204_v202.txt` | 32 | 32 | False |
| `build\shapemeter\_diff_v202_v203.txt` | 51 | 51 | False |
| `build\shapemeter\_cell_before_v115-suffixlocal.txt` | 54 | 54 | True |
| `build\shapemeter\_cell_before_v169-fullscan.txt` | 54 | 54 | True |
| `build\shapemeter\_cell_before_v192-equalbatch.txt` | 54 | 54 | True |
| `build\hs_reg23.txt` | 0 | 34 | False |
| `build\hs_v115_bxmode1.txt` | 0 | 34 | False |
| `build\hs_v134_nb.txt` | 0 | 34 | False |
| `build\v115_hs.txt` | 0 | 34 | False |
| `build\check_v211\log_v115_all.txt` | 0 | 34 | False |
| `build\hs_v125_nb.txt` | 0 | 34 | False |
| `build\hs_v128.txt` | 0 | 34 | False |
| `build\hs_v128c.txt` | 0 | 34 | False |
| `build\hs_v129-cap40.txt` | 0 | 34 | False |
| `build\hs_v130-cap52.txt` | 0 | 34 | False |
| `build\hs_check_0430.txt` | 0 | 34 | False |
| `build\hs_v117b.txt` | 0 | 33 | False |
| `build\hs_v131.txt` | 0 | 33 | False |
| `build\hs_v131b.txt` | 0 | 33 | False |
| `build\hs_v133.txt` | 0 | 33 | False |
| `build\hs_v136.txt` | 0 | 33 | False |
| `build\_v191_matrix_cellreg.txt` | 53 | 53 | True |
| `build\_v192_matrix_cellreg.txt` | 53 | 53 | True |
| `build\_v218_status.txt` | 88 | 88 | True |
| `build\prepv202j\cmp_elem_parse.out.txt` | 36 | 36 | False |
| `build\hs115.txt` | 0 | 32 | False |
| `build\hs154.txt` | 0 | 32 | False |
| `build\hostsim_v15.txt` | 0 | 33 | False |
| `build\hostsim_v17a.txt` | 0 | 33 | False |
| `build\h_v18.txt` | 0 | 33 | False |
| `build\ref_index.txt` | 0 | 33 | False |
| `build\ref_none.txt` | 0 | 33 | False |
| `build\r_index.txt` | 0 | 33 | False |
| `build\r_none.txt` | 0 | 33 | False |
| `build\v01_sim.txt` | 0 | 33 | False |
| `build\w0_v12.txt` | 0 | 33 | False |
| `build\w0_v12_nk.txt` | 0 | 33 | False |
| `build\w0_v15.txt` | 0 | 33 | False |
| `build\_lead_cd_v208.txt` | 34 | 34 | False |
| `build\_lead_cd_v207.txt` | 34 | 34 | False |
| `build\_lead_cd_v209.txt` | 34 | 34 | False |
| `build\shapemeter\_casediff_v115_v202_after_ar.txt` | 34 | 34 | False |
| `ops\radius\v151-closedby\NOTES.md` | 1 | 1 | True |
| `ops\radius\v125-closedglobal\NOTES.md` | 1 | 1 | True |
| `build\check_rzero\_v3u8.txt` | 25 | 25 | True |
| `ops\radius\v148-pyslice\NOTES.md` | 1 | 1 | True |
| `build\prepv202j\cmp_elem.out.txt` | 35 | 35 | False |
| `build\prep192\builtin_run1.txt` | 51 | 51 | True |
| `build\prep192\builtin_run2.txt` | 51 | 51 | True |
| `build\check_v215b\pre_submit_instr_on.txt` | 47 | 47 | False |
| `build\_v212_pre_submit2.txt` | 47 | 47 | True |
| `build\_v212_pre_submit_utf8.txt` | 47 | 47 | True |
| `build\cellrank\pre_submit_v181.txt` | 47 | 47 | True |
| `build\shapemeter\_casediff_v205_v206_after_ar.txt` | 34 | 34 | False |
| `build\check_v215\pre_submit_final.txt` | 47 | 47 | True |
| `build\check_v215\pre_submit_instr_on.txt` | 47 | 47 | True |
| `build\shapemeter\_casediff_v203_v202.txt` | 32 | 32 | False |
| `build\shapemeter\_casediff_v202_v205_after_ar.txt` | 34 | 34 | False |
| `build\prepv202j\presubmit_canonical.out.txt` | 47 | 47 | False |
| `build\_gate_v195_dist.u8.txt` | 47 | 94 | True |
| `build\_gate_v195_scan.u8.txt` | 47 | 94 | True |
| `build\remote\ut_out\k8_bn4.out.txt` | 161 | 161 | True |
| `build\shapemeter\_casediff_v202_v115.txt` | 32 | 32 | False |
| `ops\radius\v97-ignsame\NOTES.md` | 0 | 0 | True |
| `ops\radius\v126-localgate\NOTES.md` | 0 | 0 | True |
| `build\_v115_gate_local.u8.txt` | 47 | 47 | True |
| `build\shapemeter\_casediff_v202_v206.txt` | 32 | 32 | False |
| `build\after273\fire_v274.txt` | 0 | 27 | False |
| `build\shapemeter\_casediff_v205_v206.txt` | 32 | 32 | False |
| `build\shapemeter\_casediff_v202_v205.txt` | 32 | 32 | False |
| `build\shapemeter\_oracle_red_v205.txt` | 27 | 27 | False |
| `build\shapemeter\_build_v207_v208_v209.txt` | 28 | 28 | False |
| `ops\radius\v91-specwin\NOTES.md` | 1 | 1 | True |
| `build\prepv202j\cell_localj_base.out.txt` | 27 | 27 | False |
| `build\_lead_gatecheck.txt` | 36 | 36 | True |
| `build\shapemeter\_verify_v203.txt` | 36 | 36 | False |
| `build\check_v211\log_scope.txt` | 0 | 22 | False |
| `build\prepv202j\cell_localj_new.out.txt` | 27 | 27 | False |
| `build\check_v215b\rebuild_decode_e2-160.txt` | 29 | 29 | False |
| `build\check_v215b\rebuild_decode_e2-320.txt` | 29 | 29 | False |
| `ops\radius\v96-bwinclamp\NOTES.md` | 1 | 1 | True |
| `build\after273\val_occupied_out.txt` | 0 | 14 | False |
| `build\shapemeter\_gate_v196b.u8.txt` | 0 | 26 | False |
| `build\_lead_stmtmap_out.txt` | 0 | 34 | False |
| `ops\radius\v98-localj\NOTES.md` | 1 | 1 | True |
| `build\_gate_v195_fix2.txt` | 0 | 28 | False |
| `build\_gate_v195_fix.u8.txt` | 0 | 26 | False |
| `ops\radius\v149-pyslice-strict\NOTES.md` | 1 | 1 | True |
| `build\cellrank\_n.txt` | 36 | 36 | False |
| `build\after273\val_v274_out.txt` | 0 | 15 | False |
| `build\prepv202j\cell_localj.out.txt` | 26 | 26 | False |
| `ops\radius\v92-lastclamp\NOTES.md` | 1 | 1 | True |
| `data\hist\合并前沿.md` | 19 | 19 | False |
| `ops\radius\v100-quadrant\NOTES.md` | 1 | 1 | True |
| `build\cpuhost\v177_pack_gate.txt` | 13 | 13 | False |
| `build\shapemeter\_build_v203_v204.txt` | 19 | 19 | False |
| `build\check_v215\e2e_out.txt` | 19 | 19 | True |
| `build\pre_v170.txt` | 33 | 33 | True |
| `build\logs\_v223_final.txt` | 0 | 14 | False |
| `ops\radius\v90-hoistloads\NOTES.md` | 1 | 1 | True |
| `build\shapemeter\_ref_selftest_after.txt` | 0 | 30 | False |
| `build\audit46\rt.txt` | 0 | 10 | False |
| `build\audit_ruler2\_selfcheck_out.txt` | 32 | 32 | True |
| `build\_d198.txt` | 29 | 29 | False |
| `build\_st_final.txt` | 0 | 29 | False |
| `build\_st_now2.txt` | 0 | 29 | False |
| `build\shapemeter\_ref_selftest.txt` | 0 | 29 | False |
| `build\_lead_chk1.txt` | 8 | 8 | True |
| `build\_st_now.u8.txt` | 41 | 82 | True |
| `build\ps_v115_envless.txt` | 32 | 32 | False |
| `build\ps_v157_envless.txt` | 32 | 32 | False |
| `build\cellrank\_heads_utf8.txt` | 31 | 31 | True |
| `build\cellrank\_heads.txt` | 31 | 31 | False |
| `data\hist\稳定性.md` | 21 | 21 | False |
| `build\_io_equiv.txt` | 0 | 18 | False |
| `ops\radius\v99-selfpair\NOTES.md` | 0 | 0 | True |
| `data\hist\推进.md` | 19 | 19 | False |
| `build\drawaudit\_hostsim_help.txt` | 18 | 18 | True |
| `build\v110_broken\NOTES.md` | 1 | 1 | True |
| `ops\radius\v102-nobatch\NOTES.md` | 1 | 1 | True |
| `build\analysis\a6_stdout.txt` | 10 | 10 | True |
| `build\w0_dump.txt` | 37 | 37 | False |
| `build\_v226_gate_rerun.stdout.txt` | 24 | 24 | True |
| `build\hs_v115_faithful.txt` | 32 | 32 | False |
| `build\hs_v157_f2.txt` | 32 | 32 | False |
| `build\hs_v157_faithful.txt` | 32 | 32 | False |
| `build\_lead_v210_gate.txt` | 24 | 24 | True |
| `build\planner\_tmp.txt` | 0 | 12 | False |
| `ops\radius\v101-regfill\NOTES.md` | 1 | 1 | True |
| `build\_v220_gate_run.txt` | 0 | 12 | False |
| `build\_io_v195_decomp.txt` | 0 | 15 | False |
| `build\shapemeter\_gate.u8.txt` | 22 | 22 | True |
| `build\drawaudit\_ref_help.txt` | 34 | 34 | True |
| `build\shapemeter\_gate_v197.u8.txt` | 22 | 22 | True |
| `ops\radius\v103-fixedcost\NOTES.md` | 1 | 1 | True |
| `build\_d169.txt` | 17 | 17 | False |
| `build\_api_probe2.txt` | 1 | 1 | False |
| `build\prepv202j\make_pkg_relink.out.txt` | 27 | 27 | False |
| `build\remote\ut_out\big_bn16.out.txt` | 81 | 81 | True |
| `build\remote\ut_out\big_bn40.out.txt` | 81 | 81 | True |
| `build\remote\ut_out\big_bn1.out.txt` | 81 | 81 | True |
| `build\remote\ut_out\big_bn4.out.txt` | 81 | 81 | True |
| `build\remote\ut_out\ign_bn4.out.txt` | 81 | 81 | True |
| `build\cov277\fire_out.txt` | 26 | 26 | False |
| `build\audit46\chk1.txt` | 11 | 11 | True |
| `build\cov276\fire_out.txt` | 26 | 26 | False |
| `build\stmtfresh\diff219.txt` | 31 | 31 | True |
| `build\msg.txt` | 1 | 1 | True |
| `build\audit46\case1.txt` | 16 | 16 | True |
| `build\hs_v117b_0304.txt` | 0 | 10 | False |
| `build\_lead_ps_v204-emeter-faithful.txt` | 22 | 22 | False |
| `build\_lead_ps_v204b.txt` | 22 | 22 | False |
| `build\_lead_ps_v208-jmeter-local.txt` | 22 | 22 | False |
| `build\_lead_ps_v209-row0probe.txt` | 22 | 22 | False |
| `build\_lead_ps_v197.txt` | 22 | 22 | False |
| `build\_lead_ps_v207-jmeter.txt` | 22 | 22 | False |
| `build\after273\user_repro.txt` | 0 | 10 | False |
| `build\_v226_verbatim_check.out.txt` | 30 | 30 | True |
| `build\prep192\io_run1.txt` | 12 | 12 | False |
| `build\prep192\io_run2.txt` | 12 | 12 | False |
| `build\hostwin\pre_submit_env.txt` | 0 | 8 | False |
| `build\_tmp2.txt` | 14 | 14 | True |
| `build\shapemeter\_ref_selftest_stub.txt` | 30 | 30 | False |
| `build\_lead_v210_gate2.txt` | 14 | 14 | True |
| `build\seg519.txt` | 12 | 12 | False |
| `build\_st_final.u8.txt` | 28 | 56 | True |
| `build\_st_now2.u8.txt` | 28 | 56 | True |
| `build\shapemeter\_probe_ar_stub.txt` | 17 | 17 | False |
| `build\shapemeter\_build_v205_v206.txt` | 19 | 19 | False |
| `build\_v115_gate_global.txt` | 0 | 8 | False |
| `build\_gate_v192_final.txt` | 0 | 8 | False |
| `build\shapemeter\_s6_regress_ar.txt` | 18 | 18 | False |
| `build\_io_equiv.u8.txt` | 17 | 34 | True |
| `build\_v212_gateoff_out.txt` | 0 | 8 | False |
| `build\shapemeter\_gate_v200_new.u8.txt` | 0 | 9 | False |
| `build\shapemeter\_ar_field_demo.txt` | 12 | 12 | False |
| `build\audit46\splice_out.txt` | 5 | 5 | True |
| `build\cov277\_insp.txt` | 0 | 7 | False |
| `build\hostwin\pre_submit_v115_env.txt` | 0 | 8 | False |
| `build\pre_v170b.txt` | 7 | 7 | True |
| `build\hs_v128b.txt` | 0 | 9 | False |
| `build\_io_v195_decomp.u8.txt` | 15 | 30 | True |
| `build\_lead_query.txt` | 10 | 10 | False |
| `build\_lead_latest.txt` | 18 | 18 | False |
| `build\_v115_gate_global.u8.txt` | 7 | 7 | True |
| `build\env1\radius_env1\code\v218-wrapscan\op_host\CMakeLists.txt` | 24 | 24 | False |
| `build\env1\radius_env1\code\v278-portfolio\op_host\CMakeLists.txt` | 24 | 24 | False |
| `build\v110_broken\op_host\CMakeLists.txt` | 24 | 24 | False |
| `build\_v214_probe_dcci_only\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\template\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v01\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v02\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v03\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v04\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v05\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v06\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v07\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v08\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v09\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v10\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v100-quadrant\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v101-regfill\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v102-nobatch\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v103-fixedcost\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v11\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v110-vec\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v111-xbatch-skip\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v112-prefilter\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v113-vec-win\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v114-suffixskip\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v115-suffixlocal\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v116-suffixlocalj\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v117-vec-suffix\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v117b-vec-suffix\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v118-ringsweep\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v12\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v120-yframej\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v121-vec-yframe\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v122-top8probe\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v125-closedglobal\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v126-localgate\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v128-capfill\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v129-cap40\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v13\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v130-cap52\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v131-vecexact\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v133-vecsync\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v134-closedlocal\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v135-fillprobe10\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v136-vecnogate\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v137-closedlocalfull\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v14\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v141-bygatedprobe\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v142-bygatedfull\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v144-padprobe\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v145-prefixglobal\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v147-cntprobe\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v148-pyslice\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v149-pyslice-strict\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v14a\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v14b\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v14c\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v15\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v150-fp16arith\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v151-closedby\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v152-slots\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v153-batch-prefilter\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v154-twobitprobe\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v155-closedbx\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v156-emptyprobe\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v157-timeprobe\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v158-fillprobe\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v159-windowprobe\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v16\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v160-fullwindowprobe\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v161-fixedhprobe\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v162-timecalib\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v163-structread\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v164-ecalib\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v165-fraccode\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v166-oneflip\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v167-code3\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v168-lastxwin\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v169-fullscan\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v17\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v171-gattr\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v172-closedlocalbx\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v173-closedattrg\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v175-spinprobe\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v177-nullkernel\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v178-closedattrl\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v179-suffixnone\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v17a\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v17b\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v17c\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v18\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v180-allempty\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v181-pxlookup\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v182-pyslice\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v183-fullwinlocal\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v184-orphanempty\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v185-naivefull\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v186-fillrate\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v187-splitb0\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v188-pystart\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v189-suffixnoign\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v19\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v190-pynorm\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v191-localj\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v192-equalbatch\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v193-localboth\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v194-localrow0\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v195-nearestk\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v196-shapemeter\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v197-mmeter\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v20\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v200-pystart\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v202-faithful\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v202-localj\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v203-equalbatch\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v204-emeter-faithful\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v205-row1local\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v206-localboth\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v207-jmeter\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v208-jmeter-local\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v209-row0probe\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v21\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v210-statement\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v211-b0probe\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v212-emeter\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v213-cacheline-split\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v214-statement-derisk\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v215-bxby\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v215b-case2\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v216-blockbounds\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v216-rzero\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v218-wrapscan\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v219-wraplocal\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v22\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v220-fulllocal\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v221-wrapsorted\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v222-wrapdistidx\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v223-closedequal\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v224-wrapequal\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v225-wraplt\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v226-pxbatch\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v227-pxbatchk\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v228-ycand\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v229-pystart\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v23\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v230-wrapexcl\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v232-nextstart\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v233-lastk\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v234-localslot\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v235-bxfallback\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v236-dgeneric\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v24\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v240-rnoquad\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v243-distidx-full\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v245-strictlt\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v246-equalbatch\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v247-onecore\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v248-probe0\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v249-localone\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v25\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v250-tinycore\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v251-probe0local\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v252-probe0gexcl\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v253-gexcl\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v254-anchor\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v255-row0\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v256-row0local\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v257-halfmark\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v258-quartermark\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v259-q2head\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v26\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v260-q2ref\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v261-bandedge\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v262-q2rep\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v263-kmeter\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v264-hahb\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v265-zero0\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v266-band375\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v267-onecorerep\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v268-gated\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v269-verdict\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v27\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v271-fullfill\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v273-v202-lineowner\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v274-hoccupied\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v275-zprobe\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v276-zzprobe\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v277-row0minus\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v278-portfolio\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v279-halfsplit\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v28\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v29\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v30\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v31\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v32\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v33\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v34\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v40-probe-meta\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v41-compact\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v42-localj\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v43-pxbatch\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v44-hitprobe\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v45-shard45\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v46-fill2\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v47-row1neg1\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v48-row1neg2\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v49-yptrwin\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v50-yptrwin-skip\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v51-v22repeat\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v52-globalskip\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v53-tailwin\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v54-tailwin-skip\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v60-fullwin-skip\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v61-fullwin-noskip\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v70-probeB\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v72-probefilled\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v73-probeX\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v74-metricprobe\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v76-fillcount\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v77-hitcount\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v81-batchlocal\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v83-fillcount2\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v84-suffixwin\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v85-pxquery\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v86-pywin\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v87-capn\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v88-pad32b\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v89-memsetfirst\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v90-hoistloads\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v91-specwin\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v92-lastclamp\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v93-bclamp\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v96-bwinclamp\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v97-ignsame\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v98-localj\op_host\CMakeLists.txt` | 24 | 24 | False |
| `ops\radius\v99-selfpair\op_host\CMakeLists.txt` | 24 | 24 | False |
| `templates\custom_op\op_host\CMakeLists.txt` | 24 | 24 | False |
| `build\_v192_gate_cellreg.txt` | 7 | 7 | True |
| `build\shapemeter\_gate_v198.u8.txt` | 7 | 7 | True |
| `build\check_v215_baseline_v115.txt` | 7 | 7 | True |
| `build\cellrank\baseline_v115.txt` | 7 | 7 | True |
| `build\cellrank\pre_submit_v178.txt` | 7 | 7 | True |
| `build\check_v215b\pre_submit_instr_off.txt` | 7 | 7 | False |
| `build\cellrank\pre_submit_v179.txt` | 7 | 7 | True |
| `build\prepv202j\presubmit_env.out.txt` | 7 | 7 | False |
| `build\_v212_gateoff_utf8.txt` | 7 | 7 | True |
| `build\check_v215\pre_submit_instr_off.txt` | 7 | 7 | True |
| `build\cov277\gate_out.txt` | 8 | 8 | False |
| `build\cov276\gate_out.txt` | 8 | 8 | False |
| `build\pre_v171.txt` | 7 | 7 | True |
| `build\prepv202j\presubmit_final.out.txt` | 7 | 7 | False |
| `build\remote\ut_out\d3_bn2.out.txt` | 33 | 33 | True |
| `build\_lead_ps_help.txt` | 14 | 14 | False |
| `build\remote\ut_out\sb1x1_bn16.out.txt` | 33 | 33 | True |
| `build\remote\ut_out\m3x2_bn20.out.txt` | 33 | 33 | True |
| `build\remote\ut_out\sb1x1_bn1.out.txt` | 33 | 33 | True |
| `build\remote\ut_out\sb1x1_bn4.out.txt` | 33 | 33 | True |
| `build\remote\ut_out\m3x2_bn1.out.txt` | 33 | 33 | True |
| `build\remote\ut_out\m3x2_bn2.out.txt` | 33 | 33 | True |
| `build\remote\ut_out\m3x2_bn3.out.txt` | 33 | 33 | True |
| `build\remote\ut_out\m3x2_bn5.out.txt` | 33 | 33 | True |
| `build\remote\ut_out\m3x2_bn8.out.txt` | 33 | 33 | True |
| `build\remote\ut_out\x1y2_bn2.out.txt` | 33 | 33 | True |
| `build\remote\ut_out\x2y1_bn2.out.txt` | 33 | 33 | True |
| `build\remote\ut_out\big_bn1.in.txt` | 5 | 5 | False |
| `build\remote\ut_out\ign_bn4.in.txt` | 5 | 5 | False |
| `build\remote\ut_out\k8_bn4.in.txt` | 5 | 5 | False |
| `build\cpuhost\v115_pre_submit_control.txt` | 7 | 7 | False |
| `build\cellrank\pre_submit_v173.txt` | 7 | 7 | True |
| `build\_lead_me.txt` | 9 | 9 | False |
| `build\check_rzero\V1_r2_sweep.txt` | 7 | 7 | False |
| `build\shapemeter\_check_b1_shapes.txt` | 9 | 9 | False |
| `build\enc_probe.txt` | 7 | 7 | True |
| `build\pre_submit_w0.txt` | 6 | 6 | True |
| `build\ps_v157.txt` | 6 | 6 | False |
| `build\ps_v157_final.txt` | 6 | 6 | False |
| `build\_lead_ps_v202.txt` | 8 | 8 | False |
| `build\my_files.txt` | 0 | 8 | False |
| `ops\radius\v10\NOTES.md` | 1 | 1 | True |
| `ops\radius\v11\NOTES.md` | 1 | 1 | True |
| `build\_lead_cj_help2.txt` | 9 | 9 | False |
| `build\_lead_cj_help.txt` | 7 | 7 | False |
| `build\remote\ut_out\d3_bn2.in.txt` | 5 | 5 | False |
| `build\stmtfresh\verify.txt` | 10 | 10 | True |
| `build\_lead_shots_help.txt` | 7 | 7 | False |
| `build\remote\ut_out\m3x2_bn1.in.txt` | 5 | 5 | True |
| `build\remote\ut_out\x1y2_bn2.in.txt` | 5 | 5 | False |
| `build\remote\ut_out\x2y1_bn2.in.txt` | 5 | 5 | False |
| `build\remote\ut_out\sb1x1_bn1.in.txt` | 5 | 5 | False |
| `build\check_v215\kernel_numstat.txt` | 0 | 1 | False |
| `build\_fire_scan.txt` | 1 | 1 | False |
| `build\_lead_cd_help.txt` | 6 | 6 | False |
| `build\check_v215b\gate_flip_off.txt` | 3 | 3 | False |
| `build\check_v215b\gate_flip_on.txt` | 3 | 3 | False |
| `build\_v227_kernel.numstat.txt` | 1 | 1 | True |
| `build\v134_bxmode1.sum.txt` | 2 | 2 | False |

## 3. 标记命中矩阵（只列有命中的）


### `shotcount` —— 炮数（131 个文件）

- `build\overnight\FIRE_1118.md`（124 处）
- `build\planner\_refute.txt`（2 处）
- `ops\radius\LEDGER.md`（6 处）
- `ops\radius\v226-pxbatch\NOTES.md`（3 处）
- `build\_bak_AGENTS_before_1410.md`（18 处）
- `AGENTS.md`（48 处）
- `build\cellrank\REPORT.md`（2 处）
- `build\oracle\CASE2_PLAN.md`（5 处）
- `build\retro\TP2_RANDOM_AUDIT.md`（12 处）
- `ops\radius\v227-pxbatchk\NOTES.md`（1 处）
- `build\modeldist\REPORT2.md`（41 处）
- `build\audit2\REPORT.md`（3 处）
- `build\golden_hypo_156.md`（1 处）
- `build\xcore\REPORT.md`（1 处）
- `build\refsdeep\REPORT.md`（1 处）
- `build\audit46\REPORT.md`（2 处）
- `build\anchor\ANCHOR_REPORT.md`（47 处）
- `ops\radius\v225-wraplt\NOTES.md`（3 处）
- `build\audit46\REPORT_template.md`（2 处）
- `build\overnight\TABLE_1118.md`（9 处）
- `build\audit195\REPORT.md`（1 处）
- `build\overnight\ARCHIVE_AGENTS_1118.md`（7 处）
- `ops\radius\v228-ycand\NOTES.md`（5 处）
- `build\fillaudit\REPORT.md`（4 处）
- `build\solhunt\REPORT.md`（1 处）

### `v256` —— v256 那条“干净否掉 i-py[b]”（21 个文件）

- `build\overnight\FIRE_1118.md`（3 处）
- `AGENTS.md`（1 处）
- `build\retro\TP2_RANDOM_AUDIT.md`（1 处）
- `build\anchor\ANCHOR_REPORT.md`（7 处）
- `build\fillaudit\REPORT.md`（2 处）
- `ops\radius\SHOTS.md`（1 处）
- `README.md`（1 处）
- `build\after273\REPORT.md`（1 处）
- `build\retro\RETRO_1118.md`（1 处）
- `build\shotlog.tsv`（1 处）
- `build\retro\LEDGER_82.md`（1 处）
- `ops\radius\v261-bandedge\NOTES.md`（1 处）
- `build\retro\ledger_compact.tsv`（1 处）
- `build\cov275\REPORT.md`（3 处）
- `build\cov275\audit275_out.txt`（2 处）
- `ops\radius\v279-halfsplit\NOTES.md`（2 处）
- `build\overnight\FIRE_1119.md`（2 处）
- `build\shots_pending.tsv`（1 处）
- `ops\radius\v255-row0\NOTES.md`（2 处）
- `build\_commit_msg.txt`（2 处）
- `ops\radius\v256-row0local\NOTES.md`（1 处）

### `v278` —— v278（12 个文件）

- `build\shotlog.tsv`（1 处）
- `build\cov278\REPORT.md`（11 处）
- `ops\radius\v278-portfolio\NOTES.md`（3 处）
- `ops\radius\v279-halfsplit\NOTES.md`（7 处）
- `build\cov278\NOTES_278.md`（3 处）
- `build\overnight\FIRE_1119.md`（2 处）
- `build\env1\REPORT.md`（1 处）
- `build\shots_pending.tsv`（1 处）
- `build\env1\RUN.md`（1 处）
- `build\env1\radius_env1\RUN.md`（1 处）
- `build\env1\radius_env1\MANIFEST.txt`（9 处）
- `build\cov278\gate_out.txt`（1 处）

### `v279` —— v279（4 个文件）

- `build\shotlog.tsv`（1 处）
- `ops\radius\v279-halfsplit\NOTES.md`（4 处）
- `build\overnight\FIRE_1119.md`（2 处）
- `build\shots_pending.tsv`（1 处）

### `quota` —— 额度（58 个文件）

- `build\overnight\FIRE_1118.md`（17 处）
- `ops\radius\LEDGER.md`（1 处）
- `build\_bak_AGENTS_before_1410.md`（4 处）
- `AGENTS.md`（9 处）
- `build\retro\TP2_RANDOM_AUDIT.md`（14 处）
- `build\audit46\REPORT.md`（2 处）
- `build\anchor\ANCHOR_REPORT.md`（1 处）
- `build\audit46\REPORT_template.md`（2 处）
- `build\overnight\ARCHIVE_AGENTS_1118.md`（3 处）
- `build\goldenheist\gitcode_docs\docs__功能参考__07-赛事与题单管理.md`（1 处）
- `docs\real-machine\CANNLab-AUTOMATION.md`（6 处）
- `build\refs_intel\REPORT.md`（1 处）
- `build\oracle\PLAN.md`（1 处）
- `build\goldenheist\FINDINGS.md`（3 处）
- `build\shapemeter\REPORT.md`（1 处）
- `README.md`（3 处）
- `build\localdiscrim\REPORT.md`（1 处）
- `build\refhunt\REPORT.md`（1 处）
- `build\after273\REPORT.md`（4 处）
- `build\retro\RETRO_1118.md`（9 处）
- `ops\radius\CONTRACT.md`（1 处）
- `build\overnight\ARCHIVE_1117_S04.md`（1 处）
- `build\overnight\HANDOVER_1118_MORNING.md`（1 处）
- `ops\radius\v202-faithful\NOTES.md`（1 处）
- `ops\radius\v202-localj\NOTES.md`（1 处）

### `next` —— 下一发（43 个文件）

- `build\overnight\FIRE_1118.md`（12 处）
- `ops\radius\v226-pxbatch\NOTES.md`（1 处）
- `build\_bak_AGENTS_before_1410.md`（1 处）
- `AGENTS.md`（3 处）
- `ops\radius\v227-pxbatchk\NOTES.md`（1 处）
- `build\anchor\ANCHOR_REPORT.md`（5 处）
- `docs\research\judge_economics.md`（1 处）
- `build\audit195\REPORT.md`（1 处）
- `build\audit218\REPORT.md`（4 处）
- `ops\radius\v234-localslot\NOTES.md`（1 处）
- `ops\radius\v240-rnoquad\NOTES.md`（1 处）
- `ops\radius\v242b-nofix3\NOTES.md`（1 处）
- `build\after273\REPORT.md`（3 处）
- `build\planner\README.md`（3 处）
- `build\retro\RETRO_1118.md`（2 处）
- `ops\radius\v162-timecalib\NOTES.md`（1 处）
- `ops\radius\v157-timeprobe\NOTES.md`（1 处）
- `ops\radius\v268-gated\NOTES.md`（1 处）
- `ops\radius\v261-bandedge\NOTES.md`（2 处）
- `build\cov278\REPORT.md`（1 处）
- `build\cov276\REPORT.md`（1 处）
- `build\cov275\REPORT.md`（2 处）
- `build\DOCS_INDEX.md`（2 处）
- `ops\radius\v277-row0minus\NOTES.md`（1 处）
- `ops\radius\v267-onecorerep\NOTES.md`（1 处）

### `today1118` —— 11-18 当日额度（6 个文件）

- `build\overnight\FIRE_1118.md`（3 处）
- `AGENTS.md`（3 处）
- `ops\radius\v277-row0minus\NOTES.md`（1 处）
- `build\overnight\FIRE_1119.md`（1 处）
- `build\cov277\REPORT.md`（1 处）
- `build\cov277\_tail.txt`（1 处）

### `anchor` —— 已判不可裁决的锚点尺（39 个文件）

- `build\overnight\FIRE_1118.md`（9 处）
- `build\_bak_AGENTS_before_1410.md`（2 处）
- `AGENTS.md`（12 处）
- `build\retro\TP2_RANDOM_AUDIT.md`（26 处）
- `build\anchor\ANCHOR_REPORT.md`（2 处）
- `build\overnight\ARCHIVE_AGENTS_1118.md`（2 处）
- `build\fillaudit\REPORT.md`（9 处）
- `ops\radius\v236-dgeneric\NOTES.md`（1 处）
- `build\theorysolo\REPORT.md`（1 处）
- `build\drawaudit\REPORT.md`（2 处）
- `README.md`（1 处）
- `build\localdiscrim\REPORT.md`（2 处）
- `build\overnight\REPORT_1118_MORNING.md`（1 处）
- `build\retro\RETRO_1118.md`（5 处）
- `build\localdiscrim\out\partC.md`（4 处）
- `build\overnight\CORRECTION_1118.md`（1 处）
- `build\localdiscrim\out\partC_quick.md`（4 处）
- `build\closedform\REPORT.md`（1 处）
- `ops\radius\v268-gated\NOTES.md`（1 处）
- `build\retro\EVID_1118_17xx.md`（1 处）
- `build\retro\LEDGER_82.md`（1 处）
- `build\retro\CORRECTION_1118_16xx.md`（2 处）
- `build\overnight\PLAN_1117.md`（1 处）
- `build\cov278\REPORT.md`（1 处）
- `build\cov275\REPORT.md`（1 处）

### `todo` —— 待填（12 个文件）

- `build\refs_jsonl\docs_analysis_48.txt`（4 处）
- `build\refhunt\_doc48.md`（4 处）
- `build\refsdeep\dump\DA48_localj_analysis.md`（4 处）
- `ops\radius\v215-bxby\NOTES.md`（3 处）
- `ops\radius\v216-rzero\NOTES.md`（3 处）
- `ops\radius\v277-row0minus\NOTES.md`（1 处）
- `ops\radius\v262-q2rep\NOTES.md`（1 处）
- `ops\radius\v276-zzprobe\NOTES.md`（1 处）
- `build\cov278\NOTES_278.md`（4 处）
- `ops\radius\v263-kmeter\NOTES.md`（1 处）
- `ops\radius\v214-statement-derisk\NOTES.md`（3 处）
- `ops\radius\v266-band375\NOTES.md`（5 处）

### `cov065` —— 0.65 = 13/20（26 个文件）

- `build\overnight\FIRE_1118.md`（8 处）
- `build\_bak_AGENTS_before_1410.md`（4 处）
- `AGENTS.md`（2 处）
- `build\cellrank\REPORT.md`（2 处）
- `build\overnight\ARCHIVE_AGENTS_1118.md`（2 处）
- `build\solhunt\REPORT.md`（1 处）
- `build\theorysolo\REPORT.md`（4 处）
- `build\after273\REPORT.md`（2 处）
- `build\why325\REPORT.md`（2 处）
- `build\overnight\ARCHIVE_1117_S04.md`（1 处）
- `build\overnight\HANDOVER_1118_MORNING.md`（1 处）
- `data\summary.md`（1 处）
- `build\cov278\REPORT.md`（1 处）
- `docs\research\v114_review.md`（2 处）
- `build\cov276\REPORT.md`（1 处）
- `ops\radius\v277-row0minus\NOTES.md`（1 处）
- `ops\radius\v278-portfolio\NOTES.md`（3 处）
- `docs\research\v120_review.md`（2 处）
- `ops\radius\v279-halfsplit\NOTES.md`（8 处）
- `build\cov278\NOTES_278.md`（3 处）
- `ops\radius\v195-nearestk\NOTES.md`（1 处）
- `ops\radius\v247-onecore\NOTES.md`（1 处）
- `ops\radius\v274-hoccupied\NOTES.md`（3 处）
- `build\overnight\FIRE_1119.md`（1 处）
- `build\cov277\REPORT.md`（3 处）

### `cov325` —— 0.325（60 个文件）

- `build\overnight\FIRE_1118.md`（50 处）
- `ops\radius\LEDGER.md`（1 处）
- `build\_bak_AGENTS_before_1410.md`（14 处）
- `AGENTS.md`（10 处）
- `build\modeldist\REPORT2.md`（20 处）
- `build\audit2\REPORT.md`（4 处）
- `ops\radius\v222-wrapdistidx\NOTES.md`（1 处）
- `docs\research\judge_economics.md`（1 处）
- `build\overnight\TABLE_1118.md`（2 处）
- `build\stmtfresh\REPORT.md`（6 处）
- `build\overnight\ARCHIVE_AGENTS_1118.md`（18 处）
- `build\theorysolo\REPORT.md`（3 处）
- `ops\radius\v220-fulllocal\NOTES.md`（2 处）
- `build\audit_ruler2\REPORT.md`（1 处）
- `ops\radius\v234-localslot\NOTES.md`（3 处）
- `ops\radius\v233-lastk\NOTES.md`（1 处）
- `ops\radius\v240-rnoquad\NOTES.md`（1 处）
- `build\fuzz202\REPORT.md`（3 处）
- `ops\radius\SHOTS.md`（2 处）
- `build\refhunt\REPORT.md`（1 处）
- `build\after273\REPORT.md`（10 处）
- `build\overnight\REPORT_1118_MORNING.md`（4 处）
- `build\retro\RETRO_1118.md`（3 处）
- `build\why325\REPORT.md`（2 处）
- `ops\radius\v215b-case2\NOTES.md`（1 处）

### `p05625` —— v278 读数（10 个文件）

- `build\theorysolo\REPORT.md`（1 处）
- `ops\radius\v215b-case2\NOTES.md`（1 处）
- `build\shotlog.tsv`（1 处）
- `build\check_v215b\encode_check_out.txt`（1 处）
- `ops\radius\v278-portfolio\NOTES.md`（2 处）
- `ops\radius\v279-halfsplit\NOTES.md`（1 处）
- `build\check_v215\encode_check_out.txt`（1 处）
- `build\overnight\FIRE_1119.md`（5 处）
- `build\check_v215b\rebuild_decode_out.txt`（1 处）
- `ops\radius\v248-probe0\NOTES.md`（1 处）

### `p0225` —— v279 读数 9/40（20 个文件）

- `build\overnight\FIRE_1118.md`（4 处）
- `AGENTS.md`（4 处）
- `build\retro\TP2_RANDOM_AUDIT.md`（4 处）
- `build\theorysolo\REPORT.md`（1 处）
- `build\drawaudit\REPORT.md`（2 处）
- `build\after273\REPORT.md`（1 处）
- `ops\radius\v215b-case2\NOTES.md`（1 处）
- `ops\radius\v273-v202-lineowner\NOTES.md`（4 处）
- `ops\radius\v268-gated\NOTES.md`（1 处）
- `build\shotlog.tsv`（1 处）
- `build\retro\EVID_1118_17xx.md`（4 处）
- `build\retro\LEDGER_82.md`（1 处）
- `build\check_v215b\encode_check_out.txt`（2 处）
- `build\cov276\REPORT.md`（1 处）
- `ops\radius\v267-onecorerep\NOTES.md`（1 处）
- `ops\radius\v279-halfsplit\NOTES.md`（3 处）
- `build\overnight\FIRE_1119.md`（3 处）
- `build\check_v215b\rebuild_decode_out.txt`（1 处）
- `ops\radius\v158-fillprobe\NOTES.md`（2 处）
- `build\cov277\_lines.txt`（1 处）

### `verify94` —— 台账行数（12 个文件）

- `build\overnight\FIRE_1118.md`（1 处）
- `AGENTS.md`（2 处）
- `docs\real-machine\HIASCEND-CPU-DEBUG.md`（3 处）
- `ops\radius\v230-wrapexcl\NOTES.md`（1 处）
- `build\shape\SHAPE.md`（2 处）
- `build\matrix_tables.md`（1 处）
- `build\cov276\REPORT.md`（1 处）
- `ops\radius\v278-portfolio\NOTES.md`（2 处）
- `ops\radius\v279-halfsplit\NOTES.md`（3 处）
- `build\overnight\FIRE_1119.md`（4 处）
- `build\remote\ut\NOTES_UT.md`（2 处）
- `build\cov277\REPORT.md`（1 处）

### `dead990` —— 不可裁决（7 个文件）

- `build\overnight\FIRE_1118.md`（2 处）
- `AGENTS.md`（3 处）
- `build\retro\TP2_RANDOM_AUDIT.md`（10 处）
- `ops\radius\v271-fullfill\NOTES.md`（1 处）
- `build\overnight\FIRE_1119.md`（1 处）
- `build\asks\README.md`（1 处）
- `build\cov277\_lines.txt`（1 处）

### `ask` —— 已关闭的询问通道（6 个文件）

- `AGENTS.md`（4 处）
- `build\cov278\REPORT.md`（5 处）
- `ops\radius\v278-portfolio\NOTES.md`（1 处）
- `build\asks\PASTE_ONE.md`（2 处）
- `build\cov278\NOTES_278.md`（1 处）
- `build\asks\README.md`（4 处）

---

## 4. 11-19 00:2x 复检：本轮修完之后的实际状态

> 本节由 `build/audit/docs_check_final.py`（结构 + 断链）与 `build/audit/docs_audit_1119b.py`（手维文档）在修完后跑出。
> 上面 §1–§3 是**修之前的发现清单**，保留作对照。

### 4.1 本轮实际修掉的（全部只动结构与指针，不改任何读数/结论）

| 类别 | 数量 | 做法 |
|---|---|---|
| 断链 | **47** | `build/audit/fix_links.py`：只在目标在仓库里**唯一存在**时才改写相对路径，歧义/找不到一律只报告。零猜测 |
| UTF-8 BOM | **19** 个文件 | 去掉 BOM（`ops/radius` 下的历史 `NOTES.md` 为主，当年 PowerShell 写的） |
| CRLF / 裸 CR | **24** 个文件 | 统一 LF |
| 缺末尾换行 | **48** 个文件 | 补 `\n` |
| 反引号事故 | **2** 处 | `v10` / `v11` 的 `\x08uild/patch_v*.py` 精确还原成 `build/patch_v*.py`（当年 `` `b `` → `0x08`） |

### 4.2 过时指针 / 结论（已改）

- `README.md` §0 整块重写（78 炮 → **94 炮**、死区连续带 → **`row0` 错误按查询成块 + `c1 = 9`**、`v256` 降级）。
- `AGENTS.md`：新增顶部 🆕 块，🟢 14:5x 块整段归档；同时消掉 §0.0/§0.1/§0.4 里**仍按旧结论说话**的四处自相矛盾。
- `ops/radius/CONTRACT.md`、`ops/radius/SHOTS.md`、`ops/radius/LEDGER.md`：现状指针从已归档的 🟢 块改到 🆕 块 + `FIRE_1119.md`；
  `LEDGER.md` 与 `RETRO_1118.md` 里「任何用例非 Pass ⇒ 后面全部 Skipped」**这条判题误解已就地更正**。
- `build/asks/` **四份全部标记为永久作废**（询问通道与选手交流已关闭），README 重写。
- `build/remote/ut/NOTES_UT.md`：加"实例已关机、UT 暂停、重启由用户决定"横幅。
- `build/DOCS_INDEX.md`：`SHOTS.md` 自动块描述改为 94 炮 / 到 `v279`。

### 4.3 仍然"脏"但**故意不动**的（都有理由，别再当缺陷报）

| 位置 | 症状 | 为什么不改 |
|---|---|---|
| `ops/radius/v219-wraplocal/NOTES.md` | 含两个 `U+FFFD` | **它是内容**：那行在描述"「用例」二字被替换成 `��`"这个乱码现象本身 |
| `build/audit/DOC_AUDIT_1119.md` | 含"待填" | 那是 marker 类目名（`todo` 轴的标题），不是未回填的占位符 |
| `build/retro/RETRO_1118.md` / `EVID_1118_17xx.md` | 正文仍写"顶部 🟢 块" | 11-18 的**知识快照，不改写**；已在各自顶部加补记横幅说明它已归档 |
| `data/statements.md` | `\r\r\n` | **故意**的：两套行号口径都自洽，动了会破坏 `L242–L312` 这个权威引用 |

---

## 9. 终局（2026-11-19 15:5x，停炮后补）

> 本文是**当时（11-19 00:5x）的体检快照**，正文不改写。停炮后只补这一节，供接手的人对齐。

**新增的正本**：结算文档 [`build/overnight/SETTLE_1119.md`](../overnight/SETTLE_1119.md)
（分辨率定理 §3、已闭轴全表 §2、精确残量 §4、破局三路 §6、交接清单 §7）。

**本轮改过的文档（终局）**：

| 文档 | 改了什么 |
|---|---|
| [`README.md`](../../README.md) §0 | 94 炮 → **111 炮**；额度 2 发/剩 48 → **19 发/剩 31**；表格整表换成终局结论（`row0` 四格关闭、逐查询不可裁决、`px≠py` 已建立） |
| [`AGENTS.md`](../../AGENTS.md) 顶部 | 加 **🛑🛑 终局停炮** + 结算文档指针 + 分辨率定理一句话 |
| [`build/overnight/FIRE_1119.md`](../overnight/FIRE_1119.md) | 新增 **§4.81 终局**；§4.60 的"剩 48"加快照注记 |
| [`build/DOCS_INDEX.md`](../DOCS_INDEX.md) | §0 加 `SETTLE_1119` / `FIRE_1119` / `ut218/REPORT`，`shotlog` 78 → **111 行**，`ANCHOR_REPORT` 从 §0 **降级到 §3**（不可裁决） |
| [`build/ut218/REPORT.md`](../ut218/REPORT.md) | 新增 **§6 两处撤回订正**（剔除 bug 动不了已填槽的 `row0`；`1/160` 只给 `160 \| D`；`v297-globalexcl` 从未发出） |
| [`ops/radius/v296-ptrxtail/NOTES.md`](../../ops/radius/v296-ptrxtail/NOTES.md) §5.3/§5.4 | 撤回"三炮合起来"的并列；`ptrok` 从未实现，实发的是单条件 `px[bx] == n` |
| [`ops/radius/CONTRACT.md`](../../ops/radius/CONTRACT.md) §7 时效声明 | 94 → **111 炮**，加结算文档指针 |
| [`build/asks/README.md`](../asks/README.md) | 额度行对齐（19 发 / 剩 31 / 已停炮） |
| [`ops/radius/SHOTS.md`](../../ops/radius/SHOTS.md) | 时效声明加结算文档指针 |

**体检**：`python -B build/audit/docs_check_final.py` ⇒ **全绿**（无 CRLF / BOM / 控制字符 / 断链 / 过时结论）；
`python -B tools/shots_verify.py` ⇒ **OK 台账三要素 111 / 111**。

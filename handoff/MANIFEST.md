# MANIFEST · handoff/ 文件清单

> `ours/` 是我们的研究包（对方只读）；`gpt/` 是对方的作业区（**轻量交接下去，但它也可直接新建
> `ops/radius/vNNN-*` 变体包与 `build/*` 脚本**，见 `gpt/SCOPE.md`）；`README.md` 是导航。
> 全部文本为 **UTF-8 + LF**。`_archive/` 与 `_live/` 已折叠。

## ours/

| 文件 | 字节 | md5 |
|---|---|---|
| `ours/00_START_HERE.md` | 6322 | `1b64a447f00a8843ae2ed719b62e9565` |
| `ours/05_report_format.md` | 4548 | `d224fed0f61afdcdb4833127cb1002dc` |
| `ours/01_context/10_problem_and_contract.md` | 5689 | `6e2cb42ca3028a1df7f068b5217e9046` |
| `ours/01_context/11_numbers_and_score_math.md` | 6608 | `392d754af02d26d6c43e79e9f0bd6f49` |
| `ours/01_context/12_measured_laws.md` | 6532 | `e3de270eb1831b23cda4d478a0b8e905` |
| `ours/01_context/13_closed_directions.md` | 4982 | `6ba6b60226ef2f277d9746a5f14bcd22` |
| `ours/01_context/14_entry_ledger.md` | 8473 | `893d9f4b3b856805e75180f27c5a5d2f` |
| `ours/02_tasks/20_T1_launch_cost.md` | 7022 | `8427dfba8c4af272b88681c7c4914c71` |
| `ours/02_tasks/21_T2_v384_wa.md` | 10342 | `7ea04c99cf649e1328e87f5274b2aa80` |
| `ours/02_tasks/22_T3_evidence_audit.md` | 4280 | `49cf9b4d26bc6fa0c21bcdad759c7f4e` |
| `ours/03_code/annotations.md` | 7844 | `ca9ab759490b133c16232d76f2ecff40` |
| `ours/03_code/diffs/v372_burstsink.diff` | 18974 | `74ad229c0e705ea94034b6ec0276dbd7` |
| `ours/03_code/diffs/v384_wsink3.diff` | 7616 | `254e6b935a889794ebf13eecd8132294` |
| `ours/03_code/kernel/CMakeLists.txt` | 390 | `4b962bf68579a72538511404c5ee7ebf` |
| `ours/03_code/kernel/op_host_CMakeLists.txt` | 599 | `8fe847f485347a13c04f6faca721c014` |
| `ours/03_code/kernel/op_host_radius.cpp` | 8842 | `8c80f94c845fdd5418c2f08b4bf946e2` |
| `ours/03_code/kernel/op_kernel_CMakeLists.txt` | 293 | `a24f638f4d4a7bcc75a0c6b287d9dc67` |
| `ours/03_code/kernel/radius.cpp` | 98056 | `7cb9b829557423c8f0d011d845853aca` |
| `ours/03_code/kernel/radius_tiling.h` | 1562 | `1036a15004028cf2b3069319c56a7618` |
| `ours/03_code/kernel/tiling_key_radius.h` | 322 | `617ecda0a215f355f7493123eb2fefc3` |
| `ours/04_sandbox/README.md` | 4674 | `154a4c63fa113dc68a7fde1d34f339a5` |
| `ours/04_sandbox/suite.py` | 7348 | `7a9e8dc130668193a19695c843eae9c5` |
| `ours/04_sandbox/harness/ab2dt.py` | 19076 | `a2ac87de48ba3cc5c0de04ec58a6dafe` |
| `ours/04_sandbox/harness/drv.cpp` | 8591 | `00e3f5284c8a15e646963c6bc6904bc8` |
| `ours/04_sandbox/harness/radius_hostsim.py` | 41097 | `eb71d1a03774871cb56a8bcc37de04be` |
| `ours/04_sandbox/harness/radius_ref.py` | 97719 | `04642991d34bd1fbdf5a724a770c1c5a` |
| `ours/04_sandbox/harness/shim2dt.h` | 23646 | `41ec2a8ab6873300642215e18429b3b1` |
| `ours/04_sandbox/work/_suite_full.log` | 2676 | `752d2f9c50ae795c1b38b8aaff894702` |
| `ours/04_sandbox/work/radius.cpp` | 98056 | `7cb9b829557423c8f0d011d845853aca` |
| `ours/_archive/` （折叠，8 个文件） | 215887 | — |
| `ours/_live/` （折叠，34 个文件） | 1748609 | — |

## gpt/

| 文件 | 字节 | md5 |
|---|---|---|
| `gpt/BASE.json` | 296 | `22475b6452753add53f9f7426a73c378` |
| `gpt/BASE.list.gz` | 394194 | `bc0ca7fbb0eb659a62e0a62b644616be` |
| `gpt/BASE.tracked.gz` | 35506 | `894a455b8d852596ebd7e21abd0ff3c5` |
| `gpt/PROMPT_给GPT.md` | 7377 | `59ddbfe6e7f9ef536e249c053e72997e` |
| `gpt/SCOPE.md` | 3023 | `a4389dca7d4dc2414c1a3e54448ead21` |
| `gpt/patches/README.md` | 1153 | `19f209791c7c2781fb34c2c77bd43f96` |
| `gpt/report/README.md` | 632 | `c4a42eff2a56e39006a265fbcb8e8439` |
| `gpt/report/Radius_发射代价研究.md` | 28965 | `e9f5df3a08d33610f6c65eb6c31d8a65` |
| `gpt/scratch/README.md` | 839 | `1fa11bcdbb5fe4814835b1686ee36e57` |
| `gpt/tools/check_scope.py` | 8053 | `187ae47954ceb1f17663ca54af538786` |

**ours/ 71 文件 / 2419 KB；gpt/ 10 文件 / 469 KB。**

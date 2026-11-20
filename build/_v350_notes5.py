# -*- coding: utf-8 -*-
"""v350 NOTES：删掉引用别人的 sid（台账陷阱），补记本炮 §5 真机读数。"""
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
P = r'D:\cann_gcc_2026_mfg\ops\radius\v350-noprobe1\NOTES.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in t

OLD = '第 148 炮 `v342-densenb2048`（sid `6aff692885ad43bbe03a743d`，05:24:56）：'
NEW = '第 148 炮 `v342-densenb2048`（05:24:56；**包内不写别人的 sid**，见 AGENTS 台账陷阱）：'
assert t.count(OLD) == 1
t = t.replace(OLD, NEW)
assert '6aff692885ad43bbe03a743d' not in t

S5 = """
## 5 第 150 炮真机读数（2026-11-20 05:55:01，sid `6aff703585ad43bbe041940b`）

**结论：`Runtime Error` 仍在用例 3 ⇒ A/B/C 三处删除全部无罪。**

| 用例 | 状态 | µs | `precision` | 对比第 148 炮 |
|---|---|---|---|---|
| 1 | Pass | **45.107** | 1 | 48.240（-3.1 µs） |
| 2 | Pass | **14.347** | 1 | 19.433（-5.1 µs） |
| 3 | **Runtime Error** | — | 0 | 同（`ACL error 507035`） |
| 4–8 | Skipped | — | 0 | 同 |

⇒ **预登记的三分支里落的是第三支**：探针 1、独立 `mk32` 句柄、"标量清掩码位"三者都不是崩因。
⇒ 但这同时**否掉了我自己写在这份 NOTES §1 里的一个前提**：`v342` 与 `v332` 的差异**不是两处** ——
  `v350`（1520 行 / 91188 B）与 `v332`（77520 B）的网格臂是**两套完全不同的算法**（`v332` 用格表 `cst/cps` + `Gather` 走格，
  `v350` 是逐查询稠密扫 + `CompareScalar` + `GatherMask` 压实）。⇒ 崩因必须在"稠密扫这一段新代码"里继续二分，
  不能再用"只剩 `GatherMask` 的 `dst≠src0`"当唯一嫌疑（那是**唯一无背书项**，不是**唯一嫌疑项**）。
⇒ 下一发 `v351-gm-inplace`（md5 `6283EF5E94E8243C7BFCCEDDBFE26E97`，91545 B，门禁 PASS + 真编译 `rc=0`）
  把 `GatherMask` 改成与官方同题 kernel（`build/refhunt/_driving/kernels__op_kernel__radius.cpp` L152/L157）和 v344 逐字同形的 **in-place** 形态。
"""
t = t.rstrip('\n') + '\n' + S5
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('NOTES %d B' % len(t.encode('utf-8')))

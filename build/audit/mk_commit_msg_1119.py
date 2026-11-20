# -*- coding: utf-8 -*-
import io
MSG = """04 Radius 停炮结算：终局文档校准 + 11-19 台账与 17 个变体包入账

结论先说：用例 1 稳定 Pass（96/111，最近 26 发连续，38–56 µs，tbest 9.163 ⇒ 约 4×），
用例 2 从未到 1.0；本轮停止发炮的原因不是"想不出下一发"，而是仪器分辨率到头了。

新增文档
- build/overnight/SETTLE_1119.md —— 结算 / 交接正本：§1 仪器的数学、§2 已闭轴全表、
  §3 分辨率定理（定量：一条查询对 p 最多 1/m = 0.05，噪声垫 ±0.2 ⇒ 逐查询/逐批假设不可裁决）、
  §4 精确残量与三个出口、§5 方法论、§6 TP2 三条破局路、§7 交接清单
- build/ut218/REPORT.md —— CPU UT 逐槽对拍报告，§6 补两处撤回订正：
  剔除 bug 动不了已填槽的 row0（只影响 row1 与占用）；1/160 只给 160 | D，绝对量一律不引
- build/audit/audit_settle_docs.py —— 结算文档体检器（控制字符 / CR / BOM / 断链 / 关键断言）

文档终局校准
- AGENTS.md：顶部 🆕 块加终局停炮决定与结算指针；中部状态块 94 炮/94-94 → 111 炮/111-111，
  额度行 2 发/剩 48 → 19 发/剩 31
- README.md §0 整块重写为终局结论：row0 四格全打完（i ≈ 0.475 > i − px ≈ 0.525 > i − py = i + px − py = 0.0125）、
  逐查询不可裁决、px ≠ py 已建立、px[bx] != n / py[by] != m、锚点尺不可裁决、row1 全局号、空格 (-1,-1)
- FIRE_1119.md 追加 §4.81 终局；§4.60 的额度数字加快照注记
- DOCS_INDEX.md：§0 补 SETTLE_1119 / FIRE_1119 / ut218，shotlog 78 → 111 行，
  ANCHOR_REPORT 由 §0 降级到 §3（不可裁决）
- CONTRACT.md / SHOTS.md / asks/README.md：时效声明对齐 111 炮与结算文档
- DOC_AUDIT_1119.md 追加 §9 终局（列出本轮改过的每份文档）

代码与数据
- ops/radius/v280–v298（17 个包，第 95–111 炮）入库，含各自 NOTES 的三要素
- build/shotlog.tsv 111 行；tools/shots_verify.py ⇒ OK 台账三要素 111 / 111
- refs/radius-research/reproduce_ptr_tail_1119.py —— v295/v296 指针尾项故障注入复现脚本

体检
- build/audit/docs_check_final.py：535 个文件全绿（无 CRLF / BOM / 控制字符 / 断链 / 过时结论）
- build/audit/audit_settle_docs.py：PASS bad = 0
- build/audit/precommit_scan.py：PASS（无禁止路径 / 敏感串 / 大文件 / 换行与控制字符问题）
"""
io.open('build/audit/commit_msg_final_1119.txt', 'w', encoding='utf-8', newline='\n').write(MSG)
print('msg bytes', len(MSG.encode('utf-8')))

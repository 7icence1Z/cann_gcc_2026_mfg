# -*- coding: utf-8 -*-
"""写提交信息（UTF-8 + LF，避免 PowerShell 反引号事故）。"""
import io

MSG = """radius: 第 93/94 炮 + 全仓文档校准（停发炮，转交接）

## 真机两炮（11-19，用完剩 48 发；之后用户决定停发）
- 第 93 炮 v278-portfolio：TP1 Pass 38.468us / TP2 WA 0.05625，预登记落空
  教训：单发多候选 = 单发零裁决力（四个候选按权重分给四组，真值不在集合里就落到两档之间）
  ⇒ 纪律：一发一个候选，或先证明候选集完备
- 第 94 炮 v279-halfsplit：TP1 Pass 51.122us / TP2 WA 0.225 = 9/40，精确落在格点
  row0 = i 只写给前一半查询（i*2 < m）、row1 恒 -2 ⇒ p = c1/(2m) = c1/40，与 K/E/n/D 无关
  ⇒ c1 = 9：前 10 个查询里 9 个 row0 对，切法既非前缀也非后缀；异类集合随抽签变
- 台账 build/shotlog.tsv 94/94，shots_verify.py OK

## 结论订正
- v256「i - py[b] 已被干净否掉」降级：它读 0.0125 与 py[0] = 0 不能同时为真
  ⇒ 三个出口（py[0] != 0 / seg 其实关着 / host 传的 py 不是题面的 ptr 偏移），别再当已知量
- 判题误解就地更正：8 个用例每次都跑完，Skipped 只是首败之后的显示标记
  平台实证 v267 停在 TP5、v249 停在 TP6（两者 TP2 都是 WA）；LEDGER.md / RETRO_1118.md / README.md 同步
- 锚点尺 v255-v271（17 炮）判不可裁决：AGENTS.md 的绿块整段原文归档，不再当模型来源

## 文档
- AGENTS.md 顶部新增 11-19 块；同时消掉 0.0/0.1/0.4 里仍在按旧结论说话的四处自相矛盾
  60,947 B（上限 65,141，余 4,194）
- README.md §0 整块重写（78 -> 94 炮）；CONTRACT.md / SHOTS.md / LEDGER.md 的现状指针改到新块
- SHOTS.md 自动块 regenerate 到 94 炮（tools/shots.py table --md 就地重写）
- build/asks/ 四份标记永久作废（询问通道与选手交流已关闭）
- build/remote/ut/NOTES_UT.md 标记实例已关机 / UT 暂停 / 重启由用户决定
- FIRE_1119.md 追加 §4.60 收尾，并订正 v279 kernel md5 = e713c3f9
  （草稿期的 a95ddaab 对不上 v278/v279 任何一个包）

## 卫生（只动结构与指针，不动任何读数）
- 断链 47 处（含 SHOTS/LEDGER 原生就写错的 ../AGENTS.md，从 ops/radius 出发该是 ../../）
- BOM 19 个文件、CRLF 24 个、缺末尾换行 48 个统一为 UTF-8 + LF
- v10/v11 两处反引号事故（\\x08uild/patch_v*.py）精确还原为 build/patch_v*.py
- 新增 build/audit/{docs_check_final,fix_links,hygiene_1119}.py；终检 501 个文档全绿
- .gitignore 补 _aclout/（ACL 修复临时产物，本地诊断用）

## 新增
- ops/radius/v262..v279：16 个提交包（第 42-94 炮）
- docs/real-machine/：CANNLab WebIDE 自动化、CPU UT（tikicpulib）调试全过程
- tools/remote/：CDP 驱动 cdp.mjs、launch_cannlab.ps1、recipes
- build/remote/ut/：tikicpulib CPU UT 全套（main.cpp / CMakeLists / run.sh / cases.txt）
- refs/radius-research/：tp2-after-v273.md、reproduce_tp2_after_v273.py、test_v269_verdict.py
"""

with io.open(r'D:\cann_gcc_2026_mfg\build\audit\commit_msg_1119.txt', 'w',
             encoding='utf-8', newline='\n') as f:
    f.write(MSG)
print('提交信息 %d B / %d 行' % (len(MSG.encode('utf-8')), MSG.count('\n')))
assert '\\x08' in MSG

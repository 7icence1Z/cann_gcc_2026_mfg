# -*- coding: utf-8 -*-
"""给历史快照文档统一加「时效声明」横幅（正文一律不改）。"""
import io, os

TPL = ('> 📌 **时效声明（2026-11-18 14:1x 加；正文一字未改）**\n'
       '> 本文是 **{what}** 的快照，**不是现状**。\n'
       '> 现状只看三处：[`AGENTS.md`]({agents}) 顶部 🟢 块 · '
       '[`build/anchor/ANCHOR_REPORT.md`]({anchor}) §13–§15 · [`build/shotlog.tsv`]({shotlog})。\n'
       '> 本文**仍然有效**的部分：{valid}\n'
       '> 全量文档索引（哪些活的、哪些只是历史）：[`build/DOCS_INDEX.md`]({index})。\n'
       '\n')

ITEMS = [
    ('build/overnight/REPORT_1118_MORNING.md',
     '11-18 09:0x 的「夜间收口报告」（00:00–09:00 那 18 炮）',
     '§2 的 18 炮三要素台账、以及 §1 当时对"语义维度已关账"的判断（后来被锚点尺推翻的是**它的结论**，不是它的读数）。'),
    ('build/overnight/HANDOVER_1118_MORNING.md',
     '11-18 06:3x 的「清晨交接」',
     '过夜炮次清单，以及两条判题规则（一个用例 TLE 作废整次；`reason=cooldown` 的 429 也计额度）。'),
    ('build/overnight/TABLE_1118.md',
     '11-18 05:4x 的「54 炮读数事实表」',
     '前 54 炮的逐炮三要素与语义格（S6）标注 —— 现在是 78 炮，以 `build/shotlog.tsv` 为准。'),
    ('build/overnight/PRE_REG_1118.md',
     '11-17 23:3x 的「预登记判别表」（12 格假设矩阵）',
     '"哪些格可判 / 哪些格零信息"这套方法论，以及每条预登记的**判据写法**（这是防事后自我解释的关键）。'),
    ('build/overnight/PREFLIGHT_CHECKLIST.md',
     '11-17 18:3x 的「发射前一页纸」',
     '发射前的固定动作（S1–S6 门禁、字节数体检、LF 体检）。**点名表与队列部分已死**，别照它发炮。'),
    ('build/overnight/DERIVE_1118.md',
     '11-17 16:0x 的「用例 2 读数换算」',
     '只有"两个存活模型并排比"这个思路；**里面的换算口径（×2400 / ÷75 / ÷32）已全部作废**，因为分母当时从未被验证（见 `CORRECTION_1118.md` §1）。'),
    ('build/overnight/PLAN_1117.md',
     '11-17 下午的「用例 2 攻坚计划」',
     '无 —— 它的决定树（"12 格打完 ⇒ 无路可走"）已被锚点尺整段取代，只留作"当初为什么会走偏"的记录。'),
    ('build/overnight/CORRECTION_1118.md',
     '11-17 17:3x 的「三处自我更正」',
     '**§5 刻度结清仍然有效**（判分逐元素 `D = 2E`；`159/160` 是**比例**、与 `E` 无关）—— `AGENTS.md` §0.1 至今在引用它。其余各节只作历史。'),
    ('build/overnight/VOID_1118.md',
     '11-18 05:2x 的「用例 2 读数的可解释边界」',
     '`v218` 与 `v219/v221/v222` 之间的**算术矛盾**是真实存在的事实（后来由"数据每炮重随机"定案）。'),
    ('build/golden_hypo_156.md',
     '11-17 11:2x 的「18 骨架反推」',
     '"用精确分数探针反解 golden"这个手法；**18 个骨架的具体排序已过时**。'),
    ('build/grid_table.md',
     '11-16 的早期语义网格（`v24`–`v34`）',
     '无（`ign` 分支已由后续读数定案）。'),
    ('build/matrix_tables.md',
     '11-16 的早期本地矩阵表',
     '每格用例的 shape / 填充数（这些是**数据事实**，不会随时间失效）。'),
    ('build/doc_template.md',
     '11-16 的「用例元数据猎取报告」',
     '能拿到的用例级信息清单（这就是上限）。'),
    ('build/v248_notes_v218_inherited.md',
     '`v218-wrapscan` 的完整设计说明（11-18 11:1x 从包内继承）',
     '整份有效 —— `v218` 的语义就是现在台账里那一发（用例 2 = `0.7125`）。'),
    ('ops/radius/LEDGER.md',
     '11-17 13:4x 之前的变体台账（到 `v153`）',
     '「10:20 逐炮实际跑了哪个窗」那张 `args_.seg` 审计表 —— **这是纪律"归因前先 grep 门控变量"的原始出处**。'),
    ('ops/radius/SHOTS.md',
     '原始发射日志（到 11-18 11:3x，只记"开了几炮"）',
     '每炮的源码字节数（`tiling_h / host_cpp / kernel_cpp`）与 sid 原文。**读数索引已被 `build/shotlog.tsv` 取代。**'),
    ('ops/radius/VARIANT_AUDIT_2026-11-17.md',
     '11-17 11:1x 的变体审计',
     '无（被 `build/shotlog.tsv` 与 `FIRE_1118.md` §4 取代）。'),
]

for P, what, valid in ITEMS:
    d = os.path.dirname(P).replace('\\', '/')
    up = '../' * d.count('/') if d else ''
    ban = TPL.format(what=what, valid=valid,
                     agents=up + 'AGENTS.md',
                     anchor=up + 'build/anchor/ANCHOR_REPORT.md',
                     shotlog=up + 'build/shotlog.tsv',
                     index=up + 'build/DOCS_INDEX.md')
    with io.open(P, encoding='utf-8', newline='') as f:
        t = f.read()
    assert '\r\n' not in t, P
    assert '时效声明（2026-11-18 14:1x 加' not in t, P + ' already patched'
    lines = t.split('\n')
    idx = next((i for i, l in enumerate(lines) if l.startswith('# ')), None)
    if idx is None:
        new = ban + t
    else:
        j = idx + 1
        while j < len(lines) and lines[j].strip() == '':
            j += 1
        new = '\n'.join(lines[:j]) + '\n' + ban + '\n'.join(lines[j:])
    with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
        f.write(new)
    with io.open(P, encoding='utf-8', newline='') as f:
        back = f.read()
    assert '\r\n' not in back, P
    bad = [c for c in back if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, (P, bad[:5])
    print('OK  %-46s +%d B' % (P, len(new.encode('utf-8')) - len(t.encode('utf-8'))))

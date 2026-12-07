# -*- coding: utf-8 -*-
"""给 v2228/NOTES.md 打作废红头（只加头，正文一字不改）."""
import io

P = r'ops/radius/v2228-c6-newfam/NOTES.md'
HDR = (
    u'> # \U0001F534 作废（VOID）—— 2026-12-03，主控逐行审计 + 本地首次真实例化\n'
    u'>\n'
    u'> 本包**不得再作为基线、不得发炮**。三条硬事实：\n'
    u'>\n'
    u'> 1. 主控审计查出 4 条真机必炸/必 WA 的硬伤：`a.x` 当查询读（应 `a.y`）；`MTE2_V` 后做标量消费；\n'
    u'>    `s0j`/`p1j` 尾部未铺底（`ACL 507035` 越界读）；`gtot` 未做 32 B 长度对齐 + 内循环白付 `PIPE_ALL`。\n'
    u'> 2. 本地首次真实例化还炸出第 5 条：`GatherMask` 的落点/索引张量必须是 `int32_t`（桩 `[146]`）\n'
    u'>    ⇒ **本包的新臂此前从未被实例化**；NOTES 里所有「18/18、26/26 全绿」都是旧路径写出的结果，\n'
    u'>    对「新臂有没有跑」零信息（覆盖漏洞的三层原因见修复版 NOTES §3）。\n'
    u'> 3. 修复版 = [`../v2236-c6-newfam-fix/`](../v2236-c6-newfam-fix/NOTES.md)：4+1 条已按审计原文修完、\n'
    u'>    旧路径 34/34 绿，**但新臂仍有 1 个语义 bug（96/4320 查询各丢 1 个命中）⇒ 修复版同样未通过自验收**。\n'
    u'\n')

t = io.open(P, encoding='utf-8', newline='').read()
if t.startswith(u'> # \U0001F534 作废'):
    print('已存在，跳过')
else:
    io.open(P, 'w', encoding='utf-8', newline='\n').write(HDR + t)
    print('VOID 红头已写入')
n = io.open(P, encoding='utf-8', newline='').read()
print('CRLF=%d  bytes=%d  lines=%d' % (n.count(u'\r\n'), len(n.encode('utf-8')), n.count(u'\n')))
print('前 3 行：')
for ln in n.split(u'\n')[:3]:
    print('  ' + ln)

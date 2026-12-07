# -*- coding: utf-8 -*-
"""把 REF_STRUCT_1128.md 的三段回答压到 <=150 非空白字符（不含行号/标识符另计）。
纯文本改写，不碰任何 ops/ 包。"""
import io
import re

P = 'build/refhunt/REF_STRUCT_1128.md'
t = io.open(P, encoding='utf-8', newline='').read()

H1 = '## 1. 工作怎么切？'
H2 = '## 2. 写出去的是什么形状？'
H3 = '## 3. 它靠什么剪枝？'
H4 = '## 4. 我们能抄的只有哪一条'

n1 = ('按**批**切：`batchPerCore`/`batchPerCoreTail`/`headCoreNum`（L28-30），核号 `< headCoreNum` 取定长批、'
      '否则尾批（L41-47）。**单批 ⇒ 只有 1 个核有活**（L42）。核内逐条 y 点串行（L141）全扫该批 x（L144-157）。'
      '逐查询落盘，不攒批。\n')
n2 = ('两段。① 逐查询只写**命中**的变长流：`DataCopyPad{1, selectCnt*4}` ×2（L164-166）进 GM scratch，'
      '偏移靠**前缀和累加**（L167）⇒ 连续。② `DataMoveFinal` 每笔 **32 KB**（`numLocalPoints=8192`，L39）'
      '整块搬到 `outFinal`（L199-221），起点是跨核原子加前缀和（L176-187）。无多级缓冲。\n')
n3 = ('**零剪枝**：无索引/排序/分箱/`Mmad`（L6 只 include、L8 只 `using`）。每查询 5 条算术（L144-150）'
      '+ `CompareScalar`（L152）+ 3 条下标/压实（L155-157）= **9 条向量 op 扫满 n 点**，与我们 grid 臂同构；'
      '快的是字节数（只写 h*4）。\n')

a1 = t.index(H1) + len(H1)
b1 = t.index(H2)
a2 = b1 + len(H2)
b2 = t.index(H3)
a3 = b2 + len(H3)
b3 = t.index(H4)

out = t[:a1] + '\n\n' + n1 + t[b1:a2] + '\n\n' + n2 + t[b2:a3] + '\n\n' + n3 + '\n---\n\n' + t[b3:]
out = out.replace('\r', '')
io.open(P, 'w', encoding='utf-8', newline='\n').write(out)

print('bytes', len(out.encode('utf-8')), 'CR', out.count('\r'))
for tag, x in (('Q1', n1), ('Q2', n2), ('Q3', n3)):
    print(tag, '非空白字符', len(re.sub(r'\s+', '', x)))
print('ctrl', [hex(ord(c)) for c in out if ord(c) < 32 and c not in '\n\t'])

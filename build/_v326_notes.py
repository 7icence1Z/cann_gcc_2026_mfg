# -*- coding: utf-8 -*-
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
P = r'ops\radius\v326-vecgate\NOTES.md'
t = io.open(P, 'rb').read().decode('utf-8')
assert '\r' not in t
rep = [
 ('`#ifndef RADIUS_IOMODE` 包住的', '`#if !defined(RADIUS_IOMODE) && !defined(__aicore__)` 包住的'),
 ('L495–L646', 'L511–L662'),
 ('`python -B tools\\pre_submit.py ops\\radius\\v326-vecgate --base ops\\radius\\v325-multiplex --semantics exact`',
  '`python -B tools\\pre_submit.py ops\\radius\\v326-vecgate --base ops\\radius\\v325-multiplex`（默认 `contract` 语义）'),
 ('`pre_submit.py`：S4 本地回归 / S6 语义格 逐元素全等（向量码在 `-DRADIUS_IOMODE` 下被排除',
  '`pre_submit.py`：**`RESULT: PASS`**（S1/S2/S3/S6 全 OK；S4 的 `64/519` 是基线固有分歧，已由 S6 判为语义格等于 `wrap-attr-global-scan-beyondclamp`）。向量码在宿主模拟下被整段排除'),
 ('`CRLF=0`、裸 `CR=0`、控制字符 `0`、行数 1000、`ifndef RADIUS_IOMODE` 起于 L513、\n  之后**没有**任何向量 API 落在保护之外',
  '`CRLF=0`、裸 `CR=0`、控制字符 `0`、行数 1015、宿主模拟判别起于 L516（第二处 L674）、\n  两处 `#endif` 配平'),
]
for a, b in rep:
    if a not in t:
        print('!! 未命中:', a[:60])
    t = t.replace(a, b)

# 追加一条：为什么不用 -DRADIUS_IOMODE
add = '''
### 7.1 为什么宿主模拟判别不直接用 `RADIUS_IOMODE`
`tools/radius_hostsim.py` 有 **3 个构建臂**：`--io-case`（L793，打了 `-DRADIUS_IOMODE`）、
`--half`（L826，**没打**）、主 `--all/--alg`（L863，**没打**）。只用 `RADIUS_IOMODE` 会在后两臂上炸。
而三臂的 `PRELUDE` 都把 `__aicore__` `#define` 成空宏（L65），真机构建里它是 ccec **关键字、不是宏**
⇒ 判据写成 `!defined(RADIUS_IOMODE) && !defined(__aicore__)`，**不改共享工具**、也不影响真机构建。
（先试过给半精度臂加 `-DRADIUS_IOMODE`，被主 sim 臂同样炸掉 ⇒ 回退了那处工具改动，`tools/` 现在未改。）
'''
t = t.rstrip('\n') + '\n' + add
io.open(P, 'wb').write(t.encode('utf-8'))
print('OK, 字节 =', len(t.encode('utf-8')))

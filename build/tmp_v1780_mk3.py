# -*- coding: utf-8 -*-
"""block2 -> block3：换掉建索引一段（累积压实 -> 两遍法），并改 XS_CAP / 头部注释。"""
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
B2 = r'build\tmp_v1780_block2.txt'
B3TXT = r'build\tmp_v1780_build3.txt'
OUT = r'build\tmp_v1780_block3.txt'
t = io.open(B2, encoding='utf-8', newline='').read().split('\n')
n = io.open(B3TXT, encoding='utf-8', newline='').read().rstrip('\n').split('\n')

i0 = next(i for i, s in enumerate(t) if s.startswith('    // ---- \u2462'))
i1 = next(i for i, s in enumerate(t) if s.startswith('    // ---- \u2465 \u9010\u67e5\u8be2'))
assert i0 < i1, (i0, i1)
t = t[:i0] + n + [''] + t[i1:]
out = '\n'.join(t)

# 容量 1120 -> 1216
out = out.replace('static constexpr int XS_CAP  = 1120;  // \u6bcf\u4e2a\u6392\u5e8f\u6570\u7ec4\u5bb9\u91cf\uff08float\uff09\uff1b1120*4 B = 4480 B = 140*32 B \u5bf9\u9f50',
                  'static constexpr int XS_CAP  = 1216;  // \u6bcf\u4e2a\u6392\u5e8f\u6570\u7ec4\u5bb9\u91cf\uff08float\uff09\uff1b\u9700 \u2265 used+112+64 = 1200\uff1b1216*4 B = 4864 B = 152*32 B \u5bf9\u9f50')
assert 'XS_CAP  = 1216' in out, 'cap replace failed'

# 机制描述：三遍 -> 两遍
old_mech = ('//   \u3010\u505a\u4ec0\u4e48\u3011\u2460 \u6bcf\u683c\u4e00\u6b21\u628a `used` \u4e2a\u5019\u9009\u6309 x \u505a **16 \u6761\u5e26\u8ba1\u6570\u6392\u5e8f**\uff08\u7d2f\u79ef\u7a33\u5b9a\u538b\u5b9e\uff0c\u5168\u5411\u91cf\u5316\uff09\uff1b')
new_mech = ('//   \u3010\u505a\u4ec0\u4e48\u3011\u2460 \u6bcf\u683c\u4e00\u6b21\u628a `used` \u4e2a\u5019\u9009\u6309 x \u505a **16 \u6761\u5e26\u8ba1\u6570\u6392\u5e8f**\uff08\u4e24\u904d\uff1a\u5148\u53ea\u53d6\u8ba1\u6570\u3001\u518d\u9010\u6761\u5e26\u538b\u5b9e\uff0c\u5168\u5411\u91cf\u5316\uff09\uff1b')
assert old_mech in out, 'mech line not found'
out = out.replace(old_mech, new_mech)

# XStrip 上方的实现说明整段替换
i0 = out.index('//   UB\uff1a**\u96f6\u65b0\u589e\u5b57\u8282**')
i1 = out.index('template<int DD>\n__aicore__ inline int RadiusCellXStrip(')
newdoc = '''//   UB：**零新增字节**。`u.packed(2)` 在 DD==2 路径完全空闲（`plane/packed` 只按 d<DD 使用），
//   4096 float = 16 KiB 里取前 3*1216 float（14592 B）当 sx/sy/sid 三个条带数组；
//   基址 73728 / 78592 / 83456，均为 32 B 对齐（1216*4 = 4864 = 152×32）。
//   索引布局：条带 b 占 [off[b], off[b]+cnt[b])，off[b] 一律 8 lane（32 B）对齐 ——「先数后压」两遍法：
//   第一遍只用 `GatherMask` 的 rsvdCnt 取累积计数，第二遍每条带用自己那条掩码压到自己的对齐基址。
//   条带之间的 ≤7 lane 对齐空档在第二遍前是哨兵（x=1e30 / id=-1），第二遍的 32 B 落盘会写坏它，
//   故收尾用 ≤105 lane 的标量写补回哨兵 ⇒ 窗口 [L,R) 内**没有一格垃圾**（真机与本地同语义）。
'''
out = out[:i0] + newdoc + out[i1:]
io.open(OUT, 'w', encoding='utf-8', newline='\n').write(out)
print('bytes', len(out.encode('utf-8')))
print('lines', out.count('\n'))
print('crlf', out.count('\r\n'))
print('ctrl', len([ch for ch in out if ord(ch) < 0x20 and ch not in '\n\t']))
for s in ['XS_CAP  = 1216', '\u2462 \u7b2c\u4e00\u904d', '\u2463 \u6761\u5e26\u8d77\u70b9', '\u2464 \u5168\u6570\u7ec4\u54e8\u5175', '\u2465 \u9010\u67e5\u8be2']:
    print(repr(s), out.count(s))

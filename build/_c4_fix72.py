import io

p = r'build\research\speed2\c4.md'
s = io.open(p, encoding='utf-8', newline='').read()
pairs = [
    ('### 7.3 \u7b2c 3 \u8f6e\uff1a**\u5bbd\u5ea6\u626b\u63cf', '### 7.2 \u7b2c 3 \u8f6e\uff1a**\u5bbd\u5ea6\u626b\u63cf'),
    ('### 7.2 \u4e24\u6b21\u63a2\u9488\u7684\u75c5\u6839', '### 7.3 \u4e09\u6b21\u63a2\u9488\u7684\u75c5\u6839'),
    ('3. **\u7b2c 3 \u6b21\u8981\u4fee\u7684\u4e24\u4ef6\u4e8b**\uff08\u8fd8\u6ca1\u505a\uff09\uff1a\u2460 `o1` \u7ed1\u5b9a\uff1b\u2461 ',
     '3. **\u7b2c 3 \u6b21\uff08\u5df2\u505a\uff0c\u8bfb\u6570\u89c1 \u00a77.2\uff09**\uff1a\u52a0\u4e86 mode 6\u20139 \u5bbd\u5ea6\u626b\u63cf\uff1b\u987a\u5e26\u628a `o0` \u7684\u8eab\u4efd\u67e5\u6e05\u4e86\uff08`bad` \u5168\u7531 `o1` \u9020\u6210\uff0cmode0 \u7684 `o0` \u9010\u4f4d\u5168\u5bf9\uff09\u3002\u5c1a\u672a\u4fee\uff1a\u2460 `o1` \u5199\u4e0d\u8fdb\u53bb\u7684\u6839\u56e0\uff08`p1[so]` \u5168\u4e22\u3001\u53ea\u5b58\u7a7a\u69fd `-1`\uff09\uff1b\u2461 '),
]
for a, b in pairs:
    if a in s:
        s = s.replace(a, b, 1)
    else:
        print('MISS:', a[:40])
extra = ('\n4. **\u7b2c 3 \u6b21\u7684\u6b8b\u7559**\uff1a`mode8/9`\uff08lane 128/64\uff09\u8dd1\u4e0d\u8d77\u6765\uff0c'
         '\u542f\u52a8\u65f6 tiling \u8fd4\u56de `rc=561002`\u3002\u5b9a\u4f4d\u4e3a\u63a2\u9488 tiling \u5bf9 `mode` \u4e0a\u754c\u7684\u81ea\u8eab\u9650\u5236'
         '\uff08`mode+1 = 9`\uff09\uff0c**\u4e0d\u662f\u8bbe\u5907\u4e8b\u5b9e**\uff0c\u4e0d\u5f71\u54cd\u4efb\u4f55\u7ed3\u8bba\u3002'
         '\u8981\u8865\u8d34\u5206\uff0c\u9700\u628a tiling \u91cc\u5bf9 `prm` \u7684\u4e0a\u754c\u653e\u5bbd\u5230 10\u3002\n')
anchor = '\u21d2 **\u63a2\u9488\u53ea\u80fd\u88c1\u51b3"\u6307\u4ee4\u6761\u6570"\uff0c\u4e0d\u80fd\u88c1\u51b3"\u5bbd\u5ea6"**'
if anchor in s:
    s = s.replace(anchor, extra.lstrip('\n') + anchor, 1)
else:
    print('MISS anchor')
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
bad = [c for c in s if ord(c) < 0x20 and c not in '\n\t']
print('control:', bad, 'bytes:', len(s.encode('utf-8')))

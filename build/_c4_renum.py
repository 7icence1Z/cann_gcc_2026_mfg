import io

p = r'build\research\speed2\c4.md'
s = io.open(p, encoding='utf-8', newline='').read()
pairs = [
    ('## 10. \u26a0\ufe0f `r`/`L` 敏感性', '## 9. \u26a0\ufe0f `r`/`L` 敏感性'),
    ('### 10.1 \u8bfb\u6570', '### 9.1 \u8bfb\u6570'),
    ('### 10.2 \u7acb\u6210\u5168\u5c40\u7eaa\u5f8b', '### 9.2 \u7acb\u6210\u5168\u5c40\u7eaa\u5f8b'),
    ('### 10.3 \u5bf9 c4 \u7684\u76f4\u63a5\u540e\u679c', '### 9.3 \u5bf9 c4 \u7684\u76f4\u63a5\u540e\u679c'),
    ('## 9. \u4e00\u53e5\u8bdd\u4ea4\u63a5', '## 10. \u4e00\u53e5\u8bdd\u4ea4\u63a5'),
]
for a, b in pairs:
    if a in s:
        s = s.replace(a, b)
    else:
        print('MISS:', a)
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
bad = [c for c in s if ord(c) < 0x20 and c not in '\n\t']
print('control chars:', bad, 'bytes:', len(s.encode('utf-8')))

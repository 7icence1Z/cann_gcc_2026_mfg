import io, os
ROOT = r'D:\cann_gcc_2026_mfg'
spec = os.path.join(ROOT, 'build', 'cb01', 'root', 'ROWVEC_SPEC.md')
new_d = io.open(os.path.join(ROOT, 'build', 'cb01', 'root', '_d_new.txt'), encoding='utf-8').read()

t = io.open(spec, encoding='utf-8').read()
i = t.index('### \u6539\u52a8 D')
j = t.index('### \u6539\u52a8 E')
t = t[:i] + new_d + '\n' + t[j:]
assert 'v1 \u53ea\u5411\u91cf\u5316' not in t

old_ben = t[t.index('## 6. \u6536\u76ca\u91cd\u7b97'):t.index('## 7. \u95e8\u7981')]
new_ben = '''## 6. \u6536\u76ca\u91cd\u7b97\uff08\u5f00\u53d1\u524d\u5fc5\u987b\u5148\u770b\u8fd9\u4e00\u8282\uff09

**\u8ba1\u8d26\u53e3\u5f84\u5fc5\u987b\u662f\u300c\u51c0\u91cf\u300d\uff0c\u4e0d\u662f\u300c\u65b0\u589e\u91cf\u300d**\uff1a\u8fb9\u754c\u90a3\u51e0\u6b21 `RadiusPut2` \u539f\u6765\u4e5f\u8981\u4ed8\uff0c\u53ea\u6709\u88ab\u5411\u91cf\u5316\u6389\u7684\u90a3\u90e8\u5206\u624d\u662f\u51c0\u7701\u3002

- \u65e7\uff1a`22 cycle \u00d7 nhx`\uff08\u547d\u4e2d\u94fe\u5b9e\u6d4b\u5355\u4ef7\uff0c`qvs` / `c6x` \u4e24\u4efd\u62a5\u544a\u4e00\u81f4\uff09
- \u65b0\uff1a`22 \u00d7 (h + p)` + \u56fa\u5b9a\u5f00\u9500 `\u2248 80 cycle`
  \uff08`Adds` 10 + 2 `Cast` 20 + `Duplicate` 10 + 2 `PipeBarrier<PIPE_V>` 10 + \u542f\u52a8\u6b8b\u4f59 30\uff09
- `h = (4 - (cntq & 3)) & 3 \u2208 [0,3]`\u3001`p = (nhx - h) mod 4 \u2208 [0,3]`\uff0c\u5747\u503c\u5404 1.5 \u21d2 `h + p \u2248 3`
- **\u51c0\u7701 = 22\u00b7(nhx \u2212 3) \u2212 80**\uff0c\u76c8\u4e8f\u5206\u754c `nhx \u2248 6.6`

| \u683c | \u6bcf\uff08\u67e5\u8be2,\u5757\uff09\u547d\u4e2d `nhx` | \u51c0\u7701/\uff08\u67e5\u8be2,\u5757\uff09 | \u5757/\u67e5\u8be2 | \u6bcf\u67e5\u8be2\u51c0\u7701 | `q` | \u65b0 `T` | \u03b4 \u5747\u5206 |
|---|---|---|---|---|---|---|---|
| **c3** | ~30 | **+514** | 2.14 | **+1100** | 3636 \u2192 2536 | 6.633+44.0=**50.6** | **+1.16** |
| c1/c7 | ~20 | +294 | 1 | +294 | 1081 \u2192 787 | \u2014 | +0.2~0.3 |
| c6 | ~12 | +118 | \u22481.0 | +118 | 525 \u2192 407 | 6.633+ \u2026 | +0.15 |
| c2/c8 | ~14 | +162 | 1 | +162 | \u2014 | \u2014 | \u2014\uff08\u88ab `a.seg` \u95e8\u6392\u9664\uff09 |
| c4/c5 | \u4e0d\u8d70\u672c\u6bb5 | 0 | \u2014 | 0 | \u2014 | \u2014 | 0 |

**\u21d2 \u9884\u671f\u5747\u5206 `+1.2 ~ +1.7`\uff0c\u5176\u4e2d c3 \u5360 70%+ \u3002**

**\u26a0\ufe0f \u4e3a\u4ec0\u4e48\u4e0d\u80fd\u628a\u56fa\u5b9a\u5f00\u9500\u518d\u538b\uff1a** `Duplicate`\u2192`Cast` \u4e24\u6b65\u662f\u56e0\u4e3a `u0` \u8981\u5199\u5e38\u91cf `qi`\uff1b
\u60f3\u7701\u6389\u5b83\u5c31\u5f97\u5728\u5757\u5faa\u73af\u5916\u9884\u94fa `u0`\uff0c\u4f46\u90a3\u4f1a\u8986\u6389\u5e03\u5e95\u7684 `-1`\uff08\u89c1 \u00a74 \u6539\u52a8D \u7b2c 1 \u6761\uff09\u3002
**\u4e0d\u8bb8\u4e3a\u6b64\u81ea\u521b\u7b2c\u4e09\u5f20\u8868\u3002**

**\u26a0\ufe0f \u5f3a\u5236\u8981\u6c42\uff1a`rowOK` \u91cc\u518d\u52a0\u4e00\u6761\u8fd0\u884c\u671f\u6761\u4ef6 `nhx >= 8`**\uff08\u4e0d\u662f\u7f16\u8bd1\u671f\u95e8\uff09\u3002
\u547d\u4e2d\u592a\u5c11\u65f6\u8d70\u65b0\u8def\u662f\u4e8f\u7684\uff0c\u800c\u5b83\u5728 `selv` \u91cc\u5df2\u7ecf\u7b97\u5f97\u51fa\u6765 \u21d2 **\u4e0d\u589e\u4efb\u4f55\u5f00\u9500**\u3002

'''
t = t.replace(old_ben, new_ben)

# §5 预登记判据按新算账改写
old5 = t[t.index('| \u683c | \u9884\u671f | \u53cd\u8bc1\u6761\u4ef6 |'):t.index('**\u5355\u4e00\u673a\u5236**')]
new5 = '''| \u683c | \u9884\u671f | \u53cd\u8bc1\u6761\u4ef6 |
|---|---|---|
| **c3** | `69.754 \u2192 46~54 \u00b5s`\uff08`\u221223%~\u221234%`\uff09 | `c3 > 60 \u00b5s` \u21d2 \u673a\u5236\u672a\u5151\u73b0 |
| c1 | `8.850 \u2192 8.4~8.8` | `\u4e0d\u52a8\u6216\u53d8\u6162` \u21d2 \u672a\u5151\u73b0 |
| c7 | `8.983 \u2192 8.5~8.9` | \u540c\u4e0a |
| c6 | `385.774 \u2192 370~386` | `> 386` \u21d2 \u672a\u5151\u73b0 |
| c4/c5 | **\u4e0d\u52a8**\uff08cells \u81c2\uff0c\u4e0d\u8d70\u8fd9\u6bb5\uff09 | \u4efb\u4e00\u53d8\u52a8 >2% \u21d2 \u8def\u7531\u5224\u9519\uff0c\u6574\u5305\u4f5c\u5e9f |
| c2/c8 | **\u4e0d\u52a8**\uff08`a.seg` \u88ab\u95e8\u6392\u9664\uff09 | \u4efb\u4e00\u53d8\u52a8 >2% \u21d2 \u95e8\u5224\u9519 |

'''
t = t.replace(old5, new5)

io.open(spec, 'w', encoding='utf-8', newline='\n').write(t)
print('OK bytes=%d CR=%d' % (len(t.encode('utf-8')), t.count('\r')))
for k in ('\u6539\u52a8 B', '\u6539\u52a8 C', '\u6539\u52a8 D', '\u6539\u52a8 E', '\u6539\u52a8 F', '## 5.', '## 6.', '## 7.'):
    print(' ', k, '->', t.count(k))

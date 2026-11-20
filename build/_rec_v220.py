# -*- coding: utf-8 -*-
"""记录第 45 炮 v220-fulllocal 三要素：包 NOTES §5 + FIRE_1118.md §4。"""
import io
import re

SID = "6afd7e2585ad43bbe0fd00f1"
PKG = "v220-fulllocal"
C1 = "Pass 44.724"
C2P = "0.39375"
C2T = "17.153"

# ---------- 1. 包 NOTES ----------
notes_path = "ops/radius/%s/NOTES.md" % PKG
with io.open(notes_path, "r", encoding="utf-8", newline="") as f:
    notes = f.read()
assert "6afd7e2585ad43bbe0fd00f1" not in notes, "sid already recorded"

block = """
## 5. \u5b9e\u6d4b\uff08\u7b2c 45 \u70ae\uff0c2026-11-18 18:31\uff09

* `sid = 6afd7e2585ad43bbe0fd00f1`
* \u7528\u4f8b 1\uff1a**`Pass` 44.724 \u00b5s**
* \u7528\u4f8b 2\uff1a**`WA` `0.39375000000000004`**\uff08`17.153 \u00b5s`\uff09
* \u5224\u636e\uff1a\u4ec5 **`precision == 1.0` / \u975e `1.0`**\u3002\u5b9e\u6d4b **\u975e `1.0`**\u3002

### 5.1 \u8bfb\u6570\u610f\u5473\u7740\u4ec0\u4e48

\u672c\u5305 = \u300c\u6ee1\u8986\u76d6\uff08\u626b\u63cf\u6c60\u6052 `[0, n)`\uff0c\u4e0e\u5df2 Pass \u7684 `v169-fullscan` \u540c\u6c60\uff09+ \u4ece `0` \u8d77 + `row1` \u5c40\u90e8\u53f7\uff08\u539f\u70b9 `xloc = ptr_x[b]`\uff09\u300d\u3002
\u5bf9\u7167 `v169`\uff08\u540c\u6c60\u3001\u540c\u8d77\u70b9\u3001`row1` \u5168\u5c40\u53f7\uff09\u7684 `0.50625`\uff1a**\u6362\u6210\u5c40\u90e8\u53f7\u53cd\u800c\u4f4e `0.1125`**\u3002

* \u8fd9\u662f `row1` \u5c40\u90e8\u53f7\u7684**\u7b2c 3 \u53d1**\uff1a\u524d\u4e24\u53d1 `v219-wraplocal`\uff08`0.325`\uff09\u3001`v250-tinycore`\uff08`0.525`\uff09\u5728\u300c\u4ece `px[b]` \u8d77\u300d\u8fd9\u4e00\u683c\u4e0a\u540c\u6837\u66f4\u4f4e\u3002
  \u4e09\u53d1\u65b9\u5411\u4e00\u81f4\uff0c\u4f46\u5e45\u5ea6\u5747 `<= 0.2`\uff08\u540c\u5b57\u8282\u566a\u58f0\u57ab\uff09\uff0c\u6240\u4ee5\u53ea\u80fd\u8bf4**\u65b9\u5411\u4e0d\u652f\u6301 `row1` \u5c40\u90e8\u53f7**\uff0c\u4e0d\u80fd\u8bf4\u5df2\u88ab\u5e72\u51c0\u5426\u6389\u3002
* \u4e00\u81f4\u7684\u62a5\u544a\u53e3\u5f84\uff1a\u300c`row1` \u5c40\u90e8\u53f7\u5728 `v219/v250/v220` \u4e09\u53d1\u4e0a\u5747\u4f4e\u4e8e\u5bf9\u5e94\u5168\u5c40\u53f7\u53d1\uff0c\u5e45\u5ea6\u5728\u566a\u58f0\u57ab\u5185\u300d\u3002

### 5.2 \u5b83\u5e26\u6765\u7684\u65b0\u4fe1\u606f

1. **`row1` \u8fd9\u4e00\u7ef4\u7684\u4e09\u4e2a\u53d6\u503c\u90fd\u5df2\u7ecf\u5728\u5b8c\u6574\u8986\u76d6\u4e0b\u8bfb\u8fc7**\uff1a\u5168\u5c40\u53f7\uff08`v169` `0.50625` / `v218` `0.7125`\uff09\u3001\u5c40\u90e8\u53f7\uff08`v219` `0.325` / `v250` `0.525` / `v220` `0.39375`\uff09\u3002
   \u5168\u5c40\u53f7\u5728**\u4e24\u4e2a\u4e0d\u540c\u8d77\u70b9**\u4e0a\u90fd\u9ad8\u4e8e\u5c40\u90e8\u53f7 \u21d2 \u5c40\u90e8\u53f7\u4e0d\u662f\u90a3\u4e2a\u7f3a\u53e3\u3002
2. \u7528\u4f8b 1 \u53c8\u4e00\u6b21 `Pass`\uff08\u7b2c 37 \u6b21\uff09\u2014\u2014 `bx\u2081 = 1 \u21d2 xloc = 0 \u21d2 \u4e0e `v169` \u9010\u5b57\u8282\u76f8\u540c`\uff0c\u6784\u9020\u6027\u5b89\u5168\u5f97\u5230\u9a8c\u8bc1\u3002
3. \u65f6\u95f4\u4fa7\uff1a\u7528\u4f8b 2 \u53ea\u82b1 `17.153 \u00b5s`\u3001\u65e0 TLE \u21d2 \u300c\u6ee1\u91cf\u626b\u63cf\u5728\u591a\u6279\u4e0b\u4e0d\u4f1a\u649e\u8d85\u65f6\u300d\u8fd9\u4e00\u6761\u53c8\u5f97\u4e00\u6b21\u652f\u6301\u3002
"""

with io.open(notes_path, "a", encoding="utf-8", newline="\n") as f:
    f.write(block)
print("NOTES appended ->", notes_path)

# ---------- 2. FIRE_1118.md ----------
fire_path = "build/overnight/FIRE_1118.md"
with io.open(fire_path, "r", encoding="utf-8", newline="") as f:
    fire = f.read()
nums = [int(x) for x in re.findall(r"^### 4\.(\d+) ", fire, flags=re.M)]
nxt = max(nums) + 1

sec = """
### 4.%d \u7b2c 45 \u70ae `v220-fulllocal`\uff082026-11-18 18:31\uff0csid `6afd7e2585ad43bbe0fd00f1`\uff09\u2014\u2014 `row1` \u5c40\u90e8\u53f7\u7b2c 3 \u53d1

**\u9884\u767b\u8bb0\u5224\u636e**\uff1a`1.0` \u21d2 `row1` \u662f\u5c40\u90e8\u53f7\u3001\u7528\u4f8b 3\u20138 \u7acb\u5373\u6253\u5f00\uff1b\u975e `1.0` \u21d2 `row1` \u5c40\u90e8\u53f7\u4e0e\u300c\u4ece 0 \u8d77\u300d\u4e0d\u80fd\u5171\u5b58\u3002

| \u9879 | \u503c |
|---|---|
| \u7528\u4f8b 1 | **`Pass` 44.724 \u00b5s** |
| \u7528\u4f8b 2 | **`WA` `0.39375000000000004`**\uff08`17.153 \u00b5s`\uff09 |
| \u8bed\u4e49\u683c | `full-attrlocal-local-scan`\uff08S6 \u9010\u5143\u7d20\u5168\u7b49\uff09 |
| \u53d8\u91cf | \u76f8\u5bf9 `v169-fullscan` \u53ea\u52a8 `row1`\uff08\u53d6\u6d88\u5c40\u90e8\u5316\u7684\u81ea\u5254\u9664\u4e5f\u8ddf\u7740\u52a8\uff0c`ign` \u5728\u7528\u4f8b 2 \u4e0a\u4e0d\u53ef\u89c1\uff09 |

**\u7ed3\u679c**\uff1a\u975e `1.0`\u3002\u4e0e `v169` \u7684 `0.50625` \u76f8\u6bd4 **`-0.1125`**\uff0c\u5728\u540c\u5b57\u8282\u566a\u58f0\u57ab\uff08\u00b1`0.2`\uff09\u5185\u3002
`row1` \u5c40\u90e8\u53f7\u7d2f\u8ba1\u4e09\u53d1\uff08`v219` `0.325`\u3001`v250` `0.525`\u3001`v220` `0.39375`\uff09**\u5747\u4f4e\u4e8e\u540c\u683c\u5168\u5c40\u53f7\u53d1**\u3002
\u2192 \u53e3\u5f84\uff1a**\u65b9\u5411\u4e0d\u652f\u6301\u5c40\u90e8\u53f7\uff0c\u4e0d\u8bf4\u201c\u5df2\u5e72\u51c0\u5426\u6389\u201d**\uff08\u5e45\u5ea6\u5747 \u2264 \u566a\u58f0\u57ab\uff09\u3002

**\u65b0\u4fe1\u606f**\uff1a\u7528\u4f8b 2 \u53ea\u82b1 `17.153 \u00b5s`\u3001\u65e0 TLE \u21d2 \u6ee1\u91cf\u626b\u63cf\u5728\u591a\u6279\u4e0b\u4e0d\u649e\u8d85\u65f6\uff1b\u201c\u5168\u5c40\u53f7\u5728\u4e24\u4e2a\u4e0d\u540c\u8d77\u70b9\u4e0a\u90fd\u66f4\u9ad8\u201d\u8fd9\u4e00\u5bf9\u79f0\u6027\u9996\u6b21\u6210\u7acb\u3002
""" % nxt

if not fire.endswith("\n"):
    fire += "\n"
with io.open(fire_path, "w", encoding="utf-8", newline="\n") as f:
    f.write(fire + sec)
print("FIRE appended as 4.%d" % nxt)

# ---------- 3. 体检 ----------
for p in (notes_path, fire_path):
    with io.open(p, "rb") as f:
        raw = f.read()
    txt = raw.decode("utf-8")
    bad = [c for c in txt if ord(c) < 0x20 and c not in "\n\t"]
    print("%s: bytes=%d lines=%d CRLF=%d ctrl=%d" % (p, len(raw), txt.count("\n"), raw.count(b"\r\n"), len(bad)))

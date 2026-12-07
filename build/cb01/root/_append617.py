# -*- coding: utf-8 -*-
"""Append FACTS.md §61.7 — the DMA term I missed in §61.2, and the strided-de-interleave observation."""
import hashlib
import io
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(ROOT, '..', '..', '..'))
p = os.path.join(REPO, 'FACTS.md')

txt = io.open(p, encoding='utf-8', newline='').read()
n0 = len(open(p, 'rb').read())

TAIL = '''

### \u00a761.7 \u2605\u2605\u2605 \u8865\u8bfb L1460\u2013L1485\uff1a`RadiusCellLoad` \u771f\u6b63\u505a\u4e86\u4e09\u4ef6\u4e8b\uff0c\u800c\u7b2c\u4e00\u4ef6\u6211 \u00a761.2 \u6f0f\u4e86

\u9010\u5b57\uff08`v940-c2vec/op_kernel/radius.cpp`\uff09\uff1a

```cpp
L1461  int bulk = len & ~(FP16 ? 15 : 7);          // \u6309 32 B \u5355\u5143\u5bf9\u9f50
L1462  if (bulk) {
L1463\u2013L1469  if (FP16) { DataCopy(u.halves, gm[start*DD], bulk*DD);
                        SetFlag<HardEvent::MTE2_V>(0); WaitFlag<HardEvent::MTE2_V>(0);
                        Cast(u.raw, u.halves, RoundMode::CAST_NONE, bulk*DD); PipeBarrier<PIPE_V>(); }
L1470\u2013L1475  else      { DataCopy(u.raw, gm[start*DD], bulk*DD);
                        SetFlag<HardEvent::MTE2_V>(0); WaitFlag<HardEvent::MTE2_V>(0); }
L1476         for (int d=0; d<DD; ++d) { Gather(u.plane(d), u.raw, u.stride, 4u*d, (uint32_t)bulk); }
L1477         PipeBarrier<PIPE_ALL>();
L1479\u2013L1483  for (int j=bulk; j<len; ++j) { RadiusLoadPoint(...); u.plane(d).SetValue(j, p[d]); }   // \u6807\u91cf\u5c3e
```

**\u4e09\u4e2a\u5f53\u573a\u786e\u5b9a\u7684\u4e8b\u5b9e\uff1a**

1. **`Gather` \u7684\u5143\u7d20\u6570\u662f `bulk`\uff0c\u4e0d\u662f `al`\uff0c\u4e5f\u4e0d\u662f `len`\u3002** `len = 2 048` \u4e14 FP32 \u65f6 `bulk = 2 048 & ~7 = 2 048 = len`\uff0c\u6807\u91cf\u5c3e = 0
   \u21d2 **D=2 \u65f6 `2 \u00d7 Gather(2 048) \u00d7 1.19 = 4 874 cycle`\u3002\u00a761.2/\u00a761.3 \u7684\u7b97\u672f\u6210\u7acb\u3002**\uff08\u82e5 `len` \u4e0d\u662f 8 \u7684\u500d\u6570\uff0c\u5c3e\u90e8\u8d70\u6807\u91cf\uff0c\u90a3\u90e8\u5206\u662f `\u6bcf\u70b9 \u00b7DD\u00d773 + \u00b7DD\u00d77.4`\u3002\uff09
2. **\u6bcf\u6b21\u8c03\u7528\u8fd8\u6709\u4e00\u6b21 `DataCopy` \u7684 DMA\uff0c\u800c\u4e14\u662f `SetFlag/WaitFlag<MTE2_V>` \u5199\u6b7b\u7b49\u5f85\u3002**
   \u6bcf\u6b21 `bulk*DD = 2 048\u00d72` 个 fp32 = **16 KB**\u3002\u5168\u683c `1 840` \u6b21\u8c03\u7528 \u21d2 **\u91cd\u8bfb 29.4 MB**\uff0c
   \u800c\u53bb\u91cd\u540e\u7684\u771f\u5b9e\u6570\u636e\u91cf\u53ea\u6709 `n\u00b7D\u00b74 + m\u00b7D\u00b74 \u2248 366 KB`\u3002**80\u00d7 \u91cd\u8bfb\u5728\u5e26\u5bbd\u4e0a\u540c\u6837\u5b58\u5728\u3002**
   \u26a0\ufe0f \u4f46 366 KB \u80fd\u5b8c\u5168\u843d\u5728 L2 \u91cc \u21d2 **\u5b9e\u9645\u5e26\u5bbd\u5f88\u9ad8\uff0c\u8fd9\u90e8\u5206\u7684 cycle \u8d39\u672a\u6d4b**\u3002\u6240\u80fd\u8bf4\u7684\u53ea\u6709\uff1a
   **`WaitFlag` \u662f\u963b\u585e\u70b9\uff0c\u4e14\u6bcf\u6b21\u90fd\u8981\u7b49\u5b8c\u4e00\u6574\u5757 16 KB \u624d\u80fd\u7ee7\u7eed**\u3002\u8fd9\u4e0e `\u00a712`\u300cv836 \u7684 drain \u53ea\u82b1 8 cycle\u300d\u4e0d\u77db\u76fe\uff08\u4e0d\u540c\u6784\u4ef6\uff09\uff0c
   \u4f46**\u8fd9\u4e2a\u963b\u585e\u7b49\u5f85\u4ece\u672a\u88ab\u5355\u72ec\u5b9a\u4ef7**\u3002\u5b83\u662f `\u00a761.1` \u6b8b\u5dee 262.7 \u7684\u5019\u9009\u8005\u4e4b\u4e00\u3002
3. **\u2605 \u4e00\u4e2a\u65b0\u7684\u3001\u53ef\u80fd\u5f88\u5927\u7684\u6760\u6746\uff1a`Gather` \u5728\u8fd9\u91cc\u505a\u7684\u662f\u300c\u5b9a\u6b65\u957f\u89e3\u4ea4\u9519\u300d\u3002**
   `u.stride` \u7684\u5b9a\u4e49\u5728 L1740\u2013L1744\uff1a`for j<slab step 2: stridePairs.SetValue(j/2, (hi<<32)|lo)`\uff0c
   `lo = j*DD*4`\u3001`hi = (j+1)*DD*4` \u21d2 **`u.stride[j] = j \u00d7 DD \u00d7 4`\uff0c\u5373\u4e00\u4e2a\u5b8c\u5168\u89c4\u5219\u7684\u7b49\u5dee\u8868\u3002**
   \u21d2 \u8fd9\u4e0d\u662f\u4efb\u610f gather\uff0c\u662f**\u6bcf `DD\u00d74` \u5b57\u8282\u53d6 4 \u5b57\u8282\u7684\u6b63\u89c4\u62bd\u53d6**\u3002\u8fd9\u79cd\u4e8b\u672c\u8be5\u7531\u5e26 stride \u7684 DMA\uff08`DataCopyExtParams` \u7684 `srcStride`/`dstStride`\uff09
   \u6216\u4e00\u4e2a\u6392\u5e03\u53d8\u6362\u5b8c\u6210\uff0c\u800c\u4e0d\u662f\u4ed8 `1.19 cycle/\u5143\u7d20`\u3002**\u82e5\u80fd\u6362\u6210 DMA\uff0c\u76f4\u63a5\u62ff\u8d70\u5168\u683c 21.3% \u7684\u5927\u90e8\u5206\u3002**
   \u26a0\ufe0f \u4f46\u53cd\u9762\u4e5f\u6709\u524d\u8f66\u4e4b\u9274\uff1a\u672c\u4ed3\u8bb0\u5f55\u8fc7\u300c`DataCopyPad` \u957f\u5ea6\u591f\u4f46**\u57fa\u5740**\u975e 32 B \u5bf9\u9f50\u300d\u4e0e\u300c\u8de8\u6b65 DMA \u9700\u8981 \u226532 B \u5757\u300d\u4e24\u6761\u539f\u5219\u6027\u9650\u5236
   \uff08`u.stride` \u8868\u5b58\u5728\u7684\u7406\u7531\u5c31\u662f `Transpose` \u8981\u6c42\u6bcf\u884c \u226532 B\uff0c\u800c D=2 \u4e24\u5217\u00d74 B = 8 B \u4e0d\u5408\u6cd5\uff09\u21d2 **\u8fd9\u4e2a\u6760\u6746\u5927\u6982\u7387\u88ab\u786c\u4ef6\u7c92\u5ea6\u5361\u6b7b\u3002**
   \u21d2 \u672c\u6761\u7684\u4ef7\u503c\u4e0d\u5728\u300c\u80fd\u4e0d\u80fd\u6362\u300d\uff0c\u5728\u4e8e**\u628a\u5b83\u53d8\u6210\u4e00\u4e2a\u53ef\u4ee5\u4e00\u53e5\u8bdd\u5426\u6389\u7684\u95ee\u9898**\uff0c\u800c\u4e0d\u662f\u7559\u7740\u5f53\u60ac\u5ff5\u3002

**\u21d2 \u5bf9 \u00a761.1 \u7684\u4fee\u6b63**\uff1a\u5757\u2461 \u7684 `176.6` \u91cc\u4e0d\u542b `WaitFlag` \u7684\u66b4\u9732\u5ef6\u8fdf\uff0c\u5757\u2464 \u7684 `356.8` \u4e5f\u4e0d\u542b\u3002
\u4e24\u8005\u5171 `1 840` \u6b21\u963b\u585e DMA \u7b49\u5f85\u5168\u90e8\u843d\u5728\u90a3 `262.7` \u6b8b\u5dee\u91cc\u3002**\u82e5\u6bcf\u6b21\u66b4\u9732 57 cycle \u5c31\u80fd\u89e3\u91ca\u5b83\u5168\u90e8** \u2014\u2014 \u8fd9\u662f\u4e00\u4e2a\u5f88\u5177\u4f53\u7684\u3001\u53ef\u53cd\u8bc1\u7684\u5047\u8bbe\u3002
'''

assert '\u00a761.7 ' not in txt, 'already appended'
txt = txt.rstrip('\n') + TAIL

io.open(p, 'w', encoding='utf-8', newline='\n').write(txt)
raw = open(p, 'rb').read()
t2 = raw.decode('utf-8')
ctrl = [c for c in t2 if ord(c) < 0x20 and c not in '\n\t']
print('FACTS.md %d -> %d B (net %+d)  lines %d  CRLF=%d ctrl=%d'
      % (n0, len(raw), len(raw) - n0, raw.count(b'\n'), raw.count(b'\r\n'), len(ctrl)))
print('md5=%s' % hashlib.md5(raw).hexdigest().upper())

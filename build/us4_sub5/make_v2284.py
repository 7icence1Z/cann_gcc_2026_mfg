# -*- coding: utf-8 -*-
"""[v2284-c5-s2s4trim] 在 v2282 上做两处**只删串行标量/DMA 次数**的改动：
  ① `cidCache = false`：省掉 S2 每点 1 次 `cidP.SetValue`（c5 每核 1536+128 = 1664 次 UB 标量写），
     代价是 S4 每个 pblk 重算一次格号（`RadiusCsrCidInt`，向量，已存在的 fail-open 参考路径）。
  ② S3 的两条 40 次 `DataCopyPad` 循环各压成 1 次 2D `DataCopyPad`（80 → 2 issue）。
"""
import io
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2282-c5-andmask')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2284-c5-s2s4trim')

if not os.path.isdir(DST):
    shutil.copytree(SRC, DST)
    print('copied -> v2284-c5-s2s4trim')

p = os.path.join(DST, 'op_kernel', 'radius.cpp')
t = io.open(p, encoding='utf-8', newline='').read()


def sub(old, new, tag):
    global t
    c = t.count(old)
    assert c == 1, ('anchor %s count=%d' % (tag, c))
    t = t.replace(old, new)
    print('  ok  %s' % tag)


# ---------- ① cidCache 关掉 ----------
sub("    const bool cidCache = (npt + nq <= (int64_t)((int32_t)RadiusCsrUB<DD>::pcap - cidBase));",
    """    // [v2284 · 唯一变量 A] 关掉格号 cache：`cidP` 的每点 `SetValue`（c5 每核 1664 次 UB 标量写 ≈ 12 300 cycle
    //   ≈ 6.8 µs）比 S4 每 pblk 重算一次格号（`RadiusCsrCidInt`，向量，4 个 pblk ≈ 3 200 cycle）贵一倍。
    //   重算支路就是本函数里的 fail-open 参考实现（L4880 区域 `if (!cidCache)`），语义逐字相同。
    const bool cidCache = false;""",
    'A: cidCache=false')

# ---------- ② 两条 40 次 DMA -> 各 1 次 2D ----------
sub("""            for (int32_t r = 0; r < 40; ++r) {
                DataCopyPad(gPH[(uint32_t)(r * C + c0)], u.hblk[(uint32_t)((40 + r) * sLen)],
                            {1u, sB, 0u, 0u, 0u});
            }""",
    """            // [v2284 · 唯一变量 B] 40 次 issue 压成 1 次 2D：UB 侧行连续（步长 sLen*4 = sB）⇒ srcStride = 0，
            //   GM 侧行间隔 `gapB` 字节。这不是新形态 —— 本函数上面 20 行（L4591/L4613）的**读**用的就是同一套 5 字段。
            DataCopyPad(gPH[(uint32_t)c0], u.hblk[(uint32_t)(40 * sLen)],
                        {(uint16_t)40u, sB, 0u, gapB, 0u});""",
    'B1: gPH 40->1')

sub("""            for (int32_t r = 0; r < 40; ++r) {
                DataCopyPad(gQH[(uint32_t)(r * C + c0)], u.hblk[(uint32_t)((40 + r) * sLen)],
                            {1u, sB, 0u, 0u, 0u});
            }""",
    """            DataCopyPad(gQH[(uint32_t)c0], u.hblk[(uint32_t)(40 * sLen)],
                        {(uint16_t)40u, sB, 0u, gapB, 0u});""",
    'B2: gQH 40->1')

assert '\r\n' not in t, 'CRLF leaked'
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
n = len(t.encode('utf-8'))
print('patched v2284: kernel %d B  crlf=%d' % (n, io.open(p, 'rb').read().count(b'\r\n')))

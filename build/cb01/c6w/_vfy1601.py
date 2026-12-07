# -*- coding: utf-8 -*-
"""v1601-prow 校验 + 回填 NOTES（不再打补丁）。"""
import hashlib, io, os
ROOT = r"D:\cann_gcc_2026_mfg"
DST = os.path.join(ROOT, r"ops\radius\v1601-prow\op_kernel\radius.cpp")
SRC = os.path.join(ROOT, r"ops\radius\v940-c2vec\op_kernel\radius.cpp")
NOTES = os.path.join(ROOT, r"ops\radius\v1601-prow\NOTES.md")
md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest().upper()

new = open(DST, 'rb').read()
base = open(SRC, 'rb').read()
assert b'\r' not in new, "CRLF 出现"
assert b'enum { WSLOT = 4096 };' not in new, "旧枚举还在"
assert new.count(b'uint32_t WSLOT = 4096u;') == 1, "新定义次数 != 1"
assert new.count(b'if (nslotMax1601 > 4096)') == 1
assert new.count(b'(int64_t)WSLOT') == 1
assert new.count(b'(uint32_t)WSLOT') == 2
assert new.count(b'enum { WCHUNK = 4096 };') == 1
assert new.count(b'if (ubEnd > (188u * 1024u)) { return false; }') == 1
assert new.count(b'const bool wOK = (wEnd <= (188u * 1024u));') == 1
# 除被替换的那 5 行外，其余行必须逐字节相同
lb = base.split(b'\n'); ln = new.split(b'\n')
assert lb[973:979] == ln[973:979], "插入点之前的 6 行被动了"
tail_b, tail_n = lb[984:], ln[997:]
assert tail_b == tail_n, "被替换块之后存在差异（%d vs %d 行）" % (len(tail_b), len(tail_n))
print("HEAD  identical L1-L979      : %s" % (lb[:979] == ln[:979]))
print("TAIL  identical L985-end     : %s" % (tail_b == tail_n))
print("LINES old=%d new=%d (+%d)" % (len(lb), len(ln), len(ln) - len(lb)))
print("MD5   v940-c2vec = %s" % md5(SRC))
print("MD5   v1601-prow = %s" % md5(DST))
print("SIZE  base=%d v1601=%d (+%d)" % (len(base), len(new), len(new) - len(base)))
t = io.open(NOTES, 'r', encoding='utf-8').read()
if '<!--MD5-->' in t:
    t = t.replace('<!--MD5-->',
        "| `v940-c2vec`（基线，逐字节未改） | `%s` | `op_kernel/radius.cpp` %d 行 / %d B |\n"
        "| **`v1601-prow`（本包）** | **`%s`** | **%d 行 / %d B（+%d B，仅 +13 行）** |"
        % (md5(SRC), len(lb), len(base), md5(DST), len(ln), len(new), len(new) - len(base)))
    io.open(NOTES, 'w', encoding='utf-8', newline='\n').write(t)
    print("NOTES backfilled")
print("RESULT: VERIFY OK")

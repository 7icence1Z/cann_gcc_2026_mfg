# -*- coding: utf-8 -*-
"""v1601-prow：把攒批槽数 WSLOT 从全局常量 4096 改成「本核实际槽数」的运行时量。
唯一变量：op_kernel/radius.cpp 的 L980-984 五行（enum WSLOT + oW0/oW1/wEnd 布局）。
其余 2201 行逐字节不动。写完自检：CRLF=0 / 唯一变量命中 1 次 / 其余七格 wslot 仍 4096。"""
import hashlib, io, os, sys

ROOT = r"D:\cann_gcc_2026_mfg"
DST = os.path.join(ROOT, r"ops\radius\v1601-prow\op_kernel\radius.cpp")
SRC = os.path.join(ROOT, r"ops\radius\v940-c2vec\op_kernel\radius.cpp")
NOTES = os.path.join(ROOT, r"ops\radius\v1601-prow\NOTES.md")

def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest().upper()

raw = open(DST, 'rb').read()
data = raw.replace(b'\r\n', b'\n')
lines = data.split(b'\n')

# ---- 断言：目标块正好是我们读到的那 5 行 ----
a, b = 979, 983                      # 0-based: L980..L984
assert lines[a].startswith(b'    enum { WSLOT = 4096 };'), lines[a][:60]
assert lines[a + 1].startswith(b'    enum { WCHUNK = 4096 };'), lines[a + 1][:60]
assert lines[a + 2].startswith(b'    const uint32_t oW0 = (ubEnd + 63u)'), lines[a + 2][:60]
assert lines[a + 3].startswith(b'    const uint32_t oW1 = oW0 +'), lines[a + 3][:60]
assert lines[a + 4].startswith(b'    const uint32_t wEnd = oW1 +'), lines[a + 4][:60]
assert data.count(b'enum { WSLOT = 4096 }') == 1, "WSLOT 枚举出现次数 != 1"
assert data.count(b'(int64_t)WSLOT') == 1
assert data.count(b'(uint32_t)WSLOT') == 2

# ---- 新块：fail-closed 的运行时放大 ----
NEW = [
 b'    enum { WCHUNK = 4096 };                             // \xe5\x8d\x95\xe6\xac\xa1 DataCopyPad \xe7\x9a\x84\xe6\xa7\xbd\xe6\x95\xb0\xe4\xb8\x8a\xe9\x99\x90',
 b'    // ===== [v1601 \xc2\xb7 \xe5\x94\xaf\xe4\xb8\x80\xe5\x8f\x98\xe9\x87\x8f] \xe6\x94\x92\xe6\x89\xb9\xe6\xa7\xbd\xe6\x95\xb0 4096 -> \xe6\x9c\xac\xe6\xa0\xb8\xe5\xae\x9e\xe9\x99\x85\xe6\xa7\xbd\xe6\x95\xb0\xef\xbc\x88\xe8\xbf\x90\xe8\xa1\x8c\xe6\x97\xb6\xe9\x87\x8f\xef\xbc\x89=====',
 b'    //   \xe7\x97\x85\xe5\x9b\xa0\xef\xbc\x9ac6 (kk=16, QM=512) \xe7\x9a\x84 nslot = nq*kk = 8192 > 4096\xef\xbc\x8cL1111 \xe7\x9a\x84 bs \xe6\x81\x92\xe5\x81\x87',
 b'    //   => \xe6\xaf\x8f\xe6\x9f\xa5\xe8\xaf\xa2 16 \xe6\xa7\xbd x 2 \xe8\xa1\x8c = 32 \xe6\xac\xa1\xe6\xa0\x87\xe9\x87\x8f GM \xe5\xad\x98\xe3\x80\x82\xe6\x94\xbe\xe5\xa4\xa7\xe5\x90\x8e bs \xe4\xb8\xba\xe7\x9c\x9f\xef\xbc\x8c',
 b'    //   \xe5\x86\x99\xe7\xab\xaf\xe8\xb5\xb0 v372/v626 \xe5\xb7\xb2\xe5\x9c\xa8 c1/c3/c7 \xe4\xb8\x8a\xe7\x9c\x9f\xe6\x9c\xba\xe9\xaa\x8c\xe8\xaf\x81\xe8\xbf\x87\xe7\x9a\x84 UB \xe6\x94\x92\xe6\x89\xb9 + 2 \xe6\xac\xa1 DataCopyPad\xe3\x80\x82',
 b'    //   \xe4\xb8\xa4\xe9\x81\x93\xe9\x97\xb8\xe9\x83\xbd\xe6\x98\xaf fail-closed\xef\xbc\x8c\xe6\x95\x85\xe4\xb8\x8d\xe5\x8f\xaf\xe8\x83\xbd\xe6\x8a\x8a\xe5\x8f\xa6\xe4\xb8\x83\xe6\xa0\xbc\xe4\xb8\xad\xe4\xbb\xbb\xe4\xbd\x95\xe4\xb8\x80\xe4\xb8\xaa\xe6\xad\xa3\xe5\x9c\xa8\xe7\x94\xa8\xe7\x9a\x84\xe6\x94\x92\xe6\x89\xb9\xe5\x85\xb3\xe6\x8e\x89\xef\xbc\x9a',
 b'    //   (1) nslotMax <= 4096 => WSLOT \xe4\xbb\x8d 4096 => UB \xe5\xb8\x83\xe5\xb1\x80\xe9\x80\x90\xe5\xad\x97\xe8\x8a\x82\xe4\xb8\x8d\xe5\x8f\x98\xef\xbc\x9b',
 b'    //   (2) \xe6\x94\xbe\xe5\xa4\xa7\xe5\x90\x8e wEnd > 188 KiB => \xe4\xb8\x8d\xe6\x94\xbe\xe5\xa4\xa7\xef\xbc\x88\xe4\xbb\x8d 4096\xef\xbc\x89=> \xe4\xb8\x8e v940 \xe9\x80\x90\xe5\xad\x97\xe8\x8a\x82\xe7\x9b\xb8\xe5\x90\x8c\xe3\x80\x82',
 b'    const int64_t nqMax1601  = ((qs1 - qs0) < QM) ? (qs1 - qs0) : (int64_t)QM;',
 b'    const int64_t nslotMax1601 = nqMax1601 * kk;',
 b'    const uint32_t oW0 = (ubEnd + 63u) & ~63u;',
 b'    uint32_t WSLOT = 4096u;',
 b'    if (nslotMax1601 > 4096) {',
 b'        const uint32_t cand = (uint32_t)((nslotMax1601 + 63) & ~(int64_t)63);',
 b'        if ((uint64_t)oW0 + (uint64_t)cand * 16ull <= 188ull * 1024ull) { WSLOT = cand; }',
 b'    }',
 b'    const uint32_t oW1 = oW0 + (WSLOT * 8u);',
 b'    const uint32_t wEnd = oW1 + (WSLOT * 8u);',
]
out = lines[:a] + NEW + lines[b + 1:]
new = b'\n'.join(out)
assert b'\r' not in new
open(DST, 'wb').write(new)

# ---- 自检 ----
assert new.count(b'WSLOT') == data.count(b'WSLOT'), "WSLOT 引用总数变了（应不变：名字不变，只是量变）"
print("LINES  old=%d  new=%d" % (len(lines), len(out)))
print("MD5    v940 base = %s" % md5(SRC))
print("MD5    v1601     = %s" % md5(DST))
print("CRLF   = %d" % new.count(b'\r\n'))
print("SIZE   base=%d  v1601=%d  (+%d)" % (len(open(SRC,'rb').read()), len(new), len(new)-len(open(SRC,'rb').read())))
# 其余七格的 wslot 仍是 4096 的算术证据
for name, nq, kk in [("c1/c7", 4, 64), ("c2/c8", 1, 64), ("c3", 32, 64), ("c3(k=128)", 32, 128), ("c6", 512, 16)]:
    ns = nq * kk
    print("  %-10s nq=%-4d kk=%-4d nslotMax=%-6d -> %s" % (name, nq, kk, ns, "WSLOT=8192(放大)" if ns > 4096 else "WSLOT=4096(不变)"))

# ---- 回填 NOTES.md 的 md5 表 ----
if os.path.exists(NOTES):
    t = io.open(NOTES, 'r', encoding='utf-8').read()
    if '<!--MD5-->' in t:
        t = t.replace('<!--MD5-->', "| v940-c2vec（基线，逐字节未改） | `%s` | `op_kernel/radius.cpp` 2201 行 / 134 063 B |\n| **v1601-prow（本包）** | **`%s`** | **%d 行 / %d B（+%d B）** |"
                      % (md5(SRC), md5(DST), len(out), len(new), len(new) - len(open(SRC, 'rb').read())))
        io.open(NOTES, 'w', encoding='utf-8', newline='\n').write(t)
        print("NOTES md5 backfilled")
print("RESULT: PATCH OK")

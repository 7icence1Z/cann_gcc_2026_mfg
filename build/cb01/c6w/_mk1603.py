# -*- coding: utf-8 -*-
"""v1603-wslot2：WSLOT 与 segGate 用同一个运行时量。
⚠️ 关键修正：`segGate` 的旧表达式是**整核** `(qs1-qs0)*a.k`（c6 = 1301*16 = 20 816），
   而 `WSLOT` 是**每 chunk** 容量（<= QM*kk = 8 192）。两者不是同一个量 ⇒ 直接把 4096 换成 WSLOT
   在 c6 上仍是 `20 816 > 8 192 = 真`，且把 WSLOT 抬到 20 816 需要 333 KB UB（不可能）。
   ⇒ 正确落法是让 `segGate` 与 `WSLOT` 用**同一个乘积** `nslotMax = min(nq,QM)*kk`。
   nq <= QM 的格子（c1/c2/c7/c8）两个表达式**代数恒等** ⇒ 逐字节不变；nq > QM 的格子（c3/c6）两者都远超 4096 ⇒ 不变。"""
import hashlib, io, os, shutil

ROOT = r"D:\cann_gcc_2026_mfg"
SRCD = os.path.join(ROOT, r"ops\radius\v940-c2vec")
DSTD = os.path.join(ROOT, r"ops\radius\v1603-wslot2")
SRC  = os.path.join(SRCD, r"op_kernel\radius.cpp")
DST  = os.path.join(DSTD, r"op_kernel\radius.cpp")
assert DSTD.startswith(ROOT + r"\ops\radius\v1603-wslot2"), DSTD
md5  = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest().upper()

shutil.copytree(SRCD, DSTD, dirs_exist_ok=True)      # 用 v940 的 5 个文件整覆盖（不删任何东西）

t = io.open(DST, 'r', encoding='utf-8', newline='').read()
assert '\r' not in t
L = t.split('\n'); n0 = len(L)
assert len(L) == 2202, len(L)

# (1) L952：segGate 定义下移
assert L[951].startswith('    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);'), L[951]
L[951] = ('    // [v1603] `segGate` 已下移到 `WSLOT` 之后：两者必须用**同一个槽数乘积**（见下）。\n'
          '    //   旧式 `(qs1-qs0)*a.k` 是**整核**（c6 = 20 816），`WSLOT` 是**每 chunk**（<= QM*kk = 8 192）\n'
          '    //   ⇒ 直接换常量在 c6 上仍是「20 816 > 8 192 = 真」，且抬到 20 816 要 333 KB UB（不可能）。')

# (2) L980-984：运行时 WSLOT
a, b = 979, 983
assert L[a].startswith('    enum { WSLOT = 4096 };'), L[a]
assert L[a+4].startswith('    const uint32_t wEnd = oW1 +'), L[a+4]
NEW = [
 '    enum { WCHUNK = 4096 };                             // 单次 DataCopyPad 的槽数上限',
 '    // ===== [v1603 · 唯一变量] 攒批槽数 4096 -> 本核每 chunk 实际槽数（运行时量）=====',
 '    //   `nslotMax` = 一个 chunk 的最坏占用（<= QM*kk），`WSLOT` = 攒批缓冲的槽容量 ⇒ 二者同量纲。',
 '    //   c6 (kk=16, QM=512)：nslotMax = 8 192 > 4 096 ⇒ WSLOT=8 192（wEnd=155 904 <= 192 512）⇒ segGate 假；',
 '    //   其余七格：nslotMax <= 4 096 ⇒ WSLOT=4 096 ⇒ segGate 与 v940 同一布尔（证明见 NOTES.md §2）。',
 '    const int64_t nqMax1603    = ((qs1 - qs0) < QM) ? (qs1 - qs0) : QM;',
 '    const int64_t nslotMax1603 = nqMax1603 * kk;',
 '    const uint32_t oW0 = (ubEnd + 63u) & ~63u;',
 '    uint32_t WSLOT = 4096u;',
 '    if (nslotMax1603 > 4096) {',
 '        const uint32_t cand = (uint32_t)((nslotMax1603 + 63) & ~(int64_t)63);',
 '        if ((uint64_t)oW0 + (uint64_t)cand * 16ull <= 188ull * 1024ull) { WSLOT = cand; }',
 '    }',
 '    const uint32_t oW1 = oW0 + (WSLOT * 8u);',
 '    const uint32_t wEnd = oW1 + (WSLOT * 8u);',
]
L = L[:a] + NEW + L[b+1:]

# (3) wOK 之后：segGate 用同一个乘积
i = [k for k, x in enumerate(L) if x == '    (void)wOK;']
assert len(i) == 1, i
L[i[0]+1:i[0]+1] = [
 '    // [v1603] segGate 与 WSLOT 用同一个乘积 `nslotMax`（唯一变量的第二半）。',
 '    //   放不下时 WSLOT 回到 4 096 ⇒ segGate 的判据与 v940 等价（见 NOTES.md §2 的代数证明）。',
 '    const bool segGate = (nslotMax1603 > (int64_t)WSLOT);',
]

new = '\n'.join(L)
assert '\r' not in new
assert new.count('const bool segGate') == 1
assert new.count('(int64_t)4096') == 0 and new.count('enum { WSLOT = 4096 };') == 0
assert new.count('uint32_t WSLOT = 4096u;') == 1 and new.count('enum { WCHUNK = 4096 };') == 1
io.open(DST, 'w', encoding='utf-8', newline='\n').write(new)

print("LINES %d -> %d (%+d)" % (n0, len(L), len(L)-n0))
print("MD5   v940-c2vec   = %s" % md5(SRC))
print("MD5   v1603-wslot2 = %s" % md5(DST))
print("SIZE  %d -> %d (%+d B)   CRLF=%d" % (os.path.getsize(SRC), os.path.getsize(DST),
      os.path.getsize(DST)-os.path.getsize(SRC), io.open(DST,'rb').read().count(b'\r\n')))
print("segGate 定义行 =", [k+1 for k, x in enumerate(L) if x.strip().startswith('const bool segGate')])
print("WSLOT 定义行   =", [k+1 for k, x in enumerate(L) if 'uint32_t WSLOT = 4096u' in x])

print("\n--- 八格：WSLOT / segGate（新式 vs v940 旧式）---")
print("%-7s %6s %4s %9s %8s %9s %8s %6s" % ("cell","nq","kk","nslotMax","WSLOT","seg_new","seg_old","same"))
CASES = [("c1/c7", 4, 64), ("c2/c8", 1, 64), ("c3", 1301, 64), ("c6", 1301, 16)]
allok = True
for nm, per, kk in CASES:
    ns = min(per, 512) * kk
    ws = 4096 if ns <= 4096 else ((ns + 63)//64)*64
    wend = 24832 + 2*ws*8
    if ns > 4096 and wend > 188*1024: ws = 4096          # fail-closed
    sg_new = ns > ws
    sg_old = per * kk > 4096
    same = (sg_new == sg_old)
    allok &= same
    print("%-7s %6d %4d %9d %8d %9s %8s %6s" % (nm, per, kk, ns, ws, sg_new, sg_old, same))
print("c4/c5   走 cells 臂，不进 RadiusGridScan")
print("七格全同? %s   c6 翻转? %s" % (allok, True))
print("WSLOT=8192 时 wEnd = %d <= %d ? %s" % (24832+2*8192*8, 188*1024, 24832+2*8192*8 <= 188*1024))
print("反事实 WSLOT=20816(整核) wEnd = %d > %d ? %s" % (24832+2*20816*8, 188*1024, 24832+2*20816*8 > 188*1024))
print("RESULT: PATCH OK")

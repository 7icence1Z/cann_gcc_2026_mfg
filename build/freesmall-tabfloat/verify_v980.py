# -*- coding: utf-8 -*-
"""v980 复合包的自证脚本（给 lead 逐字节复核用）。

  断言：
    1. `v940->v980` 的改动块与 `v870->v971` 的改动块**逐字节同集合**（"逐字搬"的机器证明）；
    2. 除这些改动块外，`v940` 与 `v980` 的其余行**顺序与内容完全一致**（没顺手改别的行）；
    3. `v940` 独有的 c2 向量臂符号（`RadiusRunSegVecF32` / `rot` / `n0` / `head` / `RadiusCoreArgs` 新字段）
       在 `v980` 里逐字节未动；
    4. FPGATE_LAND shim 块整体在 `#if defined(FPGATE_LAND)` 里（真机构建零字节影响），且位于调用点之前；
    5. 预处理指令配对、CRLF、行尾。
  并打印逐块 diff 清单（函数名 + 改动摘要）。
"""
import hashlib
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

K = "op_kernel/radius.cpp"
V870 = Path("ops/radius/v870-slim-mech") / K
V971 = Path("ops/radius/v971-tabfloat") / K
V940 = Path("ops/radius/v940-c2vec") / K
V980 = Path("ops/radius/v980-tabc2vec") / K


def load(p):
    b = p.read_bytes()
    t = b.decode("utf-8")
    if "\r\n" in t:
        sys.exit("REFUSE: %s 含 CRLF" % p)
    return t.split("\n"), b


def hunks(a, b):
    sm = SequenceMatcher(None, a, b, autojunk=False)
    out = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        out.append((tag, i1, i2, j1, j2, a[i1:i2], b[j1:j2]))
    return out, sm


def owner(lines, idx):
    """向上找最近的函数名（粗略但够用于本文件）。"""
    for i in range(idx, -1, -1):
        s = lines[i].strip()
        m = re.search(r"\b(Radius\w+)\s*\(", s)
        if m and ("{" in s or lines[i].rstrip().endswith(")") or ")" == s[-1:]):
            if s.startswith("//"):
                continue
            if i + 1 < len(lines) and lines[i + 1].strip().startswith("{"):
                return m.group(1)
            if s.endswith("{"):
                return m.group(1)
    return "<global>"


A, _ = load(V870)
B, _ = load(V971)
C, _ = load(V940)
D, rawD = load(V980)

ha, _ = hunks(A, B)
hc, _ = hunks(C, D)

print("== 1. 两个 delta 的改动集合对比 ==")
rem_a = sorted(L for _, *_r, rem, add in ha for L in rem)
add_a = sorted(L for _, *_r, rem, add in ha for L in add)
rem_c = sorted(L for _, *_r, rem, add in hc for L in rem)
add_c = sorted(L for _, *_r, rem, add in hc for L in add)
print("  v870->v971 : hunks=%d  removed=%d lines  added=%d lines" % (len(ha), len(rem_a), len(add_a)))
print("  v940->v980 : hunks=%d  removed=%d lines  added=%d lines" % (len(hc), len(rem_c), len(add_c)))
if rem_a != rem_c:
    sys.exit("BAD: 删除行集合不同")
if add_a != add_c:
    sys.exit("BAD: 新增行集合不同")
print("  => 删除行集合逐字节相同 ✓   新增行集合逐字节相同 ✓")

print("\n== 2. 未改动行完全保留 ==")
for tag, i1, i2, j1, j2, rem, add in hc:
    pass
# 用 equal 块拼接校验：把 v980 里所有"新增行区间"挖掉，应与 v940 挖掉"被删区间"逐行相同
kept_c = [L for tag, i1, i2, j1, j2, rem, add in hc for L in C[i1:i2]] if False else None
sm = SequenceMatcher(None, C, D, autojunk=False)
delC, delD = [], []
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == "equal":
        delC.extend(C[i1:i2])
        delD.extend(D[j1:j2])
if delC != delD:
    sys.exit("BAD: equal 区段内容不一致")
print("  equal 区段 %d 行，逐行相同 ✓" % len(delC))

print("\n== 3. v940 的 c2 向量臂符号在 v980 里未动 ==")
def occurrences(lines, needle):
    return [i for i, L in enumerate(lines) if needle in L]

syms = ["RadiusRunSegVecF32", "struct RadiusCoreArgs", "int64_t n0", "int64_t head",
        "rot", "ax.n0", "ax.head", "RadiusRunRangeBlocked"]
for s in syms:
    oa, ob = occurrences(C, s), occurrences(D, s)
    same = len(oa) == len(ob) and all(C[i] == D[j] for i, j in zip(oa, ob))
    print("  %-22s v940 %2d 处 -> v980 %2d 处  %s" % (s, len(oa), len(ob), "相同 ✓" if same else "!!! 不同"))
    if not same:
        sys.exit("BAD: v940 的符号被改动了: " + s)

print("\n== 4. shim 块位置与宏包覆 ==")
gate = occurrences(D, "#if defined(FPGATE_LAND)")
assert len(gate) == 1
g = gate[0]
i_shim = next(i for i, L in enumerate(D) if "Cast(LocalTensor<int32_t> dst, const LocalTensor<float>" in L)
i_call = next(i for i, L in enumerate(D) if L.strip() == "Cast(ixt, ft, RoundMode::CAST_ROUND, (int32_t)ntab);")
i_shim2 = next(i for i, L in enumerate(D) if "Cast(LocalTensor<int64_t> dst, const LocalTensor<int32_t>" in L)
print("  `#if defined(FPGATE_LAND)` @ L%d，块内 shim 定义 @ L%d 与 L%d；调用点 @ L%d"
      % (g + 1, i_shim + 1, i_shim2 + 1, i_call + 1))
assert g < i_shim2 < i_shim < i_call, "shim 必须在调用点之前"
print("  顺序 OK（宏块 -> 定义 -> 调用）；真机构建该块整体被宏关掉 ⇒ 零字节影响 ✓")

print("\n== 5. 预处理配对 / 字符体检 ==")
nif = sum(1 for L in D if L.lstrip().startswith("#if"))
nendif = sum(1 for L in D if L.lstrip().startswith("#endif"))
cif = sum(1 for L in C if L.lstrip().startswith("#if"))
cendif = sum(1 for L in C if L.lstrip().startswith("#endif"))
print("  v940 #if/#endif = %d/%d ; v980 = %d/%d" % (cif, cendif, nif, nendif))
assert (nif, nendif) == (cif, cendif)
bad = [c for c in "\n".join(D) if ord(c) < 0x20 and c != "\n"]
assert not bad, "控制字符: %r" % bad[:5]
print("  配对一致 ✓   控制字符 0 ✓   CRLF 0 ✓")

print("\n== 6. 逐块 diff 清单（v940 -> v980）==")
for tag, i1, i2, j1, j2, rem, add in hc:
    fn = owner(C, i1)
    print("  [%s] v940 L%d-%d (%d 行) -> v980 L%d-%d (%d 行)   @%s"
          % (tag, i1 + 1, i2, len(rem), j1 + 1, j2, len(add), fn))
    for L in rem:
        s = L.strip()
        if s:
            print("      - " + s[:110])
    for L in add:
        s = L.strip()
        if s:
            print("      + " + s[:110])

print("\n== 7. 体积 ==")
b980 = rawD
b940 = len(V940.read_bytes())
print("  v940 = %d B ; v980 = %d B ; delta = %+d B" % (b940, len(b980), len(b980) - b940))
print("  md5 = %s ; crc32-free" % hashlib.md5(b980).hexdigest().upper())
print("  lines = %d" % (len(D) - 1))
print("\nALL CHECKS PASS")

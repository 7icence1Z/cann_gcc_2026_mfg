# -*- coding: utf-8 -*-
"""lead 独立复核 v980 == v940 (+) (v971 - v870)，逐行、逐字节。"""
import difflib
import hashlib
import re
from collections import Counter
from pathlib import Path

V870 = Path("ops/radius/v870-slim-mech/op_kernel/radius.cpp")
V971 = Path("ops/radius/v971-tabfloat/op_kernel/radius.cpp")
V940 = Path("ops/radius/v940-c2vec/op_kernel/radius.cpp")
V980 = Path("ops/radius/v980-tabc2vec/op_kernel/radius.cpp")


def read(p):
    raw = p.read_bytes()
    txt = raw.decode("utf-8")
    assert "\r\n" not in txt, p
    return raw, txt.split("\n")


def d(pa, pb, na, nb):
    _, A = read(pa)
    _, B = read(pb)
    sm = difflib.SequenceMatcher(None, A, B, autojunk=False)
    adds, dels, hunks = [], [], []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        hunks.append((tag, na, i1 + 1, i2, nb, j1 + 1, j2))
        dels += A[i1:i2]
        adds += B[j1:j2]
    return adds, dels, hunks


a1, d1, h1 = d(V870, V971, "v870", "v971")
a2, d2, h2 = d(V940, V980, "v940", "v980")

print("=" * 78)
print("v870 -> v971 : +%d -%d lines, %d hunks" % (len(a1), len(d1), len(h1)))
for t, na, i1, i2, nb, j1, j2 in h1:
    print("   %-7s %s L%d..%d  <->  %s L%d..%d" % (t, na, i1, i2, nb, j1, j2))

print("=" * 78)
print("v940 -> v980 : +%d -%d lines, %d hunks" % (len(a2), len(d2), len(h2)))
for t, na, i1, i2, nb, j1, j2 in h2:
    print("   %-7s %s L%d..%d  <->  %s L%d..%d" % (t, na, i1, i2, nb, j1, j2))

# 两次改动的"新增行/删除行"多重集必须一致
ca1, ca2 = Counter(a1), Counter(a2)
cd1, cd2 = Counter(d1), Counter(d2)
print("=" * 78)
print("新增行多重集一致 :", ca1 == ca2)
print("删除行多重集一致 :", cd1 == cd2)
for c, name in ((ca2 - ca1, "v980 多出来的新增行"), (ca1 - ca2, "v980 少了的新增行"),
                (cd2 - cd1, "v980 多出来的删除行"), (cd1 - cd2, "v980 少了的删除行")):
    if c:
        print("  !! %s (%d 种):" % (name, len(c)))
        for line, n in c.items():
            print("     x%d  %r" % (n, line))

# 三条改动是否都在
raw980, L980 = read(V980)
FULL = "\n".join(L980)
print("=" * 78)
print("A  ix64 声明已删        :", "ix64(" not in FULL)
print("B  (void)oIX 已注释掉   :", "(void)oIX;" not in FULL)
print("C  新造表块存在         :", "// ===== [v971" in FULL)
print("C  旧造表机制残留       :", ("ix64.SetValue" in FULL) or ("[v429" in FULL))
print("D  FPGATE_LAND shim 早于调用:", end=" ")
i_shim = next(i for i, x in enumerate(L980)
              if "Cast(LocalTensor<int32_t> dst, const LocalTensor<float>" in x)
i_call = next(i for i, x in enumerate(L980)
              if x.strip() == "Cast(ixt, ft, RoundMode::CAST_ROUND, (int32_t)ntab);")
print("%s  (shim L%d, call L%d)" % ("OK" if i_shim < i_call else "BAD", i_shim + 1, i_call + 1))
print("v970 的 TPL 宏未被并入  :", "ASCENDC_TPL_KERNEL_TYPE_SEL" not in FULL)
print("   与 v940 相同(h=.tiling_key 未动):",
      hashlib.md5(Path("ops/radius/v940-c2vec/op_kernel/tiling_key_radius.h").read_bytes()).hexdigest()
      == hashlib.md5(Path("ops/radius/v980-tabc2vec/op_kernel/tiling_key_radius.h").read_bytes()).hexdigest())

# v940 的 c2 机制是否还在
print("=" * 78)
print("v940 的 c2 向量臂痕迹是否保留（抽查 C2VEC 标记与出现次数）")
for pkg, p in (("v940", V940), ("v980", V980)):
    _, L = read(p)
    T = "\n".join(L)
    n = len(re.findall(r"C2VEC|c2vec", T))
    print("   %-5s C2VEC 标记 %d 处" % (pkg, n))

# 归因：逐段字节增量
print("=" * 78)
print("字节账")
for pkg, p in (("v870", V870), ("v971", V971), ("v940", V940), ("v980", V980)):
    raw = p.read_bytes()
    print("   %-5s %7d B  md5 %s" % (pkg, len(raw), hashlib.md5(raw).hexdigest().upper()))
print("   v971-v870 = %+d ; v980-v940 = %+d ; 差 %+d B"
      % (len(V971.read_bytes()) - len(V870.read_bytes()),
         len(raw980) - len(V940.read_bytes()),
         (len(raw980) - len(V940.read_bytes())) - (len(V971.read_bytes()) - len(V870.read_bytes()))))

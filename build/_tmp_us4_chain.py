# -*- coding: utf-8 -*-
"""只读：① 全包 RadiusSmallDirect 的 md5 血统链 ② shotlog 里 c2/c8 的时间序列"""
import os, re, hashlib, difflib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPS = os.path.join(ROOT, "ops", "radius")


def read(p):
    with open(p, "rb") as f:
        t = f.read().decode("utf-8", "replace")
    return t.replace("\r\n", "\n").replace("\r", "\n")


def vkey(name):
    m = re.match(r"v(\d+)", name)
    return (int(m.group(1)) if m else 10 ** 9, name)


def extract_us4(t):
    i = t.find("bool RadiusSmallDirect(")
    if i < 0:
        return None
    i = t.rfind("\n", 0, i) + 1
    j = t.find("{", i)
    depth = 0
    k = j
    while k < len(t):
        if t[k] == "{":
            depth += 1
        elif t[k] == "}":
            depth -= 1
            if depth == 0:
                break
        k += 1
    return t[i:k + 1]


print("=" * 110)
print("① RadiusSmallDirect 血统链（只列 md5 发生变化的包）")
print("=" * 110)
pkgs = sorted([d for d in os.listdir(OPS) if os.path.isdir(os.path.join(OPS, d))], key=vkey)
prev = None
chain = []
for p in pkgs:
    kp = os.path.join(OPS, p, "op_kernel", "radius.cpp")
    if not os.path.exists(kp):
        continue
    body = extract_us4(read(kp))
    if body is None:
        continue
    h = hashlib.md5(body.encode("utf-8")).hexdigest()[:10]
    nl = body.count("\n") + 1
    chain.append((p, h, nl, body))
    if h != prev:
        print("%-24s md5 %s  行数 %-4d  %s" % (p, h, nl, "（首见）" if prev else ""))
    prev = h
print("共 %d 个含该函数的包，%d 个不同版本" % (len(chain), len({c[1] for c in chain})))

# 相邻不同版本之间的语句级增删摘要
print()
print("=" * 110)
print("② 相邻版本的语句级变化（只报行数与非注释语句）")
print("=" * 110)


def code(body):
    out = []
    for ln in body.split("\n"):
        s = ln.strip()
        if not s or s.startswith("//") or s.startswith("*") or s.startswith("/*"):
            continue
        out.append(s)
    return out


uniq = []
for p, h, nl, body in chain:
    if not uniq or uniq[-1][1] != h:
        uniq.append((p, h, body))
for i in range(1, len(uniq)):
    pa, ha, ba = uniq[i - 1]
    pb, hb, bb = uniq[i]
    ca, cb = code(ba), code(bb)
    sm = difflib.SequenceMatcher(None, ca, cb, autojunk=False)
    add = [cb[y] for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal" for y in range(j1, j2)]
    dele = [ca[x] for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal" for x in range(i1, i2)]
    print("\n[%s (%s) -> %s (%s)]  删 %d 增 %d" % (pa, ha, pb, hb, len(dele), len(add)))
    for s in dele[:14]:
        print("   - %s" % s[:140])
    if len(dele) > 14:
        print("   - ...（另 %d 行）" % (len(dele) - 14))
    for s in add[:14]:
        print("   + %s" % s[:140])
    if len(add) > 14:
        print("   + ...（另 %d 行）" % (len(add) - 14))

# -*- coding: utf-8 -*-
"""只读审计：抽取各包的 RadiusSmallDirect 函数体并做语句级 diff。不写任何包。"""
import os, re, sys, difflib, hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKGS = ["v2000-c6-tb8", "v2006-us4-fast", "v2010-all8-unblock", "v2220-harvest-pack", "v2221-s4pack-c4dma"]
OUT = os.path.join(ROOT, "build", "_tmp_us4")
os.makedirs(OUT, exist_ok=True)


def read(p):
    with open(p, "rb") as f:
        b = f.read()
    t = b.decode("utf-8", "replace")
    # 裸 CR 归一到 LF，仅供行号/比对
    t = t.replace("\r\n", "\n").replace("\r", "\n")
    return t


def extract(t, sig):
    i = t.find(sig)
    if i < 0:
        return None, 0, 0
    # 回退到行首
    ls = t.rfind("\n", 0, i) + 1
    j = t.find("{", i)
    if j < 0:
        return None, 0, 0
    depth = 0
    k = j
    while k < len(t):
        c = t[k]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                break
        k += 1
    body = t[ls:k + 1]
    start_line = t.count("\n", 0, ls) + 1
    return body, start_line, body.count("\n") + 1


def code_lines(body):
    """去掉纯注释/空行，返回 (相对行号, 去空白文本)。"""
    out = []
    for n, ln in enumerate(body.split("\n"), 1):
        s = ln.strip()
        if not s or s.startswith("//") or s.startswith("*") or s.startswith("/*"):
            continue
        out.append((n, s))
    return out


def table(plist):
    res = {}
    for p in plist:
        d = os.path.join(ROOT, "ops", "radius", p)
        k = os.path.join(d, "op_kernel", "radius.cpp")
        t = read(k)
        body, sl, nb = extract(t, "bool RadiusSmallDirect(")
        if body is None:
            print("%-20s  RadiusSmallDirect 未找到" % p)
            continue
        with open(os.path.join(OUT, p + ".cpp"), "w", encoding="utf-8", newline="\n") as f:
            f.write(body)
        h = hashlib.md5(body.encode("utf-8")).hexdigest()[:10]
        print("%-20s  起 L%-6d 行数 %-5d md5 %s  文件 %d B" %
              (p, sl, nb, h, os.path.getsize(k)))
        res[p] = dict(body=body, sl=sl, lines=code_lines(body), path=k)
    return res


if __name__ == "__main__":
    print("=" * 100)
    print("① 各包 RadiusSmallDirect 概况")
    print("=" * 100)
    T = table(PKGS)

    a, b = "v2010-all8-unblock", "v2221-s4pack-c4dma"
    if a in T and b in T:
        print()
        print("=" * 100)
        print("② 语句级 diff：%s (L%d, %d 行正文)  →  %s (L%d, %d 行正文)" %
              (a, T[a]["sl"], len(T[a]["lines"]), b, T[b]["sl"], len(T[b]["lines"])))
        print("=" * 100)
        la = [s for _, s in T[a]["lines"]]
        lb = [s for _, s in T[b]["lines"]]
        sm = difflib.SequenceMatcher(None, la, lb, autojunk=False)
        nadd = ndel = 0
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                continue
            if tag in ("replace", "delete"):
                ndel += i2 - i1
            if tag in ("replace", "insert"):
                nadd += j2 - j1
            print("\n--- %s  A[%d:%d] -> B[%d:%d]" % (tag, i1, i2, j1, j2))
            for x in range(i1, i2):
                print("  - A L%-5d %s" % (T[a]["lines"][x][0], la[x][:150]))
            for y in range(j1, j2):
                print("  + B L%-5d %s" % (T[b]["lines"][y][0], lb[y][:150]))
        print("\n净变化：删 %d 行 / 增 %d 行（仅非注释语句）" % (ndel, nadd))
        same = sum(blk.size for blk in sm.get_matching_blocks())
        print("公共语句 %d / %d = %.1f%%" % (same, len(la), 100.0 * same / max(1, len(la))))
    print("\n抽取物：", OUT)

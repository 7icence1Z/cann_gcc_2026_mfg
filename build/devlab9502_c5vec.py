# -*- coding: utf-8 -*-
"""c5(f16 D=3) 向量流水法医扫描：把 `RadiusGlobalCSR` 区间里每条向量指令归到它**真正所处的 for 链**上。

只读、不改任何包。输出：按"for 链"分组的向量指令清单 + 每条指令的 lane 表达式原文，
用于把 msprof 的 `vec = 141.0 µs`（≈254k cycle/核）摊到阶段头上。

跑法：python -B build/devlab9502_c5vec.py
"""
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
KERNEL = os.path.join(ROOT, "ops", "radius", "v2136-c2-thin-unlock", "op_kernel", "radius.cpp")
L0, L1 = 3916, 5316          # RadiusGlobalCSR 正文（含被它调用的本地循环；helper 在别处另看）

# 向量/搬运指令族（按"占 lane"的能力排序）
VEC = ("GatherMask", "Gather", "Sort32", "MrgSort", "WholeReduceMax", "WholeReduceSum",
       "CompareScalar", "Compare", "Select", "Duplicate", "Cast", "DataCopyPad", "DataCopy",
       "ArithProgression", "CreateVecIndex", "Transpose", "Expand", "Brcb",
       "Adds", "Muls", "Add", "Mul", "Sub", "Max", "Min", "Abs", "And", "Or", "Not",
       "BlockReduce", "PairReduce", "ReduceMax", "ReduceSum", "ReduceMin")
VEC_RE = re.compile(r"\b(" + "|".join(VEC) + r")\s*(?:<[^;()]*>)?\s*\(")


def mask(text):
    """把注释/字符串替换成空格，保留换行与偏移。"""
    out = list(text)
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            while i < n and text[i] != "\n":
                out[i] = " "
                i += 1
        elif c == "/" and i + 1 < n and text[i + 1] == "*":
            while i < n and not (text[i] == "*" and i + 1 < n and text[i + 1] == "/"):
                if text[i] != "\n":
                    out[i] = " "
                i += 1
            for k in (i, i + 1):
                if k < n:
                    out[k] = " "
            i += 2
        elif c == '"':
            out[i] = " "
            i += 1
            while i < n and text[i] != '"':
                if text[i] != "\n":
                    out[i] = " "
                i += 1
            if i < n:
                out[i] = " "
            i += 1
        else:
            i += 1
    return "".join(out)


def main():
    raw = io.open(KERNEL, encoding="utf-8").read()
    lines = raw.split("\n")
    seg = "\n".join(lines[L0 - 1:L1])
    m = mask(seg)
    line_starts = [0]
    for i, ch in enumerate(seg):
        if ch == "\n":
            line_starts.append(i + 1)
    import bisect

    def lineno(off):
        return L0 + bisect.bisect_right(line_starts, off) - 1

    # 括号扫描：栈里存 (kind, header_text, header_line)
    stack = []
    i, n = 0, len(m)
    pending = None          # (kind, text, line, paren_balance_ok)
    groups = {}             # tuple(for-lines) -> {"headers":[...], "ops":{name:count}, "sites":set(), "iftext":...}
    order = []
    ops_total = 0

    while i < n:
        c = m[i]
        # 头部识别
        if c in "fi" and (i == 0 or not (m[i - 1].isalnum() or m[i - 1] == "_")):
            w = m[i:i + 8]
            kw = None
            if re.match(r"for\b", w):
                kw = "for"
            elif re.match(r"if\b", w):
                kw = "if"
            elif re.match(r"while\b", w):
                kw = "while"
            if kw:
                j = m.find("(", i)
                if j >= 0:
                    depth = 0
                    k = j
                    while k < n:
                        if m[k] == "(":
                            depth += 1
                        elif m[k] == ")":
                            depth -= 1
                            if depth == 0:
                                break
                        k += 1
                    hdr = " ".join(m[i:k + 1].split())[:150]
                    pending = (kw, hdr, lineno(i))
                    i = k + 1
                    continue
        if c == "{":
            if pending is not None:
                stack.append(pending)
                pending = None
            else:
                stack.append(("block", "", lineno(i)))
            i += 1
            continue
        if c == "}":
            if stack:
                stack.pop()
            pending = None
            i += 1
            continue
        if c == ";":
            pending = None
        # 指令识别
        mt = VEC_RE.match(m, i) if (i == 0 or not (m[i - 1].isalnum() or m[i - 1] == "_")) else None
        if mt:
            name = mt.group(1)
            if name in ("Add", "Mul", "Sub", "Max", "Min", "Abs", "And", "Or", "Not") and not re.match(
                    r"(Add|Mul|Sub|Max|Min|Abs|And|Or|Not)\s*\(", m[i:i + 12]):
                i += 1
                continue
            fors = tuple(h[2] for h in stack if h[0] == "for")
            ifs = [h[1] for h in stack if h[0] == "if"]
            key = fors
            if key not in groups:
                groups[key] = {"headers": [h[1] for h in stack if h[0] == "for"],
                               "ops": {}, "sites": [], "if": set()}
                order.append(key)
            g = groups[key]
            g["ops"][name] = g["ops"].get(name, 0) + 1
            ln = lineno(i)
            if len(g["sites"]) < 40:
                g["sites"].append((ln, name))
            if ifs:
                g["if"].add(ifs[-1])
            ops_total += 1
            i = mt.end()
            continue
        i += 1

    print("=" * 100)
    print("c5 法医扫描：`RadiusGlobalCSR` L%d-L%d，向量/搬运指令共 %d 处，按 for 链分组 %d 组"
          % (L0, L1, ops_total, len(order)))
    print("=" * 100)
    for key in order:
        g = groups[key]
        names = ", ".join("%s×%d" % (k, v) for k, v in sorted(g["ops"].items(), key=lambda x: -x[1]))
        print("\n【%d 层 for】%s" % (len(g["headers"]), " ┃ ".join("L%s" % h for h in g["headers"]) or "顶层"))
        for h in g["headers"]:
            print("      %s" % h)
        if g["if"]:
            print("    (+if: %s)" % " | ".join(sorted(g["if"])[:2]))
        print("    指令: %s" % names)
        print("    行: %s" % ", ".join("L%d:%s" % s for s in g["sites"][:14]))
    return 0


if __name__ == "__main__":
    sys.exit(main())

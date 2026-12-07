# -*- coding: utf-8 -*-
"""Print the full key tree of a saved JSON response (read-only, no network).

Usage:
    python -X utf8 -B build/judgeapi/probe_tree.py <file.json> [--max <n>]
                                                   [--path a.b[0].c]
                                                   [--samples 0]
"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def typ(v):
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, int):
        return "int"
    if isinstance(v, float):
        return "float"
    if v is None:
        return "null"
    if isinstance(v, str):
        return "str[%d]" % len(v)
    if isinstance(v, list):
        return "list[%d]" % len(v)
    if isinstance(v, dict):
        return "dict[%d]" % len(v)
    return type(v).__name__


def sample(v, n=64):
    if isinstance(v, str):
        s = v.replace("\n", "\\n")
        return s[:n] + ("..." if len(s) > n else "")
    if isinstance(v, (dict, list)):
        return ""
    return repr(v)


def walk(v, path="", depth=0, out=None, maxdepth=9, samples=True):
    out = out if out is not None else []
    pad = "  " * depth
    if isinstance(v, dict):
        for k, val in v.items():
            p = "%s.%s" % (path, k) if path else k
            if isinstance(val, (dict, list)) and val and depth < maxdepth:
                out.append("%s%s  %s" % (pad, k, typ(val)))
                walk(val, p, depth + 1, out, maxdepth, samples)
            else:
                out.append("%s%s  %s  %s" % (pad, k, typ(val), sample(val) if samples else ""))
    elif isinstance(v, list):
        if not v:
            return out
        if isinstance(v[0], (dict, list)) and depth < maxdepth:
            out.append("%s[0] of %d:" % (pad, len(v)))
            walk(v[0], path + "[0]", depth + 1, out, maxdepth, samples)
            if len(v) > 1:
                out.append("%s(.. %d more items)" % (pad, len(v) - 1))
        else:
            out.append("%s[0..] %s  %s" % (pad, typ(v[0]), sample(v[0]) if samples else ""))
    return out


def getpath(obj, expr):
    cur = obj
    token = ""
    for ch in expr:
        if ch == ".":
            if token:
                cur = cur[int(token)] if isinstance(cur, list) else cur[token]
            token = ""
        elif ch == "[":
            if token:
                cur = cur[int(token)] if isinstance(cur, list) else cur[token]
            token = ""
        elif ch == "]":
            cur = cur[int(token)]
            token = ""
        else:
            token += ch
    if token:
        cur = cur[int(token)] if isinstance(cur, list) else cur[token]
    return cur


def main():
    args = sys.argv[1:]
    f = args[0]
    maxdepth = 9
    if "--max" in args:
        maxdepth = int(args[args.index("--max") + 1])
    obj = json.loads(Path(f).read_text(encoding="utf-8"))
    if "--path" in args:
        obj = getpath(obj, args[args.index("--path") + 1])
        print("// path=%s  %s" % (args[args.index("--path") + 1], typ(obj)))
    for line in walk(obj, maxdepth=maxdepth):
        print(line)


if __name__ == "__main__":
    main()

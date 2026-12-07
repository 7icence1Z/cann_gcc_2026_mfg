# -*- coding: utf-8 -*-
"""_codesize.py —— 把「源码字节」和「代码字节」分开数。

存在的理由（2026-11-26 04:1x，root）：
    本项目反复用「内核源码 +N B」当作「体积税」的自变量
    （v1004 +11307 B ⇒ 归因 +5.4/+4.8/+9.2/+13.8%；v1011 +861 B ⇒ +9.4/+1.6/+11.2/+10.1%；
      v810 −32.6 KB ⇒ 零）。但这三个数都是**源文件字节**，而我们的内核里注释占极大比例
    （v940 的派生包普遍有上千行中文注释）。
    注释不进目标码 ⇒ 只要 delta 由注释贡献，「按字节的税」这条相关系就是假的。
    ⇒ 报体积时必须同时给三组数：源码字节 / 去注释字节 / 去注释去空白字节。
       后两者才是「代码量」的可用代理；第一个只是提交面的 390 KB 约束。

用法：
    python -B build/cb01/root/_codesize.py <包名> [<包名2>]
    python -B build/cb01/root/_codesize.py --all        # 队列里的几个包一起比

口径（刻意保守，宁可少算注释也不要把代码当注释删掉）：
    * 逐字符扫描，正确处理 "..." / '...' 字符串与转义，字符串里的 // 和 /* 不当注释
    * /* */ 不嵌套（C 语义），未闭合时截到文件尾并报警
    * 「去注释字节」= 原文删掉注释字符后的字节数（保留换行与空白）
    * 「代码字节」= 再去掉所有空白（空格/Tab/CR/LF）后的字节数
    * 只统计 op_kernel/*.cpp 与 op_host/*.cpp（真正决定目标码的两个文件）
"""
import sys
import os
import hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
RAD = os.path.join(ROOT, "ops", "radius")

QUEUE = ["v940-c2vec", "v1340-usprep", "v1231-idrow", "v1310-c3slot",
         "v1350-qprefetch", "v1220-cellqy"]


def strip_comments(src):
    """返回 (去注释文本, 是否遇到未闭合块注释)"""
    out = []
    i = 0
    n = len(src)
    unclosed = False
    while i < n:
        c = src[i]
        if c == '"' or c == "'":
            q = c
            out.append(c)
            i += 1
            while i < n:
                c2 = src[i]
                out.append(c2)
                if c2 == "\\":
                    if i + 1 < n:
                        out.append(src[i + 1])
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
                if c2 == q:
                    break
            continue
        if c == "/" and i + 1 < n:
            if src[i + 1] == "/":
                while i < n and src[i] != "\n":
                    i += 1
                continue
            if src[i + 1] == "*":
                i += 2
                closed = False
                while i + 1 < n:
                    if src[i] == "*" and src[i + 1] == "/":
                        i += 2
                        closed = True
                        break
                    i += 1
                if not closed:
                    unclosed = True
                    i = n
                continue
        out.append(c)
        i += 1
    return "".join(out), unclosed


def measure(pkg):
    base = os.path.join(RAD, pkg)
    if not os.path.isdir(base):
        return None
    rec = {"pkg": pkg, "files": [], "raw": 0, "nocomment": 0, "code": 0,
           "lines": 0, "unclosed": [], "md5": {}}
    for sub in ("op_kernel", "op_host"):
        d = os.path.join(base, sub)
        if not os.path.isdir(d):
            continue
        for fn in sorted(os.listdir(d)):
            if not fn.endswith(".cpp"):
                continue
            p = os.path.join(d, fn)
            with open(p, "rb") as f:
                raw = f.read()
            txt = raw.decode("utf-8", errors="replace")
            stripped, unclosed = strip_comments(txt)
            code = "".join(ch for ch in stripped if not ch.isspace())
            rec["raw"] += len(raw)
            rec["nocomment"] += len(stripped.encode("utf-8"))
            rec["code"] += len(code.encode("utf-8"))
            rec["lines"] += txt.count("\n")
            rec["md5"][sub + "/" + fn] = hashlib.md5(raw).hexdigest().upper()
            if unclosed:
                rec["unclosed"].append(sub + "/" + fn)
    return rec


def fmt(r):
    return ("%-18s raw=%7d  nocomment=%7d  code=%6d  lines=%5d  code/raw=%.3f"
            % (r["pkg"], r["raw"], r["nocomment"], r["code"], r["lines"],
               (r["code"] / r["raw"]) if r["raw"] else 0.0))


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    if "--all" in argv[1:]:
        args = QUEUE
    if not args:
        print(__doc__)
        return 2

    recs = []
    for a in args:
        r = measure(a)
        if r is None:
            print("MISSING package: %s" % a)
            continue
        recs.append(r)

    print("=" * 96)
    print("源码字节 vs 代码字节（op_kernel/*.cpp + op_host/*.cpp）")
    print("=" * 96)
    for r in recs:
        print(fmt(r))
        for f in r["unclosed"]:
            print("  !! UNCLOSED block comment in %s" % f)

    if len(recs) == 2:
        a, b = recs
        print("-" * 96)
        print("DELTA  %s -> %s" % (a["pkg"], b["pkg"]))
        print("  raw        %+8d B" % (b["raw"] - a["raw"]))
        print("  nocomment  %+8d B" % (b["nocomment"] - a["nocomment"]))
        print("  code       %+8d B   <-- 这才是「代码量」的代理" % (b["code"] - a["code"]))
        dn = b["nocomment"] - a["nocomment"]
        dr = b["raw"] - a["raw"]
        if dr != 0:
            print("  ⇒ 源码 delta 里 %.1f%% 来自注释/空白" % (100.0 * (dr - dn) / dr))
        print("  ⇒ 若「体积税」按源码字节算，它把 %.2f× 的噪声当成了自变量"
              % ((abs(dr) / abs(b["code"] - a["code"])) if b["code"] != a["code"] else 0.0))
    elif len(recs) > 2:
        print("-" * 96)
        ref = recs[0]
        print("相对 %s ：" % ref["pkg"])
        for r in recs[1:]:
            print("  %-18s raw=%+8d  nocomment=%+8d  code=%+7d"
                  % (r["pkg"], r["raw"] - ref["raw"],
                     r["nocomment"] - ref["nocomment"], r["code"] - ref["code"]))

    bad = 0
    for r in recs:
        if r["unclosed"]:
            bad += 1
    print("=" * 96)
    print("RESULT: %s" % ("OK (comments stripped cleanly)" if bad == 0
                          else "WARN: %d package(s) with unclosed block comment" % bad))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))

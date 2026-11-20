# -*- coding: utf-8 -*-
"""把 v223 的证据日志统一成 LF，并抓取 diff 全文（供 NOTES 逐字嵌入）。"""
import io
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGS = os.path.join(ROOT, "build", "logs")
os.makedirs(LOGS, exist_ok=True)

A = "ops/radius/v202-faithful/op_kernel/radius.cpp"
B = "ops/radius/v223-closedequal/op_kernel/radius.cpp"


def git(*args):
    p = subprocess.run(["git", "--no-pager"] + list(args), capture_output=True,
                       cwd=ROOT)
    out = p.stdout.decode("utf-8", "replace")
    err = p.stderr.decode("utf-8", "replace")
    return out, err


def w(path, text):
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    data = open(path, "rb").read()
    assert b"\r\n" not in data, path
    assert b"\r" not in data, path
    return len(data)


# 1) diff --unified=0 全文
u0, e0 = git("diff", "--no-index", "--unified=0", A, B)
assert u0.strip(), "diff 为空（说明两文件相同）"
print("u0 bytes =", w(os.path.join(LOGS, "_v223_diff_u0.txt"), u0))

# 2) numstat
ns, _ = git("diff", "--no-index", "--numstat", A, B)
print("numstat  =", ns.strip())
w(os.path.join(LOGS, "_v223_numstat.txt"), ns)

# 3) 把现有控制台日志 CRLF -> LF（内容不改）
for src, dst in (("build/_v223_gate.log", "_v223_gate.log"),
                 ("build/_v223_cell_diff.log", "_v223_cell_diff.log"),
                 ("build/logs/_v223_ab_console.log", "_v223_ab_console.log")):
    p = os.path.join(ROOT, src)
    if not os.path.exists(p):
        print("跳过(不存在)", src)
        continue
    raw = open(p, "rb").read().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    open(os.path.join(LOGS, dst), "wb").write(raw)
    print("normalized", dst, len(raw), "B  crlf=", raw.count(b"\r\n"))

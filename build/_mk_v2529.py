"""v2529-csrtrue: make RadiusGlobalCSR claim success at its very top.

Decisive routing probe #2.
  * cell still Pass  -> that cell NEVER entered RadiusGlobalCSR (it would have
                        produced no output at all and must have failed precision)
  * cell WA          -> that cell DID enter the arm
No timing claim is made from this package; it exists to settle usage.
"""
import hashlib
import os
import shutil

ROOT = r"D:\cann_gcc_2026_mfg"
SRC = os.path.join(ROOT, "ops", "radius", "v2523-c4dbl")
DST = os.path.join(ROOT, "ops", "radius", "v2529-csrtrue")

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST, ignore=shutil.ignore_patterns("__pycache__"))

KP = os.path.join(DST, "op_kernel", "radius.cpp")
raw = open(KP, "rb").read()
assert b"\r\n" not in raw
text = raw.decode("utf-8")

SIG = "__aicore__ __attribute__((noinline)) bool RadiusGlobalCSR(const RadiusCoreArgs &a, SyncFn syncAll) {\n"
assert text.count(SIG) == 1
i = text.index(SIG) + len(SIG)

INJECT = (
    "    // ===== [v2529 · CSRTRUE] 路由探针 #2（本包唯一变量）=====\n"
    "    //   在函数**顶部**谎报成功、不写任何输出。\n"
    "    //   语义：若某格真的进过本函数，它这一格必然一行都没写 ⇒ 精度必崩塌 ⇒ WA。\n"
    "    //   ⇒ 该格 **Pass** = 铁证它从未进入本函数；该格 **WA** = 它确实在跑这条臂。\n"
    "    //   本包不产出任何时间数据点，只为把「这条 1500 行臂到底有没有被执行」钉死。\n"
    "    if (a.bn > 0) { return true; }\n"
)
text = text[:i] + INJECT + text[i:]

out = text.encode("utf-8")
assert b"\r" not in out
assert b"\xef\xbb\xbf" not in out[:3]
open(KP, "wb").write(out)

NP = os.path.join(DST, "NOTES.md")
nt = open(NP, "rb").read().decode("utf-8").replace("\r\n", "\n")
nl = nt.index("\n") if "\n" in nt else len(nt)
head = ("# v2529-csrtrue —— 路由探针 #2：`RadiusGlobalCSR` 顶部 `return true`（谎报成功），"
        "用 Pass/WA 二值判定哪几格真的在这条 1500 行臂里\n")
notes = head + nt[nl + 1:]
open(NP, "wb").write(notes.encode("utf-8"))


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


print("kernel", len(out), "B /", out.count(b"\n"), "lines / md5", md5(KP))
print("NOTES ", os.path.getsize(NP), "B / md5", md5(NP))
print("notes line1:", notes.split("\n")[0][:110])
tot = 0
for dp, _, fns in os.walk(DST):
    for fn in fns:
        if fn.endswith((".cpp", ".h")):
            tot += os.path.getsize(os.path.join(dp, fn))
print("source total", tot, "B  headroom", 390000 - tot)

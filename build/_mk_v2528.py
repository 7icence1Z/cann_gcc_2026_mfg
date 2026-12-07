"""v2528-csrprobe: make RadiusGlobalCSR return false unconditionally.

Purpose: a ROUTING probe. The fallback arm is a correct implementation, so all 8
judge cells still Pass with precision 1 and the timing is uncontaminated.
Reading tells us, per cell:
  * unchanged  -> that cell never used RadiusGlobalCSR
  * changed    -> that cell used it, and the delta prices the arm against its fallback
"""
import hashlib
import os
import shutil

ROOT = r"D:\cann_gcc_2026_mfg"
SRC = os.path.join(ROOT, "ops", "radius", "v2523-c4dbl")
DST = os.path.join(ROOT, "ops", "radius", "v2528-csrprobe")

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST, ignore=shutil.ignore_patterns("__pycache__"))

KP = os.path.join(DST, "op_kernel", "radius.cpp")
raw = open(KP, "rb").read()
assert b"\r\n" not in raw, "CRLF in source"
text = raw.decode("utf-8")

SIG = "__aicore__ __attribute__((noinline)) bool RadiusGlobalCSR(const RadiusCoreArgs &a, SyncFn syncAll) {\n"
assert text.count(SIG) == 1, "signature not unique/found"
i = text.index(SIG) + len(SIG)

# a runtime-true guard: no unreachable-code warning, no -Werror risk
INJECT = (
    "    // ===== [v2528 · CSRPROBE] 路由探针（本包唯一变量）=====\n"
    "    //   无条件走降级路径。降级臂本身是**正确实现** ⇒ 8/8 仍 Pass、精度仍 1，\n"
    "    //   读数不受污染。逐格看 Δ：不变 ⇒ 该格从没用过本臂；变了 ⇒ 用过，且 Δ 就是本臂相对降级臂的价。\n"
    "    //   仪器，不是候选——除了「降级臂对某格更快」这一种可能的白捡。\n"
    "    if (a.bn > 0) { return false; }\n"
)
text = text[:i] + INJECT + text[i:]

out = text.encode("utf-8")
assert b"\r" not in out
assert b"\xef\xbb\xbf" not in out[:3]
open(KP, "wb").write(out)

# NOTES.md line 1
NP = os.path.join(DST, "NOTES.md")
nt = open(NP, "rb").read().decode("utf-8").replace("\r\n", "\n")
nl = nt.index("\n") if "\n" in nt else len(nt)
body = nt[nl + 1:]
head = ("# v2528-csrprobe —— 路由探针：`RadiusGlobalCSR` 无条件 `return false`，"
        "用来判定哪几格真的走这条臂、以及这条臂相对降级臂的代价\n")
notes = head + body
open(NP, "wb").write(notes.encode("utf-8"))


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


print("injected char offset:", i)
print("kernel", len(out), "B /", out.count(b"\n"), "lines / md5", md5(KP))
print("NOTES ", os.path.getsize(NP), "B / md5", md5(NP))
print("notes line1:", notes.split("\n")[0][:100])
tot = 0
for dp, _, fns in os.walk(DST):
    for fn in fns:
        if fn.endswith((".cpp", ".h")):
            tot += os.path.getsize(os.path.join(dp, fn))
print("source total", tot, "B  (ceiling 390000, headroom", 390000 - tot, ")")
print("host md5", md5(os.path.join(DST, "op_host", "radius.cpp")))

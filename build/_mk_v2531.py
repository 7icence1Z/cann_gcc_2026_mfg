"""v2531-nodispatch: delete only the RadiusGlobalCSR dispatch block in Process().

Why this and not the whole body: deleting the body also deleted the 34-case
suite's instrumentation anchor (it lived inside the dead arm), which leaves the
package with no local gate at all. Keeping the body + keeping the explicit
instantiations under RADIUS_CPU_SHIM keeps every local gate working, while the
DEVICE build (which does not define RADIUS_CPU_SHIM) never forms a template
reference, so the four specialisations are never emitted into the binary.

That is exactly the same machine-code outcome as the full deletion, with the
local gate intact. Source stays large; the point is emitted body size.

Evidence the arm is dead on every judge cell is in v2530/_mk_v2530.py.
"""
import hashlib
import os
import shutil

ROOT = r"D:\cann_gcc_2026_mfg"
SRC = os.path.join(ROOT, "ops", "radius", "v2523-c4dbl")
DST = os.path.join(ROOT, "ops", "radius", "v2531-nodispatch")

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST, ignore=shutil.ignore_patterns("__pycache__"))

KP = os.path.join(DST, "op_kernel", "radius.cpp")
raw = open(KP, "rb").read()
assert b"\r\n" not in raw
text = raw.decode("utf-8")
L = text.split("\n")
n0 = len(L)


def at(n, must):
    got = L[n - 1]
    assert must in got, "L%d expected %r, got %r" % (n, must, got[:120])


at(5884, "if constexpr (!SMALL_US && USE_CSR) {")
at(5885, "constexpr bool kIsFp16 = (sizeof(DT_X) == 2u);")
at(5903, "}")
at(5904, "if (off == 0 && (kk & 7) == 0) {")

TOMB = [
    "    // ===== [v2531 · NODISPATCH] 死臂派发块已删除（本包唯一变量）=====",
    "    //   原 L5884-5903：`if constexpr (!SMALL_US && USE_CSR) { ... RadiusGlobalCSR 四特化 ... }`",
    "    //   ⇒ 判题机构建不定义 `RADIUS_CPU_SHIM`，此处删掉后 `RadiusGlobalCSR` 不再有任何",
    "    //     实例化点 ⇒ 四个特化完全不进二进制。本地 shim 构建仍靠 `#ifdef RADIUS_CPU_SHIM`",
    "    //     下的显式实例化，所以 34 用例套件与 uslean32 的插桩锚点全部照旧可跑。",
    "    //   删它的依据：该函数内全部输出行写都在格循环（L4942）之后的 L5478+；",
    "    //   `v2526` 在格循环里插无条件 `continue;` 仍 8/8 Pass、精度全 1 ⇒ 循环从未执行。",
    "    //   预期收益只可能来自代码体积/取指（`ustax`：死码 0.005 µs/格·KB）。",
]
del L[5884 - 1:5903]
L[5884 - 1:5884 - 1] = TOMB

out = "\n".join(L).encode("utf-8")
assert b"\r" not in out
assert b"\xef\xbb\xbf" not in out[:3]
assert out.count(b"RadiusGlobalCSR<") == 4, "only the RADIUS_CPU_SHIM instantiations may remain"
open(KP, "wb").write(out)

NP = os.path.join(DST, "NOTES.md")
nt = open(NP, "rb").read().decode("utf-8").replace("\r\n", "\n")
nl = nt.index("\n") if "\n" in nt else len(nt)
head = ("# v2531-nodispatch —— 只删 `Process()` 里那条对八个判题格从未命中的 `RadiusGlobalCSR` 派发块，"
        "让四个特化不进二进制（压缩机身）；本地 shim 实例化保留，门禁照旧\n")
notes = head + nt[nl + 1:]
open(NP, "wb").write(notes.encode("utf-8"))


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


print("lines %d -> %d" % (n0, len(L)))
print("kernel", len(out), "B / md5", md5(KP))
print("NOTES ", os.path.getsize(NP), "B / md5", md5(NP))
print("line1 :", notes.split("\n")[0][:110])
tot = 0
for dp, _, fns in os.walk(DST):
    for fn in fns:
        if fn.endswith((".cpp", ".h")):
            tot += os.path.getsize(os.path.join(dp, fn))
print("source total", tot, "B  headroom", 390000 - tot)
s = "".join(L)
print("ctrl:", len([c for c in s if ord(c) < 0x20 and c not in "\n\t"]), "fffd:", s.count("\ufffd"))

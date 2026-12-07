"""v2530-nocsrarm: delete the entire provably-unexecuted RadiusGlobalCSR arm.

Evidence the arm never runs on any judge cell:
  * every output-row write inside the function is at L5478 or later, i.e. INSIDE
    the grid loop at L4942;
  * v2526 inserted an unconditional `continue;` at L5146 (inside that loop) and
    still scored 8/8 Pass with precision_ratio 1 on all cells.
  => if the loop ran at all, that cell's rows would be unwritten and precision
     would collapse. It did not.

So the arm is dead weight. Removing it compresses the body by ~26 % of source and
whatever binary the four specialisations emitted. The fallback path is a correct
implementation (that is precisely why the eight cells pass today).

Pre-registered reading:
  * c1/c7/c8 at least one dropping >= 0.30 us -> dead-code body tax is real
  * all eight cells moving < 0.15 us  -> the 0.005 us/KB dead-code law does not
    apply in the removal direction; record as a neutral instrument, not a win
"""
import hashlib
import os
import shutil

ROOT = r"D:\cann_gcc_2026_mfg"
SRC = os.path.join(ROOT, "ops", "radius", "v2523-c4dbl")
DST = os.path.join(ROOT, "ops", "radius", "v2530-nocsrarm")

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST, ignore=shutil.ignore_patterns("__pycache__"))

KP = os.path.join(DST, "op_kernel", "radius.cpp")
raw = open(KP, "rb").read()
assert b"\r\n" not in raw
text = raw.decode("utf-8")
L = text.split("\n")
n0 = len(L)

# ---- assert every boundary by exact text (1-based line numbers) ----
def at(n, must):
    got = L[n - 1]
    assert must in got, "L%d expected %r, got %r" % (n, must, got[:120])

at(4209, "template <int DD, bool FP16, class SyncFn>")
at(4210, "bool RadiusGlobalCSR(const RadiusCoreArgs &a, SyncFn syncAll) {")
at(5773, "return true;")
at(5774, "}")
at(5776, "#ifdef RADIUS_CPU_SHIM")
at(5777, "template bool RadiusGlobalCSR<2, false, RadiusCsrNoSync>")
at(5780, "template bool RadiusGlobalCSR<3, true,  RadiusCsrNoSync>")
at(5781, "#endif")
at(5884, "if constexpr (!SMALL_US && USE_CSR) {")
at(5889, "RadiusGlobalCSR<2, false>(args_, DevSyncAll{})")
at(5903, "}")
at(5904, "if (off == 0 && (kk & 7) == 0) {")

# ---- delete bottom-up so indices stay valid ----
NOTE = [
    "",
    "    // ===== [v2530 · NOCSRARM] 死臂已整体删除（本包唯一变量）=====",
    "    //   `RadiusGlobalCSR`（原 L4209-5774，1 566 行）+ 4 条显式实例化（原 L5776-5781）",
    "    //   + `Process()` 里的派发块（原 L5884-5903）全部删除。",
    "    //   证据：该函数内**全部**输出行写都在格循环（原 L4942）之后的 L5478+；",
    "    //   `v2526` 在循环内插无条件 `continue;` 仍 8/8 Pass、精度全 1 ⇒ 循环从未执行。",
    "    //   ⇒ 这是纯死重量，删它不动任何语义；降级臂本来就是正确实现（八格今天就走它）。",
    "    //   预期收益只可能来自代码体积/取指，按 `ustax` 的死码价 0.005 µs/格·KB 估。",
    "",
]

del L[5884 - 1:5903]          # dispatch block
del L[5776 - 1:5781]          # explicit instantiations (whole #ifdef block)
L[5884 - 1 - 20 - 6:5884 - 1 - 20 - 6] = []  # placeholder no-op for clarity
del L[4209 - 1:5774]          # template line + whole function body
# insert the tombstone where the function used to be
L[4209 - 1:4209 - 1] = NOTE

out = "\n".join(L).encode("utf-8")
assert b"\r" not in out
assert b"\xef\xbb\xbf" not in out[:3]
# comments may still name the arm (kept as provenance); no CALL or instantiation may
assert b"RadiusGlobalCSR<" not in out, "a template reference to the deleted arm survived"
assert b"RadiusGlobalCSR(" not in out, "a call to the deleted arm survived"
open(KP, "wb").write(out)

NP = os.path.join(DST, "NOTES.md")
nt = open(NP, "rb").read().decode("utf-8").replace("\r\n", "\n")
nl = nt.index("\n") if "\n" in nt else len(nt)
head = ("# v2530-nocsrarm —— 删掉对整个判题格从未执行的 `RadiusGlobalCSR` 死臂（1 566 行 + 4 实例化 + 派发块），"
        "压缩机身；唯一可能收益是代码体积/取指\n")
notes = head + nt[nl + 1:]
open(NP, "wb").write(notes.encode("utf-8"))


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


print("lines %d -> %d  (-%d, %.1f%%)" % (n0, len(L), n0 - len(L), 100.0 * (n0 - len(L)) / n0))
print("kernel", len(out), "B / md5", md5(KP))
print("NOTES ", os.path.getsize(NP), "B / md5", md5(NP))
print("line1 :", notes.split("\n")[0][:110])
tot = 0
for dp, _, fns in os.walk(DST):
    for fn in fns:
        if fn.endswith((".cpp", ".h")):
            tot += os.path.getsize(os.path.join(dp, fn))
print("source total", tot, "B  headroom", 390000 - tot)
ctrl = [c for c in "".join(L) if ord(c) < 0x20 and c not in "\n\t"]
print("ctrl chars:", len(ctrl), " fffd:", "".join(L).count("\ufffd"))

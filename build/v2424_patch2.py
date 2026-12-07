# -*- coding: utf-8 -*-
"""v2424 patch 2: move the phase self-proof to namespace scope, C++11-compatible.

The first attempt put a `static_assert` inside the function template body, guarded by
`__cplusplus >= 201402L`. The suite compiled at -std=c++17 and still passed 34/34, i.e.
the assert was never evaluated (deferred inside the template body) -- a dormant gate.
This patch replaces it with a namespace-scope, C++11-only recursion proof that must be
evaluated at compile time, and uses the closed form (doubling = 24-word period).
"""
import hashlib
import pathlib
import sys

P = pathlib.Path(__file__).resolve().parent.parent / "ops" / "radius" / "v2424-uspipe-fix" / "op_kernel" / "radius.cpp"

START = "#if defined(__cplusplus) && (__cplusplus >= 201402L)\n"
END = 'static_assert((24u % 3u) == 0u, "v2424: 种子字数必须是周期 3 的整数倍");\n#endif\n'

ANCHOR = """#ifdef RADIUS_HAVE_VEC
template <int DD, bool FP16>
__aicore__ inline bool RadiusSmallDirect("""

PROOF = """#ifdef RADIUS_HAVE_VEC
// ===== [v2424] 周期 3 掩码相位自证（命名空间作用域 ⇒ 必被求值；纯编译期，零运行时成本）=====
//   ① 参考位流：word k 的 bit b 置位 <=> ((32k + b) % 3 == p)。
//   ② 实际铺设：24 字种子 mw[(k+p)%3]，再按 w = 24 -> 48 -> 96 整块倍长到 192 字。
//      整块倍长的结果**恒等于种子的 24 字周期**（每轮把已铺前缀原样复制一遍）
//      ⇒ 只需证  mwWord(k % 24, p) == refWord(k, p)  对 p<3、k<192 全成立。
//   ③ 用 C++11 递归写（不用 constexpr 循环）⇒ 任何 -std 下都会被求值，不会被优化掉。
namespace v2424mk {
constexpr uint32_t mwBank(uint32_t r) {
    return (r == 0u) ? 0x49249249u : ((r == 1u) ? 0x92492492u : 0x24924924u);
}
constexpr uint32_t mwWord(uint32_t k, uint32_t p) { return mwBank((k + p) % 3u); }
constexpr uint32_t refBits(uint32_t k, uint32_t p, uint32_t b) {
    return (b == 32u) ? 0u
         : ((((((32u * k) + b) % 3u) == p) ? (1u << b) : 0u) | refBits(k, p, b + 1u));
}
constexpr uint32_t refWord(uint32_t k, uint32_t p) { return refBits(k, p, 0u); }
constexpr bool chkWords(uint32_t p, uint32_t k) {
    return (k == 192u) ? true : ((mwWord(k % 24u, p) == refWord(k, p)) && chkWords(p, k + 1u));
}
constexpr bool chkPlanes(uint32_t p) {
    return (p == 3u) ? true : (chkWords(p, 0u) && chkPlanes(p + 1u));
}
}  // namespace v2424mk
static_assert(v2424mk::chkPlanes(0u), "v2424: 周期 3 掩码种子/倍长相位自证失败");
static_assert((192u % 24u) == 0u, "v2424: 铺满长度必须是种子字数的整数倍");
static_assert((24u % 3u) == 0u, "v2424: 种子字数必须是周期 3 的整数倍");
template <int DD, bool FP16>
__aicore__ inline bool RadiusSmallDirect("""


def md5(p):
    return hashlib.md5(pathlib.Path(p).read_bytes()).hexdigest()


def main():
    text = P.read_bytes().decode("utf-8")
    i = text.find(START)
    j = text.find(END)
    if i < 0 or j < 0 or j < i:
        print(f"ABORT: markers not found (i={i}, j={j})")
        return 2
    end = j + len(END)
    removed = text[i:end]
    if "struct V2424Chk" not in removed:
        print("ABORT: removal span does not contain the old check")
        return 3
    text = text[:i] + text[end:]

    n = text.count(ANCHOR)
    if n != 1:
        print(f"ABORT: anchor occurs {n} times")
        return 4
    text = text.replace(ANCHOR, PROOF, 1)

    if "\r" in text:
        print("ABORT: CR present")
        return 5
    if [c for c in text if ord(c) < 0x20 and c not in "\n\t"]:
        print("ABORT: control chars")
        return 6
    if "V2424Chk" in text:
        print("ABORT: old check still present")
        return 7

    P.write_bytes(text.encode("utf-8"))
    print(f"patched {P.name}: {len(text.encode('utf-8'))} B, md5 {md5(P)}")
    print(f"lines = {text.count(chr(10))}")
    for tag in ("v2424mk::chkPlanes", "mwWord", "uint32_t mkW", "w < mkW"):
        print(f"  occurrences of {tag!r} = {text.count(tag)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

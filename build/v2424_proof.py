# -*- coding: utf-8 -*-
"""v2424 mask phase self-proof (v2, matches the namespace-scope C++11 kernel form).

(a) exhaustively compares the 24-word seed + doubling expansion against the reference
    bit stream for all 3 planes x 192 words;
(b) compiles the SAME namespace-scope constexpr proof with -std=c++11 and -std=c++17,
    plus a deliberately phase-swapped variant, to prove the assert is live;
(c) prints runtime word count / Adds rounds for n = 448 and n = 2048.
"""
import pathlib
import subprocess
import sys
import tempfile

MW = (0x49249249, 0x92492492, 0x24924924)
SEEDW, CAP = 24, 192


def ref_word(k, p):
    w = 0
    for b in range(32):
        if (32 * k + b) % 3 == p:
            w |= 1 << b
    return w


def expand(seed):
    cur, w = list(seed), SEEDW
    while w < CAP:
        cur.extend(cur[:w])
        w *= 2
    return cur


def check(phase_swap=False):
    for p in range(3):
        seed = [MW[(k + p) % 3] for k in range(SEEDW)] if not phase_swap \
            else [MW[(k - p) % 3] for k in range(SEEDW)]
        full = expand(seed)
        for k in range(CAP):
            if full[k] != ref_word(k, p):
                return (p, k, hex(full[k]), hex(ref_word(k, p)))
    return None


def mkW_for(n, d=3):
    need = (n * d + 31) >> 5
    w, rounds = SEEDW, 0
    x = SEEDW
    while w < need and w < CAP:
        w <<= 1
    while x < w:
        rounds += 1
        x <<= 1
    return need, min(w, CAP), rounds


CPP = r"""
#include <cstdint>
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
constexpr bool chkBad(uint32_t p, uint32_t k) {   // 错相位：x/z 平面互换
    return (k == 192u) ? true
         : ((mwBank(((k % 24u) + (3u - p) % 3u) % 3u) == refWord(k, p)) && chkBad(p, k + 1u));
}
}  // namespace v2424mk
static_assert(v2424mk::chkPlanes(0u), "phase self-check MUST pass");
#ifdef WANT_BAD_PROOF
static_assert(v2424mk::chkBad(1u, 0u), "expected to fire");
#endif
int main() { return v2424mk::chkPlanes(0u) ? 0 : 1; }
"""


def main():
    ok = True
    print("=== (a) 全量相位自证：3 平面 x 192 字，逐 bit 对参考位流 ===")
    good = check()
    swapped = check(phase_swap=True)
    print(f"  correct seed  : {'PASS' if good is None else 'FAIL ' + str(good)}")
    print(f"  swapped seed  : {'PASS(BAD!)' if swapped is None else 'FAIL as expected ' + str(swapped)}")
    ok = (good is None) and (swapped is not None)

    print("=== (b) 同一段 constexpr 实编（证明 static_assert 是活门，不是空门）===")
    with tempfile.TemporaryDirectory() as td:
        d = pathlib.Path(td)
        src = d / "chk.cpp"
        src.write_text(CPP, encoding="utf-8", newline="\n")
        for std in ("c++11", "c++17"):
            r = subprocess.run(["g++", f"-std={std}", "-o", str(d / "g.exe"), str(src)],
                               capture_output=True, text=True)
            print(f"  {std} correct -> exit {r.returncode} (0 = 断言通过)")
            if r.returncode != 0:
                print(r.stderr[-800:])
                ok = False
            rn = subprocess.run(["g++", f"-std={std}", "-x", "c++", "-fsyntax-only",
                                 "-DWANT_BAD_PROOF", str(src)], capture_output=True, text=True)
            fired = (rn.returncode != 0) and ("phase self-check" not in rn.stderr)
            print(f"  {std} swapped -> exit {rn.returncode} (非 0 且炸在错相位断言 = 活门)")
            ok = ok and fired

    print("=== (c) 运行时铺装字数 / Adds 轮数（按 kernel 里的算法）===")
    print(f"  {'n':>6} {'nd3=3n':>8} {'need':>5} {'mkW':>5} {'轮/平面':>7} {'Adds':>5} {'SetValue':>9}")
    for n in (448, 2048):
        need, w, rounds = mkW_for(n)
        print(f"  {n:6d} {3*n:8d} {need:5d} {w:5d} {rounds:7d} {3*rounds:5d} {3*SEEDW:9d}")
    print("  (v2360 恒 192 字/3 轮/9 Adds；v2424 在 n=448 上 48 字/1 轮/3 Adds)")

    print("=== (d) 倍长闭式：expansion[k] == seed[k % 24]（故运行时前缀也被覆盖）===")
    for n in (448, 2048):
        _, w, _ = mkW_for(n)
        for p in range(3):
            seed = [MW[(k + p) % 3] for k in range(SEEDW)]
            full = expand(seed)
            assert all(full[k] == seed[k % SEEDW] for k in range(CAP))
        print(f"  n={n:4d} mkW={w:3d}: periodic + prefix invariant OK (3 planes)")

    print(f"\nRESULT: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

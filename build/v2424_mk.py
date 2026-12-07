# -*- coding: utf-8 -*-
"""Build ops/radius/v2424-uspipe-fix from v2360-uspipe.

Single variable: the period-3 GatherMask mask is expanded to a RUNTIME-computed
word count (need = ceil(nvu*DD/32), grown 24 -> 48 -> ... from a 24-word seed,
capped at 192) instead of always being expanded to a fixed 192 words.
Plus a compile-time (zero-runtime-cost) phase self-proof over all 3 planes x 192 words.
"""
import hashlib
import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "ops" / "radius" / "v2360-uspipe"
DST = ROOT / "ops" / "radius" / "v2424-uspipe-fix"

OLD_A = """    if constexpr (DD == 3) {
        const uint32_t mw[3] = {0x49249249u, 0x92492492u, 0x24924924u};
        for (int32_t p = 0; p < 3; ++p) {
            for (int32_t k = 0; k < 24; ++k) {
                m3.SetValue((uint32_t)(p * 192 + k), mw[(uint32_t)((k + p) % 3)]);
            }
        }
    }
"""

NEW_A = """    //   ===== [v2424] 掩码铺装长度改由运行时算（不再写死 192 字）=====
    //   需要的最小字数 need = ceil(nvu*DD / 32)；从 24 字种子按 2 的幂倍长到 >= need，
    //   上限 192 字（oM3 仅有 3*192 字）。n=448 => need=42 => 铺 48 字（1 轮）；
    //   n=2048 => need=192 => 铺 192 字（3 轮）。种子恒 24 字
    //   （24 % 3 == 0 且 24*4 = 96 B = 3 个 32 B ⇒ 可整块倍长且满足 32 B 落盘）。
    uint32_t mkW = 0u;                                   // 本核实际铺到的字数/平面（0 = 不用掩码）
    (void)mkW;
    if constexpr (DD == 3) {
#if defined(__cplusplus) && (__cplusplus >= 201402L)
        //   相位自证（编译期，零运行时成本）：把「24 字种子 + 倍长」逐字铺到 192 字，
        //   再与参考位流「word k 的 bit b = ((32k + b) % 3 == p)」逐 bit 比对，
        //   3 个平面 × 192 字**全比**（不是只看前 24 字）。
        struct V2424Chk {
            static constexpr uint32_t Mw(uint32_t k, uint32_t p) {
                return (((k + p) % 3u) == 0u) ? 0x49249249u
                     : ((((k + p) % 3u) == 1u) ? 0x92492492u : 0x24924924u);
            }
            static constexpr bool Ok() {
                for (uint32_t p = 0u; p < 3u; ++p) {
                    uint32_t cur[192];
                    for (uint32_t k = 0u; k < 24u; ++k) { cur[k] = Mw(k, p); }
                    for (uint32_t w = 24u; w < 192u; w <<= 1u) {
                        for (uint32_t k = 0u; k < w; ++k) { cur[w + k] = cur[k]; }
                    }
                    for (uint32_t k = 0u; k < 192u; ++k) {
                        uint32_t ref = 0u;
                        for (uint32_t b = 0u; b < 32u; ++b) {
                            if ((((32u * k) + b) % 3u) == p) { ref |= (1u << b); }
                        }
                        if (cur[k] != ref) { return false; }
                    }
                }
                return true;
            }
        };
        static_assert(V2424Chk::Ok(), "v2424: 周期 3 掩码种子/倍长相位自证失败");
        static_assert((192u % 24u) == 0u, "v2424: 铺满长度必须是种子字数的整数倍");
        static_assert((24u % 3u) == 0u, "v2424: 种子字数必须是周期 3 的整数倍");
#endif
        const uint32_t need = ((((uint32_t)nvu * (uint32_t)DD) + 31u) >> 5u);
        mkW = 24u;
        while ((mkW < need) && (mkW < 192u)) { mkW <<= 1u; }
        if (mkW > 192u) { mkW = 192u; }
        const uint32_t mw[3] = {0x49249249u, 0x92492492u, 0x24924924u};
        for (int32_t p = 0; p < 3; ++p) {
            for (int32_t k = 0; k < 24; ++k) {
                m3.SetValue((uint32_t)(p * 192 + k), mw[(uint32_t)((k + p) % 3)]);
            }
        }
    }
"""

OLD_B = """            for (uint32_t w = 24u; w < 192u; w <<= 1) {
                Adds(mi[base + w], mi[base], (int32_t)0, (int32_t)w);
                PipeBarrier<PIPE_V>();
            }
"""

NEW_B = """            for (uint32_t w = 24u; w < mkW; w <<= 1) {
                Adds(mi[base + w], mi[base], (int32_t)0, (int32_t)w);
                PipeBarrier<PIPE_V>();
            }
"""


def md5(p: pathlib.Path) -> str:
    return hashlib.md5(p.read_bytes()).hexdigest()


def main() -> int:
    if DST.exists():
        print(f"REFUSE: {DST} already exists")
        return 2
    shutil.copytree(SRC, DST)

    k = DST / "op_kernel" / "radius.cpp"
    text = k.read_bytes().decode("utf-8")

    for name, old in (("A", OLD_A), ("B", OLD_B)):
        n = text.count(old)
        if n != 1:
            print(f"ABORT: anchor {name} occurs {n} times (need exactly 1)")
            return 3

    text = text.replace(OLD_A, NEW_A, 1)
    text = text.replace(OLD_B, NEW_B, 1)

    # encoding hygiene: LF only, no BOM, no control chars
    if "\r" in text:
        print("ABORT: CR present")
        return 4
    bad = [c for c in text if ord(c) < 0x20 and c not in "\n\t"]
    if bad:
        print(f"ABORT: control chars {bad[:5]}")
        return 5

    k.write_bytes(text.encode("utf-8"))

    # forbidden constructs
    if "PRINTF" in text or "getenv" in text:
        print("ABORT: PRINTF/getenv")
        return 6

    files = sorted(p for p in DST.rglob("*") if p.suffix in (".cpp", ".h"))
    tot = 0
    for p in files:
        rel = p.relative_to(DST)
        b = p.stat().st_size
        tot += b
        same = ""
        sp = SRC / rel
        if sp.exists() and md5(sp) == md5(p):
            same = "  == v2360"
        print(f"{str(rel):32s} {b:7d} B  {md5(p)}{same}")
    print(f"TOTAL 4-file bytes = {tot}  (limit 390000, headroom {390000 - tot})")

    kern = (DST / "op_kernel" / "radius.cpp").read_bytes().decode("utf-8")
    print(f"lines kernel = {kern.count(chr(10))}")
    print(f"mkW occurrences = {kern.count('mkW')}")
    print(f"SetValue(p*192+k) occurrences = {kern.count('m3.SetValue')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

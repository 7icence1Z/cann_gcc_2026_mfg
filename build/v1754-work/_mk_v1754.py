# -*- coding: utf-8 -*-
"""v1754-gmask-combo 生成器：把 v1460-gmask 的「GatherMask 用户掩码解交错」逐字节合入 v1752。

做法：**全部插入/替换文本都从 v1460 的交付字节里原样切片**（不手抄），
只在 v1752 上用唯一锚点定位。唯一的手写偏差是两条过时行号引用（见 NOTES §2）。

跑法：python -X utf8 -B build\\v1754-work\\_mk_v1754.py [--dry]
"""
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
V1460 = ROOT / "ops/radius/v1460-gmask/op_kernel/radius.cpp"
V1752 = ROOT / "ops/radius/v1752-c6wslot-c4grid10x8/op_kernel/radius.cpp"
OUT = ROOT / "ops/radius/v1754-gmask-combo/op_kernel/radius.cpp"


def read_text(p):
    raw = p.read_bytes()
    assert b"\r\n" not in raw, f"{p}: CRLF"
    return raw.decode("utf-8")


def slice_between(t, start_marker, end_marker, keep_end=True):
    """从 start_marker 起、到 end_marker（含）止，返回唯一命中的片段。"""
    n = t.count(start_marker)
    assert n == 1, f"marker {start_marker!r} hits {n}"
    i = t.index(start_marker)
    j = t.index(end_marker, i)
    return t[i:(j + len(end_marker))] if keep_end else t[i:j]


def main():
    dry = "--dry" in sys.argv
    t14 = read_text(V1460)
    t75 = read_text(V1752)
    print(f"v1460 {len(t14)} chars / v1752 {len(t75)} chars")

    # ---------------- 供体片段（逐字节取自 v1460） ----------------
    D_planes = slice_between(
        t14,
        "    // [v1460] 三张平面各**多留 64 个 float 槽**",
        "    const uint32_t oC2  = cur; cur = ((cur + (uint32_t)((DD == 3 ? (NB + 64) : 1) * 4) + 63u) & ~63u);\n",
    )
    D_msk = slice_between(
        t14,
        "    // [v1460] 解交错掩码槽：DD 张位图**连排**",
        "    const uint32_t oMSK  = cur; cur = ((cur + (uint32_t)(NRC_GM_PLANE ? 0 : (DD * nwtot * 4)) + 63u) & ~63u);\n",
    )
    D_pmsk = slice_between(
        t14,
        "    // [v1460] 解交错掩码（DD 张连排；详见造掩码段）",
        "    LocalTensor<int32_t> pmsk(TPosition::VECCALC, oMSK, (uint32_t)(DD * nwtot));\n",
    )
    D_build = slice_between(
        t14,
        "    // ===== [v1460 · 本包唯一变量] 解交错掩码：每 DD 个 float 取同一张平面 =====\n",
        "#endif\n",
    )
    D_gather = slice_between(
        t14,
        "            // ===== [v1460 · 本包唯一变量] 三（两）处 `Gather(cN, raw, ix, off, nvu)`",
        "                (void)rsv;\n            }\n",
    )
    D_poison_line = slice_between(
        t14,
        "            //     `Gather(cN, raw, ix, off, nvu)` 覆盖 `[0, nvu)`（v1460 起改为",
        "）；\n",
    )
    for name, s in [("planes", D_planes), ("msk", D_msk), ("pmsk", D_pmsk),
                    ("build", D_build), ("gather", D_gather), ("poison", D_poison_line)]:
        print(f"  donor {name:7s} {len(s):5d} chars / {s.count(chr(10)):3d} lines")

    out = t75

    def sub1(old, new, tag):
        nonlocal out
        n = out.count(old)
        assert n == 1, f"[{tag}] anchor hits {n}"
        out = out.replace(old, new, 1)
        print(f"  [ok] {tag}: +{len(new) - len(old):+d} chars")

    # 1) UB 三张平面 +64 槽
    old1 = (
        "    const uint32_t oC0  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);\n"
        "    const uint32_t oC1  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);\n"
        "    const uint32_t oC2  = cur; cur = ((cur + (uint32_t)((DD == 3 ? NB : 1) * 4) + 63u) & ~63u);\n"
    )
    sub1(old1, D_planes, "1/planes+64")

    # 2) 掩码槽 oMSK + nwtot（紧跟 oQFL，before ubEnd）
    old2 = "    const uint32_t ubEnd = cur;\n"
    sub1(old2, D_msk + old2, "2/oMSK")

    # 3) pmsk 张量声明
    old3 = "    LocalTensor<half>     rawH(TPosition::VECCALC, oRAWH, (uint32_t)((FP16 && !NRC_GM_PLANE) ? (NB * DD) : 1));\n"
    sub1(old3, old3 + D_pmsk, "3/pmsk")

    # 4) 一次性造掩码（MTE2 前移之后、第一次 WaitFlag<MTE2_V> 之前）
    old4 = (
        "    // 布局：`oIX` 槽位（NB*4 B）**保留不删**（基线 v355 的同一条理由：动布局会一次性改变所有槽地址）。\n"
        "\n"
        "    for (int64_t qbase = qs0; qbase < qs1; qbase += QM) {\n"
    )
    new4 = (
        "    // 布局：`oIX` 槽位（NB*4 B）**保留不删**（基线 v355 的同一条理由：动布局会一次性改变所有槽地址）。\n"
        "\n"
        + D_build + "\n"
        "    for (int64_t qbase = qs0; qbase < qs1; qbase += QM) {\n"
    )
    sub1(old4, new4, "4/build-mask")

    # 5) 三处 Gather → GatherMask
    old5 = (
        "            Gather(c0, raw, ix, 0u, nvu);\n"
        "            Gather(c1, raw, ix, 4u, nvu);\n"
        "            if (DD == 3) { Gather(c2, raw, ix, 8u, nvu); }\n"
    )
    sub1(old5, D_gather, "5/gather->gathermask")

    # 6) 投毒段那句注释的同步（v1460 已改口径）
    old6 = "            //     `Gather(cN, raw, ix, off, nvu)` 覆盖 `[0, nvu)`；\n"
    sub1(old6, D_poison_line, "6/poison-comment")

    # 7) 过时行号引用 → 改成不随行号漂移的锚点（唯一的手写偏差，共 3 处，语义零改动）
    for old, new, tag in [
        ("本函数 L1277 的 `GatherMask(..., mk8, ..., nvu)`", "本函数命中压实处的 `GatherMask(..., mk8, ..., nvu)`", "7a/line-num"),
        ("    //   两张表的读点只有 `Gather(...,nvu)`（L1121-1123，拆平面）与 `GatherMask(...,nvu)`（L1170，命中压实）",
         "    //   表的读点恒定只剩 `GatherMask(...,nvu)`（命中压实，src = 字节偏移表 `ix`）", "7b/line-num+ix-consumer"),
        ("调用形态逐字对照本函数 L1277 的 `GatherMask(sel, ix, mk8, true, nvu, {1,1,0,0}, selv)`",
         "调用形态逐字对照本函数命中压实处的 `GatherMask(sel, ix, mk8, true, nvu, {1,1,0,0}, selv)`", "7c/line-num"),
    ]:
        if out.count(old) == 1:
            sub1(old, new, tag)
        else:
            print(f"  [skip] {tag}: hits {out.count(old)} (v1752 无此行号引用)")

    # ---------------- 体检 ----------------
    assert "\r" not in out, "CR"
    bad = [c for c in out if ord(c) < 0x20 and c not in "\n\t"]
    assert not bad, f"control chars {bad[:5]}"
    # AICore 禁：float 从无符号表达式强转
    import re
    m = re.findall(r"\(float\)\s*\(\s*[A-Za-z_]\w*\s*[\)\*+\-/]", out)
    float_u = [(i + 1, ln) for i, ln in enumerate(out.split("\n"))
               if re.search(r"\(float\)\s*\(", ln) and "int32_t" not in ln]
    print(f"  (float)( non-int32 casts: {len(float_u)} -> {float_u[:4]}")
    print(f"  lines={out.count(chr(10))} bytes={len(out.encode('utf-8'))}")

    if dry:
        print("DRY: not written")
        return 0
    OUT.write_bytes(out.encode("utf-8"))
    raw = OUT.read_bytes()
    assert b"\r\n" not in raw and b"\r" not in raw
    print(f"WROTE {OUT}  {len(raw)} B")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

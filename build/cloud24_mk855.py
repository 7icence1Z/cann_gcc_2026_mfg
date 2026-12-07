# -*- coding: utf-8 -*-
"""v855-gateB：把 v848 的 A/B 双 gate 假说**只留 B 组**（位型数组形态），删掉 A 组。

本包是 `v854-gateA` 的镜像，**为 v854 万一 WA 预先备好**：
  · v854 8/8 Pass ⇒ A 组就是真的那组，B 是死重，v854 定型（+体积 +一条少算的 `WholeReduceMax`），本包作废。
  · v854 任一格 WA ⇒ **B 组才是真的**，A 是死重 ⇒ 立刻改发本包（同样 −体积、同样少算一条 `WholeReduceMax`）。

做法：把 A 组那行 `WholeReduceMax(gg[gb], tt, uint64_t(64), (uint8_t)VEC_REP, 1, 1, 8);`
换成 B 形态 `WholeReduceMax(gg[gb], tt, m64, (int32_t)VEC_REP, 1, 1, 8);`（`m64` 提前构造），
并删掉原来 `gg[gb + 128]` 上的那一次调用与 `g10/g18` 两次读。
落点仍保留 **步长 2 与步长 8** 两个（那是第二个未知，两个包都不赌它）。

血统 `v848-clamp-gridpair`（今晚最好、体积最小的机制包）。
"""
import hashlib
import pathlib
import shutil

NAME = "v855-gateB"
SRC = "v848-clamp-gridpair"

A_OLD1 = """                // A 组：pinv_pipeline.h:344 的**计数形态**标量 mask（逐字同构）
                WholeReduceMax(gg[gb], tt, uint64_t(64), (uint8_t)VEC_REP, 1, 1, 8);
"""
A_OLD2 = """                // A 组：pinv_pipeline.h:344 的**计数形态**标量 mask
                WholeReduceMax(gg[gb], tt, uint64_t(64), (uint8_t)VEC_REP, 1, 1, 8);
"""
A_NEW = """                // [v855] **只留 B 组**（v133 真机跑过的位型数组 mask），删掉 pinv 的计数形态 A 组。
"""
B_OLD = """                // B 组：v133 真机跑过的**位型数组** mask
                uint64_t m64[2] = { ~0ull, 0ull };
                WholeReduceMax(gg[gb + 128], tt, m64, (int32_t)VEC_REP, 1, 1, 8);
"""
B_NEW = """                uint64_t m64[2] = { ~0ull, 0ull };
                WholeReduceMax(gg[gb], tt, m64, (int32_t)VEC_REP, 1, 1, 8);
"""

R_OLD = """                    const float g10 = gg.GetValue((uint32_t)(gb + 128 + rb * 2));
                    const float g18 = gg.GetValue((uint32_t)(gb + 128 + rb * 8));
                    if (g00 <= 0.0f && g08 <= 0.0f && g10 <= 0.0f && g18 <= 0.0f) { continue; }"""
R_NEW = """                    if (g00 <= 0.0f && g08 <= 0.0f) { continue; }"""


def main():
    src = pathlib.Path("ops/radius") / SRC
    dst = pathlib.Path("ops/radius") / NAME
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    text = raw.decode("utf-8")
    for old, new, want in ((A_OLD1, A_NEW, 1), (A_OLD2, A_NEW, 1), (B_OLD, B_NEW, 2), (R_OLD, R_NEW, 2)):
        assert text.count(old) == want, (text.count(old), want, old.splitlines()[0])
        text = text.replace(old, new)
    out = text.encode("utf-8")
    assert b"\r\n" not in out
    assert out.count(b"WholeReduceMax") == raw.count(b"WholeReduceMax") - 2
    kp.write_bytes(out)
    md5 = hashlib.md5(out).hexdigest().upper()
    (dst / "NOTES.md").write_text(f"""# {NAME}

**A/B 双 gate 假说只留 B 组（位型数组形态），删掉 A 组（计数形态）。`v854-gateA` 的镜像备胎。**

## 指纹

- 血统 `ops/radius/{SRC}`（md5 `{hashlib.md5(raw).hexdigest().upper()}`，{len(raw)} B）
- 本包 md5 `{md5}`，{len(out)} B（**{len(out)-len(raw):+d} B**）
- 生成 `build/cloud24_mk855.py`
- 改动点：`RadiusVecGateScan`（v848 L641-645 / L659-661）与 `RadiusVecGateScanHalf`（L830-833 / L847-849），各一份。

## 何时发本包

- **只在 `v854-gateA` 出现 WA 时发**（⇒ 证明 B 组是真的、A 组是死重）。
- 若 `v854` 8/8 Pass ⇒ A 组是真的，本包作废（不要为了"两边都试"浪费一发）。

## 唯一变量

把「两组 gate 假说 OR」降成「B 组一组」，标量侧从 4 读 4 比降成 2 读 2 比。

## 预期与预登记判据（`[UNVERIFIED]`）

- 与 `v854-gateA` 完全同构：体积 −{(len(raw)-len(out))} B（按 `FACTS.md` §12.14 的 **−0.64 均分/KB** ⇒ +{(len(raw)-len(out))/1024*0.64:.2f} 均分），
  每组查询少 1 次 `WholeReduceMax`（c1/c2/c3/c7/c8 五格走这条路径），c3 预期 −2%~−6%。
- **兑现**：8/8 Pass、prec 全 1，c3 ≤ 71.7 µs 或均分 ≥ 33.0。
- **作废**：任一格 WA ⇒ 两种 mask 形态**都不是**单独可行（那只能说明它们是**互补**的，即真机某条路径只在部分 lane/落点上返回非零）
  ⇒ 这条线当场关死，两组必须同时保留，写进 FACTS。

## 门禁

`_suite_vec` 29/29、`_suite_cells` 8/8（shim 两种形态都有实现 ⇒ PASS 不能证明真机哪一组是真的）。
""", encoding="utf-8", newline="\n")
    print(f"{NAME} {len(out)} B ({len(out)-len(raw):+d}) md5 {md5}")


if __name__ == "__main__":
    main()

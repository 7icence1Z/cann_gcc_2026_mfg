# -*- coding: utf-8 -*-
"""cells 臂格数 `nc` 的纯常量扫描包（**零字节税**）。

## 为什么只打这个旋钮

今天两发复核了 AGENTS §0.7.5：**加代码就是税**。
`v799-dry`（+2750 B，整行 DMA 写回）在箱上稠密代理档 **−45%**，判题机却 **一次没触发**，
只把 µs 四格推出 **+4~6%**（c1 8.82→9.21 / c3 70.07→73.85 / c8 7.66→8.11），衍生均分 33.10 → 31.92。
⇒ 任何 +KB 的包先要交约 **−0.5 均分**的税；**只有纯常量或纯删除才可能净赚**（v648 是峰正因为它是 −27 B）。

`nc`（`radius.cpp` L2142）是 cells 臂的格数，**一个字面量**：
`const int nc = (a.n > 32768) ? 40 : 80;`
- 改它 **不增任何字节**（`80`→`120`/`160` 只是字符），也没有 UB 影响（每格 UB 占用与 `nc` 无关）；
- cells 臂是 c4/c5/c6 的主成本（v741 同炮 A/B：cells 636.3/312.7 vs grid 1302.2/908.1 ⇒ 2.05×/2.90×），
  所以它是**唯一同时满足「零税」和「打在活口上」**的旋钮；
- 已知两点：源码注释记录的偏好是 c4 喜 `nc=80`(655.4) / c5 喜 `nc=40`(317.1)，
  现行 `n>32768 ? 40 : 80` 恰给 c4=80、c5=40 ⇒ **在 {40,80} 里已各自最优**；本包试的是**格数更细**的邻域。
- `nc` 只由 `n` 分支 ⇒ `n<32768` 的 c4（n≈2e4）与 c6（n<8192）一起动，c5（n≈6e4）不动 ⇒ **c6b 必须同测**。

## 唯一变量

`radius.cpp` L2142 的 `: 80` → `: <N>`（本包 `N=120`）。内核其余逐字节不变，host/tiling 不变。

## 预登记判据

箱上 A/B/A（稠密代理 `ab24_c4_*_2`、稀疏 `_0.126`、`c6b`）：
- c4 稠密 **≥5% 快**且 c4 稀疏、`c6b` 都不慢 >2% ⇒ 值得发炮（纯常量，零税，判题兑现概率远高于 +KB 包）；
- 三档全在 ±2% ⇒ 格数不是灵敏度方向，`nc` 整族结案，写进 FACTS。

用法: python -X utf8 -B build/cloud24_mknc.py <N> <包名>
"""
import hashlib
import pathlib
import shutil
import sys

BASE = "v735-qcells-ncby-n"
KMD5_BASE = "DEDA94B5A45279914314F687E144A922"
OLD = "    const int nc = (a.n > 32768) ? 40 : 80;\n"


def main():
    n = sys.argv[1]
    new = sys.argv[2]
    assert n.isdigit() and int(n) != 80, n
    src = pathlib.Path(f"ops/radius/{BASE}")
    dst = pathlib.Path(f"ops/radius/{new}")
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    assert hashlib.md5(raw).hexdigest().upper() == KMD5_BASE
    text = raw.decode("utf-8")
    assert text.count(OLD) == 1, text.count(OLD)
    assert text.count("const int nc = ") == 1
    text = text.replace(OLD, f"    const int nc = (a.n > 32768) ? 40 : {n};\n", 1)
    out = text.encode("utf-8")
    assert b"\r\n" not in out
    kp.write_bytes(out)
    md5 = hashlib.md5(out).hexdigest().upper()
    (dst / "NOTES.md").write_text(
        __doc__.split("用法:")[0].replace('"""cells 臂格数', '# cells 臂格数') +
        f"\n## 落盘指纹\n\n- 血统：`{BASE}`（内核 md5 `{KMD5_BASE}`，160 736 B）\n"
        f"- 本包内核 md5 `{md5}`，{len(out)} B（**{len(out)-len(raw):+d} B**，与基线同长附近 ⇒ 零税）\n"
        f"- 唯一变量：`radius.cpp` L2142 `(a.n > 32768) ? 40 : 80` → `... : {n}`\n"
        "- 生成：`build/cloud24_mknc.py`；**未发**。\n",
        encoding="utf-8", newline="\n")
    print(f"{new} kernel {len(out)} B ({len(out)-len(raw):+d}) md5 {md5}")


if __name__ == "__main__":
    main()

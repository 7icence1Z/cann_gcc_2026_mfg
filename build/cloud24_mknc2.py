# -*- coding: utf-8 -*-
"""cells 臂格数 `nc` 的均衡常数包（零税）。

## 读数依据（箱上 48 AIV，`build/cloud24_ab3.py`，20 reps，全 PASS）

| 包 | `n<32768` 档的 nc | c4 稠密 r=2.0 | c4 稀疏 r=0.126 | c6b |
|---|---|---|---|---|
| v735 | 80 | 625.2 | 375.2 | 223.2 |
| `v804-nc120` | 120 | **872.6（+40%）** | **522.6（+39%）** | 223.4（0%） |

⇒ ① cells 臂成本**近似正比于格数**（建候选主导），c6 类形状与格数**无关**；
② 但箱 **48 核** / 判题机 **40 核**，`ceil(nc/48)` 与 `ceil(nc/40)` 的负载均衡不同 ——
   `nc=120` 在箱上要跑 3 轮/核、临界路径 3/2 ⇒ **+40% 里有一部分是负载不均伪信号**；
   源码注释「c4 喜 80(655.4) / 40 更差(714.7)」同样出自 48 核（`80→2 轮` vs `40→1 轮但 8 核空转`）。

## 本包做什么

把 `radius.cpp` L2142 `const int nc = (a.n > 32768) ? 40 : 80;` 换成**均衡常数**：

- `v808-nc48`：`nc = 48`（= 箱 48 AIV，**1 格/核、绝对均衡**）⇒ 干净地量「每格成本」，剔除负载不均；
- `v807-nc40`：`nc = 40`（= 判题机 40 核，1 格/核）⇒ 若判题口径成立，这是**可发的那个**。

纯字面量，不带任何新代码、不动 UB 槽位 ⇒ **零字节税**（`v808`/`v807` 都比基线短）。

## 预登记判据

- `v808-nc48` 在 c4 稠密上 **≥15% 快** ⇒ 「每格成本」主导成立 ⇒ `v807-nc40` 直接发炮（判题 40 核 1 格/核）；
- `v808` 与基线持平 ⇒ 格数不是灵敏轴（+40% 全是负载不均）⇒ `nc` 整族结案，写进 FACTS。

用法: python -X utf8 -B build/cloud24_mknc2.py
"""
import hashlib
import pathlib
import shutil

BASE = "v735-qcells-ncby-n"
KMD5_BASE = "DEDA94B5A45279914314F687E144A922"
OLD = "    const int nc = (a.n > 32768) ? 40 : 80;\n"

BODY = """# {name} —— cells 臂格数均衡常数（零税）

血统 `{base}`（内核 md5 `{kmd5}`，160 736 B）。

**唯一变量**：`op_kernel/radius.cpp` L2142
`const int nc = (a.n > 32768) ? 40 : 80;` → `const int nc = {val};`（八格统一）。

内核 md5 `{md5}`，{size} B（**{delta:+d} B**，纯字面量 ⇒ 零字节税、不动 UB 槽位）。

## 为什么只动这一个数字

箱上 A/B（48 AIV、20 reps、全 PASS、判题代理 fixture）：

| 包 | `n<32768` 档 nc | c4 稠密 r=2.0 | c4 稀疏 r=0.126 | `c6b` |
|---|---|---|---|---|
| v735 | 80 | 625.2 | 375.2 | 223.2 |
| `v804-nc120` | 120 | **872.6（+40%）** | **522.6（+39%）** | 223.4（0%） |

⇒ cells 臂成本**近似正比于格数**（建候选主导）；`c6` 类形状与格数无关。
但箱 **48 核**、判题机 **40 核**，`ceil(nc/48)` 与 `ceil(nc/40)` 不同 ⇒ `+40%` 含负载不均伪信号；
源码注释「c4 喜 80(655.4) / 40 更差(714.7)」也出自 48 核（`80→2 轮` vs `40→1 轮但 8 核空转`）。

本包取 `nc={val}`（{note}），
把「每格成本」从负载均衡里剥出来。

## 预登记判据

- `v808-nc48` 在 c4 稠密上 **≥15% 快** ⇒ 每格成本主导 ⇒ `v807-nc40` 发炮；
- 与基线持平 ⇒ 格数不是灵敏轴（+40% 全是负载不均）⇒ `nc` 整族结案，写进 FACTS。

## 状态

**未发**。
"""


def main():
    base = pathlib.Path(f"ops/radius/{BASE}")
    for val, name in ((48, "v808-nc48"), (40, "v807-nc40")):
        dst = pathlib.Path(f"ops/radius/{name}")
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(base, dst)
        kp = dst / "op_kernel" / "radius.cpp"
        raw = kp.read_bytes()
        assert hashlib.md5(raw).hexdigest().upper() == KMD5_BASE
        text = raw.decode("utf-8")
        assert text.count(OLD) == 1
        text = text.replace(OLD, f"    const int nc = {val};\n", 1)
        out = text.encode("utf-8")
        assert b"\r\n" not in out
        kp.write_bytes(out)
        md5 = hashlib.md5(out).hexdigest().upper()
        (dst / "NOTES.md").write_text(
            BODY.format(name=name, base=BASE, kmd5=KMD5_BASE, val=val, md5=md5,
                        size=len(out), delta=len(out) - len(raw),
                        note=("= 箱 48 AIV，1 格/核、绝对均衡" if val == 48 else "= 判题机 40 核，1 格/核")),
            encoding="utf-8", newline="\n")
        print(name, len(out), len(out) - len(raw), md5)


if __name__ == "__main__":
    main()

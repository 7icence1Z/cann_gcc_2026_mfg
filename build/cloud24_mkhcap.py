# -*- coding: utf-8 -*-
"""[v800-hcapN / v801-hmsM] **纯 host**：只改 `op_host/radius.cpp` 的 blockDim 钳位表，内核一字节不动。

## 为什么现在动 host

- `[判]` v737（内核 = v735，仅一支 armWorth 关）读数：c1 `8.823` / c2 `7.230` / c3 `70.067` /
  c4 `1302.940` / c5 `908.510` / c6 `414.880` / c7 `9.330` / c8 `7.660`。
  ⇒ µs 四格（c1/c2/c7/c8）离 `tbest`（5.130/4.527/5.197/4.660）最近，但它们的时间几乎全是
  **每核固定成本 + 派发税 t(B) = 3.55 + 0.121·B µs**（v578/v579 判题机实测）⇒ 这是**纯 host 旋钮**。
- `[码]` 现表（host L148-151）：`wide_axis = (n>=8192) || (m*k>=65536)`，`cap = wide_axis ? block_dim : 20`
  ⇒ µs 四格一律 B=20，而这张表**是 v589 用 v584 时代的内核量的**（当时的核内固定成本与现在差一个量级）。
- `[码]` v589 的原始证据（判题机，v584 内核）：c1 48→19.7/21.3、24→20.6、**16→17.66**；
  c7 48→15.7/14.2、24→17.6、**32→14.07**；c2 **8→8.49**；c8 **8→9.40**。
  ⇒ 方向结构（c1≈16、c7≈32、c2/c8≈8）与内核版本无关，但**具体值必须用当前内核重测**。

## 本批（全部内核 = v735 的 `1E4C94B33E72944ED468D35C0991F6EA`，逐字节）

- `v800-hcap8/12/16/24/32`：µs 档钳位 `20 → N`
- `v801-hms32/hms24`：ms 档（`wide_axis`）把 `block_dim` 再钳到 32 / 24（现在 = 判题机 AIV 数）

## 验收

箱上 A/B/A（同 run 可比），逐 fixture 只看 µs；`verify=PASS` 必须保持（host 只改核数，不该动语义）。
**判据**：µs 四格中任一格比 v735 同 run 快 ≥0.4 µs（≈+1 分）⇒ 值得打包发炮；ms 格同理看 ≥5%。

用法: python -X utf8 -B build/cloud24_mkhcap.py
"""
import hashlib
import pathlib
import shutil

BASE = "v735-qcells-ncby-n"
KMD5 = "DEDA94B5A45279914314F687E144A922"

MU = "    int32_t cap = wide_axis ? block_dim : 20;"
MS = "    int32_t cap = wide_axis ? block_dim : 20;"

CASES = []
for n in (8, 12, 16, 24, 32):
    CASES.append((f"v800-hcap{n}", MU, f"    int32_t cap = wide_axis ? block_dim : {n};",
                  f"µs 档钳位 20 → {n}"))
for m in (24, 32):
    CASES.append((f"v801-hms{m}", MS,
                  f"    int32_t cap = wide_axis ? (block_dim < {m} ? block_dim : {m}) : 20;",
                  f"ms 档再钳到 ≤ {m}")) 


def main():
    for new, old, repl, why in CASES:
        src = pathlib.Path(f"ops/radius/{BASE}")
        dst = pathlib.Path(f"ops/radius/{new}")
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst)
        hp = dst / "op_host" / "radius.cpp"
        kp = dst / "op_kernel" / "radius.cpp"
        raw_h = hp.read_bytes()
        assert kp.read_bytes() == (src / "op_kernel" / "radius.cpp").read_bytes()
        assert hashlib.md5(kp.read_bytes()).hexdigest().upper() == KMD5
        text = raw_h.decode("utf-8")
        assert text.count(old) == 1, text.count(old)
        text = text.replace(old, repl, 1)
        out = text.encode("utf-8")
        hp.write_bytes(out)
        assert kp.read_bytes() == (src / "op_kernel" / "radius.cpp").read_bytes()
        (dst / "NOTES.md").write_text(
            f"# {new}\n\n"
            f"- 血统：`{BASE}`；**内核 `op_kernel/radius.cpp` 与基线逐字节相同**（md5 `{KMD5}`，已断言）。"
            f"host 侧 `{len(out) - len(raw_h):+d} B`。\n"
            f"- **唯一变量**：`op_host/radius.cpp` 的 blockDim 钳位 —— {why}。\n"
            f"- 依据：`[判]` v737 八格读数（c1 8.823 / c2 7.230 / c3 70.067 / c4 1302.940 / c5 908.510 / "
            f"c6 414.880 / c7 9.330 / c8 7.660）+ `[判]` v578/v579 的派发税 `t(B)=3.55+0.121·B` ⇒ µs 四格的时间"
            f"主体是核唤醒，不是计算；现表的 20 是 v584 时代内核量出来的，必须用当前内核重测。\n"
            f"- 为什么不是已封方向：AGENTS §0.5 的 `[v577/v599 全压 20]` 是**一刀切**（ms 三格白丢一倍），"
            f"v616 修的是宽窄分档；本批是**在分档之内**逐格重标定这个常数，内核不变 ⇒ 不交体积税（纪律 ⑪）。\n"
            f"- 预登记判据：箱上 A/B/A，µs 格任一格同 run 快 ≥0.4 µs ⇒ 值得发炮；`verify` 必须仍 `PASS`。\n"
            f"- 未发（等真机 A/B）。\n",
            encoding="utf-8", newline="\n")
        print(f"{new} host {len(out) - len(raw_h):+d} B  kernel md5 {KMD5}")


if __name__ == "__main__":
    main()

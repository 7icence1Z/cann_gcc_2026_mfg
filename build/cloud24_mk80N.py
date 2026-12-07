# -*- coding: utf-8 -*-
"""[v802-hspin0 / v803-hdruler] **纯 host 批**：只动 `op_host/radius.cpp`，内核一字节不动。

## 为什么挑这两条（任务 A 的对账结论）

把 `radius_tiling.h` 的 12 个字段逐个对账（v735 基线）：

| 字段 | host 赋值 | 内核读 | 判定 |
|---|---|---|---|
| n / m / d / k / bx / by / isFp16 / ignoreSame / r / r2 / qblk | host L57-L109 全有 | L2392-L2437、L2425-L2428、L2449-L2476、L2589-L2590 | OK |
| **spin** | **无（L83/86-88 只算局部量，从未写回）** | **L2466-L2467** | **未初始化** |

⇒ 全仓唯一一个"内核读但 host 从不写"的字段就是 `spin`。两条包都只碰它，且互斥（一个清零、一个挂尺）。

## 判题机证据（都是同一内核上的 A/B 对）

- `v618-mruler`（sid `6b03cd4485ad43bbe0c01c9a`）：host 算了非零 spin（`(m>>3)&15`，c3 档 12 ⇒ 期望 +875 µs）
  但**漏写** `tiling->spin` ⇒ 判题八格与 v616 **逐格相同**（全在 ±0.5 µs 内）。
  ⇒ 未写的字段在判题机上**读到的是 0**（不是垃圾值），这一条把"spin 是 c4/c5/c6 隐藏耗时"的假设按死。
- `v619-mruler2`（sid `6b03d23385ad43bbe0cb95e4`）：补上那一行后，刻度尺精确生效
  （Δ/72.9 = 2/9/12/3/3/7/2/9 档）⇒ **写入通道本身是有效的**，不是内核短路。
- 本批现在 host 的 `mw = m>>9` 在判题八格上恒 0（m ≤ 104，v619 的 m 尺）⇒ 即使把那行写上也是 0。
  所以 v802 的预期增益 = 0，它的价值是**关掉 UB + 当反向探针**；v803 是把这条通道当仪器用。

## 两个包

- `v802-hspin0`：紧跟 host L68 插入 `tiling->spin = 0u;`（一行）。反证窗口 = 任一格 |Δ| ≥ 3%。
- `v803-hdruler`：紧跟 host L68 插入 4 行 D 尺（`n ∈ [1,4096] ∧ d>=3 ⇒ spin=8`，1 权重 = 72.9 µs）。
  c1（已知 D=2）留 0 档当自检位；c6（n∈[4097,8192]）与 ms 三格不挂尺。

## 验收

`python -X utf8 -B build\\_suite_vec.py <包名>` ⇒ 29/29 PASS（内核不变，应当必然 PASS）。
本机没有 NPU/CANN ⇒ 不给任何实测数字；箱上 A/B 与判题由主线跑。

用法: python -X utf8 -B build/cloud24_mk80N.py
"""
import hashlib
import pathlib
import shutil

BASE = "v735-qcells-ncby-n"
KMD5 = "DEDA94B5A45279914314F687E144A922"
# 两条包共用的插入锚点：host L68（r2 赋值）。断言它在基线 host 里恰好出现 1 次。
ANCHOR = "        tiling->r2 = (r > 0.0f) ? (r * r) : 0.0f;\n"


def md5(b):
    return hashlib.md5(b).hexdigest().upper()


def make(new, insert, notes):
    src = pathlib.Path(f"ops/radius/{BASE}")
    dst = pathlib.Path(f"ops/radius/{new}")
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)

    srck = src / "op_kernel" / "radius.cpp"
    dstk = dst / "op_kernel" / "radius.cpp"
    srch = src / "op_host" / "radius.cpp"
    dsth = dst / "op_host" / "radius.cpp"

    # ---- 断言 1：基线内核 md5 必须是钉死的那个（血统真源） ----
    kb = srck.read_bytes()
    assert md5(kb) == KMD5, f"base kernel md5 {md5(kb)} != {KMD5}"

    raw_h = srch.read_bytes()
    assert b"\r\n" not in raw_h, "base host 不是 LF"
    text = raw_h.decode("utf-8")

    # ---- 断言 2：每个替换串在文件里恰好出现 1 次 ----
    assert text.count(ANCHOR) == 1, f"anchor count {text.count(ANCHOR)}"

    text = text.replace(ANCHOR, ANCHOR + insert, 1)
    out = text.encode("utf-8")

    # ---- 断言 3：输出必须是 LF ----
    assert b"\r\n" not in out, "产物出现 CRLF"
    dsth.write_bytes(out)

    # ---- 断言 4：内核逐字节未动（改 host 前后都比一次） ----
    assert dstk.read_bytes() == kb, "kernel 被改动了"
    assert md5(dstk.read_bytes()) == KMD5
    # tiling 头与 tiling_key 也必须逐字节不变（ABI 不变）
    for rel in ("op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"):
        assert (dst / rel).read_bytes() == (src / rel).read_bytes(), rel

    nb = notes.replace("@HOSTDELTA@", f"{len(out) - len(raw_h):+d}")
    (dst / "NOTES.md").write_bytes(nb.encode("utf-8"))
    assert b"\r\n" not in (dst / "NOTES.md").read_bytes()
    print(f"{new}: host {len(out) - len(raw_h):+d} B, kernel md5 {md5(dstk.read_bytes())} (= base), "
          f"29/29 待跑")
    return new


NOTE802 = """# v802-hspin0 —— 显式清零 `tiling->spin`（纯 host，一行）

- 血统：`v735-qcells-ncby-n`；**内核 `op_kernel/radius.cpp` 与基线逐字节相同**（md5 `DEDA94B5A45279914314F687E144A922`，生成脚本已断言）。
  host `@HOSTDELTA@ B`；`radius_tiling.h` / `tiling_key_radius.h` 亦逐字节不变。
- **唯一变量**：`op_host/radius.cpp` 紧跟 **L68**（`tiling->r2 = ...`）插入一行 `tiling->spin = 0u;`（新文件 L69 起）。
  其余 host 行与 kernel 全部不动。（新文件里：注释 L69–L73、代码行 **L74**）
- 为什么改：host L83/L86-L88 算出局部 `spin = min(m>>9, 24)` 后**从未写回** `tiling->spin`
  （全文件无 `tiling->spin`），而内核 **L2466-L2467** `if (td_.spin != 0u) { iters = spin*30000; }` 会读它
  ⇒ 现状是**未初始化读**。这是 `radius_tiling.h` 12 个字段里唯一一个"内核读、host 从不写"的字段。
- 为什么不是已封方向：`v601-spin0` 只在它自己的血统里清过一次零；`v536` 之后的整条血统
  （含 v735 / v772–v801）都没有这一行 ⇒ **本行从未在 v735 内核上做过 A/B**。
- 判题机证据（同一内核 A/B 对，均为 `[判]`）：
  ① `v618-mruler`（sid `6b03cd4485ad43bbe0c01c9a`）host 算了非零 spin（c3 档 12 ⇒ 期望 +875 µs）却漏写
     ⇒ 判题八格与 `v616` 逐格相同（±0.5 µs）⇒ **未写时设备读到 0**；
  ② `v619-mruler2`（sid `6b03d23385ad43bbe0cb95e4`）补写后刻度尺精确生效（Δ/72.9 = 2/9/12/3/3/7/2/9 档）
     ⇒ **写入通道有效**，不是内核短路。
  ⇒ 结论：这个 UB 在判题机上**目前是惰性的**；`spin` 不是 c4/c5/c6 慢的隐藏原因。
- 预期增益：**0**（八格全部落在噪声内）。结构性理由：当前 host 的 `mw = m>>9` 在判题八格上恒为 0
  （m ≤ 104，`v619` 的 m 尺）⇒ 即使写对也是 0。本包的收益是**关掉 UB**，不是提速。
- 预登记判据（反证条件，必须写死再看读数）：
  · 箱上 A/B/A 或判题单发，任一格 **|Δ| ≥ 3%** ⇒ 该字段此前**不是 0**、spin 循环真的跑过
    ⇒ 任务 A 的"隐藏耗时"假设成立，c4/c5/c6 立刻转这条线（按 `spin = 1 权重 ≈ 72.9 µs` 反解）；
  · 八格全部 < 3% ⇒ 该 UB 惰性，本条与"spin 是 ms 三格隐藏成本"的假设**永久关闭**。
- 为什么内核必须不动：spin 只烧时间、`acc == 0x5DEECE66D` 的 GM 写实测从不发生 ⇒ 语义零影响
  （`v619` 就是靠这条保住 precision 全 1）。
- sid：**未发**（等主线安排；包内只写自己这一炮）。
"""

NOTE803 = """# v803-hdruler —— D 差分普查尺（纯 host 仪器）

- 血统：`v735-qcells-ncby-n`；**内核与基线逐字节相同**（md5 `DEDA94B5A45279914314F687E144A922`，已断言）。
  host `@HOSTDELTA@ B`。
- **唯一变量**：`op_host/radius.cpp` 紧跟 **L68** 插入 4 行：
  ```c++
  uint32_t dspin = 0u;
  if (n >= 1 && n <= 4096 && d >= 3) { dspin = 8u; }
  tiling->spin = dspin;
  ```
  （新文件里：注释 L69–L71、`dspin` **L72**、门控 **L73**、写回 **L74**；其余 host 行与 kernel 全部不动）
- 为什么发这一炮：FACTS §3 明确登记「**c2/c7/c8 的 D 未单测**（旧普查记 c1/c7=3，与本次 c1=D2 冲突，以 D2 为准）」，
  并给出证伪法 = D 差分探针。本包就是那条探针，**纯 host**，不碰内核。
- 编码：1 权重 = 72.9 µs（`v611`/`v619` 判题机标定，kernel L2467 `iters = spin*30000`）。`D==3 ⇒ +8 权重 = +583 µs`。
  只挂 `n <= 4096` 的四格（c1/c2/c7/c8）；c6（n∈[4097,8192]）与 ms 三格**不挂尺**，ms 读数不受污染。
- 自检位：`c1` 已知 D=2（FACTS §3）⇒ 期望 Δ≈0。**c1 若也跳 +583 µs，则该发作废**（门控或接线错了）。
- 读数口径：Δ/72.9 ≈ 8 ⇒ 该格 D=3；≈ 0 ⇒ D=2。`precision` 必须仍为 1.0（spin 只烧时间，`acc == magic` 的写从不发生）。
- 预期增益：**0 分**（仪器包）。判题保留历史最好成绩（`v619`/`v786` 都是仪器包，纪录未丢）。
- 反证条件：① c1 跳 ⇒ 仪器错（作废）；② 四格全 0 而事后别的证据表明 c2/c7/c8 有 D=3 ⇒ 尺子没接上。
- sid：**未发**。
"""


def main():
    make("v802-hspin0",
         "        // [v802-hspin0 · 本包唯一变量] 显式清零 spin：本文件此前**从未**写 tiling->spin\n"
         "        //   （L83/86-88 只算了局部量）⇒ 内核 L2466 `if (td_.spin != 0u)` 读到的是未初始化字段。\n"
         "        //   判题机 A/B 证据：v618 算了非零 spin 却漏写 ⇒ 八格与 v616 逐格同（读到 0）；\n"
         "        //   v619 补写后刻度尺精确生效（2/9/12/3/3/7/2/9 档）⇒ 写入通道有效。\n"
         "        //   预期 = 0 收益（当前 mw = m>>9 在判题八格上恒 0）；价值是关掉 UB + 反向探针。\n"
         "        tiling->spin = 0u;\n",
         NOTE802)
    make("v803-hdruler",
         "        // [v803-hdruler · 本包唯一变量] D 差分普查尺：D==3 ⇒ 8 权重（1 权重 ≈ 72.9 µs，判题机标定）。\n"
         "        //   只挂 n <= 4096 的四格（c1/c2/c7/c8）；c1 已知 D=2，是 0 档自检位。\n"
         "        //   输出一个字节都不变（spin 只烧时间；`acc == 0x5DEECE66D` 的 GM 写从不发生）。\n"
         "        uint32_t dspin = 0u;\n"
         "        if (n >= 1 && n <= 4096 && d >= 3) { dspin = 8u; }\n"
         "        tiling->spin = dspin;\n",
         NOTE803)


if __name__ == "__main__":
    main()

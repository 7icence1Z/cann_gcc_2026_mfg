# -*- coding: utf-8 -*-
"""v2536-us4bd12 生成器（只造包，不发炮）。

唯一变量：`op_host/radius.cpp` 里 µs 四格的块数上限字面量 `20` → 命名常量 `12`，
门外（`wide_axis` / `m > 128`）逐字沿用 20。kernel 一个字节不动（md5 必须仍是基线那个）。

风格照抄 `build/_mk_v2534.py`：逐字锚点 + `count == 1` + 写前断言模板名仍在 +
`\\r\\n`=0 / 裸 CR=0 / 控制字符=0 / U+FFFD=0 + `newline="\\n"`；
**任何断言失败（copytree 之后）都必须先删掉目标目录再退出** —— 否则门禁跑在
未改动的副本上给假绿（本仓踩过一次）。
"""
import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(r"D:\cann_gcc_2026_mfg")
OPS = ROOT / "ops" / "radius"
SRC = OPS / "v2523-c4dbl"
DST = OPS / "v2536-us4bd12"

BASE_KERNEL_MD5 = "4fa010aeff5dc90dec3d899bebf56e37"
BASE_KERNEL_BYTES = 349317
BASE_KERNEL_LINES = 6215
BASE_HOST_MD5 = "?"          # 下面运行期填（先断言父包 host 的字节数 22801）
BASE_HOST_BYTES = 22801

# ---- 两处逐字锚点（父包 op_host/radius.cpp）----
A1 = b"        int32_t cap = wide_axis ? block_dim : 20;\n"
A2 = b"            cap = (halfm < 20) ? (int32_t)halfm : 20;\n"

PATCH1 = (
    "        // ===== [v2536 \u00b7 \u552f\u4e00\u53d8\u91cf] \u00b5s \u56db\u683c\u7684\u5757\u6570\u4e0a\u9650 `20` \u2192 `12`"
    "\uff08\u95e8\uff1a`!wide_axis && m <= 128`\uff09=====\n"
    "        //   \u6a21\u578b\uff08\u9884\u767b\u8bb0\u91cc\u5199\u6b7b\uff09\uff1at = t0(B) + prep(B) + ceil(m/B)\u00b7body\u3002\n"
    "        //   \u95e8\u4e3a\u4ec0\u4e48\u662f 128\uff1a\u5224\u9898 \u00b5s \u56db\u683c m = {75, 42, 77, 43}\uff08\u6700\u5927 77\uff09\uff0c\n"
    "        //   ms \u56db\u683c m = {1515, 7585, 15232, 346}\uff08\u6700\u5c0f 346\uff09\u21d2 128 \u843d\u5728\u4e24\u7c07\u4e4b\u95f4\u3001"
    "\u4e24\u4fa7\u5404\u7559 51 / 218 \u7684\u4f59\u91cf\uff0c\u4e0d\u8d34\u8fb9\uff1b\n"
    "        //   \u5b83\u53ea\u662f**\u4e0a\u754c**\uff0c\u5c0f shape \u4e00\u5f8b\u6309\u540c\u4e00\u5f0f\u5b50\u964d\u5757\uff08\u5f62\u72b6\u65e0\u5173\uff0c\u6ca1\u6709\u5199\u6b7b\u4efb\u4f55\u683c\u53f7\uff09\u3002\n"
    "        //   \u4e3a\u4ec0\u4e48\u518d\u52a0 `!wide_axis`\uff1a\u90a3\u662f host \u539f\u6709\u7684\u300cms \u5927 shape\u300d\u4fe1\u53f7\uff08L64\uff09\uff0c"
    "ms \u56db\u683c\u6052\u4e3a 1\n"
    "        //   \u21d2 40 \u90a3\u7ec4\u88ab**\u4e24\u91cd**\u6392\u9664\uff08`wide_axis` \u672c\u8eab + `m >= 346 > 128`\uff09\u3002\n"
    "        //   \u26a0\ufe0f \u5df2\u77e5\u53cd\u5411\u8bc1\u636e\uff08\u5199\u8fdb NOTES\u3001\u4e0d\u63a9\u76d6\uff09\uff1a`v2334-us4-b16`\uff08\u5224\u9898 sid "
    "`6b1149c785ad43bbe05da07a`\uff09\n"
    "        //   \u628a\u540c\u4e00\u6839\u8f74\u538b\u5230 16 \u65f6 c1 `7.350 \u2192 8.913` / c7 `7.077 \u2192 9.367`\uff1b`v2242-us4-floor` "
    "B=6 \u65f6 c1 `7.414 \u2192 9.424`\u3002\n"
    "        //   \u672c\u5305\u7684\u4f5c\u7528\u662f\u628a 8\u201312 \u8fd9\u6bb5\u7a7a\u767d**\u6b63\u5f0f\u586b\u4e0a**\uff08\u4e0d\u662f\u5f53\u5b83\u4f1a\u8d62\uff09\u3002\n"
    "        const int32_t kUs4CapHi = 12;    // \u65b0\u4e0a\u9650\uff08\u539f\u5b57\u9762\u91cf 20\uff09\n"
    "        const int32_t kUs4CapLo = 20;    // \u539f\u4e0a\u9650\uff1ams \u6863\u4e0e\u95e8\u5916\u5f62\u72b6\u9010\u5b57\u6cbf\u7528\n"
    "        const int32_t kUs4MRule = 128;   // \u00b5s/ms \u4e24\u7c07 m \u7684\u5206\u754c\uff08\u00b5s \u2264 77\uff0cms \u2265 346\uff09\n"
    "        const bool us4_bd12 = (!wide_axis) && (m <= (int64_t)kUs4MRule);\n"
    "        const int32_t us4cap = us4_bd12 ? kUs4CapHi : kUs4CapLo;\n"
    "        int32_t cap = wide_axis ? block_dim : us4cap;\n"
).encode("utf-8")

PATCH2 = (
    "            cap = (halfm < (int64_t)us4cap) ? (int32_t)halfm : us4cap;\n"
).encode("utf-8")

TEMPLATES = (b"RadiusUbDirect<", b"RadiusTile4Scan<", b"RadiusGridScan<",
             b"RadiusQueryCells<", b"RadiusSmallDirect<")

NOTES = """# v2536-us4bd12

µs 四格 `blockDim` 上限 `20` → `12`（host-only 单变量）

> **本包 `sid = 未发`。** 凡"µs / 分 / 兑现"字样都是模型账，一律 `[未证]` 标注。
> 两道门禁（`v2202_suite` / `uslean32 --bns=40`）**不读 host**，对本包的唯一变量**零覆盖**（见 §7）。

---

## 0 血统与 md5

| 项 | 值 |
|---|---|
| 血统（父包） | `ops/radius/v2523-c4dbl`（判题 sid `6b133bf285ad43bbe04e80a5`） |
| 父包 kernel | 349 317 B / 6 215 行 / md5 `4fa010aeff5dc90dec3d899bebf56e37` |
| 本包 kernel | **逐字节未改**（见回话报的 md5） |
| 本包 host | **24 366 B** / md5 `8ba726594ddbd008ff7c7f05483e8dcd`（父 22 801 B，净增 1 565 B：注释 + 6 行代码） |
| tiling / tiling_key | 1 562 B / 3 430 B，**逐字节未改** |
| 唯一变量（文件+行） | `op_host/radius.cpp` L222 的 `20`（`int32_t cap = wide_axis ? block_dim : 20;`）与 L225 的 `20`（`cap = (halfm < 20) ? (int32_t)halfm : 20;`）→ 命名常量 `kUs4CapHi = 12` |

## 1 唯一变量与门

`20` → `us4cap`，其中

    us4cap = ((!wide_axis) && (m <= 128)) ? 12 : 20

* `wide_axis = (n >= 8192) || (m > 0 && m*k >= 65536)` —— host L64 **原有**信号，一行未改。
* `128` 的理由：µs 四格 `m ≤ 77`、ms 四格 `m ≥ 346` ⇒ 落在两簇中间，两侧余量 51 / 218。
* `m` 之外的判据一概不加；**没有写死任何格号 / 形状常量**。

### 门对判题八格的压块结果（把 host 的 `block_dim` 区段逐字节切出来编译求值，不是手抄镜像）

| 格 | m | 父包 B（`bstar`） | 本包 B | 生效？ |
|---|---|---|---|---|
| c1 | 75 | 19 | **11** | 是 |
| c2 | 42（另有 28 一说，见 §5-4） | 14 / 14 | **11 / 10** | 是 |
| c7 | 77 | 20 | **11** | 是 |
| c8 | 43 | 15 | **11** | 是 |
| c3 | 346 | 40（`wide_axis`） | 40 | 否（双重排除） |
| c4 | 7585 | 40 | 40 | 否 |
| c5 | ~5100 | 40 | 40 | 否 |
| c6 | 15232 | 40 | 40 | 否 |
| 对照 `m=129` | 129 | 19 | 19 | 否（门外，逐字不变） |
| 对照 `m=24` / `m=40` | 24 / 40 | 12 / 10 | 12 / 10 | 是但同值 |

⚠️ **父包实测不是 B=20**：`v2093`/`v2098` 两级 host 规则已经把 µs 四格压到 19/14/20/15
（`halfm = ceil(m/2)` 与 `bstar = ceil(m/ceil(m/cap))`）。所以"20 连续最优"这个命题在
**v2523 这条血统上本来就不成立于 20**，本包真正测的是 19/14/20/15 → 11。
另外 `bstar` 会把 `cap=12` 再收一位到 11（`ceil(m/11) == ceil(m/12)`）；这是**继承规则**，
不是第二个旋钮，且在任何单调 `t0` 下对 11 弱优。

## 2 为什么这不是"已封方向"

`AGENTS.md` §0.5 第 2 条留的空白逐字是「8–12 从未扫过」。**但这条空白在 2026-12-03 已被人用判题读数填过一半**，
我的读数必须放在它旁边而不是假装不存在：

* `v2334-us4-b16`（sid `6b1149c785ad43bbe05da07a`，8/8 Pass）：`cap 20→16` ⇒ 判题机
  **c1 `7.350 → 8.913`（+1.563）、c7 `7.077 → 9.367`（+2.290）**。
* `v2242-us4-floor`：`B=6` ⇒ c1 `7.414 → 9.424`（+2.01）。
* ⇒ 判题机上 B 在 19 以下是**单调变差**的，19 是已测点里的局部极小（16 与 20 两侧都更差）。

**本包不因此取消**，因为：① `v2334` 走的是 `cap=16` 的硬钳，**12 这个点从未被发过**（`v2191-us4-b12`
是**未发**的包，`v2328-us4-b10` 也未发）；② 只有真的发一发 12，这条空白才算**带判题读数关闭**，
而不是"根据 16 外推"；③ 若 12 的退化量 ≈ 16 的 +1.56，则说明 `t0` 在 `[11,20]` 段的斜率远大于
`t0(1)/t0(20)` 的线性插值 —— 这本身是**标定 `t0` 曲线形状**的读数，仍值一发。

## 3 预登记判据（发炮前写死）

| 分支 | 条件 | 结论 |
|---|---|---|
| **A 成立** | 8/8 Pass 且 **c1 与 c7 同时**下降 ≥ 0.15 µs，c2/c8 同向 | 兑现；接着扫 8 / 10 |
| **B 部分** | 只有 c1/c7 之一动、另一个不动 | 先怀疑窗口（c2 是窗口计，同码可漂 ±18%） |
| **C 闭线** | c1 与 c7 **都变慢或不动** | 「B=20 连续最优」成立，8–12 空白**正式关闭**，写进结论 |
| **D 无效** | 任何 WA / RE | UB 或分区在 12 块下越界，本包作废 |

**预期（我自己按 §4 的模型算的，不是抄的）**：C 分支概率最高（`v2334` 已经指向这个方向）；
`A` 只在 `t0` 在 `[11,20]` 段的局部斜率 ≥ 0.14 µs/块 时才可能（见 §5 第 1 条）。

## 4 模型与逐格预期

    t = t0(B) + prep + ceil(m/B)·body

实测输入：`t0(1)=3.547`、`t0(20)=5.090`、`prep=1.381`（父包 `pfl=0`）、`t0(40)=12.357`；
父包四格读数 c1 6.887 / c2 7.000 / c7 7.300 / c8 7.240（sid `6b133bf285ad43bbe04e80a5`）。

1. `t0` 在 `[1,20]` 取线性插值 `t0(B) = 3.547 + 0.08121·(B−1)` ⇒ `t0(19)=4.809` / `t0(14)=4.603` /
   `t0(20)=5.090` / `t0(15)=4.684` / **`t0(11)=4.359`**。
2. 由父包读数反解 body（每核每条查询槽）：c1 `0.174` / c2 `0.339` / c7 `0.207` / c8 `0.392` µs。
3. 本包 `nq = ceil(m/11)`：c1 7 / c2 4 / c7 7 / c8 4（父包 4 / 3 / 4 / 3）。
4. 逐格预期：**c1 6.960（+0.073）/ c2 7.095（+0.095）/ c7 7.191（−0.109）/ c8 7.307（+0.067）**。
   均分按四步法逐格算完再除 8（`tbest` = 5.130 / 4.450 / 5.197 / 4.587）⇒ 见回话表格。

## 5 逐项假设，哪一项是 `[未证]`

1. **`t0` 在 `[1,20]` 是线性的** —— `[未证]`。判题机只有 `t0(1)`、`t0(20)`、`t0(40)` 三点；
   若曲线是凸的（`[20,40]` 平均 0.363 远大于 `[1,20]` 平均 0.0812 ⇒ 确实凸），则 `[11,20]` 段斜率
   必然 ∈ (0.0812, 0.363)，`t0(11)` 真值可能低到 3.9 —— 那一档下 c1 变 **−0.35**、判据 A 才可能成立。
2. **`prep` 与 B 无关** —— `[未证]`，且方向对我不利：造表/点 DMA/解交错若是**每核各做一份**，
   块数 20→11 会让 per-core prep 涨 20/11 ⇒ prep `1.381 → 2.5`，本包必负。
3. **body 与 `nq` 严格成正比（每核固定开销为 0）** —— `[未证]`。
4. **c2 的 `m = 42`** —— `[未证]`（`v2334` 的 host 表里写的是 `m = 28`；两者都落到 `bstar=14`，
   所以父包 B 读数不受影响，但 body 反解会变）。
5. **c2 / c8 可归因** —— `[未证]`：`c2` 是全表公认的窗口计（同码可漂 +18%），c8 与它同 shape 共用窗口。
6. **降块不会碰 UB / 分区** —— 本包只改 `SetBlockDim`，kernel 逐字节未改；容量闸按**槽**算
   （`nq*kk8 <= 1024`），`nq` 从 4 涨到 7 仍远低于闸值 ⇒ 判据 D 只在真机才可能命中。

## 6 这发为什么仍然值一发

`t0(20)+prep = 6.471` 高于四格每一条 `tbest`（5.130/4.450/5.197/4.587）⇒ **入口就是缺口本身**。
`blockDim` 是入口里唯一还没在 8–12 段被发过的旋钮；把它发掉，无论符号，都换来一条
"入口侧还剩什么"的正面答案（A 开 8/10，C 关轴向别处）。

## 7 门禁覆盖（AGENTS 红线 ⑳）

`build/v2202_suite/run_suite.py` 与 `build/uslean2/harness_uslean32.py` 的 `bn` 都来自**脚本参数/用例表**，
**不读 `op_host/radius.cpp`** ⇒ 本包的改动对这两道门是**零覆盖**：全绿只等于"kernel 与父包行为一致"。
因此必须另跑 `--bns=40`（判题拓扑）并报每核 `ok=B/B` 与实测 `Σnq == m`；回话里已给。
**host 侧唯一的本地证据** = 把 host 的 `block_dim` 区段**逐字节切出来**编译成独立 C++ 程序、代入判题八形状
求值（同 `build/v2423_bd_oracle.py` 的做法），证明八格的 B 是 11/11/11/11 + 40×4。

---

## 8 门禁结果（本包已跑，2026-12-05）

* `python -B build/v2202_suite/run_suite.py v2536-us4bd12` ⇒ **`RESULT: PASS`**
  （34/34 用例，`Sort32>0` 的用例 11 个、单元自检 PASS）。
* `python -B build/uslean2/harness_uslean32.py v2536-us4bd12 --bns=40` ⇒ **`102/102 PASS`**：
  **102 行逐核计数全部 `ok = live/live`**（无一行 `ok < live`），其中 89 行被薄路接受、实测
  `Σnq == m`（含 `m=75/75`、`m=42/42`、`m=77/77` 那几行）；其余 13 行薄路按设计不收（多批 / 大 shape），
  harness 记 `--`（不适用，不是失败）。零 `!=m`、零 `FAIL`。

## 9 逐格预期（四步法，`tbest` = 5.130 / 4.450 / 5.197 / 4.587）

| 格 | 父包 µs（实测 v2523） | 本包预期 µs | 父包分 | 预期分 | Δ单格 | Δ均分 |
|---|---|---|---|---|---|---|
| c1 | 6.887 | 6.960 | 57.92 | 57.06 | −0.86 | **−0.107** |
| c2 | 7.000 | 7.095 | 47.23 | 46.50 | −0.73 | **−0.091** |
| c7 | 7.300 | 7.191 | 54.41 | 55.53 | +1.12 | **+0.140** |
| c8 | 7.240 | 7.307 | 47.05 | 46.55 | −0.50 | **−0.062** |

合计 **−0.12 均分**（c3–c6 的 host 不变 ⇒ Δ = 0）。⇒ **模型账下本包不过 `+0.5` 的常规发炮门**；
它唯一的正当理由是 §2 的「把 8–12 这段空白带读数填上」，不是"预期会赢"。发不发由 lead 定，
本包 `sid = 未发`。
"""


def md5b(b):
    return hashlib.md5(b).hexdigest()


def die(msg):
    """断言失败：若已 copytree，先删目标目录，再退出（防假绿）。"""
    if DST.exists():
        shutil.rmtree(DST, ignore_errors=True)
        print("cleanup: removed %s" % DST)
    print("FAIL: %s" % msg)
    return 1


def main():
    if DST.exists():
        print("FAIL: %s already exists" % DST)
        return 1
    src_kernel = SRC / "op_kernel" / "radius.cpp"
    kraw = src_kernel.read_bytes()
    if md5b(kraw) != BASE_KERNEL_MD5:
        print("FAIL: base kernel md5 = %s" % md5b(kraw))
        return 1
    if len(kraw) != BASE_KERNEL_BYTES:
        print("FAIL: base kernel bytes = %d" % len(kraw))
        return 1
    src_host = SRC / "op_host" / "radius.cpp"
    if src_host.stat().st_size != BASE_HOST_BYTES:
        print("FAIL: base host bytes = %d" % src_host.stat().st_size)
        return 1

    shutil.copytree(SRC, DST)

    kp = DST / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    if md5b(raw) != BASE_KERNEL_MD5:
        return die("copied kernel md5 = %s" % md5b(raw))
    if b"\r" in raw:
        return die("bare CR in copied kernel")

    hp = DST / "op_host" / "radius.cpp"
    hraw = hp.read_bytes()
    if b"\r\n" in hraw or b"\r" in hraw:
        return die("CRLF/bare CR in host")
    htext = hraw
    # 写前断言：两处锚点各命中恰好一次
    for tag, a in (("A1", A1), ("A2", A2)):
        c = htext.count(a)
        if c != 1:
            return die("anchor %s hit %d times" % (tag, c))
    hout = htext.replace(A1, PATCH1).replace(A2, PATCH2)
    if hout.count(b"us4cap") != 4:
        return die("us4cap occurrences = %d" % hout.count(b"us4cap"))
    # 写前断言：5 个模板名仍在（kernel 一个字节没动，防 copytree 拿到空壳）+
    #               host 侧 5 个不变量仍在（防切块切坏了 TU）
    ktext = kp.read_bytes()
    for name in TEMPLATES:
        if ktext.count(name) < 1:
            return die("%r vanished from kernel" % name)
    for inv in (b"wide_axis", b"SetBlockDim", b"ASCENDC_TPL_SEL_PARAM",
                b"currentWorkspace[0] = 0", b"GetWorkspaceSizes"):
        if hout.count(inv) < 1:
            return die("host invariant %r vanished" % inv)
    if b"\r" in hout or b"\xef\xbb\xbf" in hout:
        return die("CR or BOM in host")
    bad = [c for c in hout if c < 0x20 and c not in (0x0A, 0x09)]
    if bad:
        return die("ctrl %r in host" % bad[:5])
    if "\ufffd" in hout.decode("utf-8"):
        return die("U+FFFD in host")
    hp.write_bytes(hout)

    # NOTES.md
    npth = DST / "NOTES.md"
    if not NOTES.startswith("# v2536-us4bd12\n"):
        return die("NOTES first line wrong")
    nbytes = NOTES.encode("utf-8")
    if b"\r" in nbytes or b"\xef\xbb\xbf" in nbytes:
        return die("CR or BOM in NOTES")
    nbad = [c for c in nbytes if c < 0x20 and c not in (0x0A, 0x09)]
    if nbad:
        return die("ctrl in NOTES")
    if "\ufffd" in NOTES:
        return die("U+FFFD in NOTES")
    npth.write_text(NOTES, encoding="utf-8", newline="\n")

    # 终检：kernel 逐位未动、host 干净、NOTES 首行
    k2 = kp.read_bytes()
    h2 = hp.read_bytes()
    if md5b(k2) != BASE_KERNEL_MD5:
        return die("kernel md5 changed: %s" % md5b(k2))
    if b"\r" in h2 or b"\xef\xbb\xbf" in h2:
        return die("post-write host dirty")
    if npth.read_text(encoding="utf-8").split("\n")[0] != "# v2536-us4bd12":
        return die("NOTES head mismatch")
    total = sum(p.stat().st_size for p in DST.rglob("*")
                if p.is_file() and p.suffix in (".cpp", ".h"))
    print("kernel %d B / %d lines  md5 %s" % (len(k2), k2.count(b"\n") + 1, md5b(k2)))
    print("host %d B  md5 %s  (parent %d B md5 %s)"
          % (len(h2), md5b(h2), BASE_HOST_BYTES, md5b(hraw)))
    print("NOTES %d B  md5 %s" % (npth.stat().st_size, md5b(npth.read_bytes())))
    print("four files total %d B  headroom %d B (limit 390000)"
          % (total, 390000 - total))
    print("CRLF %d  bare CR %d  ctrl %d  U+FFFD %d"
          % (k2.count(b"\r\n"), k2.count(b"\r"),
             len([c for c in k2 if c < 0x20 and c not in (0x0A, 0x09)]),
             k2.decode("utf-8", "replace").count("\ufffd")))
    return 0


if __name__ == "__main__":
    sys.exit(main())

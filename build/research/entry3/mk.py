# -*- coding: utf-8 -*-
"""entry3 探针 P1 生成器 —— **tiling 取法：框架宏 → 逐字段 GM 标量读**

用法（在仓库根 `D:\\cann_gcc_2026_mfg` 下）：

    python -X utf8 -B build\\research\\entry3\\mk.py                 # 落到 build/research/entry3/pkg/v466-tilread/
    python -X utf8 -B build\\research\\entry3\\mk.py --dst ops\\radius # 直接落成变体包（由验收方执行，本人不写 ops/）
    python -X utf8 -B build\\research\\entry3\\mk.py --check         # 只做锚点/字段自检，不写文件

唯一变量：内核入口把 `GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling)`
换成「同一个 tiling 指针 + 12 个逐字段标量读」。**`REGISTER_TILING_DEFAULT` 保留不动**
（v460 的 Runtime Error 最可能就是删了它，见 REPORT §4-P1 的失败模式表）。

语义：逐字段同指针/同偏移/同类型读同一个结构体 ⇒ 12 个标量值与宏版本逐位相同
⇒ 对所有 shape 的 kernel 输出逐字节相同（除非编译器把顺序改了，但我们不依赖顺序）。

所有数字都是 [UNVERIFIED]：本脚本只改文本，不编译、不上机。
"""

import argparse
import hashlib
import io
import os
import re
import shutil
import sys

# ---------------------------------------------------------------- 常量

BASE_PKG = os.path.join("ops", "radius", "v464-burstgrid")
DEFAULT_DST = os.path.join("build", "research", "entry3", "pkg")
DEFAULT_NAME = "v466-tilread"

# `op_kernel/radius_tiling.h` 的字段顺序（ABI）。脚本会重新解析该头文件并断言一致。
FIELDS = ["n", "m", "d", "k", "bx", "by", "isFp16", "ignoreSame", "r2", "r", "spin", "qblk"]

# 锚点：必须**逐字节**在基线里出现且只出现一次。
ANCHOR_OLD = (
    "    REGISTER_TILING_DEFAULT(RadiusTilingData);\n"
    "    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);\n"
)

ANCHOR_NEW = (
    "    REGISTER_TILING_DEFAULT(RadiusTilingData);\n"
    "    // [entry3-P1] 唯一变量：不再走框架的 tiling 拷贝（GM→UB DMA + 落栈 + 事件同步），\n"
    "    //   改成「同一个 tiling 指针 + 逐字段标量读」。等价性：同指针、同偏移、同类型，12 个值逐位相同。\n"
    "    //   一手先例：上届（同判题平台）非前三名队伍 hit_lasth0pe 的 8/8 包也只留\n"
    "    //   `REGISTER_TILING_DEFAULT` 而**从不调用 GET_TILING_DATA***，靠\n"
    "    //   `const __gm__ TilingT& Plan() const { return *reinterpret_cast<__gm__ TilingT*>(gm_ws_); }`\n"
    "    //   逐字段读（见 build/research/eigh-distill/extract/hit_lasth0pe/eigh/op_kernel/linalg_eigh.cpp:181-189,244-248）。\n"
    "    //   反证条件：若判题读数与基线差 < 1 µs（均分差 < +0.5），则「tiling 拷贝」这条线**永久关闭**。\n"
    "    __gm__ RadiusTilingData *td_g = reinterpret_cast<__gm__ RadiusTilingData *>(tiling);\n"
    "    RadiusTilingData tiling_data;\n"
    + "".join("    tiling_data.%s = td_g->%s;\n" % (f, f) for f in FIELDS)
)

KERNEL_REL = os.path.join("op_kernel", "radius.cpp")
TILING_REL = os.path.join("op_kernel", "radius_tiling.h")


# ---------------------------------------------------------------- 工具

def md5(path):
    with open(path, "rb") as fh:
        return hashlib.md5(fh.read()).hexdigest().upper()


def read_text(path):
    with io.open(path, "r", encoding="utf-8", newline="") as fh:
        return fh.read()


def write_text(path, text):
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def die(msg):
    sys.stderr.write("FAIL: %s\n" % msg)
    raise SystemExit(2)


def parse_fields(root):
    """从基线头文件解析字段顺序，和 FIELDS 断言一致（防止基线换代后脚本静默改错 ABI）。"""
    txt = read_text(os.path.join(root, TILING_REL))
    body = re.search(r"struct\s+RadiusTilingData\s*\{(.*?)\n\};", txt, re.S)
    if not body:
        die("radius_tiling.h 里找不到 `struct RadiusTilingData { ... };`")
    fields = re.findall(r"^\s*(?:uint32_t|float)\s+(\w+)\s*;", body.group(1), re.M)
    if fields != FIELDS:
        die("头文件字段顺序 %r 与脚本 FIELDS %r 不一致 —— 基线换了代，先核对 ABI" % (fields, FIELDS))
    return fields


# ---------------------------------------------------------------- 主流程

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=BASE_PKG)
    ap.add_argument("--dst", default=DEFAULT_DST)
    ap.add_argument("--name", default=DEFAULT_NAME)
    ap.add_argument("--check", action="store_true", help="只自检，不落盘")
    args = ap.parse_args(argv)

    root = args.base
    if not os.path.isdir(root):
        die("基线包不存在：%s" % root)

    fields = parse_fields(root)
    kpath = os.path.join(root, KERNEL_REL)
    src = read_text(kpath)

    # 锚点：exactly once
    n_old = src.count(ANCHOR_OLD)
    if n_old != 1:
        die("锚点出现 %d 次（要求恰好 1 次）:\n%s" % (n_old, ANCHOR_OLD))
    if src.count("REGISTER_TILING_DEFAULT(RadiusTilingData);") != 1:
        die("`REGISTER_TILING_DEFAULT` 不是恰好 1 次 —— 基线换了代")
    if src.count("GET_TILING_DATA") != 1:
        die("基线里 `GET_TILING_DATA` 不止 1 处 —— 先看清再改")
    if "td_g" in src:
        die("基线里已经有 `td_g` 标识符，换一个名字")

    new = src.replace(ANCHOR_OLD, ANCHOR_NEW, 1)
    # 注释里会提到 `GET_TILING_DATA*` 这个名字，所以只断言**调用**消失
    assert new.count("GET_TILING_DATA_WITH_STRUCT(RadiusTilingData") == 0
    assert new.count("REGISTER_TILING_DEFAULT(RadiusTilingData);") == 1
    assert new.count("op.SetTiling(tiling_data);") == 1

    print("[check] 字段 %d 个，顺序与 ABI 一致：%s" % (len(fields), ", ".join(fields)))
    print("[check] 锚点命中 1 次；改后 GET_TILING_DATA = 0，REGISTER_TILING_DEFAULT = 1")
    print("[check] 骨架行数 %d → %d（+%d）"
          % (src.count("\n"), new.count("\n"), new.count("\n") - src.count("\n")))
    if args.check:
        return 0

    out = os.path.join(args.dst, args.name)
    if os.path.exists(out):
        die("目标已存在（不覆盖）：%s" % out)
    os.makedirs(out)

    # 整包复制（保留相对结构）
    for dirpath, _, files in os.walk(root):
        rel = os.path.relpath(dirpath, root)
        odir = out if rel == "." else os.path.join(out, rel)
        if not os.path.isdir(odir):
            os.makedirs(odir)
        for f in files:
            shutil.copyfile(os.path.join(dirpath, f), os.path.join(odir, f))

    write_text(os.path.join(out, KERNEL_REL), new)

    # ---- 落 NOTES.md 草稿（覆盖复制过来的那份，血统与唯一变量全部写明）
    notes = NOTES_TMPL.format(
        name=args.name,
        base=os.path.basename(root.rstrip("\\/")),
        base_kernel_md5=md5(os.path.join(root, KERNEL_REL)),
        new_kernel_md5=md5(os.path.join(out, KERNEL_REL)),
        base_kernel_bytes=os.path.getsize(os.path.join(root, KERNEL_REL)),
        new_kernel_bytes=os.path.getsize(os.path.join(out, KERNEL_REL)),
        fields=", ".join(fields),
    )
    write_text(os.path.join(out, "NOTES.md"), notes)

    print("\n[ok] 生成 %s" % out)
    print("     内核 md5 %s → %s" % (md5(os.path.join(root, KERNEL_REL)), md5(os.path.join(out, KERNEL_REL))))
    print("     内核 %d B → %d B"
          % (os.path.getsize(os.path.join(root, KERNEL_REL)), os.path.getsize(os.path.join(out, KERNEL_REL))))
    return 0


NOTES_TMPL = """# {name} —— entry3-P1：tiling 取法（框架宏 → 逐字段 GM 标量读）

> 本包由 `build/research/entry3/mk.py` 生成。**未编译、未上机、未发射**（sid = 未发）。
> 全部时间/收益均为 `[UNVERIFIED]`。

## 1. 血统与唯一变量

- 血统：`ops/radius/{base}`，`op_kernel/radius.cpp` md5 `{base_kernel_md5}`（{base_kernel_bytes} B）。
- 本包：`op_kernel/radius.cpp` md5 `{new_kernel_md5}`（{new_kernel_bytes} B）。
- **唯一变量 = kernel 入口怎么拿 tiling**：
  基线 `GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);`
  → 本包 `__gm__ RadiusTilingData *td_g = reinterpret_cast<__gm__ RadiusTilingData *>(tiling);`
  然后逐字段标量读 `tiling_data.<f> = td_g-><f>;`（{fields}）。
- **不动**：`REGISTER_TILING_DEFAULT(RadiusTilingData);`、`KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);`、
  `(void)workspace;`、`op.Init(...)`、`op.SetTiling(tiling_data)`、`op.Process()`、host 侧一字未改、tiling 结构 48 B 一字未改。

## 2. 为什么不是已封方向

- v427 的"tiling DMA 已到地板"是**静态论证**（`p00entry` 与 `ptil` 的执行符号同为 10 280 B）+ 一次落在 ±3.5 µs 分辨率内的空差，
  **从来没有一次隔离计时**；`build/devlab/notes/ENTRY_DECOMP.md` §6 明确记着那条 tiling-DMA 探针**发炮前被砍掉**。
- `build/research/eigh-distill/FLOOR.md:150,160` 的"0.05 µs"用的是**CPU UT stub 的 memcpy 语义**
  （`celu_tiling.h:30-41`），不是 device 实现；且它用"一条 cache line 装得下"当**利好**，
  而官方 `avoid_same_address_access` 说的是"多核同时撞同一 512 B 窗口会被**串行**"——一条 cache line 是**最坏**情形。
- 一手先例：`build/research/eigh-distill/extract/hit_lasth0pe/eigh/op_kernel/linalg_eigh.cpp:244-248`
  是上届同平台**跑到过分**的包，它只保留 `REGISTER_TILING_DEFAULT`、**从不调用 `GET_TILING_DATA*`**，逐字段读 GM。

## 3. 预期增益 `[UNVERIFIED]`

- 依据：官方 A 类文档「`GET_TILING_DATA` … 拷贝耗时为 us 级别」；`docs/speedup-playbook.md:36,49` 记 3.0 µs；
  竞品一手注释 `two full struct copies from every launch … matters most on the small shapes`（`aa0c4809b497:103`）。
- 现金折算（本仓现役读数）：四格各降 1 µs ⇒ 均分 **+1.05**；各降 3 µs ⇒ 均分 **+1.54**。
- **反证条件**：若均分 Δ < +0.5 且四格各自都在 ±3 µs 内 ⇒ tiling 拷贝这条线**永久关闭**，
  "我们还剩 9–10 µs 启动税"只能去框架/硬件侧找，本文档的 entry 线就此结案。

## 4. 失败模式（按可能性排）

1. **Runtime Error**：框架在无 `GET_TILING_DATA*` 时仍然要求某个内部符号。（先例：v460 删了**两个**宏 ⇒ RE；
   本包只删一个，保留 `REGISTER_TILING_DEFAULT`。）
2. **编译失败**：`reinterpret_cast<__gm__ T*>` 或 `uint32_t = __gm__ uint32_t` 被拒。
   → 兜底形态见 `build/research/entry3/mk2.py --form member`（`SetTiling(const __gm__ RadiusTilingData &)`）。
3. **WA**：不应发生 —— 12 个字段值逐位相同；若真 WA，说明 tiling 指针不是我们以为的布局，那本身就是一条硬结论。
4. **变慢**：12 次标量 GM 读 → 若编译器不并行发射，每次 ~0.3 µs 会变成 3.6 µs。
   → 这是本探针**唯一的真实下行风险**，也是它值得一发的原因：这个数现在没人知道。

## 5. 发炮读数（未发）

| 项 | 值 |
|---|---|
| sid | 未发 |
| 时间 | 未发 |
| 逐格 µs | 未发 |
| 均分 | 未发 |
"""


if __name__ == "__main__":
    raise SystemExit(main())

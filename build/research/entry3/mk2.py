# -*- coding: utf-8 -*-
"""entry3 探针 P2 / P3 生成器（P1 用 mk.py）。

    python -X utf8 -B build\\research\\entry3\\mk2.py                 # 默认 --form agg（P2 兜底形态）
    python -X utf8 -B build\\research\\entry3\\mk2.py --form mixaiv    # P3 诊断：核形态声明
    python -X utf8 -B build\\research\\entry3\\mk2.py --form aiconly
    python -X utf8 -B build\\research\\entry3\\mk2.py --check --form agg

| form | 唯一变量（都是 1 处编辑） | 相对谁 | 一手先例 |
|---|---|---|---|
| `agg`（P2） | 宏 → **一次聚合 `__gm__` 解引用**赋给局部 `RadiusTilingData` | v464 基线（**不要**叠在 P1 上） | `hit_lasth0pe/linalg_eigh.cpp:181-183`（`Plan()` 返回 `const __gm__ T&`） |
| `mixaiv`（P3） | `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)` → `KERNEL_TYPE_MIX_AIV_1_0` | 自动（P1 在场就叠 P1） | `xdInternet/.../linalg_eigh.cpp:19` |
| `aiconly`（P3） | 同行 → `if ASCEND_IS_AIC {{ return; }}`（不声明 task type） | 自动 | `hit_lasth0pe:244` / `jnu_op-zxfj:2035` |

⚠️ **P2 是兜底形态，不是并列候选**：`KuaaMU_design.md:125` 明确记着「SIMT 启动路径**不按值传聚合结构（已证实不可靠）**，
改由 GM 指针传递」⇒ 整结构赋值这条路有前车之鉴。P1（逐字段读）先发；只有 P1 编译不过、
或 P1 读出「标量逐字段读本身很贵」时才发 P2。

所有时间/收益均为 `[UNVERIFIED]`：本脚本只改文本，不编译、不上机。
"""

import argparse
import hashlib
import io
import os
import re
import shutil
import sys

P1_NAME = "v466-tilread"
BASE_FALLBACK = os.path.join("ops", "radius", "v464-burstgrid")
DEFAULT_DST = os.path.join("build", "research", "entry3", "pkg")

FORM_NAME = {"agg": "v466b-aggderef", "mixaiv": "v467-mixaiv", "aiconly": "v467-aicguard"}
KERNEL_REL = os.path.join("op_kernel", "radius.cpp")

TIL_OLD = (
    "    REGISTER_TILING_DEFAULT(RadiusTilingData);\n"
    "    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);\n"
)
TIL_NEW = {
    "agg": (
        "    REGISTER_TILING_DEFAULT(RadiusTilingData);\n"
        "    // [entry3-P2-agg] 唯一变量：宏 → 一次聚合 `__gm__` 解引用（同一指针、同一结构、同一字节数）。\n"
        "    //   与 P1 的差别只在**发射形态**：这里是「一次整体解引用」，P1 是「12 条逐字段读」。\n"
        "    //   先例：hit_lasth0pe 的 `Plan()` 就是 `*reinterpret_cast<__gm__ LinalgEighTilingData*>(gm_ws_)`。\n"
        "    //   ⚠️ 反面先例：KuaaMU 设计文档记着「不按值传聚合结构（已证实不可靠）」⇒ 本形态仅作兜底。\n"
        "    RadiusTilingData tiling_data = *reinterpret_cast<__gm__ RadiusTilingData *>(tiling);\n"
    ),
}

TASK_OLD = "    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);\n"
TASK_NEW = {
    "mixaiv": (
        "    // [entry3-P3-mixaiv] 唯一变量：AIV_ONLY → MIX_AIV_1_0（1 AIV : 0 AIC）。\n"
        "    //   一手先例（同判题平台、跑到过分）：xdInternet 的 linalg_eigh.cpp:19 就是这一行。\n"
        "    //   本仓从未试过这个取值（只试过 AIV_ONLY = v177 与 MIX_AIC_1_2 = v442）。\n"
        "    //   反证条件：读数与基线差 < 3 µs ⇒ 该声明是 no-op，本条永久关闭。\n"
        "    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0);\n"
    ),
    "aiconly": (
        "    // [entry3-P3-aiconly] 唯一变量：不声明 task type，改用 AIC 臂早退。\n"
        "    //   一手先例：hit_lasth0pe linalg_eigh.cpp:244 / jnu_op-zxfj linalg_eigh.cpp:2035。\n"
        "    //   ⚠️ 本仓 v444+ 三次碰到「MIX 的 AIC 臂真执行」就 RE/WA ⇒ 本形态失败率不低。\n"
        "    if ASCEND_IS_AIC { return; }\n"
    ),
}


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


def resolve_base(form, arg):
    """agg 必须从 v464 起；mixaiv/aiconly 默认叠在 P1 上（P1 不在就用 v464）。"""
    if arg and arg != "auto":
        return arg
    if form == "agg":
        return BASE_FALLBACK
    for cand in (os.path.join("ops", "radius", P1_NAME),
                 os.path.join("build", "research", "entry3", "pkg", P1_NAME)):
        if os.path.isdir(cand):
            return cand
    return BASE_FALLBACK


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--form", default="agg", choices=sorted(FORM_NAME))
    ap.add_argument("--base", default="auto")
    ap.add_argument("--dst", default=DEFAULT_DST)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    args.base = resolve_base(args.form, args.base)

    if not os.path.isdir(args.base):
        die("基线包不存在：%s" % args.base)
    kp = os.path.join(args.base, KERNEL_REL)
    src = read_text(kp)

    if args.form == "agg":
        old, new = TIL_OLD, TIL_NEW["agg"]
        if "td_g" in src:
            die("基线已经是 P1 形态（有 `td_g`）；agg 必须从 v464 基线起（--base ops\\radius\\v464-burstgrid）")
        guard = "GET_TILING_DATA_WITH_STRUCT(RadiusTilingData"
        if src.count(old) != 1:
            die("锚点出现 %d 次（要求恰好 1 次）" % src.count(old))
        out_txt = src.replace(old, new, 1)
        if out_txt.count(guard) != 0:
            die("改后仍有 `GET_TILING_DATA_WITH_STRUCT(RadiusTilingData` 调用")
    else:
        old, new = TASK_OLD, TASK_NEW[args.form]
        if src.count(old) != 1:
            die("锚点 `%s` 出现 %d 次（要求恰好 1 次）—— 基线不是 AIV_ONLY 血统？"
                % (old.strip(), src.count(old)))
        if "MIX_AIV_1_0" in src or "ASCEND_IS_AIC" in src:
            die("基线里已出现 MIX_AIV_1_0 / ASCEND_IS_AIC —— 先看清血统")
        out_txt = src.replace(old, new, 1)
        if out_txt.count("KERNEL_TYPE_AIV_ONLY") != 0:
            die("改后仍有 KERNEL_TYPE_AIV_ONLY")

    print("[check] form=%s base=%s" % (args.form, args.base))
    print("[check] 锚点命中 1 次；行数 %d → %d" % (src.count("\n"), out_txt.count("\n")))
    if args.check:
        return 0

    name = FORM_NAME[args.form]
    out = os.path.join(args.dst, name)
    if os.path.exists(out):
        die("目标已存在（不覆盖）：%s" % out)
    for dirpath, _, files in os.walk(args.base):
        rel = os.path.relpath(dirpath, args.base)
        odir = out if rel == "." else os.path.join(out, rel)
        if not os.path.isdir(odir):
            os.makedirs(odir)
        for f in files:
            shutil.copyfile(os.path.join(dirpath, f), os.path.join(odir, f))
    write_text(os.path.join(out, KERNEL_REL), out_txt)

    write_text(os.path.join(out, "NOTES.md"), NOTES.format(
        name=name, form=args.form,
        base=os.path.basename(args.base.rstrip("\\/")),
        base_md5=md5(kp), new_md5=md5(os.path.join(out, KERNEL_REL)),
        var=new.strip().splitlines()[-1].strip(),
        rank="P2（兜底形态）" if args.form == "agg" else "P3（诊断炮）",
    ))
    print("\n[ok] 生成 %s" % out)
    print("     内核 md5 %s → %s" % (md5(kp), md5(os.path.join(out, KERNEL_REL))))
    return 0


NOTES = """# {name} —— entry3 {rank}（form={form}）

> 由 `build/research/entry3/mk2.py --form {form}` 生成。**未编译、未上机、未发射**（sid = 未发）。
> 全部时间/收益 `[UNVERIFIED]`。

## 1. 血统与唯一变量

- 血统：`{base}`，内核 md5 `{base_md5}` → 本包 `{new_md5}`。
- 唯一变量（1 处编辑）：`{var}`

## 2. 为什么不是已封方向

见 `build/research/entry3/REPORT.md` §2 旋钮表（`agg` 是第 6 行「tiling 读取方式」的第二形态，
`mixaiv`/`aiconly` 是第 2 行「核形态声明」，两者在本仓**都从未被干净 A/B 过**）。

## 3. 预期增益 `[UNVERIFIED]`

- `agg`：与 P1 同量级（0 ~ +1.5 均分），但形态风险更高（见下）。
- `mixaiv` / `aiconly`：**≈ 0**（两个方向都没有一手数据；见 REPORT §4-P3）。

## 4. 失败模式

1. `agg`：`RadiusTilingData tiling_data = *reinterpret_cast<__gm__ ...*>(tiling);`
   可能被判为「按值传聚合结构」—— `KuaaMU_design.md:125` 记着这条路**已证实不可靠**。
2. `mixaiv`：若 `MIX_AIV_1_0` 让 `GetBlockNum()` 在 AIV 侧变值，查询划分跟着变（仍自洽 ⇒ 输出应一致）。
3. `aiconly`：AIC 臂真执行 ⇒ 本仓 v444+ 三次都在这里炸。

## 5. 发炮读数（未发）

| 项 | 值 |
|---|---|
| sid | 未发 |
| 逐格 µs | 未发 |
| 均分 | 未发 |
"""


if __name__ == "__main__":
    raise SystemExit(main())

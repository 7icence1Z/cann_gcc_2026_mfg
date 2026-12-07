# -*- coding: utf-8 -*-
"""wr511 ladder —— 在 `_pkg511` 上加 4 级「早退阶梯」，一次 run 就能把任一大格的耗时
拆成 **入口 / 造表+查询准备 / 装载 / 扫描 / 空槽+写出** 五段。

diag 位（追加，bit0/bit1/bit3..bit8 已被 wr511_mk 占用；512..4096 是空的）：

    512  (1<<9)  进入 `RadiusGridScan`、算完 `canScan` 就 `return true`      ⇒ 平台启动 + tiling + 核唤醒
    1024 (1<<10) 造表与查询准备（qy/qbase/qfl 那段）做完、进分块循环前       ⇒ + 造表 + 准备
    2048 (1<<11) 第一块装载（DMA + 3×Duplicate + 3×Gather）做完、查询循环前  ⇒ + 装载
    4096 (1<<12) 全部块的查询扫描做完、空槽收尾/攒批落 GM 之前               ⇒ + 扫描
    d0（0）      正常 ⇒ 再 + 空槽填充 + 写出

`diag == 0` 时这四行全是 `& 0` 恒假 ⇒ 语义与 v511 逐位相同（`_suite_vec` 可验）。
⚠️ diag != 0 时输出是垃圾，**永不提交判题**。

用法：`python -X utf8 -B build/devlab/wr/wr511_ladder.py`（先把 `_pkg511` 生成好）
      `python -X utf8 -B build/devlab/wr/wr511_mk.py build/devlab/wr/_pkg511`
"""
import hashlib
import io
import pathlib
import shutil

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE / "_pkg511"
OUT = HERE / "_pkg511L"

RUNGS = [
    ("        if ((a.diag & 512u) != 0u) { return true; }   // [ladder] R1 入口\n",
     "    const bool canScan = (a.r > 0.0f) || (a.r2 > 0.0f);\n",
     "after"),
    ("        if ((a.diag & 1024u) != 0u) { return true; }  // [ladder] R2 造表+准备\n",
     "        for (int64_t nbase = 0; nbase < n && remain > 0; nbase += NB) {\n",
     "before"),
    ("            if ((a.diag & 2048u) != 0u && nbase == 0) { return true; }  // [ladder] R3 装载\n",
     "            // ---- 逐查询：一次稠密向量扫描 + 位压缩 + 压缩下标（零标量复核）----\n",
     "before"),
    ("        if ((a.diag & 4096u) != 0u) { return true; }  // [ladder] R4 扫描\n",
     "        // ---- 空槽收尾：(-1,-1)（第 125 炮定案，v332 同口径）----\n",
     "before"),
]

if OUT.exists():
    shutil.rmtree(OUT)
shutil.copytree(SRC, OUT)

k = OUT / "op_kernel/radius.cpp"
t = io.open(k, encoding="utf-8").read()
doc = io.open(OUT / "op_kernel/radius_tiling.h", encoding="utf-8").read()
assert "diag" in doc, "先跑 wr511_mk.py 生成带 diag 字段的 _pkg511"

for ins, anchor, where in RUNGS:
    assert t.count(anchor) == 1, (t.count(anchor), anchor[:60])
    new = (anchor + ins) if where == "after" else (ins + anchor)
    t = t.replace(anchor, new)

io.open(k, "w", encoding="utf-8", newline="\n").write(t)
md5 = hashlib.md5(k.read_bytes().replace(b"\r\n", b"\n")).hexdigest().upper()
print("KERNEL_MD5=", md5)
print("rungs =", sum(t.count("// [ladder]") for _ in [0]))
print("PKG=", OUT)

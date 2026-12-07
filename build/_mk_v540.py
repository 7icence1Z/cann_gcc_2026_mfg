# -*- coding: utf-8 -*-
"""v540-plane —— 小 n 的 fp32 走「按步长平面 DMA」，跳过索引表与 3 次 Gather。

依据（全可查）：
  · `radius.cpp` L1189–L1230 里本来就写着 `#if NRC_GM_PLANE` 的平面臂（`#define NRC_GM_PLANE 0` 关着）：
    它把 c0/c1/c2 用 3 条 `DataCopyPad(blockCount=nvu, blockLen=4, srcStride=(DD-1)*4)` 直接抓出来，
    既不需要 `ix` 索引表（省 ntab/2 次 64 位标量 SetValue），也不需要 3 条 `Gather`。
    L1073–L1095 还留着它自带的语义自检（8 点逐元素对 GM 真值），说明这条臂是**测过**的。
  · ENTRY_DECOMP（真机）：`造表后即 return` 的增量 = +2.1/+10.1/+10.3/**+16.7**/+19.1 µs @ n=320/900/1025/2048/4097
    ⇒ **造表 ≈ 20 ns/表项**，n=1024 时约 10 µs。而 c1 全格只读 18.5 µs、榜首 5.3 µs
    ⇒ 「小 n 格的造表」就是那笔钱。
  · 但平面 DMA 是 **nvu 个 4 B 小块**，每块有固定开销 ⇒ 对大 n（c3/c4/c5/c6，n≥16384）会明显变慢。
  ⇒ **本发按 n 门控**：只有 `!FP16 && 8 <= n <= 4096` 走平面臂；其余（含全部 ms 格与你 fp16 格）逐字节走原路。

⚠️ 一个变量：把三处编译期门（造表 `#if !NRC_GM_PLANE`、装载 `#if NRC_GM_PLANE`/`#else`）改成同一个运行时 `planeG`。
   `NRC_GM_PLANE` 常量仍是 0 ⇒ `UNIT` / UB 偏移 / 表容量**一个字节都没动**（不动布局是刻意的）。

用法：`python -X utf8 -B build/_mk_v540.py`
"""
import hashlib
import io
import pathlib
import shutil

ROOT = pathlib.Path(__file__).resolve().parents[1]
BASE = ROOT / "ops" / "radius" / "v511-f2cast"
OUT = ROOT / "ops" / "radius" / "v540-plane"

if OUT.exists():
    shutil.rmtree(OUT)
shutil.copytree(BASE, OUT)

k = OUT / "op_kernel/radius.cpp"
t = io.open(k, encoding="utf-8").read()

EDITS = [
    # ---- 1. 造表：加运行时门 + 定义 planeG ----
    ("    const uint32_t ntab = (uint32_t)((n < NB) ? n : NB);\n"
     "\n"
     "#if !NRC_GM_PLANE\n",
     "    const uint32_t ntab = (uint32_t)((n < NB) ? n : NB);\n"
     "\n"
     "    // [v540 · 本发唯一变量] 平面臂从编译期改成运行时门：**只给小 n 的 fp32** 走。\n"
     "    //   依据：真机 ENTRY_DECOMP 读出造表 20 ns/表项 ⇒ n=1024 时 ~10 us（c1 全格才 18.5 us）；\n"
     "    //   平面 DMA 是 nvu 个 4 B 小块，块开销随 n 线性 ⇒ 大 n（c3/c4/c5/c6）必须走老路。\n"
     "    //   `NRC_GM_PLANE` 常量仍为 0 ⇒ UNIT / UB 偏移 / 表容量一个字节不动。\n"
     "    const bool planeG = (!FP16) && (n >= 8) && (n <= 4096);\n"
     "    if (!planeG) {\n"),
    # ---- 2. 造表块收尾 ----
    ("        if (e < ntab) { ix.SetValue(e, e * st); }\n"
     "    }\n"
     "#endif\n",
     "        if (e < ntab) { ix.SetValue(e, e * st); }\n"
     "    }\n"
     "    }\n"),
    # ---- 3. 装载：平面臂 ----
    ("#if NRC_GM_PLANE\n"
     "            DataCopyExtParams cpp;\n",
     "            if (planeG) {\n"
     "            DataCopyExtParams cpp;\n"),
    # ---- 4. 装载：老路 ----
    ("#else\n"
     "            const uint32_t nf8 = (uint32_t)(((valid * DD) + 7) & ~((int64_t)7));\n",
     "            } else {\n"
     "            const uint32_t nf8 = (uint32_t)(((valid * DD) + 7) & ~((int64_t)7));\n"),
    # ---- 4b. 平面臂必须补尾段：老路每块先 Duplicate(GRID_FAR) 整段再覆盖，[nvu,NB) 恒安全；
    #          平面臂不铺底 ⇒ 上一块的数据会留在尾段里（n=1025 的第二块就是 1 个点）。
    ("            if (DD == 3) { DataCopyPad(c2, gx[(uint32_t)(nbase * DD) + 2u], cpp, ppp); }\n"
     "            SetFlag<HardEvent::MTE2_V>(0);\n"
     "            WaitFlag<HardEvent::MTE2_V>(0);\n",
     "            if (DD == 3) { DataCopyPad(c2, gx[(uint32_t)(nbase * DD) + 2u], cpp, ppp); }\n"
     "            SetFlag<HardEvent::MTE2_V>(0);\n"
     "            WaitFlag<HardEvent::MTE2_V>(0);\n"
     "            // [v540] 尾段 [nvu,NB) 必须也写成 GRID_FAR：老路是先整段铺底再 Gather 覆盖，\n"
     "            //   平面臂没有铺底 ⇒ 不补的话尾段是**上一块的坐标**（n=1025 的第二块只有 1 个点）。\n"
     "            if (nvu < (uint32_t)NB) {\n"
     "                const uint32_t ntl = (uint32_t)NB - nvu;\n"
     "                Duplicate(c0[nvu], GRID_FAR, ntl);\n"
     "                Duplicate(c1[nvu], GRID_FAR, ntl);\n"
     "                if (DD == 3) { Duplicate(c2[nvu], GRID_FAR, ntl); }\n"
     "                PipeBarrier<PIPE_V>();\n"
     "            }\n"),
    # ---- 5. 装载块收尾 ----
    ("            //   越写出来的污染位由 GRID_FAR = 1e30 平方成 inf 挡住。少一层未经真机证的屏障舞。\n"
     "#endif\n",
     "            //   越写出来的污染位由 GRID_FAR = 1e30 平方成 inf 挡住。少一层未经真机证的屏障舞。\n"
     "            }\n"),
]
for old, new in EDITS:
    assert t.count(old) == 1, (t.count(old), old[:50])
    t = t.replace(old, new)

io.open(k, "w", encoding="utf-8", newline="\n").write(t)

md5 = hashlib.md5(k.read_bytes().replace(b"\r\n", b"\n")).hexdigest().upper()
bmd5 = hashlib.md5((BASE / "op_kernel/radius.cpp").read_bytes()
                   .replace(b"\r\n", b"\n")).hexdigest().upper()
src = io.open(k, encoding="utf-8").read()
print("kernel md5 =", md5)
print("base   md5 =", bmd5)
print("lines =", src.count("\n") + 1)
print("gates:", src.count("planeG"), " NRC_GM_PLANE 仍为 0 =", "#define NRC_GM_PLANE 0" in src)

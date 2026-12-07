# -*- coding: utf-8 -*-
"""v971-tabfloat 唯一变量落地脚本：把 RadiusGridScan 里活着的字节偏移表
   `ix[e] = e*(DD*4)` 的 ntab/2 次标量 64 位 `SetValue` 换成
   「8 次标量种子 + 6~8 次浮点倍长 `Adds` + 1 次 float->int32 `Cast`」。

   只做三处外科手术（全部带断言，找不到就报错退出，绝不半途写文件）：
     A. 删 `ix64` 声明（它唯一的消费者是被替换掉的循环）
     B. `(void)oIX;` 那一行改注释（oIX 从"空槽"变成"float 草稿"）
     C. 替换造表块：注释 8 行 + 代码 10 行 -> 新注释 + 12 行代码

   输出一律 LF（newline=''），写完自检 CRLF==0。
"""
import hashlib
import sys
from pathlib import Path

PKG = Path("ops/radius/v971-tabfloat")
SRC = PKG / "op_kernel/radius.cpp"
PARENT_MD5 = "04D9720CD00CDCC59E1D0FC2E75D74BB"   # v870-slim-mech 内核 md5（血统锚点）

text = SRC.read_text(encoding="utf-8", newline="")
orig_md5 = hashlib.md5(SRC.read_bytes()).hexdigest().upper()
if orig_md5 != PARENT_MD5:
    sys.exit("REFUSE: 起点内核 md5 %s != 血统 %s（说明复制不干净）" % (orig_md5, PARENT_MD5))
if "\r\n" in text:
    sys.exit("REFUSE: 起点内核含 CRLF")

lines = text.split("\n")

# ---------------------------------------------------------------- A: 删 ix64
hits = [i for i, L in enumerate(lines) if "ix64(" in L]
if len(hits) != 1:
    sys.exit("REFUSE: ix64 声明行命中 %d 次（期望 1）" % len(hits))
ia = hits[0]
assert lines[ia].strip().startswith("LocalTensor<int64_t>  ix64"), lines[ia]
lines[ia] = ("    // [v971] `ix64`（64 位并写视图）已删：它的唯一消费者是下面被替换掉的标量造表循环。")

# ---------------------------------------------------- B: (void)oIX 改注释
hits = [i for i, L in enumerate(lines) if "(void)oIX;" in L]
if len(hits) != 1:
    sys.exit("REFUSE: (void)oIX 命中 %d 次（期望 1）" % len(hits))
ib = hits[0]
lines[ib] = ("    // [v971] `oIX` 槽重新启用：造表期间当 float 草稿（NB*4 B，64 B 对齐，见造表段）。")

# ------------------------------------------------------------ C: 替换造表块
anchor_if = [i for i, L in enumerate(lines) if L.strip() == "#if !NRC_GM_PLANE"]
anchor_st = [i for i, L in enumerate(lines) if L.strip() == "const uint32_t st = (uint32_t)(DD * 4);"]
anchor_lp = [i for i, L in enumerate(lines) if L.strip() == "ix64.SetValue(e >> 1, (int64_t)((hi << 32) | lo));"]
anchor_end = [i for i, L in enumerate(lines) if L.strip() == "if (e < ntab) { ix.SetValue(e, e * st); }"]
if not (len(anchor_st) == 1 and len(anchor_lp) == 1 and len(anchor_end) == 1 and len(anchor_if) >= 1):
    sys.exit("REFUSE: 造表块锚点不唯一 st=%d lp=%d end=%d if=%d"
             % (len(anchor_st), len(anchor_lp), len(anchor_end), len(anchor_if)))
j_st, j_lp, j_end = anchor_st[0], anchor_lp[0], anchor_end[0]
# `#if !NRC_GM_PLANE` 在本模板里出现多次 ⇒ 取 j_st 之前最近的那一个
above = [i for i in anchor_if if i < j_st]
if not above:
    sys.exit("REFUSE: 造表块上方找不到 #if !NRC_GM_PLANE")
j_if = above[-1]

# 结构断言：块形状必须是  if / cmt1 / cmt2..cmt7 / { / st / e / for / lo / hi / lp / } / ifend / } / #endif
i_open = j_st - 1
i_close = j_end + 1
assert lines[i_open].strip() == "{", repr(lines[i_open])
assert lines[i_close].strip() == "}", repr(lines[i_close])
assert lines[i_close + 1].strip() == "#endif", repr(lines[i_close + 1])
assert j_if == i_open - 8, "注释行数不是 8（%d）" % (i_open - j_if)
assert "v429" in lines[j_if + 2], repr(lines[j_if + 2])
assert lines[j_if + 1].lstrip().startswith("//"), repr(lines[j_if + 1])

NEW = [
    "    // ===== [v971 · 唯一变量] 造表：ntab/2 次标量 `SetValue` → 8 次种子 + 6~8 次浮点倍长 `Adds` + 1 次 `Cast` =====",
    "    //   旧路每核 ntab/2 次 64 位标量 UB 存（c1/c7/c8 上 ntab≈448 ⇒ 224 次 ≈1.1 µs/核，占 c1 的 12%）。",
    "    //   新路借空槽 `oIX` 当 float 草稿：种 8 项 → `Adds(ft+len,ft,st*len,cnt)` 倍长（cnt<=len ⇒ 读写不交叠）→ `Cast` 落地；",
    "    //   `st*e<=49140<2^24` ⇒ float 精确 ⇒ 逐位等于 `e*st`。全程**不用 int32 向量算术**（§0.5 已封四发都死在那族），",
    "    //   只用本文件在跑的两条：float `Adds`（L1521）＋ float→int32 `Cast`（L1569）。UB 不新增槽。",
    "    {",
    "        const uint32_t st = (uint32_t)(DD * 4);",
    "        LocalTensor<float>   ft  (TPosition::VECCALC, oIX, (uint32_t)NB);",
    "        LocalTensor<int32_t> ixt (TPosition::VECCALC, oIXB, (uint32_t)NB);",
    "        uint32_t len = (ntab < 8u) ? ntab : 8u;",
    "        for (uint32_t e = 0; e < len; ++e) { ft.SetValue(e, (float)(e * st)); }",
    "        PipeBarrier<PIPE_ALL>();",
    "        while (len < ntab) {",
    "            const uint32_t cnt = ((ntab - len) < len) ? (ntab - len) : len;",
    "            LocalTensor<float> ftd(TPosition::VECCALC, oIX + (uint32_t)(len * 4u), (uint32_t)cnt);",
    "            Adds(ftd, ft, (float)(st * len), (int32_t)cnt);",
    "            PipeBarrier<PIPE_V>();",
    "            len += cnt;",
    "        }",
    "        Cast(ixt, ft, RoundMode::CAST_ROUND, (int32_t)ntab);",
    "    }",
]

out = lines[:j_if + 1] + NEW + lines[i_close + 1:]
newtext = "\n".join(out)
if "\r\n" in newtext:
    sys.exit("REFUSE: 产物含 CRLF")
if any(("ix64.SetValue" in L) or ("[v429" in L) for L in out):
    sys.exit("REFUSE: 旧机制残留（[v429 / ix64.SetValue）")
SRC.write_text(newtext, encoding="utf-8", newline="")

raw = SRC.read_bytes()
print("old_md5 =", orig_md5)
print("new_md5 =", hashlib.md5(raw).hexdigest().upper())
print("bytes   =", len(raw), " (parent 131316, delta %+d)" % (len(raw) - 131316))
print("CRLF    =", raw.count(b"\r\n"), " LF =", raw.count(b"\n"))
print("lines   =", newtext.count("\n"))
